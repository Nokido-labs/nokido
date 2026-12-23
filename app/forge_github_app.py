# -*- coding: utf-8 -*-
"""
app/forge_github_app.py — Authentification App GitHub (nokido-agent) et commits signés.

Phase 1 :
- Jeton JWT RS256 signé avec la clé privée de l'App (iat=now-60, exp<=10 min, iss=app_id),
  mis en cache tant que `exp - 5 min > now`.
- Jeton d'installation via POST /app/installations/{id}/access_tokens, mis en cache jusqu'à
  `expires_at - 5 min > now`.
- Clé absente ou illisible : erreur explicite mentionnant ILLISIBLE, sans jamais se replier
  sur un jeton owner.
- `commit_signe` via GraphQL `createCommitOnBranch` avec `expectedHeadOid` (refus si tête
  divergente) et garde de rôle (`config/nokido_bot.json` -> `roles`).
"""
from __future__ import annotations

import base64
import fnmatch
import hashlib
import json
import logging
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

__FORGE_COLOR__ = "gouvernance/github-app"

_log = logging.getLogger("forge.github_app")

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "nokido_bot.json"
PRIVATE_KEY_SECRET_NAME = "NOKIDO_AGENT_APP_PRIVATE_KEY"
GITHUB_API_URL = "https://api.github.com"
GITHUB_GRAPHQL_URL = "https://api.github.com/graphql"

JWT_TTL_S = 540  # 9 min : avec iat = now - 60, exp - iat = 600s (<= 10 min) et exp - now <= 10 min
CACHE_REFRESH_MARGIN_S = 300  # 5 min
MAX_LOT_BASE64_BYTES = 20 * 1024 * 1024  # 20 Mo max par lot createCommitOnBranch

_GRAPHQL_CREATE_COMMIT = """
mutation ($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) {
    commit {
      oid
      url
    }
  }
}
""".strip()

# Caches mémoire bornés par identifiant (app_id / (installation_id, depot))
_JWT_CACHE: dict[str, tuple[str, int, str]] = {}
_INSTALLATION_TOKEN_CACHE: dict[tuple[str, str, tuple[tuple[str, str], ...]], tuple[str, float]] = {}
# Moindre privilege : `contents` seul partout ; la voie PR ajoute `pull_requests` (22/12 : POST /pulls rendait 403
# « Resource not accessible by integration », le droit de l'App n'etait jamais demande pour le jeton).
PERMISSIONS_JETON_DEFAUT = {"contents": "write"}
PERMISSIONS_JETON_PR = {"contents": "write", "pull_requests": "write"}


class GitHubAppError(RuntimeError):
    """Erreur de base pour les opérations de l'App GitHub nokido-agent."""


class PrivateKeyUnreadableError(GitHubAppError):
    """Clé privée absente ou ILLISIBLE (aucun repli vers le jeton owner)."""


class GitHubAppGuardError(GitHubAppError):
    """Refus par garde de rôle ou protection de branche/dépôt."""


class GitHubAppAPIError(GitHubAppError):
    """Erreur HTTP ou GraphQL renvoyée par l'API GitHub."""


class HeadDivergedError(GitHubAppAPIError):
    """La tête distante ne correspond pas à `expectedHeadOid` (refus d'écrasement)."""


def clear_caches() -> None:
    """Vide les caches mémoire JWT et jeton d'installation (utile en test)."""
    _JWT_CACHE.clear()
    _INSTALLATION_TOKEN_CACHE.clear()


def charger_config_bot(config_path: Path | None = None) -> dict[str, Any]:
    """Charge la configuration du bot depuis `config/nokido_bot.json`."""
    chemin = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    try:
        donnees = json.loads(chemin.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise GitHubAppError(f"Configuration bot illisible ({chemin}): {type(exc).__name__}") from exc
    if not isinstance(donnees, dict):
        raise GitHubAppError(f"Configuration bot invalide ({chemin}): objet JSON attendu")
    return donnees


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _get_secret_coffre(secret_name: str) -> Optional[str]:
    """Lit la clé privée uniquement via `forge_secrets.get_secret` (jamais de repli owner)."""
    get_secret_fn = None
    for mod_name in ("nokido_agent.app.forge_secrets", "app.forge_secrets", "forge_secrets"):
        try:
            mod = __import__(mod_name, fromlist=["get_secret"])
            get_secret_fn = getattr(mod, "get_secret", None)
            if callable(get_secret_fn):
                break
        except ImportError:  # muet-ok : chaine de noms d'import, l'absence finale leve plus bas
            continue
    if get_secret_fn is None:
        raise PrivateKeyUnreadableError(
            f"Coffre forge_secrets ILLISIBLE pour {secret_name} : aucun repli vers le jeton owner"
        )
    try:
        return get_secret_fn(secret_name, required=False)
    except Exception as exc:  # noqa: BLE001
        raise PrivateKeyUnreadableError(
            f"Clé privée {secret_name} ILLISIBLE dans le coffre ({type(exc).__name__}) : "
            "aucun repli vers le jeton owner"
        ) from exc


def _charger_cle_rsa(
    private_key: str | bytes | None = None,
    secret_name: str = PRIVATE_KEY_SECRET_NAME,
) -> tuple[Any, str]:
    """Charge une clé privée RSA PEM et retourne `(cle_rsa, empreinte_sha256)`."""
    if private_key is None:
        raw = _get_secret_coffre(secret_name)
    else:
        raw = private_key

    if not raw or (isinstance(raw, str) and not raw.strip()):
        raise PrivateKeyUnreadableError(
            f"Clé privée {secret_name} absente ou ILLISIBLE : aucun repli vers le jeton owner"
        )

    pem_bytes = raw.encode("utf-8") if isinstance(raw, str) else bytes(raw)
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey

        key_obj = serialization.load_pem_private_key(pem_bytes, password=None)
    except Exception as exc:  # noqa: BLE001
        raise PrivateKeyUnreadableError(
            f"Clé privée {secret_name} ILLISIBLE (PEM invalide: {type(exc).__name__}) : "
            "aucun repli vers le jeton owner"
        ) from exc

    if not isinstance(key_obj, RSAPrivateKey):
        raise PrivateKeyUnreadableError(
            f"Clé privée {secret_name} ILLISIBLE (clé RSA requise pour RS256)"
        )

    empreinte = hashlib.sha256(pem_bytes).hexdigest()[:16]
    return key_obj, empreinte


def get_app_jwt(
    app_id: int | str | None = None,
    private_key: str | bytes | None = None,
    *,
    config_path: Path | None = None,
    now_fn: Callable[[], float] = time.time,
    force_refresh: bool = False,
) -> str:
    """
    Génère ou renvoie depuis le cache un JWT RS256 pour l'App GitHub.

    Claims :
    - `iat = now - 60`
    - `exp = now + 540` (`exp - iat = 600 s <= 10 min`, `exp - now <= 10 min`)
    - `iss = str(app_id)`

    Cache conservé tant que `exp - 5 min > now`.
    """
    cfg = None
    if app_id is None:
        cfg = charger_config_bot(config_path)
        app_id = cfg.get("app_id")
    if app_id is None or str(app_id).strip() == "":
        raise GitHubAppError("app_id manquant pour générer le JWT de l'App GitHub")

    secret_name = PRIVATE_KEY_SECRET_NAME
    if cfg is not None and cfg.get("private_key_secret"):
        secret_name = str(cfg["private_key_secret"])

    rsa_key, key_fp = _charger_cle_rsa(private_key=private_key, secret_name=secret_name)
    cache_key = str(app_id)
    now = int(now_fn())

    if not force_refresh and cache_key in _JWT_CACHE:
        cached_jwt, cached_exp, cached_fp = _JWT_CACHE[cache_key]
        if cached_fp == key_fp and (cached_exp - CACHE_REFRESH_MARGIN_S) > now:
            return cached_jwt

    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    iat = now - 60
    exp = now + JWT_TTL_S
    header_b64 = _b64url_encode(
        json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    payload_b64 = _b64url_encode(
        json.dumps({"iat": iat, "exp": exp, "iss": str(app_id)}, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = rsa_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    jwt_token = f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"

    _JWT_CACHE[cache_key] = (jwt_token, exp, key_fp)
    _log.debug("JWT App GitHub généré (app_id=%s, exp=%d)", app_id, exp)
    return jwt_token


def _default_http_request(
    method: str,
    url: str,
    headers: dict[str, str],
    json_body: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict[str, Any]]:
    """Transport HTTP JSON via la bibliothèque standard (sans journaliser les en-têtes)."""
    data = json.dumps(json_body).encode("utf-8") if json_body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 200))
            raw = resp.read().decode("utf-8") or "{}"
            return status, json.loads(raw)
    except urllib.error.HTTPError as err:
        raw_err = err.read().decode("utf-8", errors="replace") if err.fp else "{}"
        try:
            body = json.loads(raw_err)
        except Exception:  # noqa: BLE001
            body = {"message": raw_err}
        return int(err.code), body


def _default_http_post(
    url: str,
    headers: dict[str, str],
    json_body: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict[str, Any]]:
    """Transport HTTP POST JSON via la bibliothèque standard (sans journaliser les en-têtes)."""
    return _default_http_request("POST", url, headers, json_body=json_body, timeout=timeout)


def _default_http_put(
    url: str,
    headers: dict[str, str],
    json_body: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict[str, Any]]:
    """Transport HTTP PUT JSON via la bibliothèque standard (sans journaliser les en-têtes)."""
    return _default_http_request("PUT", url, headers, json_body=json_body, timeout=timeout)


def _default_http_get(
    url: str,
    headers: dict[str, str],
    timeout: float = 30.0,
) -> tuple[int, dict[str, Any]]:
    """Transport HTTP GET JSON via la bibliothèque standard (sans journaliser les en-têtes)."""
    return _default_http_request("GET", url, headers, json_body=None, timeout=timeout)


def _parse_iso_timestamp(value: str | None, fallback_ts: float) -> float:
    if not value:
        return fallback_ts
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def get_installation_token(
    installation_id: int | str | None = None,
    *,
    depot: str | None = None,
    app_id: int | str | None = None,
    private_key: str | bytes | None = None,
    config_path: Path | None = None,
    http_post: Callable[[str, dict[str, str], dict[str, Any] | None], tuple[int, dict[str, Any]]] | None = None,
    now_fn: Callable[[], float] = time.time,
    force_refresh: bool = False,
    api_url: str = GITHUB_API_URL,
    permissions: dict[str, str] | None = None,
) -> str:
    """
    Obtient ou renvoie depuis le cache un jeton d'installation GitHub App restreint à `depot`.

    POST `/app/installations/{installation_id}/access_tokens` avec le JWT App et le corps
    `{"repositories": ["<nom sans owner>"], "permissions": permissions}` (défaut `PERMISSIONS_JETON_DEFAUT`).
    Cache conservé par `(installation_id, depot, permissions)` tant que `expires_at - 5 min > now` : un jeton
    n'est jamais resservi à un appel qui demande d'autres droits.
    """
    droits = dict(PERMISSIONS_JETON_DEFAUT if permissions is None else permissions)
    if not droits:
        raise GitHubAppError("permissions vides : GitHub accorderait TOUS les droits de l'App")
    if installation_id is None or app_id is None:
        cfg = charger_config_bot(config_path)
        if installation_id is None:
            installation_id = cfg.get("installation_id")
        if app_id is None:
            app_id = cfg.get("app_id")

    if installation_id is None or str(installation_id).strip() == "":
        raise GitHubAppError("installation_id manquant pour obtenir le jeton d'installation")

    depot_clean = (depot or "").strip() if isinstance(depot, str) else ""
    if not depot_clean:
        raise GitHubAppError("depot obligatoire pour obtenir un jeton d'installation restreint")
    repo_name = depot_clean.rsplit("/", 1)[-1].strip()
    if not repo_name:
        raise GitHubAppError(f"Format de dépôt invalide pour le jeton d'installation : {depot!r}")

    cache_key = (str(installation_id), depot_clean.lower(), tuple(sorted(droits.items())))
    now = float(now_fn())
    if not force_refresh and cache_key in _INSTALLATION_TOKEN_CACHE:
        cached_token, cached_exp = _INSTALLATION_TOKEN_CACHE[cache_key]
        if (cached_exp - CACHE_REFRESH_MARGIN_S) > now:
            return cached_token

    jwt_token = get_app_jwt(
        app_id=app_id,
        private_key=private_key,
        config_path=config_path,
        now_fn=now_fn,
    )
    transport = http_post or _default_http_post
    url = f"{api_url.rstrip('/')}/app/installations/{installation_id}/access_tokens"
    headers = {
        "Authorization": f"Bearer {jwt_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
    }
    token_body = {
        "repositories": [repo_name],
        "permissions": droits,
    }
    status, body = transport(url, headers, token_body)
    if status < 200 or status >= 300:
        msg = body.get("message", "Erreur API GitHub") if isinstance(body, dict) else str(body)
        raise GitHubAppAPIError(
            f"Échec POST access_tokens (installation_id={installation_id}, status={status}): {msg}"
        )

    token = body.get("token") if isinstance(body, dict) else None
    if not token or not isinstance(token, str):
        raise GitHubAppAPIError("Réponse access_tokens invalide : champ 'token' absent")

    expires_at_ts = _parse_iso_timestamp(body.get("expires_at"), fallback_ts=now + 3600.0)
    _INSTALLATION_TOKEN_CACHE[cache_key] = (token, expires_at_ts)
    _log.debug(
        "Jeton d'installation GitHub App mis en cache (installation_id=%s, exp=%.0f)",
        installation_id,
        expires_at_ts,
    )
    return token


def _extraire_roles_valides(
    cfg: dict[str, Any],
) -> dict[str, list[tuple[str, list[str], list[str]]]]:
    """Valide la structure `roles` (objet -> listes de `{depot, branches, tags?}`) et la normalise."""
    roles = cfg.get("roles")
    if not isinstance(roles, dict) or not roles:
        raise GitHubAppGuardError("Configuration 'roles' absente ou mal formée (objet attendu)")

    valides: dict[str, list[tuple[str, list[str], list[str]]]] = {}
    for nom_role, entrees in roles.items():
        if not isinstance(nom_role, str) or not nom_role.strip() or not isinstance(entrees, list):
            raise GitHubAppGuardError(f"Configuration 'roles[{nom_role!r}]' mal formée (liste attendue)")
        cibles: list[tuple[str, list[str], list[str]]] = []
        for entree in entrees:
            if not isinstance(entree, dict):
                raise GitHubAppGuardError(f"Entrée de rôle mal formée pour {nom_role!r} (objet attendu)")
            depot = entree.get("depot")
            branches = entree.get("branches")
            tags = entree.get("tags")
            if not isinstance(depot, str) or "/" not in depot.strip():
                raise GitHubAppGuardError(f"Champ 'depot' invalide dans roles[{nom_role!r}]")
            if (
                not isinstance(branches, list)
                or not branches
                or any(not isinstance(b, str) or not b.strip() for b in branches)
            ):
                raise GitHubAppGuardError(f"Champ 'branches' invalide dans roles[{nom_role!r}]")
            if tags is None:
                tags_clean: list[str] = []
            elif isinstance(tags, list) and all(isinstance(t, str) and t.strip() for t in tags):
                tags_clean = [t.strip() for t in tags]
            else:
                raise GitHubAppGuardError(f"Champ 'tags' invalide dans roles[{nom_role!r}]")
            cibles.append((depot.strip().lower(), [b.strip() for b in branches], tags_clean))
        valides[nom_role.strip()] = cibles
    return valides


def verifier_cible(
    role: str | None,
    depot: str | None,
    branche: str | None = None,
    config_path: Path | None = None,
    *,
    ref: str | None = None,
) -> str:
    """
    Vérifie en liste blanche que `(role, depot, branche)` ou `(role, depot, ref)` est autorisé
    par `config/nokido_bot.json`.

    - Config illisible ou `roles` mal formé -> refus (`GitHubAppGuardError`).
    - Comparaison `depot` insensible à la casse ; `branche` et `tags` évalués via `fnmatch.fnmatchcase`.
    - Tout ce qui n'est pas explicitement listé est refusé.
    """
    if not role or not isinstance(role, str) or not role.strip():
        raise GitHubAppGuardError("Rôle obligatoire pour commit_signe (aucun rôle déclaré)")
    role_clean = role.strip()

    depot_clean = depot.strip() if isinstance(depot, str) else ""
    if "/" not in depot_clean:
        raise GitHubAppGuardError(
            f"Cible invalide pour le garde (depot={depot!r}, branche={branche!r}, ref={ref!r})"
        )

    tag_name: str | None = None
    branche_clean = ""
    if ref is not None:
        ref_clean = ref.strip() if isinstance(ref, str) else ""
        if ref_clean.startswith("refs/tags/"):
            tag_name = ref_clean[len("refs/tags/") :]
            if not tag_name:
                raise GitHubAppGuardError(f"Cible invalide pour le garde (ref={ref!r})")
        elif ref_clean.startswith("refs/heads/"):
            branche_clean = ref_clean[len("refs/heads/") :]
            if not branche_clean:
                raise GitHubAppGuardError(f"Cible invalide pour le garde (ref={ref!r})")
        else:
            raise GitHubAppGuardError(
                f"Ref refusée par le garde (attendu refs/tags/* ou refs/heads/* : {ref!r})"
            )
    else:
        branche_clean = branche.strip() if isinstance(branche, str) else ""
        if not branche_clean:
            raise GitHubAppGuardError(
                f"Cible invalide pour le garde (depot={depot!r}, branche={branche!r})"
            )

    try:
        cfg = charger_config_bot(config_path)
    except GitHubAppError as exc:
        raise GitHubAppGuardError(f"Configuration bot illisible ou invalide : {exc}") from exc

    roles_valides = _extraire_roles_valides(cfg)
    entrees = roles_valides.get(role_clean)
    if entrees is None:
        raise GitHubAppGuardError(
            f"Rôle refusé par le garde ({role_clean!r} hors liste {list(roles_valides)!r})"
        )

    depot_lower = depot_clean.lower()
    for depot_autorise, motifs_branches, motifs_tags in entrees:
        if depot_lower != depot_autorise:
            continue
        if tag_name is not None:
            if any(fnmatch.fnmatchcase(tag_name, motif) for motif in motifs_tags):
                return role_clean
        elif any(fnmatch.fnmatchcase(branche_clean, motif) for motif in motifs_branches):
            return role_clean

    raise GitHubAppGuardError(
        f"Cible refusée par le garde (role={role_clean!r}, depot={depot_clean!r}, "
        f"branche={branche!r}, ref={ref!r})"
    )


def _decouper_message(message: str) -> dict[str, str]:
    texte = message.strip()
    if not texte:
        raise GitHubAppError("Le message de commit ne peut pas être vide")
    if "\n\n" in texte:
        headline, body = texte.split("\n\n", 1)
        return {"headline": headline.strip(), "body": body.strip()}
    lines = texte.splitlines()
    if len(lines) > 1:
        return {"headline": lines[0].strip(), "body": "\n".join(lines[1:]).strip()}
    return {"headline": texte}


def commit_signe(
    depot: str,
    branche: str,
    tete_attendue: str,
    ajouts: dict[str, bytes | str] | None = None,
    suppressions: list[str] | None = None,
    message: str = "",
    *,
    role: str | None = None,
    config_path: Path | None = None,
    installation_id: int | str | None = None,
    app_id: int | str | None = None,
    private_key: str | bytes | None = None,
    http_post: Callable[[str, dict[str, str], dict[str, Any] | None], tuple[int, dict[str, Any]]] | None = None,
    now_fn: Callable[[], float] = time.time,
    graphql_url: str = GITHUB_GRAPHQL_URL,
    api_url: str = GITHUB_API_URL,
) -> str:
    """
    Crée un commit signé par `nokido-agent[bot]` via GraphQL `createCommitOnBranch`.

    Garde-fous :
    - `(role, depot, branche)` doit correspondre à une entrée en liste blanche de `config/nokido_bot.json["roles"]`.
    - `expectedHeadOid` imposé ; toute divergence de tête lève `HeadDivergedError`.
    """
    verifier_cible(role, depot, branche, config_path=config_path)

    depot_clean = (depot or "").strip()
    branche_clean = (branche or "").strip()
    tete_clean = (tete_attendue or "").strip()
    if "/" not in depot_clean:
        raise GitHubAppError(f"Format de dépôt invalide ('owner/repo' attendu): {depot_clean!r}")
    if not branche_clean:
        raise GitHubAppError("Nom de branche obligatoire")
    if not tete_clean:
        raise GitHubAppError("tete_attendue (expectedHeadOid) obligatoire")

    msg_obj = _decouper_message(message)
    additions = [
        {
            "path": path,
            "contents": base64.b64encode(
                content if isinstance(content, bytes) else content.encode("utf-8")
            ).decode("ascii"),
        }
        for path, content in (ajouts or {}).items()
    ]
    deletions = [{"path": path} for path in (suppressions or [])]

    token = get_installation_token(
        installation_id=installation_id,
        depot=depot_clean,
        app_id=app_id,
        private_key=private_key,
        config_path=config_path,
        http_post=http_post,
        now_fn=now_fn,
        api_url=api_url,
    )

    transport = http_post or _default_http_post
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
    }
    payload = {
        "query": _GRAPHQL_CREATE_COMMIT,
        "variables": {
            "input": {
                "branch": {
                    "repositoryNameWithOwner": depot_clean,
                    "branchName": branche_clean,
                },
                "message": msg_obj,
                "fileChanges": {
                    "additions": additions,
                    "deletions": deletions,
                },
                "expectedHeadOid": tete_clean,
            }
        },
    }

    status, body = transport(graphql_url, headers, payload)
    if status < 200 or status >= 300:
        msg = body.get("message", "Erreur GraphQL GitHub") if isinstance(body, dict) else str(body)
        raise GitHubAppAPIError(f"Échec GraphQL createCommitOnBranch (status={status}): {msg}")

    errors = body.get("errors") if isinstance(body, dict) else None
    if errors:
        err_text = "; ".join(str(e.get("message", e)) if isinstance(e, dict) else str(e) for e in errors)
        err_lower = err_text.lower()
        if any(tok in err_lower for tok in ("expected head oid", "expectedheadoid", "was modified")):
            raise HeadDivergedError(
                f"Tête distante divergente de expectedHeadOid={tete_clean} : {err_text}"
            )
        raise GitHubAppAPIError(f"Erreur GraphQL createCommitOnBranch : {err_text}")

    try:
        oid = body["data"]["createCommitOnBranch"]["commit"]["oid"]
    except (KeyError, TypeError) as exc:
        raise GitHubAppAPIError("Réponse createCommitOnBranch invalide : commit.oid absent") from exc

    _log.info(
        "Commit signé créé via nokido-agent[bot] (depot=%s, branche=%s, role=%s, oid=%s)",
        depot_clean,
        branche_clean,
        role,
        oid,
    )
    return str(oid)


def creer_ref(
    depot: str,
    ref: str,
    sha: str,
    role: str | None = None,
    *,
    config_path: Path | None = None,
    installation_id: int | str | None = None,
    app_id: int | str | None = None,
    private_key: str | bytes | None = None,
    http_post: Callable[[str, dict[str, str], dict[str, Any] | None], tuple[int, dict[str, Any]]] | None = None,
    now_fn: Callable[[], float] = time.time,
    api_url: str = GITHUB_API_URL,
) -> dict[str, Any]:
    """
    Crée une référence distante (`POST /repos/{depot}/git/refs`) avec le jeton App.

    Garde-fou : `(role, depot, ref)` doit correspondre à `config/nokido_bot.json["roles"]`
    (ex. `publieur` -> `tags: ["v*"]`). Tout refus intervient avant le moindre appel HTTP.
    """
    verifier_cible(role, depot, config_path=config_path, ref=ref)

    depot_clean = (depot or "").strip()
    ref_clean = (ref or "").strip()
    sha_clean = (sha or "").strip()
    if "/" not in depot_clean:
        raise GitHubAppError(f"Format de dépôt invalide ('owner/repo' attendu): {depot_clean!r}")
    if not ref_clean:
        raise GitHubAppError("Nom de ref obligatoire")
    if not sha_clean:
        raise GitHubAppError("sha obligatoire pour créer une ref")

    token = get_installation_token(
        installation_id=installation_id,
        depot=depot_clean,
        app_id=app_id,
        private_key=private_key,
        config_path=config_path,
        http_post=http_post,
        now_fn=now_fn,
        api_url=api_url,
    )

    transport = http_post or _default_http_post
    url = f"{api_url.rstrip('/')}/repos/{depot_clean}/git/refs"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
    }
    status, body = transport(url, headers, {"ref": ref_clean, "sha": sha_clean})
    if status < 200 or status >= 300:
        msg = body.get("message", "Erreur API GitHub") if isinstance(body, dict) else str(body)
        raise GitHubAppAPIError(
            f"Échec POST git/refs (depot={depot_clean}, ref={ref_clean}, status={status}): {msg}"
        )

    _log.info(
        "Ref créée via nokido-agent[bot] (depot=%s, ref=%s, sha=%s, role=%s)",
        depot_clean,
        ref_clean,
        sha_clean[:12],
        role,
    )
    return body if isinstance(body, dict) else {"ref": ref_clean, "sha": sha_clean}


def _run_git_bytes(
    args: list[str],
    cwd: Path,
    *,
    check: bool = True,
) -> subprocess.CompletedProcess[bytes]:
    cmd = ["git", "-c", "safe.directory=*", *args]
    res = subprocess.run(cmd, cwd=str(cwd), capture_output=True, check=False)
    if check and res.returncode != 0:
        err = res.stderr.decode("utf-8", errors="replace").strip()
        raise GitHubAppError(f"Échec git {' '.join(args)} (rc={res.returncode}): {err}")
    return res


def _analyser_diff_arbre(
    depot_path: Path,
    sha_distant: str,
    sha_local: str,
) -> tuple[list[str], list[str]]:
    """
    Exécute `git diff --name-status --no-renames` et vérifie les modes via `git diff --raw --no-renames`.
    Refuse symlinks (120000), sous-modules (160000) et modes changés / exécutables.
    Retourne `(chemins_ajouts_ou_modifs, chemins_suppressions)`.
    """
    # Appel explicite --name-status --no-renames pour la conformité de trace
    _run_git_bytes(
        ["diff", "--name-status", "--no-renames", sha_distant, sha_local],
        depot_path,
    )
    raw_res = _run_git_bytes(
        ["diff", "--raw", "--no-renames", "-z", sha_distant, sha_local],
        depot_path,
    )
    tokens = raw_res.stdout.split(b"\x00")
    ajouts: list[str] = []
    suppressions: list[str] = []
    idx = 0
    while idx < len(tokens):
        meta = tokens[idx]
        if not meta:
            idx += 1
            continue
        if idx + 1 >= len(tokens):
            raise GitHubAppError("Sortie git diff --raw -z tronquée")
        path = tokens[idx + 1].decode("utf-8", errors="replace")
        idx += 2
        # Format: :<old_mode> <new_mode> <old_oid> <new_oid> <status>
        parts = meta.decode("ascii", errors="replace").lstrip(":").split()
        if len(parts) < 5:
            raise GitHubAppError(f"Entrée git diff --raw inattendue: {meta!r}")
        old_mode, new_mode, _old_oid, _new_oid, status = parts[:5]
        if "120000" in (old_mode, new_mode):
            raise GitHubAppGuardError(
                f"REFUS : symlink non supporté par createCommitOnBranch ({path})"
            )
        if "160000" in (old_mode, new_mode):
            raise GitHubAppGuardError(
                f"REFUS : sous-module non supporté par createCommitOnBranch ({path})"
            )
        if old_mode != "000000" and new_mode != "000000" and old_mode != new_mode:
            raise GitHubAppGuardError(
                f"REFUS : mode changé ({old_mode} -> {new_mode}) non supporté par createCommitOnBranch ({path})"
            )
        if new_mode == "100755":
            raise GitHubAppGuardError(
                f"REFUS : mode exécutable (100755) non supporté par createCommitOnBranch ({path})"
            )
        status_code = status[:1]
        if status_code == "D":
            suppressions.append(path)
        elif status_code in ("A", "M"):
            ajouts.append(path)
        else:
            raise GitHubAppGuardError(
                f"REFUS : statut diff {status!r} non supporté par createCommitOnBranch ({path})"
            )
    return ajouts, suppressions


def _construire_lots_changes(
    ajouts_bytes: list[tuple[str, bytes]],
    suppressions: list[str],
    max_lot_bytes: int,
) -> list[tuple[dict[str, bytes], list[str]]]:
    """Découpe les ajouts en lots dont la taille base64 totale ne dépasse pas `max_lot_bytes`."""
    if not ajouts_bytes and not suppressions:
        return []
    lots: list[tuple[dict[str, bytes], list[str]]] = []
    courant: dict[str, bytes] = {}
    taille_courante = 0
    for path, raw in ajouts_bytes:
        b64_len = ((len(raw) + 2) // 3) * 4
        if b64_len > max_lot_bytes:
            raise GitHubAppError(
                f"Fichier trop volumineux pour un lot <= {max_lot_bytes} octets base64 : {path} ({b64_len})"
            )
        if courant and (taille_courante + b64_len) > max_lot_bytes:
            lots.append((courant, []))
            courant = {}
            taille_courante = 0
        courant[path] = raw
        taille_courante += b64_len
    if courant or not lots:
        lots.append((courant, list(suppressions)))
    elif suppressions:
        lots[-1] = (lots[-1][0], list(suppressions))
    return lots


def publier_arbre_signe(
    depot: str,
    branche: str,
    depot_git: str | Path,
    sha_local: str,
    message: str = "",
    role: str | None = None,
    *,
    config_path: Path | None = None,
    installation_id: int | str | None = None,
    app_id: int | str | None = None,
    private_key: str | bytes | None = None,
    http_get: Callable[[str, dict[str, str]], tuple[int, dict[str, Any]]] | None = None,
    http_post: Callable[[str, dict[str, str], dict[str, Any] | None], tuple[int, dict[str, Any]]] | None = None,

    now_fn: Callable[[], float] = time.time,
    graphql_url: str = GITHUB_GRAPHQL_URL,
    api_url: str = GITHUB_API_URL,
    github_url: str | None = None,
    max_lot_bytes: int = MAX_LOT_BASE64_BYTES,
) -> dict[str, Any]:
    """
    Publie l'arbre de `sha_local` sur `depot`/`branche` via `createCommitOnBranch`
    (commits signés `nokido-agent[bot]`, chaînés par `expectedHeadOid` en lots <= 20 Mo base64).

    Retourne `{"oid_final": str, "lots": int, "verdict": bool}`.
    """
    verifier_cible(role, depot, branche, config_path=config_path)

    depot_clean = (depot or "").strip()
    branche_clean = (branche or "").strip()
    sha_clean = (sha_local or "").strip()
    if "/" not in depot_clean:
        raise GitHubAppError(f"Format de dépôt invalide ('owner/repo' attendu): {depot_clean!r}")
    if not branche_clean:
        raise GitHubAppError("Nom de branche obligatoire")
    if not sha_clean:
        raise GitHubAppError("sha_local obligatoire")
    depot_path = Path(depot_git)

    token = get_installation_token(
        installation_id=installation_id,
        depot=depot_clean,
        app_id=app_id,
        private_key=private_key,
        config_path=config_path,
        http_post=http_post,
        now_fn=now_fn,
        api_url=api_url,
    )

    get_transport = http_get or _default_http_get
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    ref_url = f"{api_url.rstrip('/')}/repos/{depot_clean}/git/refs/heads/{branche_clean}"
    status, body = get_transport(ref_url, headers)
    if status < 200 or status >= 300:
        msg = body.get("message", "Erreur API GitHub") if isinstance(body, dict) else str(body)
        raise GitHubAppAPIError(
            f"Échec GET git/refs/heads/{branche_clean} (status={status}): {msg}"
        )
    try:
        sha_distant = str(body["object"]["sha"]).strip()
    except (KeyError, TypeError) as exc:
        raise GitHubAppAPIError("Réponse GET git/refs invalide : object.sha absent") from exc

    # Vérifier si la tête distante est présente localement ; sinon fetch (URL publique)
    cat_res = _run_git_bytes(["cat-file", "-e", f"{sha_distant}^{{commit}}"], depot_path, check=False)
    if cat_res.returncode != 0:
        fetch_url = github_url or f"https://github.com/{depot_clean}.git"
        _run_git_bytes(["fetch", fetch_url, f"refs/heads/{branche_clean}"], depot_path, check=True)

    chemins_ajouts, suppressions = _analyser_diff_arbre(depot_path, sha_distant, sha_clean)
    ajouts_bytes: list[tuple[str, bytes]] = []
    for path in chemins_ajouts:
        blob = _run_git_bytes(["cat-file", "blob", f"{sha_clean}:{path}"], depot_path).stdout
        ajouts_bytes.append((path, blob))

    lots = _construire_lots_changes(ajouts_bytes, suppressions, max_lot_bytes=max_lot_bytes)
    n_lots = len(lots)
    current_head = sha_distant
    headline = (message or "").splitlines()[0].strip() if message else "publish"

    for idx, (lot_ajouts, lot_supps) in enumerate(lots, start=1):
        lot_msg = message if idx == n_lots else f"{headline} (lot {idx}/{n_lots})"
        current_head = commit_signe(
            depot_clean,
            branche_clean,
            current_head,
            ajouts=lot_ajouts,
            suppressions=lot_supps,
            message=lot_msg,
            role=role,
            config_path=config_path,
            installation_id=installation_id,
            app_id=app_id,
            private_key=private_key,
            http_post=http_post,
            now_fn=now_fn,
            graphql_url=graphql_url,
            api_url=api_url,
        )

    oid_final = current_head
    commit_url = f"{api_url.rstrip('/')}/repos/{depot_clean}/git/commits/{oid_final}"
    c_status, c_body = get_transport(commit_url, headers)
    if c_status < 200 or c_status >= 300:
        msg = c_body.get("message", "Erreur API GitHub") if isinstance(c_body, dict) else str(c_body)
        raise GitHubAppAPIError(f"Échec GET git/commits/{oid_final} (status={c_status}): {msg}")
    try:
        distant_tree = str(c_body["tree"]["sha"]).strip()
    except (KeyError, TypeError) as exc:
        raise GitHubAppAPIError("Réponse GET git/commits invalide : tree.sha absent") from exc

    local_tree = (
        _run_git_bytes(["rev-parse", f"{sha_clean}^{{tree}}"], depot_path)
        .stdout.decode("utf-8", errors="replace")
        .strip()
    )
    verdict = distant_tree == local_tree
    res = {"oid_final": oid_final, "lots": n_lots, "verdict": verdict}
    verification = c_body.get("verification") if isinstance(c_body, dict) else None
    if isinstance(verification, dict) and "verified" in verification:
        res["verified"] = bool(verification.get("verified"))
        res["verification_reason"] = verification.get("reason")
    return res


def verifier_signatures_miroir(
    depot: str,
    *,
    branche: str = "main",
    limite: int = 30,
    config_path: Path | None = None,
    installation_id: int | str | None = None,
    app_id: int | str | None = None,
    private_key: str | bytes | None = None,
    http_get: Callable[[str, dict[str, str]], tuple[int, dict[str, Any]]] | None = None,
    api: Callable[[str], tuple[int, Any]] | None = None,
    now_fn: Callable[[], float] = time.time,
    api_url: str = GITHUB_API_URL,
) -> dict[str, Any]:
    """REL-SIGN : controle que les `limite` (30) derniers commits de `branche` sur le miroir public
    portent `verification.verified == True`."""
    depot_clean = (depot or "").strip()
    branche_clean = (branche or "main").strip()
    url = f"{api_url.rstrip('/')}/repos/{depot_clean}/commits?sha={branche_clean}&per_page={int(limite)}"
    if api is not None:
        status, body = api(url)
    else:
        token = get_installation_token(
            installation_id=installation_id,
            depot=depot_clean,
            app_id=app_id,
            private_key=private_key,
            config_path=config_path,
            now_fn=now_fn,
            api_url=api_url,
        )
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        status, body = (http_get or _default_http_get)(url, headers)
    if status < 200 or status >= 300:
        raise GitHubAppAPIError(f"Echec GET commits miroir ({status}) : {body}")
    if not isinstance(body, list) or not body:
        return {"ok": False, "etat": "ILLISIBLE", "verifies": 0, "total": 0,
                "non_verifies": [], "raison": "aucun commit lu sur le miroir"}
    non_verifies: list[str] = []
    verifies = 0
    for c in body[:int(limite)]:
        sha = str((c or {}).get("sha") or "?")
        verif = ((c or {}).get("verification")) or (((c or {}).get("commit") or {}).get("verification")) or {}
        if verif.get("verified") is True:
            verifies += 1
        else:
            non_verifies.append(sha)
    total = len(body[:int(limite)])
    return {
        "ok": total > 0 and not non_verifies,
        "etat": "VERIFIED" if (total > 0 and not non_verifies) else "NON_VERIFIE",
        "depot": depot_clean,
        "branche": branche_clean,
        "verifies": verifies,
        "total": total,
        "non_verifies": non_verifies,
    }


def verifier_depot_local(
    depot_git: str | Path,
    *,
    config_path: Path | None = None,
) -> Path:
    """Vérifie que `depot_git` (résolu via `realpath`) est sous une racine de `depots_locaux`."""
    brut = str(depot_git).strip() if depot_git is not None else ""
    if not brut:
        raise GitHubAppGuardError("depot_git obligatoire")
    try:
        cfg = charger_config_bot(config_path)
    except GitHubAppError as exc:
        raise GitHubAppGuardError(f"Garde bot indisponible : {exc}") from exc

    racines = cfg.get("depots_locaux")
    if not isinstance(racines, list) or not racines:
        raise GitHubAppGuardError("Configuration bot invalide : 'depots_locaux' absent ou vide")

    cible = Path(os.path.realpath(brut))
    cible_norm = os.path.normcase(str(cible))
    for r in racines:
        if not isinstance(r, str) or not r.strip():
            continue
        racine_norm = os.path.normcase(os.path.realpath(r.strip()))
        prefixe = racine_norm.rstrip("\\/") + os.sep
        if cible_norm == racine_norm or cible_norm.startswith(prefixe):
            return cible

    raise GitHubAppGuardError(
        f"Refus garde : depot_git hors racines autorisées (depots_locaux) : {brut!r}"
    )


def _client_hub_defaut(role: str | None) -> Any:
    for mod_name in ("nokido_agent.app.forge_hub_client", "app.forge_hub_client", "forge_hub_client"):
        try:
            mod = __import__(mod_name, fromlist=["HubClient"])
            cls = getattr(mod, "HubClient", None)
            if cls is not None:
                agent = "PUBLIEUR" if role == "publieur" else "AGENT"
                return cls(agent=agent)
        except ImportError:  # muet-ok : chaine de noms d'import, l'absence finale leve GitHubAppError
            continue
    raise GitHubAppError("forge_hub_client indisponible pour appeler l'action hub github")


def _extraire_reponse_hub(rep: Any, client: Any, action: str) -> dict[str, Any]:
    if rep is None:
        detail = getattr(client, "derniere_erreur", "") or "hub injoignable ou refus HTTP"
        raise GitHubAppError(f"Échec appel hub github action={action} : {detail}")

    if isinstance(rep, dict) and "error" in rep and "result" not in rep:
        err = rep["error"]
        msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
        raise GitHubAppError(f"Erreur JSON-RPC hub github action={action} : {msg}")

    raw_res = rep.get("result") if isinstance(rep, dict) else rep
    if isinstance(raw_res, dict) and isinstance(raw_res.get("content"), list):
        textes = [
            str(item.get("text", ""))
            for item in raw_res["content"]
            if isinstance(item, dict) and item.get("text") is not None
        ]
        texte = "\n".join(textes).strip()
    elif isinstance(raw_res, dict):
        texte = json.dumps(raw_res)
    else:
        texte = str(raw_res or "").strip()

    if not texte:
        raise GitHubAppError(f"Réponse vide du hub pour github action={action}")

    try:
        data = json.loads(texte)
    except ValueError as exc:
        raise GitHubAppError(f"Réponse non JSON du hub pour github action={action} : {texte[:200]}") from exc

    if not isinstance(data, dict):
        raise GitHubAppError(f"Réponse invalide du hub pour github action={action}")

    err_code = data.get("error")
    if err_code:
        detail = str(data.get("detail") or data.get("motif") or err_code)
        if err_code == "GitHubAppGuardError":
            raise GitHubAppGuardError(detail)
        if err_code == "PrivateKeyUnreadableError":
            raise PrivateKeyUnreadableError(detail)
        if err_code == "HeadDivergedError":
            raise HeadDivergedError(detail)
        if err_code == "GitHubAppAPIError":
            raise GitHubAppAPIError(detail)
        raise GitHubAppError(f"{err_code}: {detail}")

    return data


def bot_commit_via_hub(
    depot: str,
    branche: str,
    tete_attendue: str,
    ajouts: dict[str, bytes | str] | None = None,
    suppressions: list[str] | None = None,
    message: str = "",
    role: str | None = None,
    *,
    hub_client: Any = None,
) -> dict[str, Any]:
    """Délègue `commit_signe` à l'action hub `github action=bot_commit` (aucune clé locale)."""
    client = hub_client or _client_hub_defaut(role)
    ajouts_b64: dict[str, str] = {}
    for chemin, contenu in (ajouts or {}).items():
        brut = contenu.encode("utf-8") if isinstance(contenu, str) else bytes(contenu)
        ajouts_b64[chemin] = base64.b64encode(brut).decode("ascii")
    rep = client.appel_outil(
        "github",
        {
            "action": "bot_commit",
            "depot": depot,
            "branche": branche,
            "tete_attendue": tete_attendue,
            "ajouts_b64": ajouts_b64,
            "suppressions": list(suppressions or []),
            "message": message,
            "role": role,
        },
    )
    return _extraire_reponse_hub(rep, client, "bot_commit")


def bot_ref_via_hub(
    depot: str,
    ref: str,
    sha: str,
    role: str | None = None,
    *,
    hub_client: Any = None,
) -> dict[str, Any]:
    """Délègue `creer_ref` à l'action hub `github action=bot_ref` (aucune clé locale)."""
    client = hub_client or _client_hub_defaut(role)
    rep = client.appel_outil(
        "github",
        {
            "action": "bot_ref",
            "depot": depot,
            "ref": ref,
            "sha": sha,
            "role": role,
        },
    )
    return _extraire_reponse_hub(rep, client, "bot_ref")


NOTES_RELEASE_MAX = 20000


def marqueur_notes(version: str) -> str:
    return "<!-- notes-synthese %s -->" % version


def _http_release(methode: str, url: str, jeton: str, corps: dict | None = None) -> tuple[int, dict[str, Any]]:
    import urllib.request as _ur

    req = _ur.Request(url, data=json.dumps(corps).encode("utf-8") if corps is not None else None, method=methode,
                      headers={"Authorization": "Bearer %s" % jeton, "Accept": "application/vnd.github+json",
                               "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json",
                               "User-Agent": "nokido-agent-bot"})
    with _ur.urlopen(req, timeout=60) as r:
        brut = r.read()
        return r.status, (json.loads(brut.decode("utf-8")) if brut else {})


def prefixer_notes_release(depot: str, version: str, notes: str, role: str | None = None, *,
                           jeton: str | None = None, http: Callable[..., tuple[int, dict[str, Any]]] | None = None,
                           api_url: str = GITHUB_API_URL) -> dict[str, Any]:
    """Cote HOTE (owner 12/12) : met `notes` en tete du corps de la release du tag `version`, corps existant
    conserve dessous, idempotent par marqueur, sous l'identite nokido-agent[bot] (jeton d'installation). Le jeton
    ne se fabrique qu'ici : la cle de l'App n'est lisible que par le hub."""
    notes = (notes or "").strip()
    if not re.fullmatch(r"v\d+\.\d+\.\d+", str(version or "")):
        raise GitHubAppError("version invalide pour les notes : %r" % version)
    if not notes or len(notes) > NOTES_RELEASE_MAX:
        raise GitHubAppError("notes vides ou > %d caracteres" % NOTES_RELEASE_MAX)
    # Trou 15/12 : `role` etait recu puis ignore, le PATCH partait sur tout depot ou l'App est installee (dont le
    # depot prive). Meme liste blanche que commit_signe/creer_ref, jugee AVANT le jeton et tout appel HTTP.
    verifier_cible(role, depot, ref="refs/tags/%s" % version)
    http = http or _http_release
    jeton = jeton or get_installation_token(depot=depot)
    base = "%s/repos/%s/releases" % (api_url.rstrip("/"), depot)
    _, release = http("GET", "%s/tags/%s" % (base, version), jeton)
    corps = release.get("body") or ""
    if corps.startswith(marqueur_notes(version)):
        return {"ecrit": False, "release": release.get("id"), "note": "deja en tete"}
    neuf = "%s\n%s\n\n---\n\n%s" % (marqueur_notes(version), notes, corps)
    statut, _ = http("PATCH", "%s/%s" % (base, release["id"]), jeton, {"body": neuf})
    return {"ecrit": True, "release": release.get("id"), "statut": statut, "caracteres": len(neuf)}


def bot_release_notes_via_hub(depot: str, version: str, notes: str, role: str | None = "publieur", *,
                              hub_client: Any = None) -> dict[str, Any]:
    """Delegue `prefixer_notes_release` a l'action hub `github action=bot_release_notes` (aucune cle locale)."""
    client = hub_client or _client_hub_defaut(role)
    rep = client.appel_outil("github", {"action": "bot_release_notes", "depot": depot, "version": version,
                                        "ref": "refs/tags/%s" % version, "notes": notes, "role": role})
    return _extraire_reponse_hub(rep, client, "bot_release_notes")


def bot_publier_arbre_via_hub(
    depot: str,
    branche: str,
    depot_git: str | Path,
    sha_local: str,
    message: str = "",
    role: str | None = None,
    *,
    github_url: str | None = None,
    hub_client: Any = None,
) -> dict[str, Any]:
    """Délègue `publier_arbre_signe` à l'action hub `github action=bot_publier_arbre` (aucune clé locale)."""
    client = hub_client or _client_hub_defaut(role)
    rep = client.appel_outil(
        "github",
        {
            "action": "bot_publier_arbre",
            "depot": depot,
            "branche": branche,
            "depot_git": str(depot_git),
            "sha_local": sha_local,
            "message": message,
            "role": role,
            "github_url": github_url,
        },
    )
    res = _extraire_reponse_hub(rep, client, "bot_publier_arbre")
    # REL-SIGN-001, liste BLANCHE, pour les 3 chemins de release qui passent ici (forge_dist_publish,
    # forge_release_chaine.pousser_dist, launch_public_mirror.phase_push) : n'est accepté que ce qui
    # est PROUVÉ. forge_dist_publish testait `verified is False` : un `verified` absent passait.
    if res.get("verdict") is not True or res.get("verified") is not True:
        raise GitHubAppAPIError(
            f"REL-SIGN-001 : publication non prouvée sur {branche} (oid={res.get('oid_final')!r}, "
            f"verdict={res.get('verdict')!r}, verified={res.get('verified')!r}, "
            f"reason={res.get('verification_reason')!r})"
        )
    return res


# --- Release par PR (REL-PR-001..004, matrice CI/CD, décision owner 18/12 « spec puis code ») ---------------

CHEMIN_POLITIQUE_RELEASE_PR = Path(__file__).resolve().parents[1] / "config" / "release_par_pr.json"
JOURNAL_RELEASE_PR = Path(__file__).resolve().parents[1] / "sandbox" / "release_par_pr.jsonl"


def politique_release_par_pr(chemin: str | Path | None = None) -> dict[str, Any]:
    """Interrupteur de la release par PR, relu à CHAQUE appel (jamais figé à l'import).

    Absente = inactive (défaut de la spec tant que REL-PR-005 n'est pas satisfaite). Illisible ou invalide =
    refus : un fichier abîmé n'est jamais pris pour « inactive ». Active sans contrôles NOMMÉS, ou avec une autre
    fusion que `merge` (squash/rebase : commits signés par GitHub, chaîne du bot rompue) = refus (REL-PR-002).
    """
    p = Path(chemin) if chemin else CHEMIN_POLITIQUE_RELEASE_PR
    if not p.exists():
        return {"actif": False, "controles_requis": [], "merge_method": "merge", "source": "absente"}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GitHubAppError(f"Politique de release par PR illisible ({p}) : {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("actif", False), bool):
        raise GitHubAppError(f"Politique de release par PR invalide ({p}) : objet avec 'actif' booléen attendu")
    brut = data.get("controles_requis", [])
    if not isinstance(brut, list):
        raise GitHubAppError(f"Politique de release par PR invalide ({p}) : 'controles_requis' doit être une liste")
    controles = [str(c).strip() for c in brut if str(c).strip()]
    methode = str(data.get("merge_method") or "merge").strip().lower()
    actif = bool(data.get("actif", False))
    if actif and not controles:
        raise GitHubAppError(f"Politique de release par PR active sans contrôles requis nommés ({p}) : REL-PR-002")
    if methode != "merge":
        raise GitHubAppError(f"Politique de release par PR : merge_method {methode!r} refusée, 'merge' seule (REL-PR-002)")
    return {"actif": actif, "controles_requis": controles, "merge_method": methode, "source": str(p)}


def bot_publier_par_pr_via_hub(
    depot: str,
    branche_cible: str,
    depot_git: str | Path,
    sha_local: str,
    message: str = "",
    role: str | None = None,
    *,
    controles_requis: list[str],
    merge_method: str = "merge",
    github_url: str | None = None,
    hub_client: Any = None,
) -> dict[str, Any]:
    """Délègue `publier_par_pr` (via_pr=True) à l'action hub `github action=bot_publier_par_pr` (aucune clé
    locale). Liste blanche sur la réponse : `FUSIONNE` exige `merged is True` et `sha_merge` ;
    `EN_ATTENTE_CONTROLES` exige `merged is False` ; tout autre verdict = refus."""
    client = hub_client or _client_hub_defaut(role)
    rep = client.appel_outil(
        "github",
        {
            "action": "bot_publier_par_pr",
            "depot": depot,
            "branche": branche_cible,
            "depot_git": str(depot_git),
            "sha_local": sha_local,
            "message": message,
            "role": role,
            "github_url": github_url,
            "controles_requis": list(controles_requis),
            "merge_method": merge_method,
        },
    )
    res = _extraire_reponse_hub(rep, client, "bot_publier_par_pr")
    verdict = res.get("verdict")
    if verdict == "FUSIONNE":
        if res.get("merged") is not True or not str(res.get("sha_merge") or "").strip():
            raise GitHubAppAPIError(
                f"REL-PR : fusion annoncée sans preuve (merged={res.get('merged')!r}, sha_merge={res.get('sha_merge')!r})"
            )
    elif verdict == "EN_ATTENTE_CONTROLES":
        if res.get("merged") is not False:
            raise GitHubAppAPIError(f"REL-PR : attente annoncée avec merged={res.get('merged')!r}")
    else:
        raise GitHubAppAPIError(f"REL-PR : verdict inconnu du hub {verdict!r}")
    if res.get("pr_number") is None:
        raise GitHubAppAPIError("REL-PR : réponse sans numéro de PR")
    return res


def _journaliser_release_pr(journal: str | Path | None, depot: str, sha_local: str, sortie: dict[str, Any]) -> None:
    """REL-PR-004 : état de la release persisté (append + fsync). Échec d'écriture = erreur, jamais avalé."""
    import os

    p = Path(journal) if journal else JOURNAL_RELEASE_PR
    ev = {
        "schema": "release_par_pr.v1",
        "ts": time.time(),
        "depot": depot,
        "sha_local": sha_local,
        "etat": sortie.get("etat"),
        "pr_number": sortie.get("pr_number"),
        "branche_pr": sortie.get("branche_pr"),
        "oid": sortie.get("oid"),
        "motif": sortie.get("motif"),
    }
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
    except OSError as exc:
        raise GitHubAppError(f"REL-PR-004 : état de release non persisté ({p}) : {exc}") from exc


_ETATS_RELEASE_PR = frozenset({"PENDANTE", "PUBLIE", "ABANDONNEE"})


def release_pendante(depot: str, journal: str | Path | None = None) -> dict[str, Any] | None:
    """REL-PR-004 : RELIT le journal (aucun état en mémoire : chaque appel vaut un redémarrage). Rend la dernière entrée
    de `depot` si son état est PENDANTE, sinon None (journal absent, dernière entrée PUBLIE ou ABANDONNEE).
    Liste BLANCHE : ligne illisible ou état inconnu => GitHubAppError -- un état illisible n'est pas « rien en attente »."""
    p = Path(journal) if journal else JOURNAL_RELEASE_PR
    if not p.exists():
        return None
    try:
        lignes = p.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise GitHubAppError(f"REL-PR-004 : journal de release illisible ({p}) : {exc}") from exc
    derniere: dict[str, Any] | None = None
    for n, ligne in enumerate(lignes, 1):
        if not ligne.strip():
            continue
        try:
            ev = json.loads(ligne)
        except ValueError as exc:
            raise GitHubAppError(f"REL-PR-004 : journal de release illisible ({p}, ligne {n})") from exc
        if not isinstance(ev, dict) or ev.get("etat") not in _ETATS_RELEASE_PR:
            raise GitHubAppError(f"REL-PR-004 : entrée de journal inconnue ({p}, ligne {n})")
        if str(ev.get("depot") or "").lower() == depot.lower():
            derniere = ev
    return derniere if derniere is not None and derniere["etat"] == "PENDANTE" else None


def _refuser_si_release_pendante(depot: str, sha_local: str, mode: str, journal: str | Path | None) -> None:
    """REL-PR-004 : une release PENDANTE bloque toute AUTRE publication (autre sha, ou mode direct) : sinon l'ancienne
    PR pourrait fusionner plus tard sur la nouvelle. Seule la reprise du même sha en mode PR passe (idempotente)."""
    pend = release_pendante(depot, journal)
    if pend is None or (mode == "pr" and pend.get("sha_local") == sha_local):
        return
    raise GitHubAppError(
        f"REL-PR-004 : release PENDANTE {str(pend.get('sha_local'))[:12]} (PR #{pend.get('pr_number')}, "
        f"{pend.get('branche_pr')}) non conclue : relancer avec ce sha, ou abandonner_release_pendante() si la PR a "
        f"été fermée ; aucune autre publication ({mode}) d'ici là"
    )


def abandonner_release_pendante(
    depot: str, sha_local: str, motif: str, *, journal: str | Path | None = None
) -> None:
    """REL-PR-004 : clôt EXPLICITEMENT une release PENDANTE (PR fermée à la main). Exige le sha exact et un motif ;
    l'abandon est journalisé, jamais effacé."""
    if not isinstance(motif, str) or not motif.strip():
        raise GitHubAppError("REL-PR-004 : abandon sans motif refusé")
    pend = release_pendante(depot, journal)
    if pend is None or pend.get("sha_local") != sha_local:
        raise GitHubAppError(f"REL-PR-004 : aucune release PENDANTE pour {depot}@{str(sha_local)[:12]}")
    _journaliser_release_pr(journal, depot, sha_local, {
        "etat": "ABANDONNEE", "pr_number": pend.get("pr_number"), "branche_pr": pend.get("branche_pr"),
        "oid": None, "motif": motif.strip(),
    })


def publier_release_main(
    depot: str,
    depot_git: str | Path,
    sha_local: str,
    message: str = "",
    *,
    role: str = "publieur",
    github_url: str | None = None,
    hub_client: Any = None,
    politique_path: str | Path | None = None,
    journal: str | Path | None = None,
) -> dict[str, Any]:
    """Point UNIQUE de publication d'une release vers `main` (REL-PR-001/003/004).

    Politique inactive : publication directe (`bot_publier_arbre_via_hub`, REL-SIGN-001), comportement d'avant.
    Politique active : AUCUNE publication directe sur `main` ; `bot_publier_par_pr_via_hub`. `FUSIONNE` =>
    `etat=PUBLIE`, `oid_tag` = commit de FUSION ; `EN_ATTENTE_CONTROLES` => `etat=PENDANTE`, `oid_tag=None`
    (ni tag ni « publié » : REQUESTED != ACHIEVED), relance idempotente (même branche, même PR).
    Sortie : `mode` (direct|pr), `etat`, `oid`, `oid_tag` + champs de la réponse du hub.
    """
    pol = politique_release_par_pr(politique_path)
    _refuser_si_release_pendante(depot, sha_local, "pr" if pol["actif"] else "direct", journal)
    if not pol["actif"]:
        res = bot_publier_arbre_via_hub(
            depot, "main", depot_git, sha_local, message, role=role, github_url=github_url, hub_client=hub_client
        )
        oid = res.get("oid_final") or res.get("oid")
        return {**res, "mode": "direct", "etat": "PUBLIE", "oid": oid, "oid_tag": oid}
    res = bot_publier_par_pr_via_hub(
        depot,
        "main",
        depot_git,
        sha_local,
        message,
        role=role,
        controles_requis=pol["controles_requis"],
        merge_method=pol["merge_method"],
        github_url=github_url,
        hub_client=hub_client,
    )
    if res["verdict"] == "FUSIONNE":
        sortie = {**res, "mode": "pr", "etat": "PUBLIE", "oid": res["sha_merge"], "oid_tag": res["sha_merge"]}
    else:
        sortie = {**res, "mode": "pr", "etat": "PENDANTE", "oid": res.get("oid_final"), "oid_tag": None}
    _journaliser_release_pr(journal, depot, sha_local, sortie)
    return sortie


PREFIXE_BRANCHE_PR = "bot/pr-"


MAX_PAGES_CONTROLES = 10


def _lister_check_runs(get_transport: Any, headers: dict[str, str], base_api: str, depot: str, oid: str) -> list[Any]:
    """Toutes les pages de check-runs de `oid` (100 par page), bornées à MAX_PAGES_CONTROLES."""
    runs: list[Any] = []
    for page in range(1, MAX_PAGES_CONTROLES + 1):
        url = f"{base_api}/repos/{depot}/commits/{oid}/check-runs?per_page=100&page={page}"
        s, b = get_transport(url, headers)
        if s < 200 or s >= 300:
            msg = b.get("message", "Erreur API GitHub") if isinstance(b, dict) else str(b)
            raise GitHubAppAPIError(f"Échec GET check-runs ({oid}, page {page}, status={s}): {msg}")
        lot = b.get("check_runs") if isinstance(b, dict) else None
        if not isinstance(lot, list):
            raise GitHubAppAPIError(f"Réponse check-runs illisible ({oid}, page {page})")
        runs.extend(lot)
        total = b.get("total_count")
        if len(lot) < 100 or (isinstance(total, int) and len(runs) >= total):
            return runs
    raise GitHubAppAPIError(f"check-runs de {oid} : plus de {MAX_PAGES_CONTROLES * 100} entrées, liste non bornée")


def _lister_statuts(get_transport: Any, headers: dict[str, str], base_api: str, depot: str, oid: str) -> list[Any]:
    """Statuts de commit (API legacy, statut combiné : le dernier par contexte), toutes pages,
    bornées à MAX_PAGES_CONTROLES ; au-delà, échec explicite (jamais une liste tronquée prise pour complète)."""
    statuts: list[Any] = []
    for page in range(1, MAX_PAGES_CONTROLES + 1):
        url = f"{base_api}/repos/{depot}/commits/{oid}/status?per_page=100&page={page}"
        s, b = get_transport(url, headers)
        if s < 200 or s >= 300:
            msg = b.get("message", "Erreur API GitHub") if isinstance(b, dict) else str(b)
            raise GitHubAppAPIError(f"Échec GET status ({oid}, page {page}, status={s}): {msg}")
        lot = b.get("statuses") if isinstance(b, dict) else None
        if not isinstance(lot, list):
            raise GitHubAppAPIError(f"Réponse status illisible ({oid}, page {page})")
        statuts.extend(lot)
        total = b.get("total_count")
        if isinstance(total, int):
            if len(statuts) >= total:
                return statuts
            if not lot:
                raise GitHubAppAPIError(f"Statuts de {oid} : {total} contextes annoncés, {len(statuts)} lus (page {page} vide)")
        elif len(lot) < 100:
            return statuts
    raise GitHubAppAPIError(f"Statuts de {oid} : plus de {MAX_PAGES_CONTROLES * 100} contextes, liste non bornée")


def _pr_ouverte(
    get_transport: Any, headers: dict[str, str], base_api: str, depot: str, branche_pr: str, cible: str
) -> dict[str, Any]:
    """PR ouverte `branche_pr` -> `cible` (reprise après 422 à la création) ; sinon GitHubAppAPIError."""
    from urllib.parse import quote

    owner = depot.split("/", 1)[0]
    url = (
        f"{base_api}/repos/{depot}/pulls?head={quote(f'{owner}:{branche_pr}', safe=':/')}"
        f"&base={quote(cible, safe='/')}&state=open"
    )
    s, b = get_transport(url, headers)
    if 200 <= s < 300 and isinstance(b, list):
        for pr in b:
            if isinstance(pr, dict) and pr.get("number") is not None:
                return pr
    raise GitHubAppAPIError(f"Création de PR refusée (422) et aucune PR ouverte retrouvée pour {branche_pr} -> {cible}")


def _evaluer_check_runs(
    check_runs: Any,
    controles_requis: list[str] | tuple[str, ...] | None = None,
    statuts: Any = None,
) -> bool:
    """True ssi les contrôles sont verts.

    Sans `controles_requis` : `check_runs` non vide et tous completed+success.
    Avec : chaque nom requis est vert -- tous ses check-runs completed+success, ou, s'il n'a
    aucun check-run, un statut de commit legacy `success`. Un check-run rouge n'est jamais
    racheté par un statut vert (liste blanche : n'est vert que ce qui est prouvé vert).
    """
    if not isinstance(check_runs, list) or any(not isinstance(r, dict) for r in check_runs):
        return False

    def _ok(run: dict[str, Any]) -> bool:
        status = str(run.get("status") or "").strip().lower()
        conclusion = str(run.get("conclusion") or "").strip().lower()
        return status == "completed" and conclusion == "success"

    if controles_requis is None:
        return len(check_runs) > 0 and all(_ok(r) for r in check_runs)

    requis = [str(c).strip() for c in controles_requis if str(c).strip()]
    if not requis:
        return False
    vus: set[str] = set()
    rouges: set[str] = set()
    for run in check_runs:
        nom = str(run.get("name") or "").strip()
        if nom:
            vus.add(nom)
            if not _ok(run):
                rouges.add(nom)
    verts = vus - rouges
    for st in statuts if isinstance(statuts, list) else ():
        if not isinstance(st, dict):
            continue
        ctx = str(st.get("context") or "").strip()
        if ctx and ctx not in vus and str(st.get("state") or "").strip().lower() == "success":
            verts.add(ctx)
    return all(req in verts for req in requis)


def publier_par_pr(
    depot: str,
    branche_cible: str,
    depot_git: str | Path,
    sha_local: str,
    message: str = "",
    role: str | None = None,
    *,
    branche_pr: str | None = None,
    titre_pr: str | None = None,
    corps_pr: str = "",
    controles_requis: list[str] | tuple[str, ...] | None = None,
    merge_method: str = "merge",
    via_pr: bool = False,
    config_path: Path | None = None,
    installation_id: int | str | None = None,
    app_id: int | str | None = None,
    private_key: str | bytes | None = None,
    http_get: Callable[[str, dict[str, str]], tuple[int, dict[str, Any]]] | None = None,
    http_post: Callable[[str, dict[str, str], dict[str, Any] | None], tuple[int, dict[str, Any]]] | None = None,
    http_put: Callable[[str, dict[str, str], dict[str, Any] | None], tuple[int, dict[str, Any]]] | None = None,
    now_fn: Callable[[], float] = time.time,
    graphql_url: str = GITHUB_GRAPHQL_URL,
    api_url: str = GITHUB_API_URL,
    github_url: str | None = None,
    max_lot_bytes: int = MAX_LOT_BASE64_BYTES,
) -> dict[str, Any]:
    """
    Publie `sha_local` vers `branche_cible` via une branche intermédiaire et une Pull Request :
    1. Crée (ou reprend si elle pointe déjà sur `sha_base`) la branche intermédiaire.
    2. Pousse des commits signés `nokido-agent[bot]` via `publier_arbre_signe`.
    3. Ouvre la PR vers `branche_cible` et vérifie les `check_runs` (non vide, `completed` + `success`).
    4. Fusionne uniquement si tous les contrôles requis sont verts, avec `merge_method` (défaut `"merge"`).

    Un refus ne veut pas toujours dire « aucune écriture » : les refus de paramètres (branche, contrôles)
    tombent AVANT tout appel réseau, mais un refus d'arbre ou de signature tombe APRÈS la publication sur
    la branche `bot/pr-` -- elle reste (trace exploitable, reprise possible) ; ni PR ni fusion.
    """
    if not via_pr:
        return publier_arbre_signe(
            depot,
            branche_cible,
            depot_git,
            sha_local,
            message=message,
            role=role,
            config_path=config_path,
            installation_id=installation_id,
            app_id=app_id,
            private_key=private_key,
            http_get=http_get,
            http_post=http_post,
            now_fn=now_fn,
            graphql_url=graphql_url,
            api_url=api_url,
            github_url=github_url,
            max_lot_bytes=max_lot_bytes,
        )

    method_clean = (merge_method or "merge").strip().lower()
    if method_clean not in {"merge", "squash", "rebase"}:
        raise GitHubAppError(f"Méthode de fusion invalide : {merge_method!r}")

    verifier_cible(role, depot, branche_cible, config_path=config_path)

    depot_clean = (depot or "").strip()
    cible_clean = (branche_cible or "").strip()
    sha_clean = (sha_local or "").strip()
    if "/" not in depot_clean:
        raise GitHubAppError(f"Format de dépôt invalide ('owner/repo' attendu): {depot_clean!r}")
    if not cible_clean:
        raise GitHubAppError("Nom de branche cible obligatoire")
    if not sha_clean:
        raise GitHubAppError("sha_local obligatoire")

    # Validations AVANT tout appel réseau (jeton compris) : un refus ne laisse aucune écriture.
    # Branche intermédiaire confinée à l'espace bot/pr- et distincte de la cible : sinon la reprise
    # 422 (ref == sha_base) faisait pousser publier_arbre_signe DIRECT sur la cible.
    branche_pr_clean = (branche_pr or f"bot/pr-{cible_clean}-{sha_clean[:8]}").strip()
    if (
        not branche_pr_clean.startswith(PREFIXE_BRANCHE_PR)
        or not branche_pr_clean[len(PREFIXE_BRANCHE_PR):].strip()
        or branche_pr_clean == cible_clean
    ):
        raise GitHubAppError(
            f"branche_pr refusée : {branche_pr_clean!r} (préfixe {PREFIXE_BRANCHE_PR!r} obligatoire, distincte de la cible)"
        )
    # Liste explicite et non vide : sans elle, la fusion partait dès que les runs PRÉSENTS étaient
    # verts, donc avant que la CI requise soit seulement enregistrée.
    requis_clean = [str(c).strip() for c in (controles_requis or ()) if str(c).strip()]
    if not requis_clean:
        raise GitHubAppError("controles_requis obligatoire en mode PR : liste explicite et non vide")

    token = get_installation_token(
        installation_id=installation_id,
        depot=depot_clean,
        app_id=app_id,
        private_key=private_key,
        config_path=config_path,
        http_post=http_post,
        now_fn=now_fn,
        api_url=api_url,
        permissions=PERMISSIONS_JETON_PR,
    )

    get_transport = http_get or _default_http_get
    post_transport = http_post or _default_http_post
    put_transport = http_put or _default_http_put
    base_api = api_url.rstrip("/")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
    }

    ref_cible_url = f"{base_api}/repos/{depot_clean}/git/refs/heads/{cible_clean}"
    s_ref, b_ref = get_transport(ref_cible_url, headers)
    if s_ref < 200 or s_ref >= 300:
        msg = b_ref.get("message", "Erreur API GitHub") if isinstance(b_ref, dict) else str(b_ref)
        raise GitHubAppAPIError(f"Échec GET git/refs/heads/{cible_clean} (status={s_ref}): {msg}")
    sha_base = str(b_ref["object"]["sha"]).strip()

    refs_url = f"{base_api}/repos/{depot_clean}/git/refs"
    s_create, b_create = post_transport(
        refs_url,
        headers,
        {"ref": f"refs/heads/{branche_pr_clean}", "sha": sha_base},
    )
    if s_create == 422:
        ref_pr_url = f"{base_api}/repos/{depot_clean}/git/refs/heads/{branche_pr_clean}"
        s_exist, b_exist = get_transport(ref_pr_url, headers)
        sha_exist = str(b_exist.get("object", {}).get("sha", "")).strip() if isinstance(b_exist, dict) else ""
        # Reprise : la branche bot/pr- existe (appel précédent interrompu). Elle n'a pas à pointer sur
        # sha_base : publier_arbre_signe part de SON sommet et l'arbre final est vérifié plus bas.
        if s_exist < 200 or s_exist >= 300 or not sha_exist:
            msg = b_create.get("message", "Référence déjà existante") if isinstance(b_create, dict) else str(b_create)
            raise GitHubAppAPIError(f"Échec création branche {branche_pr_clean} (422): {msg}")
    elif s_create < 200 or s_create >= 300:
        msg = b_create.get("message", "Erreur API GitHub") if isinstance(b_create, dict) else str(b_create)
        raise GitHubAppAPIError(f"Échec POST git/refs ({branche_pr_clean}, status={s_create}): {msg}")

    pub_res = publier_arbre_signe(
        depot_clean,
        branche_pr_clean,
        depot_git,
        sha_clean,
        message=message,
        role=role,
        config_path=config_path,
        installation_id=installation_id,
        app_id=app_id,
        private_key=private_key,
        http_get=get_transport,
        http_post=post_transport,
        now_fn=now_fn,
        graphql_url=graphql_url,
        api_url=api_url,
        github_url=github_url,
        max_lot_bytes=max_lot_bytes,
    )
    oid_final = pub_res["oid_final"]
    # publier_arbre_signe RENDAIT son verdict sans lever : un arbre distant différent de l'arbre
    # local, ou une signature non vérifiée, ouvrait quand même la PR et la fusion.
    if pub_res.get("verdict") is not True:
        raise GitHubAppAPIError(
            f"Arbre publié sur {branche_pr_clean} ({oid_final}) différent de l'arbre local de {sha_clean[:12]} : ni PR ni fusion"
        )
    if pub_res.get("verified") is not True:
        raise GitHubAppAPIError(
            f"Signature de {oid_final} non vérifiée par GitHub ({pub_res.get('verification_reason')!r}) : ni PR ni fusion"
        )

    headline = (message or "").splitlines()[0].strip() if message else f"Publish {sha_clean[:8]}"
    pulls_url = f"{base_api}/repos/{depot_clean}/pulls"
    s_pr, b_pr = post_transport(
        pulls_url,
        headers,
        {
            "title": titre_pr or headline,
            "head": branche_pr_clean,
            "base": cible_clean,
            "body": corps_pr,
        },
    )
    if s_pr == 422:
        # Reprise : une PR ouverte existe déjà pour cette branche (appel précédent interrompu).
        b_pr = _pr_ouverte(get_transport, headers, base_api, depot_clean, branche_pr_clean, cible_clean)
    elif s_pr < 200 or s_pr >= 300:
        msg = b_pr.get("message", "Erreur API GitHub") if isinstance(b_pr, dict) else str(b_pr)
        raise GitHubAppAPIError(f"Échec création PR ({branche_pr_clean} -> {cible_clean}, status={s_pr}): {msg}")
    pr_number = b_pr["number"]
    pr_url = b_pr.get("html_url", "")

    check_runs = _lister_check_runs(get_transport, headers, base_api, depot_clean, oid_final)
    controles_ok = _evaluer_check_runs(check_runs, controles_requis=requis_clean)
    if not controles_ok:
        # Un contrôle requis peut être publié par l'API des statuts de commit (legacy) et non en check-run.
        statuts = _lister_statuts(get_transport, headers, base_api, depot_clean, oid_final)
        controles_ok = _evaluer_check_runs(check_runs, controles_requis=requis_clean, statuts=statuts)
    if not controles_ok:
        return {
            "merged": False,
            "verdict": "EN_ATTENTE_CONTROLES",
            "pr_number": pr_number,
            "pr_url": pr_url,
            "branche_pr": branche_pr_clean,
            "oid_final": oid_final,
            "merge_method": method_clean,
        }

    merge_url = f"{base_api}/repos/{depot_clean}/pulls/{pr_number}/merge"
    # Fusion épinglée sur le commit CONTRÔLÉ : un commit poussé entre le contrôle et la fusion
    # fait échouer le PUT (409) au lieu d'être fusionné sans vérification.
    s_mrg, b_mrg = put_transport(merge_url, headers, {"merge_method": method_clean, "sha": oid_final})
    if s_mrg < 200 or s_mrg >= 300 or not isinstance(b_mrg, dict) or b_mrg.get("merged") is not True:
        msg = b_mrg.get("message", "Erreur fusion PR") if isinstance(b_mrg, dict) else str(b_mrg)
        raise GitHubAppAPIError(f"Échec fusion PR #{pr_number} (status={s_mrg}): {msg}")

    return {
        "merged": True,
        "verdict": "FUSIONNE",
        "pr_number": pr_number,
        "pr_url": pr_url,
        "branche_pr": branche_pr_clean,
        "oid_final": oid_final,
        "merge_method": method_clean,
        "sha_merge": b_mrg.get("sha"),
    }