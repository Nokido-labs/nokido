# -*- coding: utf-8 -*-
"""NR phase 1 : JWT RS256, jeton d'installation, garde de rôle et commit signé nokido-agent[bot]."""
from __future__ import annotations

import base64
import importlib.util
import json
import logging
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

_RACINE = Path(__file__).resolve().parents[2]
for _p in (str(_RACINE), str(_RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from app import forge_github_app as gha
except ImportError:
    _mod_path = _RACINE / "app" / "forge_github_app.py"
    _spec = importlib.util.spec_from_file_location("forge_github_app", _mod_path)
    assert _spec is not None and _spec.loader is not None
    gha = importlib.util.module_from_spec(_spec)
    sys.modules["forge_github_app"] = gha
    _spec.loader.exec_module(gha)


def _generer_paire_rsa() -> tuple[str, rsa.RSAPublicKey]:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    return pem, priv.public_key()


def _b64url_decode(segment: str) -> bytes:
    pad = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + pad)


@pytest.fixture(autouse=True)
def _reset_caches():
    gha.clear_caches()
    yield
    gha.clear_caches()


def test_config_nokido_bot_json_conforme():
    cfg_path = Path(__file__).resolve().parents[2] / "config" / "nokido_bot.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert cfg["login"] == "nokido-agent[bot]"
    assert cfg["user_id"] == 363697338
    assert cfg["slug"] == "nokido-agent"
    assert cfg["app_id"] == 6014381
    assert cfg["installation_id"] == 187999232
    assert cfg["roles"] == {
        # bot/pr-main-* : release par PR (REL-PR-001), derogation owner 18/12 (1d994b9b9)
        "publieur": [{"depot": "Nokido-labs/nokido", "branches": ["main", "bot/pr-main-*"], "tags": ["v*"]}],
        "agents": [{"depot": "Nokido-labs/nokido-private", "branches": ["tache/*"]}],
    }


def test_jwt_rs256_bien_forme_et_verifiable():
    pem, pub = _generer_paire_rsa()
    now = 1_796_200_000

    token = gha.get_app_jwt(6014381, pem, now_fn=lambda: now)
    parts = token.split(".")
    assert len(parts) == 3

    header = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
    payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
    sig = _b64url_decode(parts[2])

    assert header["alg"] == "RS256"
    assert header["typ"] == "JWT"
    assert payload["iss"] == "6014381"
    assert payload["iat"] == now - 60
    assert payload["exp"] <= now + 600
    assert payload["exp"] - payload["iat"] <= 600

    signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
    pub.verify(sig, signing_input, padding.PKCS1v15(), hashes.SHA256())


def test_jwt_cache_jusqua_exp_moins_5_min():
    pem, _ = _generer_paire_rsa()
    clock = [1_796_200_000]

    jwt1 = gha.get_app_jwt(6014381, pem, now_fn=lambda: clock[0])
    # exp = t0 + 540 ; exp - 300 = t0 + 240. À t0 + 200, encore en cache.
    clock[0] += 200
    jwt2 = gha.get_app_jwt(6014381, pem, now_fn=lambda: clock[0])
    assert jwt2 == jwt1

    # À t0 + 250 (>= exp - 300), le cache expire et un nouveau JWT est émis.
    clock[0] += 50
    jwt3 = gha.get_app_jwt(6014381, pem, now_fn=lambda: clock[0])
    assert jwt3 != jwt1


def test_installation_token_cache_et_renouvellement():
    pem, _ = _generer_paire_rsa()
    t0 = 1_796_200_000
    clock = [float(t0)]
    calls: list[tuple[str, dict[str, str], dict | None]] = []

    def fake_post(url: str, headers: dict[str, str], body: dict | None):
        calls.append((url, headers, body))
        idx = len(calls)
        exp_dt = datetime.fromtimestamp(clock[0], tz=timezone.utc) + timedelta(hours=1)
        return 201, {
            "token": f"ghs_fake_token_{idx}",
            "expires_at": exp_dt.isoformat().replace("+00:00", "Z"),
        }

    tok1 = gha.get_installation_token(
        187999232,
        depot="Nokido-labs/nokido-private",
        app_id=6014381,
        private_key=pem,
        http_post=fake_post,
        now_fn=lambda: clock[0],
    )
    assert tok1 == "ghs_fake_token_1"
    assert len(calls) == 1
    assert calls[0][0].endswith("/app/installations/187999232/access_tokens")
    assert calls[0][1]["Authorization"].startswith("Bearer ")
    assert calls[0][2] == {
        "repositories": ["nokido-private"],
        "permissions": {"contents": "write"},
    }

    # 50 min plus tard (< 55 min) : toujours en cache pour le même dépôt
    clock[0] = float(t0 + 50 * 60)
    tok2 = gha.get_installation_token(
        187999232,
        depot="Nokido-labs/nokido-private",
        app_id=6014381,
        private_key=pem,
        http_post=fake_post,
        now_fn=lambda: clock[0],
    )
    assert tok2 == tok1
    assert len(calls) == 1

    # Autre dépôt : clé de cache distincte (installation_id, depot) et corps restreint
    tok_other = gha.get_installation_token(
        187999232,
        depot="Nokido-labs/nokido",
        app_id=6014381,
        private_key=pem,
        http_post=fake_post,
        now_fn=lambda: clock[0],
    )
    assert tok_other == "ghs_fake_token_2"
    assert len(calls) == 2
    assert calls[1][2] == {
        "repositories": ["nokido"],
        "permissions": {"contents": "write"},
    }

    # 56 min plus tard (>= 55 min = exp - 5 min) : renouvelé pour nokido-private
    clock[0] = float(t0 + 56 * 60)
    tok3 = gha.get_installation_token(
        187999232,
        depot="Nokido-labs/nokido-private",
        app_id=6014381,
        private_key=pem,
        http_post=fake_post,
        now_fn=lambda: clock[0],
    )
    assert tok3 == "ghs_fake_token_3"
    assert len(calls) == 3


def test_cle_absente_dit_illisible_sans_repli_owner(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_owner_secret_must_never_be_used")
    monkeypatch.setenv("GH_TOKEN", "ghp_owner_secret_must_never_be_used")
    monkeypatch.setattr(gha, "_get_secret_coffre", lambda name: None)

    with pytest.raises(gha.PrivateKeyUnreadableError) as exc_info:
        gha.get_app_jwt(6014381)

    assert "ILLISIBLE" in str(exc_info.value)


def test_commit_signe_refuse_tete_divergente():
    pem, _ = _generer_paire_rsa()

    def fake_post(url: str, headers: dict[str, str], body: dict | None):
        if "/access_tokens" in url:
            return 201, {"token": "ghs_fake", "expires_at": "2099-01-01T00:00:00Z"}
        return 200, {
            "errors": [
                {"message": "Head branch was modified. Expected head oid abc123, actual is def456."}
            ]
        }

    with pytest.raises(gha.HeadDivergedError):
        gha.commit_signe(
            "Nokido-labs/nokido-private",
            "tache/demo",
            "abc123",
            ajouts={"README.md": b"hello"},
            suppressions=[],
            message="docs: update",
            role="agents",
            private_key=pem,
            http_post=fake_post,
        )


def test_erreur_graphql_branch_head_not_found_pas_head_diverged():
    pem, _ = _generer_paire_rsa()

    def fake_post(url: str, headers: dict[str, str], body: dict | None):
        if "/access_tokens" in url:
            return 201, {"token": "ghs_fake", "expires_at": "2099-01-01T00:00:00Z"}
        return 200, {
            "errors": [{"message": "branch head not found"}]
        }

    with pytest.raises(gha.GitHubAppAPIError) as exc_info:
        gha.commit_signe(
            "Nokido-labs/nokido-private",
            "tache/demo",
            "abc123",
            ajouts={"README.md": b"hello"},
            suppressions=[],
            message="docs: update",
            role="agents",
            private_key=pem,
            http_post=fake_post,
        )
    assert not isinstance(exc_info.value, gha.HeadDivergedError)


@pytest.mark.parametrize("bad_role", [None, "", "   ", "owner", "alpha", "admin"])
def test_garde_role_refuse_role_absent_ou_hors_liste(bad_role):
    called = []

    def fake_post(url: str, headers: dict[str, str], body: dict | None):
        called.append(url)
        return 200, {}

    with pytest.raises(gha.GitHubAppGuardError):
        gha.commit_signe(
            "Nokido-labs/nokido-private",
            "tache/demo",
            "abc123",
            ajouts={"a.txt": b"x"},
            suppressions=[],
            message="feat: test",
            role=bad_role,
            http_post=fake_post,
        )
    assert called == []


@pytest.mark.parametrize(
    ("role", "depot", "branche"),
    [
        ("agents", "Nokido-labs/nokido-workspace", "alpha"),
        ("agents", "Nokido-labs/nokido-private", "alpha"),
        ("publieur", "Nokido-labs/nokido", "tache/x"),
        ("agents", "Nokido-labs/depot-inconnu", "tache/x"),
        ("publieur", "Nokido-labs/nokido-private", "main"),
    ],
)
def test_garde_liste_blanche_refuse_cibles_hors_role_sans_http(role, depot, branche):
    called = []

    def fake_post(url: str, headers: dict[str, str], body: dict | None):
        called.append(url)
        return 200, {}

    with pytest.raises(gha.GitHubAppGuardError):
        gha.commit_signe(
            depot,
            branche,
            "abc123",
            ajouts={"a.txt": b"x"},
            suppressions=[],
            message="feat: interdit",
            role=role,
            http_post=fake_post,
        )
    assert called == []


def test_garde_refuse_config_illisible_ou_roles_mal_forme_sans_http(tmp_path):
    called = []

    def fake_post(url: str, headers: dict[str, str], body: dict | None):
        called.append(url)
        return 200, {}

    absent_cfg = tmp_path / "absent.json"
    with pytest.raises(gha.GitHubAppGuardError):
        gha.commit_signe(
            "Nokido-labs/nokido-private",
            "tache/x",
            "abc123",
            ajouts={"a.txt": b"x"},
            role="agents",
            config_path=absent_cfg,
            http_post=fake_post,
        )

    bad_roles_cfg = tmp_path / "bad_roles.json"
    bad_roles_cfg.write_text(json.dumps({"roles": ["publieur", "agents"]}), encoding="utf-8")
    with pytest.raises(gha.GitHubAppGuardError):
        gha.commit_signe(
            "Nokido-labs/nokido-private",
            "tache/x",
            "abc123",
            ajouts={"a.txt": b"x"},
            role="agents",
            config_path=bad_roles_cfg,
            http_post=fake_post,
        )

    assert called == []


def test_verifier_cible_depot_insensible_casse():
    assert gha.verifier_cible("agents", "nokido-labs/NOKIDO-PRIVATE", "tache/casse") == "agents"
    assert gha.verifier_cible("publieur", "NOKIDO-LABS/NOKIDO", "main") == "publieur"


def test_commit_signe_nominal_envoie_create_commit_on_branch():
    pem, _ = _generer_paire_rsa()
    token_payloads: list[dict] = []
    graphql_payloads: list[dict] = []

    def fake_post(url: str, headers: dict[str, str], body: dict | None):
        if "/access_tokens" in url:
            token_payloads.append(body or {})
            return 201, {"token": "ghs_nominal_token", "expires_at": "2099-01-01T00:00:00Z"}
        graphql_payloads.append(body or {})
        return 200, {
            "data": {
                "createCommitOnBranch": {
                    "commit": {
                        "oid": "deadbeef1234567890",
                        "url": "https://github.com/Nokido-labs/nokido-private/commit/deadbeef1234567890",
                    }
                }
            }
        }

    oid = gha.commit_signe(
        "Nokido-labs/nokido-private",
        "tache/test-signe",
        "1111111111111111",
        ajouts={"app/exemple.py": b"print('ok')\n"},
        suppressions=["ancien.py"],
        message="feat(bot): commit signe\n\nCorps detaille.",
        role="agents",
        private_key=pem,
        http_post=fake_post,
    )

    assert oid == "deadbeef1234567890"
    assert token_payloads == [
        {"repositories": ["nokido-private"], "permissions": {"contents": "write"}}
    ]
    assert len(graphql_payloads) == 1
    gql_input = graphql_payloads[0]["variables"]["input"]
    assert gql_input["branch"] == {
        "repositoryNameWithOwner": "Nokido-labs/nokido-private",
        "branchName": "tache/test-signe",
    }
    assert gql_input["expectedHeadOid"] == "1111111111111111"
    assert gql_input["message"] == {"headline": "feat(bot): commit signe", "body": "Corps detaille."}
    assert gql_input["fileChanges"]["additions"] == [
        {"path": "app/exemple.py", "contents": base64.b64encode(b"print('ok')\n").decode("ascii")}
    ]
    assert gql_input["fileChanges"]["deletions"] == [{"path": "ancien.py"}]


def test_aucun_secret_dans_les_journaux(caplog):
    pem, _ = _generer_paire_rsa()
    secret_token = "ghs_" + "super_secret_token_do_not_log"

    def fake_post(url: str, headers: dict[str, str], body: dict | None):
        if "/access_tokens" in url:
            return 201, {"token": secret_token, "expires_at": "2099-01-01T00:00:00Z"}
        return 200, {
            "data": {"createCommitOnBranch": {"commit": {"oid": "cafebabe"}}}
        }

    with caplog.at_level(logging.DEBUG, logger="forge.github_app"):
        jwt_val = gha.get_app_jwt(6014381, pem)
        gha.commit_signe(
            "Nokido-labs/nokido",
            "main",
            "000000",
            ajouts={"a.txt": b"1"},
            suppressions=[],
            message="chore: test logs",
            role="publieur",
            private_key=pem,
            http_post=fake_post,
        )

    assert "BEGIN PRIVATE KEY" not in caplog.text
    assert jwt_val not in caplog.text
    assert secret_token not in caplog.text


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


def _init_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-b", "main")
    _git(path, "config", "user.name", "Test")
    _git(path, "config", "user.email", "test@example.com")


def test_creer_ref_nominal_et_garde_tags():
    pem, _ = _generer_paire_rsa()
    posts: list[tuple[str, dict]] = []

    def fake_post(url: str, headers: dict[str, str], body: dict | None):
        posts.append((url, body or {}))
        if "/access_tokens" in url:
            return 201, {"token": "ghs_tok", "expires_at": "2099-01-01T00:00:00Z"}
        return 201, {"ref": "refs/tags/v0.3.0", "object": {"sha": "abc123"}}

    res = gha.creer_ref(
        "Nokido-labs/nokido",
        "refs/tags/v0.3.0",
        "abc123",
        role="publieur",
        private_key=pem,
        http_post=fake_post,
    )
    assert res["ref"] == "refs/tags/v0.3.0"
    assert any(u.endswith("/repos/Nokido-labs/nokido/git/refs") for u, _ in posts)
    assert posts[-1][1] == {"ref": "refs/tags/v0.3.0", "sha": "abc123"}


@pytest.mark.parametrize(
    ("role", "ref"),
    [
        ("publieur", "refs/tags/release-1.0"),
        ("publieur", "refs/notes/commits"),
        ("publieur", "v0.1.0"),
        ("agents", "refs/tags/v0.1.0"),
    ],
)
def test_creer_ref_refuse_hors_liste_sans_http(role, ref):
    pem, _ = _generer_paire_rsa()
    appels = 0

    def fake_post(url: str, headers: dict[str, str], body: dict | None):
        nonlocal appels
        appels += 1
        return 201, {}

    with pytest.raises(gha.GitHubAppGuardError):
        gha.creer_ref(
            "Nokido-labs/nokido",
            ref,
            "abc123",
            role=role,
            private_key=pem,
            http_post=fake_post,
        )
    assert appels == 0


def test_publier_arbre_signe_lots_chaines_et_verdict(tmp_path):
    pem, _ = _generer_paire_rsa()
    repo = tmp_path / "dist"
    _init_repo(repo)
    (repo / "README.md").write_text("v1\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "base")
    sha_distant = _git(repo, "rev-parse", "HEAD")

    (repo / "a.txt").write_text("A" * 40, encoding="utf-8")
    (repo / "b.txt").write_text("B" * 40, encoding="utf-8")
    _git(repo, "add", "a.txt", "b.txt")
    _git(repo, "commit", "-m", "release v0.2.0\n\nnotes")
    sha_local = _git(repo, "rev-parse", "HEAD")
    local_tree = _git(repo, "rev-parse", f"{sha_local}^{{tree}}")

    graphql_calls: list[dict] = []
    oids = ["oid_lot_1", "oid_lot_2"]

    def fake_get(url: str, headers: dict[str, str]):
        if url.endswith("/git/refs/heads/main"):
            return 200, {"object": {"sha": sha_distant}}
        if url.endswith(f"/git/commits/{oids[-1]}"):
            return 200, {"sha": oids[-1], "tree": {"sha": local_tree}}
        raise AssertionError(f"GET inattendu: {url}")

    def fake_post(url: str, headers: dict[str, str], body: dict | None):
        if "/access_tokens" in url:
            return 201, {"token": "ghs_tok", "expires_at": "2099-01-01T00:00:00Z"}
        graphql_calls.append(body or {})
        oid = oids[len(graphql_calls) - 1]
        return 200, {"data": {"createCommitOnBranch": {"commit": {"oid": oid}}}}

    # Chaque fichier (40 octets -> 56 octets b64) tient dans max_lot_bytes=80, mais pas les deux ensemble
    res = gha.publier_arbre_signe(
        "Nokido-labs/nokido",
        "main",
        repo,
        sha_local,
        "release v0.2.0\n\nnotes",
        role="publieur",
        private_key=pem,
        http_get=fake_get,
        http_post=fake_post,
        max_lot_bytes=80,
    )

    assert res == {"oid_final": "oid_lot_2", "lots": 2, "verdict": True}
    assert len(graphql_calls) == 2
    in1 = graphql_calls[0]["variables"]["input"]
    in2 = graphql_calls[1]["variables"]["input"]
    assert in1["expectedHeadOid"] == sha_distant
    assert "(lot 1/2)" in in1["message"]["headline"]
    assert in2["expectedHeadOid"] == "oid_lot_1"
    assert in2["message"] == {"headline": "release v0.2.0", "body": "notes"}


def test_publier_arbre_signe_refuse_symlink(tmp_path):
    pem, _ = _generer_paire_rsa()
    repo = tmp_path / "dist_sym"
    _init_repo(repo)
    (repo / "README.md").write_text("v1\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "base")
    sha_distant = _git(repo, "rev-parse", "HEAD")

    # Créer une entrée symlink (mode 120000) dans l'index sans dépendre du FS Windows
    blob_oid = _git(repo, "hash-object", "-w", "--stdin") if False else subprocess.run(
        ["git", "-c", "safe.directory=*", "hash-object", "-w", "--stdin"],
        cwd=str(repo),
        input="README.md",
        text=True,
        errors="replace",
        capture_output=True,
        check=True,
    ).stdout.strip()
    _git(repo, "update-index", "--add", "--cacheinfo", f"120000,{blob_oid},lien.txt")
    _git(repo, "commit", "-m", "add symlink")
    sha_local = _git(repo, "rev-parse", "HEAD")

    gql_calls = 0

    def fake_get(url: str, headers: dict[str, str]):
        return 200, {"object": {"sha": sha_distant}}

    def fake_post(url: str, headers: dict[str, str], body: dict | None):
        nonlocal gql_calls
        if "/access_tokens" in url:
            return 201, {"token": "ghs_tok", "expires_at": "2099-01-01T00:00:00Z"}
        gql_calls += 1
        return 200, {}

    with pytest.raises(gha.GitHubAppGuardError, match="symlink"):
        gha.publier_arbre_signe(
            "Nokido-labs/nokido",
            "main",
            repo,
            sha_local,
            "add symlink",
            role="publieur",
            private_key=pem,
            http_get=fake_get,
            http_post=fake_post,
        )
    assert gql_calls == 0
