# -*- coding: utf-8 -*-
"""NR : publication publique signée via nokido-agent[bot] (GitHub -> Codeberg même SHA)."""
from __future__ import annotations

import subprocess
import sys
import types
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

_RACINE = Path(__file__).resolve().parents[2]
for _p in (str(_RACINE), str(_RACINE / "app"), str(_RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_dist_publish as fdp  # noqa: E402
import forge_github_app as gha  # noqa: E402


@pytest.fixture(autouse=True)
def _isoler_sources_coffre(monkeypatch):
    import os
    gha.clear_caches()
    try:
        from app import forge_secrets as FS
        monkeypatch.setattr(FS, "_machine_vault", lambda _k: None)
        monkeypatch.setattr(FS, "_wcm", lambda _k: None)
        monkeypatch.setattr(FS, "_dotenv", lambda _k: None)
        monkeypatch.setattr(FS, "_coffre_reserve", lambda _k: None)
        monkeypatch.setattr(FS, "_coffre_test", lambda _k: None)
        monkeypatch.setattr(FS, "_cache", {})
        monkeypatch.setattr(FS, "_cache_miss", set())
        monkeypatch.setattr(FS, "_CACHE_TS", {})
        monkeypatch.setattr(FS, "_MISS_TS", {})
        monkeypatch.setattr(FS, "_SOURCE_DU_CACHE", {})
        monkeypatch.setattr(FS, "_ETAT_COFFRE_RESERVE", {})
    except ImportError:
        pass
    for k in list(os.environ):
        if k.startswith(("VAULT_", "COFFRE_", "FORGE_TOKEN_", "NOKIDO_COFFRE_TEST")) or k == "NOKIDO_AGENT_APP_PRIVATE_KEY":
            monkeypatch.delenv(k, raising=False)
    yield
    gha.clear_caches()


def _git(cwd: Path, *args: str) -> str:
    r = subprocess.run(
        ["git", "-c", "safe.directory=*", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return r.stdout.strip()


def _generer_pem() -> str:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")


def _setup_repos(tmp_path: Path) -> tuple[Path, Path, Path, str, str]:
    gh_bare = tmp_path / "github_bare.git"
    cb_bare = tmp_path / "codeberg_bare.git"
    _git(tmp_path, "init", "--bare", "-b", "main", str(gh_bare))
    _git(tmp_path, "init", "--bare", "-b", "main", str(cb_bare))

    seed = tmp_path / "seed"
    seed.mkdir()
    _git(seed, "init", "-b", "main")
    _git(seed, "config", "user.name", "Seed")
    _git(seed, "config", "user.email", "seed@example.com")
    (seed / "README.md").write_text("init\n", encoding="utf-8")
    _git(seed, "add", "README.md")
    _git(seed, "commit", "-m", "init")
    _git(seed, "push", str(gh_bare), "main:main")
    _git(seed, "push", str(cb_bare), "main:main")
    base_sha = _git(seed, "rev-parse", "HEAD")

    dist = tmp_path / "dist"
    _git(tmp_path, "clone", str(gh_bare), str(dist))
    _git(dist, "config", "user.name", "user")
    _git(dist, "config", "user.email", "user@users.noreply.github.com")
    _git(dist, "remote", "rename", "origin", "github")
    _git(dist, "remote", "add", "codeberg", str(cb_bare))

    (dist / "CHANGELOG.md").write_text("## v0.4.0\n", encoding="utf-8")
    _git(dist, "add", "CHANGELOG.md")
    _git(dist, "commit", "-m", "release v0.4.0")
    _git(dist, "tag", "-a", "v0.4.0", "-m", "v0.4.0")
    local_sha = _git(dist, "rev-parse", "HEAD")
    return dist, gh_bare, cb_bare, base_sha, local_sha


def test_push_remotes_porte_publique_toujours_avant(tmp_path, monkeypatch):
    dist, gh_bare, cb_bare, _base, _local = _setup_repos(tmp_path)
    gha.clear_caches()

    gate_mod = types.ModuleType("forge_publication_gate")
    gate_mod.porte_publique = lambda: (False, "REFUS porte_publique test")
    monkeypatch.setitem(sys.modules, "forge_publication_gate", gate_mod)

    # Même si la clé est absente, porte_publique doit refuser en premier
    sec_mod = types.ModuleType("forge_secrets")
    sec_mod.get_secret = lambda _k: (_ for _ in ()).throw(AssertionError("ne doit pas lire le coffre"))
    monkeypatch.setitem(sys.modules, "forge_secrets", sec_mod)

    with pytest.raises(SystemExit, match="REFUS porte_publique test"):
        fdp.push_remotes(
            dist,
            {"github": str(gh_bare), "codeberg": str(cb_bare)},
            "0.4.0",
            do_push=True,
        )


def test_push_remotes_refuse_si_jeton_illisible_sans_repli_owner(tmp_path, monkeypatch):
    import json
    dist, gh_bare, cb_bare, _base, _local = _setup_repos(tmp_path)
    gha.clear_caches()

    gate_mod = types.ModuleType("forge_publication_gate")
    gate_mod.porte_publique = lambda: (True, "OK")
    monkeypatch.setitem(sys.modules, "forge_publication_gate", gate_mod)

    class FakeHubClient:
        def __init__(self, *a, **kw):
            self.derniere_erreur = ""

        def appel_outil(self, name, args):
            return {
                "jsonrpc": "2.0",
                "id": 1,
                "result": {
                    "content": [{
                        "type": "text",
                        "text": json.dumps({
                            "error": "PrivateKeyUnreadableError",
                            "detail": "Clé privée NOKIDO_AGENT_APP_PRIVATE_KEY ILLISIBLE",
                        }),
                    }]
                },
            }

    hc_mod = types.ModuleType("forge_hub_client")
    hc_mod.HubClient = FakeHubClient
    monkeypatch.setitem(sys.modules, "forge_hub_client", hc_mod)
    monkeypatch.setitem(sys.modules, "app.forge_hub_client", hc_mod)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_hub_client", hc_mod)

    monkeypatch.setattr(
        fdp,
        "_push_remotes_sans_bot",
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("repli owner interdit")),
    )

    with pytest.raises(SystemExit, match="ILLISIBLE"):
        fdp.push_remotes(
            dist,
            {"github": str(gh_bare), "codeberg": str(cb_bare)},
            "0.4.0",
            do_push=True,
        )


def test_push_remotes_ordre_github_puis_codeberg_meme_sha(tmp_path, monkeypatch):
    dist, gh_bare, cb_bare, _base, local_sha = _setup_repos(tmp_path)
    gha.clear_caches()
    pem = _generer_pem()
    local_tree = _git(dist, "rev-parse", f"{local_sha}^{{tree}}")
    # Mode DIRECT declare ici : la politique vivante (active depuis le 22/12) ne decide pas de ce NR.
    monkeypatch.setattr(gha, "CHEMIN_POLITIQUE_RELEASE_PR", tmp_path / "politique_absente.json")

    gate_mod = types.ModuleType("forge_publication_gate")
    gate_mod.porte_publique = lambda: (True, "OK")
    monkeypatch.setitem(sys.modules, "forge_publication_gate", gate_mod)

    sec_mod = types.ModuleType("forge_secrets")
    sec_mod.get_secret = lambda k, **_kw: pem if k == "NOKIDO_AGENT_APP_PRIVATE_KEY" else "ghp_dummy"
    monkeypatch.setitem(sys.modules, "forge_secrets", sec_mod)
    # 02/12 : _get_secret_coffre essaie `nokido_agent.app.forge_secrets` AVANT `forge_secrets` -- le faux module
    # ci-dessus ne suffit pas a isoler du VRAI coffre. On coupe a la source.
    monkeypatch.setattr(gha, "_get_secret_coffre", lambda name: pem)

    ordre: list[str] = []
    oid_signe_cree: list[str] = []

    def fake_get(url: str, headers: dict[str, str], timeout: float = 30.0):
        if url.endswith("/git/refs/heads/main"):
            ordre.append("github:get_ref")
            head = _git(gh_bare, "rev-parse", "refs/heads/main")
            return 200, {"object": {"sha": head}}
        if "/git/commits/" in url:
            ordre.append("github:get_commit")
            sha = url.rsplit("/", 1)[-1]
            tree = _git(gh_bare, "rev-parse", f"{sha}^{{tree}}")
            return 200, {"sha": sha, "tree": {"sha": tree}, "verification": {"verified": True, "reason": "valid"}}
        raise AssertionError(f"GET inattendu: {url}")

    def fake_post(url: str, headers: dict[str, str], json_body: dict | None = None, timeout: float = 30.0):
        if "/access_tokens" in url:
            return 201, {"token": "ghs_tok", "expires_at": "2099-01-01T00:00:00Z"}
        if url.endswith("/graphql"):
            ordre.append("github:commit_signe")
            # Construire un vrai commit signé simulé dans gh_bare avec le même arbre mais un SHA distinct
            parent = _git(gh_bare, "rev-parse", "refs/heads/main")
            _git(gh_bare, "fetch", str(dist), local_sha)
            new_oid = subprocess.run(
                [
                    "git",
                    "-c",
                    "safe.directory=*",
                    "commit-tree",
                    local_tree,
                    "-p",
                    parent,
                    "-m",
                    "release v0.4.0 [bot]",
                ],
                cwd=str(gh_bare),
                env={
                    "GIT_AUTHOR_NAME": "nokido-agent[bot]",
                    "GIT_AUTHOR_EMAIL": "nokido-agent[bot]@users.noreply.github.com",
                    "GIT_COMMITTER_NAME": "GitHub",
                    "GIT_COMMITTER_EMAIL": "noreply@github.com",
                },
                capture_output=True,
                text=True,
                errors="replace",
                check=True,
            ).stdout.strip()
            _git(gh_bare, "update-ref", "refs/heads/main", new_oid)
            oid_signe_cree.append(new_oid)
            return 200, {"data": {"createCommitOnBranch": {"commit": {"oid": new_oid}}}}
        if url.endswith("/git/refs"):
            ordre.append("github:creer_ref")
            ref = (json_body or {})["ref"]
            sha = (json_body or {})["sha"]
            _git(gh_bare, "update-ref", ref, sha)
            return 201, {"ref": ref, "object": {"sha": sha}}
        raise AssertionError(f"POST inattendu: {url}")

    monkeypatch.setattr(gha, "_default_http_get", fake_get)
    monkeypatch.setattr(gha, "_default_http_post", fake_post)

    # Côté client, push_remotes passe par l'action hub (aucun chargement local de clé).
    import json as _json

    class FakeHubClient:
        def __init__(self, *a, **kw):
            self.derniere_erreur = ""

        def appel_outil(self, name, args):
            assert name == "github"
            act = args.get("action")
            if act == "bot_publier_arbre":
                res = gha.publier_arbre_signe(
                    args["depot"],
                    args["branche"],
                    args["depot_git"],
                    args["sha_local"],
                    message=args.get("message", ""),
                    role=args.get("role"),
                    private_key=pem,
                    http_get=fake_get,
                    http_post=fake_post,
                    github_url=args.get("github_url"),
                )
                # Forme du VRAI _handle_github_bot : {"ok", "action", **res} (oid_final, verdict, verified).
                payload = {"ok": True, "action": "bot_publier_arbre", **res}
            elif act == "bot_ref":
                res = gha.creer_ref(
                    args["depot"],
                    args["ref"],
                    args["sha"],
                    role=args.get("role"),
                    private_key=pem,
                    http_post=fake_post,
                )
                payload = {"oid": args["sha"], "url": "https://github.com/...", "verdict": True}
            else:
                raise AssertionError(f"action hub inattendue: {act}")
            return {"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": _json.dumps(payload)}]}}

    hc_mod = types.ModuleType("forge_hub_client")
    hc_mod.HubClient = FakeHubClient
    monkeypatch.setitem(sys.modules, "forge_hub_client", hc_mod)
    monkeypatch.setitem(sys.modules, "app.forge_hub_client", hc_mod)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_hub_client", hc_mod)

    # Remettre un get_secret qui fournit uniquement GITHUB_TOKEN pour codeberg/ls-remote (jamais la clé RSA)
    sec_mod.get_secret = lambda k, **_kw: (_ for _ in ()).throw(AssertionError("clé RSA interdite côté client")) if k == "NOKIDO_AGENT_APP_PRIVATE_KEY" else "ghp_dummy"
    monkeypatch.setattr(gha, "_get_secret_coffre", lambda name: (_ for _ in ()).throw(AssertionError("clé RSA interdite côté client")))

    orig_run = fdp.run

    def spy_run(cmd, cwd=None, check=True, capture=False, env=None):
        if "push" in cmd and "codeberg" in cmd:
            ordre.append("codeberg:push")
        return orig_run(cmd, cwd=cwd, check=check, capture=capture, env=env)

    monkeypatch.setattr(fdp, "run", spy_run)

    fdp.push_remotes(
        dist,
        {"github": str(gh_bare), "codeberg": str(cb_bare)},
        "0.4.0",
        do_push=True,
    )

    assert len(oid_signe_cree) == 1
    oid_final = oid_signe_cree[0]
    assert oid_final != local_sha
    assert ordre.index("github:commit_signe") < ordre.index("github:creer_ref")
    assert ordre.index("github:creer_ref") < ordre.index("codeberg:push")
    assert _git(gh_bare, "rev-parse", "refs/heads/main") == oid_final
    assert _git(cb_bare, "rev-parse", "refs/heads/main") == oid_final
    assert _git(cb_bare, "rev-parse", "refs/tags/v0.4.0") == oid_final
    assert _git(dist, "rev-parse", "refs/heads/main") == oid_final


def test_push_remotes_dry_run_plan_sans_ecriture(tmp_path, capsys):
    dist, gh_bare, cb_bare, _base, local_sha = _setup_repos(tmp_path)
    fdp.push_remotes(
        dist,
        {"github": str(gh_bare), "codeberg": str(cb_bare)},
        "0.4.0",
        do_push=False,
    )
    out = capsys.readouterr().out
    assert "Plan bot publieur" in out
    assert "refs/tags/v0.4.0" in out
    assert "codeberg" in out
    assert _git(dist, "rev-parse", "HEAD") == local_sha


def test_push_remotes_refuse_tag_hors_v_star(tmp_path, monkeypatch):
    dist, gh_bare, cb_bare, _base, _local = _setup_repos(tmp_path)
    gha.clear_caches()
    pem = _generer_pem()

    gate_mod = types.ModuleType("forge_publication_gate")
    gate_mod.porte_publique = lambda: (True, "OK")
    monkeypatch.setitem(sys.modules, "forge_publication_gate", gate_mod)

    sec_mod = types.ModuleType("forge_secrets")
    sec_mod.get_secret = lambda k: pem if k == "NOKIDO_AGENT_APP_PRIVATE_KEY" else "ghp_dummy"
    monkeypatch.setitem(sys.modules, "forge_secrets", sec_mod)

    # creer_ref appelé avec une ref hors v* (ex. rc-1) doit être refusé avant HTTP
    with pytest.raises(gha.GitHubAppGuardError):
        gha.creer_ref("Nokido-labs/nokido", "refs/tags/rc-1", "deadbeef", role="publieur", private_key=pem)
