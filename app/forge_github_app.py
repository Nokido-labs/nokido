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
_INSTALLATION_TOKEN_CACHE: dict[tuple[str, str], tuple[str, float]] = {}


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
) -> str:
    """
    Obtient ou renvoie depuis le cache un jeton d'installation GitHub App restreint à `depot`.

    POST `/app/installations/{installation_id}/access_tokens` avec le JWT App et le corps
    `{"repositories": ["<nom sans owner>"], "permissions": {"contents": "write"}}`.
    Cache conservé par `(installation_id, depot)` tant que `expires_at - 5 min > now`.
    """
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

    cache_key = (str(installation_id), depot_clean.lower())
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
        "permissions": {"contents": "write"},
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
    return {"oid_final": oid_final, "lots": n_lots, "verdict": verdict}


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
    return _extraire_reponse_hub(rep, client, "bot_publier_arbre")
