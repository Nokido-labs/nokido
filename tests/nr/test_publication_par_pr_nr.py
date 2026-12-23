"""Tests NR — Publication par PR (OSPS-AC-03.01) sans appel réseau réel."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

import app.forge_github_app as fga


def _init_repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "bot@nokido.local"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "nokido-bot"], cwd=repo, check=True, capture_output=True)
    (repo / "README.md").write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True, errors="replace"
    ).stdout.strip()
    return repo, sha


def _fake_config(tmp_path: Path) -> Path:
    cfg = tmp_path / "nokido_bot.json"
    cfg.write_text(
        json.dumps(
            {
                "app_id": "12345",
                "installation_id": "67890",
                "roles": {
                    "publieur": [
                        {
                            "depot": "Nokido-labs/nokido",
                            "branches": ["main", "bot/*"],
                        }
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    return cfg


def _make_transports(
    sha_base: str,
    oid_final: str,
    tree_sha: str,
    check_runs: list[dict[str, Any]],
    *,
    branch_exists_422: bool = False,
    verified: bool = True,
) -> tuple[list[tuple[str, str, dict[str, Any] | None]], Any, Any, Any]:
    calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def fake_get(url: str, headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
        calls.append(("GET", url, None))
        if "/git/refs/heads/" in url:
            return 200, {"object": {"sha": sha_base}}
        if "/git/commits/" in url:
            return 200, {"tree": {"sha": tree_sha}, "verification": {"verified": verified, "reason": "valid"}}
        if url.split("?")[0].endswith("/status"):
            return 200, {"statuses": [], "total_count": 0}
        if "/commits/" in url and "/check-runs" in url:
            return 200, {"check_runs": check_runs}
        return 404, {"message": "not found"}

    def fake_post(url: str, headers: dict[str, str], body: dict[str, Any] | None) -> tuple[int, dict[str, Any]]:
        calls.append(("POST", url, body))
        if "/access_tokens" in url:
            return 201, {"token": "ghs_fake", "expires_at": "2099-01-01T00:00:00Z"}
        if "/git/refs" in url:
            if branch_exists_422:
                return 422, {"message": "Reference already exists"}
            return 201, {"ref": (body or {}).get("ref"), "object": {"sha": sha_base}}
        if "graphql" in url:
            return 200, {"data": {"createCommitOnBranch": {"commit": {"oid": oid_final}}}}
        if "/pulls" in url:
            return 201, {"number": 42, "html_url": "https://github.com/Nokido-labs/nokido/pull/42"}
        return 404, {"message": "not found"}

    def fake_put(url: str, headers: dict[str, str], body: dict[str, Any] | None) -> tuple[int, dict[str, Any]]:
        calls.append(("PUT", url, body))
        if "/pulls/42/merge" in url:
            return 200, {"merged": True, "sha": "deadbeef" * 5}
        return 404, {"message": "not found"}

    return calls, fake_get, fake_post, fake_put


def _tree_sha(repo: Path, sha: str) -> str:
    return subprocess.run(
        ["git", "rev-parse", f"{sha}^{{tree}}"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        errors="replace",
    ).stdout.strip()


def test_jeton_de_la_pr_porte_pull_requests_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """22/12 : release 0.23.2, POST /pulls en 403. Faux GitHub qui applique les droits du jeton PRESENTE."""
    repo, sha = _init_repo(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    fga._INSTALLATION_TOKEN_CACHE.clear()
    calls, fake_get, fake_post, fake_put = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), [])
    droits: dict[str, dict[str, str]] = {}
    vus: list[str] = []

    def post(url: str, headers: dict[str, str], body: dict[str, Any] | None) -> tuple[int, dict[str, Any]]:
        if "/access_tokens" in url:
            calls.append(("POST", url, body))
            nom = f"ghs_{len(droits)}"
            droits[nom] = dict((body or {})["permissions"])
            return 201, {"token": nom, "expires_at": "2099-01-01T00:00:00Z"}
        if url.endswith("/pulls"):
            nom = headers["Authorization"].removeprefix("Bearer ")
            vus.append(nom)
            if droits[nom].get("pull_requests") != "write":
                return 403, {"message": "Resource not accessible by integration"}
        return fake_post(url, headers, body)

    res = fga.publier_par_pr(
        "Nokido-labs/nokido", "main", repo, sha, message="test", role="publieur", via_pr=True,
        controles_requis=["ci"], config_path=_fake_config(tmp_path), http_get=fake_get, http_post=post,
        http_put=fake_put,
    )
    fga._INSTALLATION_TOKEN_CACHE.clear()
    assert res["pr_number"] == 42
    assert [droits[n] for n in vus] == [{"contents": "write", "pull_requests": "write"}]


def test_cache_ne_melange_pas_les_droits_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    fga._INSTALLATION_TOKEN_CACHE.clear()
    demandes: list[dict[str, str]] = []

    def post(url: str, headers: dict[str, str], body: dict[str, Any] | None) -> tuple[int, dict[str, Any]]:
        demandes.append((body or {})["permissions"])
        return 201, {"token": f"ghs_{len(demandes)}", "expires_at": "2099-01-01T00:00:00Z"}

    def jeton(**kw: Any) -> str:
        return fga.get_installation_token(
            depot="Nokido-labs/nokido", config_path=_fake_config(tmp_path), http_post=post, **kw)

    assert jeton() == "ghs_1"
    assert jeton(permissions=fga.PERMISSIONS_JETON_PR) == "ghs_2"
    assert jeton() == "ghs_1"
    assert demandes == [{"contents": "write"}, {"contents": "write", "pull_requests": "write"}]
    with pytest.raises(fga.GitHubAppError, match="permissions vides"):
        jeton(permissions={})
    fga._INSTALLATION_TOKEN_CACHE.clear()


def test_check_runs_vide_refuse_fusion_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    calls, fake_get, fake_post, fake_put = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), [])

    res = fga.publier_par_pr(
        "Nokido-labs/nokido",
        "main",
        repo,
        sha,
        message="test",
        role="publieur",
        via_pr=True,
        controles_requis=["ci"],
        config_path=cfg,
        http_get=fake_get,
        http_post=fake_post,
        http_put=fake_put,
    )
    assert res["merged"] is False
    assert res["verdict"] == "EN_ATTENTE_CONTROLES"
    assert not any(m == "PUT" for m, _, _ in calls)


def test_controle_in_progress_refuse_fusion_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    runs = [{"name": "ci", "status": "in_progress", "conclusion": None}]
    calls, fake_get, fake_post, fake_put = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), runs)

    res = fga.publier_par_pr(
        "Nokido-labs/nokido",
        "main",
        repo,
        sha,
        message="test",
        role="publieur",
        via_pr=True,
        controles_requis=["ci"],
        config_path=cfg,
        http_get=fake_get,
        http_post=fake_post,
        http_put=fake_put,
    )
    assert res["merged"] is False
    assert res["verdict"] == "EN_ATTENTE_CONTROLES"
    assert not any(m == "PUT" for m, _, _ in calls)


def test_branche_existante_422_reprise_et_fusion_verte_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    runs = [{"name": "ci", "status": "completed", "conclusion": "success"}]
    calls, fake_get, fake_post, fake_put = _make_transports(
        sha,
        "abc12345" * 5,
        _tree_sha(repo, sha),
        runs,
        branch_exists_422=True,
    )

    res = fga.publier_par_pr(
        "Nokido-labs/nokido",
        "main",
        repo,
        sha,
        message="test",
        role="publieur",
        via_pr=True,
        controles_requis=["ci"],
        config_path=cfg,
        http_get=fake_get,
        http_post=fake_post,
        http_put=fake_put,
    )
    assert res["merged"] is True
    assert res["verdict"] == "FUSIONNE"
    assert res["merge_method"] == "merge"
    put_calls = [(u, b) for m, u, b in calls if m == "PUT"]
    assert len(put_calls) == 1
    # Fusion épinglée : un commit poussé entre le contrôle et la fusion fait échouer le PUT (409).
    assert put_calls[0][1] == {"merge_method": "merge", "sha": res["oid_final"]}
    # Le commit épinglé est celui dont les contrôles ont été lus.
    assert any(m == "GET" and f"/commits/{res['oid_final']}/check-runs" in u for m, u, _ in calls)


def test_default_http_request_sans_injection_http_put_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    runs = [{"name": "ci", "status": "completed", "conclusion": "success"}]
    _, fake_get, fake_post, _ = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), runs)

    put_seen: list[tuple[str, str, dict[str, Any] | None]] = []

    def fake_default_http_request(
        method: str,
        url: str,
        headers: dict[str, str],
        json_body: dict[str, Any] | None = None,
        timeout: float = 30.0,
    ) -> tuple[int, dict[str, Any]]:
        put_seen.append((method, url, json_body))
        return 200, {"merged": True, "sha": "deadbeef" * 5}

    monkeypatch.setattr(fga, "_default_http_request", fake_default_http_request)

    res = fga.publier_par_pr(
        "Nokido-labs/nokido",
        "main",
        repo,
        sha,
        message="test",
        role="publieur",
        via_pr=True,
        controles_requis=["ci"],
        config_path=cfg,
        http_get=fake_get,
        http_post=fake_post,
    )
    assert res["merged"] is True
    assert len(put_seen) == 1
    assert put_seen[0][0] == "PUT"
    assert put_seen[0][2] == {"merge_method": "merge", "sha": res["oid_final"]}


# --- Bloquants de la revue du 18/12 (publication par PR) -------------------------------------

_RUNS_VERTS = [{"name": "ci", "status": "completed", "conclusion": "success"}]


def _appel(repo: Path, sha: str, cfg: Path, fake_get: Any, fake_post: Any, fake_put: Any, **kw: Any) -> dict[str, Any]:
    params: dict[str, Any] = dict(
        message="test",
        role="publieur",
        via_pr=True,
        controles_requis=["ci"],
        config_path=cfg,
        http_get=fake_get,
        http_post=fake_post,
        http_put=fake_put,
    )
    params.update(kw)
    return fga.publier_par_pr("Nokido-labs/nokido", "main", repo, sha, **params)


def _ecritures(calls: list[tuple[str, str, dict[str, Any] | None]]) -> list[tuple[str, str]]:
    """Appels qui modifient GitHub : création de ref, commit GraphQL, PR, fusion (le jeton n'en est pas un)."""
    return [(m, u) for m, u, _ in calls if m == "PUT" or (m == "POST" and "/access_tokens" not in u)]


@pytest.mark.parametrize("branche_pr", ["main", " main ", "feature/x", "bot/pr-", "bot/pr-  "])
def test_branche_pr_hors_espace_bot_refusee_sans_ecriture_nr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, branche_pr: str
) -> None:
    """Bloquant 1 : branche_pr == cible passait par la reprise 422 (sha == sha_base) et
    publier_arbre_signe poussait DIRECT sur la cible -- contournement du mode PR."""
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    calls, g, p, u = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), _RUNS_VERTS, branch_exists_422=True)
    with pytest.raises(fga.GitHubAppError):
        _appel(repo, sha, cfg, g, p, u, branche_pr=branche_pr)
    assert _ecritures(calls) == []


def test_branche_pr_bot_explicite_acceptee_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    calls, g, p, u = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), _RUNS_VERTS)
    res = _appel(repo, sha, cfg, g, p, u, branche_pr="bot/pr-main-manuel")
    assert res["merged"] is True
    assert res["branche_pr"] == "bot/pr-main-manuel"
    refs = [b for m, url, b in calls if m == "POST" and url.endswith("/git/refs")]
    assert refs and refs[0]["ref"] == "refs/heads/bot/pr-main-manuel"


@pytest.mark.parametrize("controles", [None, [], ["", "  "]])
def test_controles_requis_explicites_obligatoires_nr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, controles: Any
) -> None:
    """Bloquant 3 : sans liste explicite, la fusion partait dès que les runs PRÉSENTS étaient verts,
    c.-à-d. avant que la CI requise soit seulement enregistrée."""
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    calls, g, p, u = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), _RUNS_VERTS)
    with pytest.raises(fga.GitHubAppError):
        _appel(repo, sha, cfg, g, p, u, controles_requis=controles)
    assert _ecritures(calls) == []


@pytest.mark.parametrize("reponse", [(200, {}), (200, {"merged": False}), (200, "ok"), (200, None)])
def test_reponse_fusion_non_confirmee_echoue_nr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reponse: tuple[int, Any]
) -> None:
    """Bloquant 4 : `merged` absent valait True ; un corps non dict levait AttributeError."""
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    calls, g, p, _ = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), _RUNS_VERTS)

    def put_ko(url: str, headers: dict[str, str], body: dict[str, Any] | None) -> tuple[int, Any]:
        calls.append(("PUT", url, body))
        return reponse

    with pytest.raises(fga.GitHubAppAPIError):
        _appel(repo, sha, cfg, g, p, put_ko)


# --- Lot 2 (18/12) : verdict d'arbre, reprises, pagination, statuts legacy ---------------------


def _avec(calls: list[Any], base: Any, regles: list[tuple[Any, Any]]) -> Any:
    """Transport qui répond `rep` quand `motif(url)` est vrai, sinon délègue au faux de base."""

    def f(url: str, headers: dict[str, str], *corps: Any) -> tuple[int, Any]:
        for motif, rep in regles:
            if motif(url):
                calls.append(("GET" if not corps else "POST", url, corps[0] if corps else None))
                return rep(url) if callable(rep) else rep
        return base(url, headers, *corps)

    return f


def _pas_d_ecriture_pr_ni_fusion(calls: list[Any]) -> bool:
    return not any(m == "PUT" or (m == "POST" and u.split("?")[0].endswith("/pulls")) for m, u, _ in calls)


def test_arbre_publie_different_refuse_ni_pr_ni_fusion_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """publier_arbre_signe RENDAIT verdict=False sans lever ; publier_par_pr l'ignorait et fusionnait."""
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    calls, g, p, u = _make_transports(sha, "abc12345" * 5, "f" * 40, _RUNS_VERTS)
    with pytest.raises(fga.GitHubAppAPIError):
        _appel(repo, sha, cfg, g, p, u)
    assert _pas_d_ecriture_pr_ni_fusion(calls)


def test_signature_non_verifiee_refuse_ni_pr_ni_fusion_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    calls, g, p, u = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), _RUNS_VERTS, verified=False)
    with pytest.raises(fga.GitHubAppAPIError):
        _appel(repo, sha, cfg, g, p, u)
    assert _pas_d_ecriture_pr_ni_fusion(calls)


def test_reprise_branche_bot_deja_publiee_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Re-appel après interruption : la branche bot/pr- pointe sur le commit déjà publié (≠ sha_base)."""
    repo, sha1 = _init_repo(tmp_path)
    (repo / "README.md").write_text("v2\n", encoding="utf-8")
    subprocess.run(["git", "commit", "-qam", "v2"], cwd=repo, check=True, capture_output=True)
    sha2 = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True, errors="replace"
    ).stdout.strip()
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    calls, g, p, u = _make_transports(sha1, "abc12345" * 5, _tree_sha(repo, sha2), _RUNS_VERTS, branch_exists_422=True)
    g2 = _avec(calls, g, [(lambda url: "/git/refs/heads/bot/pr-" in url, (200, {"object": {"sha": sha2}}))])
    res = _appel(repo, sha2, cfg, g2, p, u)
    assert res["merged"] is True


def test_pr_deja_ouverte_reprise_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    calls, g, p, u = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), _RUNS_VERTS)
    p2 = _avec(calls, p, [(lambda url: url.endswith("/pulls"), (422, {"message": "A pull request already exists"}))])
    pr = {"number": 42, "html_url": "https://github.com/Nokido-labs/nokido/pull/42"}
    g2 = _avec(calls, g, [(lambda url: "/pulls?" in url and "state=open" in url, (200, [pr]))])
    res = _appel(repo, sha, cfg, g2, p2, u)
    assert res["merged"] is True and res["pr_number"] == 42


def test_pr_422_sans_pr_ouverte_echoue_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    calls, g, p, u = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), _RUNS_VERTS)
    p2 = _avec(calls, p, [(lambda url: url.endswith("/pulls"), (422, {"message": "Validation Failed"}))])
    g2 = _avec(calls, g, [(lambda url: "/pulls?" in url, (200, []))])
    with pytest.raises(fga.GitHubAppAPIError):
        _appel(repo, sha, cfg, g2, p2, u)
    assert not any(m == "PUT" for m, _, _ in calls)


def test_check_runs_page_2_lue_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Le contrôle requis est en page 2 : une lecture de la seule page 1 ne fusionnait jamais."""
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    page1 = [{"name": f"x{i}", "status": "completed", "conclusion": "success"} for i in range(100)]
    calls, g, p, u = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), page1)
    g2 = _avec(calls, g, [(lambda url: "/check-runs" in url and "page=2" in url, (200, {"check_runs": _RUNS_VERTS}))])
    res = _appel(repo, sha, cfg, g2, p, u)
    assert res["merged"] is True


@pytest.mark.parametrize("etat,fusion", [("success", True), ("pending", False), ("failure", False)])
def test_statut_legacy_compte_pour_le_controle_requis_nr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, etat: str, fusion: bool
) -> None:
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    calls, g, p, u = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), [])
    st = (200, {"statuses": [{"context": "ci", "state": etat}], "total_count": 1})
    g2 = _avec(calls, g, [(lambda url: url.split("?")[0].endswith("/status"), st)])
    res = _appel(repo, sha, cfg, g2, p, u)
    assert res["merged"] is fusion
    assert any(m == "PUT" for m, _, _ in calls) is fusion


def test_statuts_legacy_page_2_lue_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Revue externe 18/12 point B : plus de 100 statuts annoncés -> échec de disponibilité ; on pagine."""
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    calls, g, p, u = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), [])
    page1 = [{"context": f"s{i}", "state": "success"} for i in range(100)]
    g2 = _avec(
        calls,
        g,
        [
            (lambda url: url.split("?")[0].endswith("/status") and "page=2" in url,
             (200, {"statuses": [{"context": "ci", "state": "success"}], "total_count": 101})),
            (lambda url: url.split("?")[0].endswith("/status"), (200, {"statuses": page1, "total_count": 101})),
        ],
    )
    res = _appel(repo, sha, cfg, g2, p, u)
    assert res["merged"] is True


def test_check_run_rouge_non_rachete_par_statut_vert_nr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, sha = _init_repo(tmp_path)
    cfg = _fake_config(tmp_path)
    monkeypatch.setattr(fga, "get_app_jwt", lambda **kw: "fake.jwt.token")
    runs = [{"name": "ci", "status": "completed", "conclusion": "failure"}]
    calls, g, p, u = _make_transports(sha, "abc12345" * 5, _tree_sha(repo, sha), runs)
    st = (200, {"statuses": [{"context": "ci", "state": "success"}], "total_count": 1})
    g2 = _avec(calls, g, [(lambda url: url.split("?")[0].endswith("/status"), st)])
    res = _appel(repo, sha, cfg, g2, p, u)
    assert res["merged"] is False
    assert not any(m == "PUT" for m, _, _ in calls)
