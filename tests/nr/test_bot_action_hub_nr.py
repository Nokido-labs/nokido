# -*- coding: utf-8 -*-
"""NR lot 3 : actions bot GitHub cote hote dans forge_mcp_registry + forge_oauth_route."""
from __future__ import annotations

import ast
import asyncio
import base64
import json
import sys
import types
from pathlib import Path

import pytest

_RACINE = Path(__file__).resolve().parents[2]
for _p in (str(_RACINE), str(_RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import forge_github_app as gha  # noqa: E402
from app import forge_mcp_registry as fmr  # noqa: E402
from app import forge_oauth_route as for_mod  # noqa: E402


def _creer_registry_minimal() -> fmr.ToolRegistry:
    reg = fmr.ToolRegistry.__new__(fmr.ToolRegistry)
    reg.root = _RACINE
    return reg


def _installer_faux_nokido_agent(monkeypatch: pytest.MonkeyPatch, importable: bool) -> None:
    """Configure sys.modules pour simuler nokido_agent importable ou absent."""
    if not importable:
        for nom in list(sys.modules):
            if nom == "nokido_agent" or nom.startswith("nokido_agent."):
                monkeypatch.setitem(sys.modules, nom, None)
        return

    pkg_root = types.ModuleType("nokido_agent")
    pkg_app = types.ModuleType("nokido_agent.app")
    pkg_root.app = pkg_app
    monkeypatch.setitem(sys.modules, "nokido_agent", pkg_root)
    monkeypatch.setitem(sys.modules, "nokido_agent.app", pkg_app)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_github_app", gha)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_oauth_route", for_mod)


@pytest.mark.parametrize("nokido_agent_importable", [True, False])
def test_resolution_module_unique_avec_ou_sans_nokido_agent(
    monkeypatch: pytest.MonkeyPatch, nokido_agent_importable: bool
):
    _installer_faux_nokido_agent(monkeypatch, nokido_agent_importable)
    assert fmr._module_github_app() is gha
    assert fmr._module_oauth_route() is for_mod


@pytest.mark.parametrize("nokido_agent_importable", [True, False])
def test_portee_agents_sur_tache_x_appel_forge_github_app_et_reponse_sans_secrets(
    monkeypatch: pytest.MonkeyPatch, nokido_agent_importable: bool
):
    _installer_faux_nokido_agent(monkeypatch, nokido_agent_importable)
    appels: list[dict] = []

    fake_gh = types.SimpleNamespace(
        GitHubAppError=gha.GitHubAppError,
        GitHubAppGuardError=gha.GitHubAppGuardError,
        HeadDivergedError=gha.HeadDivergedError,
        PrivateKeyUnreadableError=gha.PrivateKeyUnreadableError,
        GitHubAppAPIError=gha.GitHubAppAPIError,
        commit_signe=lambda depot, branche, tete_attendue, **kw: (
            appels.append({"depot": depot, "branche": branche, "tete": tete_attendue, **kw})
            or "deadbeef1234"
        ),
    )
    monkeypatch.setattr(fmr, "_module_github_app", lambda: fake_gh)
    monkeypatch.setattr(fmr, "_module_oauth_route", lambda: for_mod)

    reg = _creer_registry_minimal()
    contenu_b64 = base64.b64encode(b"bonjour").decode("ascii")
    raw = asyncio.run(
        reg.handle_github(
            {
                "action": "bot_commit",
                "role": "agents",
                "depot": "Nokido-labs/nokido-private",
                "branche": "tache/x",
                "tete_attendue": "0" * 40,
                "ajouts_b64": {"docs/note.txt": contenu_b64},
                "suppressions": [],
                "message": "chore: note",
            },
            agent="claude",
            ring=1,
        )
    )
    rep = json.loads(raw)
    assert rep["ok"] is True
    assert rep["oid"] == "deadbeef1234"
    assert len(appels) == 1
    assert appels[0]["role"] == "agents"
    assert appels[0]["ajouts"] == {"docs/note.txt": b"bonjour"}
    for marqueur in ("ghs_", "ghp_", "-----BEGIN", "eyJ"):
        assert marqueur not in raw


@pytest.mark.parametrize("nokido_agent_importable", [True, False])
def test_depot_git_hors_racines_refuse(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, nokido_agent_importable: bool
):
    _installer_faux_nokido_agent(monkeypatch, nokido_agent_importable)
    appels: list[str] = []

    fake_gh = types.SimpleNamespace(
        GitHubAppError=gha.GitHubAppError,
        GitHubAppGuardError=gha.GitHubAppGuardError,
        HeadDivergedError=gha.HeadDivergedError,
        PrivateKeyUnreadableError=gha.PrivateKeyUnreadableError,
        GitHubAppAPIError=gha.GitHubAppAPIError,
        publier_arbre_signe=lambda *a, **kw: appels.append("called") or {},
    )
    monkeypatch.setattr(fmr, "_module_github_app", lambda: fake_gh)
    monkeypatch.setattr(fmr, "_module_oauth_route", lambda: for_mod)

    reg = _creer_registry_minimal()
    reg.root = tmp_path / "racine_isolee"
    hors_racine = tmp_path / "depot_externe"
    hors_racine.mkdir()
    raw = asyncio.run(
        reg.handle_github(
            {
                "action": "bot_publier_arbre",
                "role": "publieur",
                "depot": "Nokido-labs/nokido",
                "branche": "main",
                "depot_git": str(hors_racine),
                "sha_local": "1" * 40,
                "message": "release",
            },
            agent="owner",
            ring=0,
        )
    )
    rep = json.loads(raw)
    assert rep["ok"] is False
    assert rep["status"] == 403
    assert "hors racines" in rep["detail"]
    assert appels == []


# --- REL-PR-001 (dérogation owner 18/12) : action hub bot_publier_par_pr --------------------------------


def _gh_pr(appels: list, reponse: dict | None = None):
    return types.SimpleNamespace(
        GitHubAppError=gha.GitHubAppError,
        GitHubAppGuardError=gha.GitHubAppGuardError,
        HeadDivergedError=gha.HeadDivergedError,
        PrivateKeyUnreadableError=gha.PrivateKeyUnreadableError,
        GitHubAppAPIError=gha.GitHubAppAPIError,
        publier_par_pr=lambda *a, **kw: appels.append((a, kw))
        or dict(reponse or {"merged": False, "verdict": "EN_ATTENTE_CONTROLES", "pr_number": 7}),
        publier_arbre_signe=lambda *a, **kw: appels.append(("DIRECT", a)) or {},
    )


def _racine_git(tmp_path: Path) -> Path:
    import subprocess

    racine = tmp_path / "racine"
    racine.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=racine, check=True, capture_output=True)
    return racine.resolve()


def _args_pr(depot_git: Path, **kw) -> dict:
    a = {
        "action": "bot_publier_par_pr",
        "role": "publieur",
        "depot": "Nokido-labs/nokido",
        "branche": "main",
        "depot_git": str(depot_git),
        "sha_local": "1" * 40,
        "message": "release",
        "controles_requis": ["ci"],
        "merge_method": "merge",
    }
    a.update(kw)
    return a


def _reg_pr(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, appels: list):
    _installer_faux_nokido_agent(monkeypatch, True)
    monkeypatch.setattr(fmr, "_module_github_app", lambda: _gh_pr(appels))
    monkeypatch.setattr(fmr, "_module_oauth_route", lambda: for_mod)
    reg = _creer_registry_minimal()
    reg.root = _racine_git(tmp_path)
    return reg


def test_bot_publier_par_pr_route_vers_publier_par_pr_en_mode_pr(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    appels: list = []
    reg = _reg_pr(monkeypatch, tmp_path, appels)
    rep = json.loads(asyncio.run(reg.handle_github(_args_pr(reg.root), agent="owner", ring=0)))
    assert rep["ok"] is True and rep["action"] == "bot_publier_par_pr", rep
    assert rep["verdict"] == "EN_ATTENTE_CONTROLES"
    assert len(appels) == 1 and appels[0][0] != "DIRECT"
    a, kw = appels[0]
    assert a[1] == "main" and kw["via_pr"] is True and kw["role"] == "publieur"
    assert kw["controles_requis"] == ["ci"] and kw["merge_method"] == "merge"


@pytest.mark.parametrize("controles", [None, "ci", {"ci": True}])
def test_bot_publier_par_pr_controles_non_liste_400(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, controles):
    appels: list = []
    reg = _reg_pr(monkeypatch, tmp_path, appels)
    rep = json.loads(asyncio.run(reg.handle_github(_args_pr(reg.root, controles_requis=controles), agent="owner", ring=0)))
    assert rep["ok"] is False and rep["status"] == 400 and appels == []


def test_bot_publier_par_pr_depot_git_hors_racines_403(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    appels: list = []
    reg = _reg_pr(monkeypatch, tmp_path, appels)
    hors = tmp_path / "depot_externe"
    hors.mkdir()
    rep = json.loads(asyncio.run(reg.handle_github(_args_pr(hors), agent="owner", ring=0)))
    assert rep["ok"] is False and rep["status"] == 403 and appels == []


@pytest.mark.parametrize(
    "branche,admise",
    [("main", True), ("bot/pr-main-1234abcd", True), ("bot/pr-other-1234abcd", False),
     ("bot/pr-", False), ("feature/x", False), ("tache/x", False)],
)
def test_portee_publieur_vraie_config_bot_pr_main_seulement(branche: str, admise: bool):
    """config/nokido_bot.json RÉELLE : le publieur n'écrit que main et bot/pr-main-* (motif de publier_par_pr)."""
    if admise:
        assert gha.verifier_cible("publieur", "Nokido-labs/nokido", branche) == "publieur"
    else:
        with pytest.raises(gha.GitHubAppGuardError):
            gha.verifier_cible("publieur", "Nokido-labs/nokido", branche)


@pytest.mark.parametrize("action", ["bot_commit", "bot_ref", "bot_publier_arbre", "bot_release_notes",
                                    "bot_publier_par_pr"])
def test_toute_action_bot_du_schema_atteint_le_handler_bot(monkeypatch: pytest.MonkeyPatch, action: str):
    """18/12 : handle_github ne routait que 3 actions ; bot_release_notes (déclaré au schéma) tombait dans la
    branche API classique (« repo requis »). Sa NR appelait _handle_github_bot directement et masquait le trou."""
    reg = _creer_registry_minimal()
    vus: list = []

    async def _faux(args, agent, ring):
        vus.append(args["action"])
        return "ROUTE"

    monkeypatch.setattr(reg, "_handle_github_bot", _faux)
    assert asyncio.run(reg.handle_github({"action": action}, agent="owner", ring=0)) == "ROUTE"
    assert vus == [action]


def test_schema_github_declare_actions_bot_et_champs():
    src = (_RACINE / "app" / "forge_mcp_registry.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    schema_github = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            keys = [k.value if isinstance(k, ast.Constant) else None for k in node.keys]
            if "name" in keys and "inputSchema" in keys:
                idx = keys.index("name")
                val = node.values[idx]
                if isinstance(val, ast.Constant) and val.value == "github":
                    schema_github = ast.literal_eval(node)
                    break

    assert schema_github is not None
    inp = schema_github["inputSchema"]
    props = inp["properties"]
    assert props["action"]["enum"] == ["bot_commit", "bot_ref", "bot_publier_arbre", "bot_release_notes",
                                       "bot_publier_par_pr"]
    for champ in (
        "role",
        "depot",
        "branche",
        "tete_attendue",
        "ajouts_b64",
        "suppressions",
        "message",
        "ref",
        "sha",
        "depot_git",
        "sha_local",
        "github_url",
        "controles_requis",
        "merge_method",
    ):
        assert champ in props
    assert "repo" not in inp.get("required", [])

    reg = _creer_registry_minimal()
    rep_rest = asyncio.run(reg.handle_github({"sub": "info"}, agent="owner", ring=0))
    assert "repo requis" in rep_rest


def test_appels_bloquants_passes_par_asyncio_to_thread(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    enregistres: list[str] = []

    async def _fake_to_thread(fn, *args, **kwargs):
        enregistres.append(fn.__name__)
        return fn(*args, **kwargs)

    monkeypatch.setattr(fmr.asyncio, "to_thread", _fake_to_thread)

    # 02/12 : fonctions NOMMEES (des lambdas faisaient relever '<lambda>' au lieu du nom appele).
    def commit_signe(*a, **kw):
        return "oid1"

    def creer_ref(*a, **kw):
        return {"ref": "refs/tags/v1.0.0"}

    def publier_arbre_signe(*a, **kw):
        return {"oid_final": "oid2", "lots": 1, "verdict": True}

    fake_gh = types.SimpleNamespace(
        GitHubAppError=gha.GitHubAppError,
        GitHubAppGuardError=gha.GitHubAppGuardError,
        HeadDivergedError=gha.HeadDivergedError,
        PrivateKeyUnreadableError=gha.PrivateKeyUnreadableError,
        GitHubAppAPIError=gha.GitHubAppAPIError,
        commit_signe=commit_signe,
        creer_ref=creer_ref,
        publier_arbre_signe=publier_arbre_signe,
    )
    monkeypatch.setattr(fmr, "_module_github_app", lambda: fake_gh)
    monkeypatch.setattr(fmr, "_module_oauth_route", lambda: for_mod)
    # 02/12 « Resserrer » : depot_git doit etre un toplevel git EGAL a une racine declaree (un simple dossier sous une
    # racine est refuse) -- la fixture publie donc depuis un vrai depot declare racine.
    depot_local = tmp_path / "dist"
    depot_local.mkdir()
    _git_nr(depot_local, "init", "-q")
    monkeypatch.setenv("LAFORGE_BOT_GIT_ROOTS", str(depot_local))

    reg = _creer_registry_minimal()
    # Ce NR porte sur asyncio.to_thread, pas sur la politique des depots : sous run_job, tmp_path vit sous
    # Nokido/sandbox/workspace/tmp, que le resserrement refuse A JUSTE TITRE (« sous sandbox/ », job_b0f7bbb134a3).
    monkeypatch.setattr(reg, "_motif_depot_git_refuse", lambda p: None)
    asyncio.run(
        reg.handle_github(
            {
                "action": "bot_commit",
                "role": "agents",
                "depot": "Nokido-labs/nokido-private",
                "branche": "tache/demo",
                "tete_attendue": "a" * 40,
                "message": "m",
            },
            agent="claude",
            ring=1,
        )
    )
    asyncio.run(
        reg.handle_github(
            {
                "action": "bot_ref",
                "role": "publieur",
                "depot": "Nokido-labs/nokido",
                "ref": "refs/tags/v1.0.0",
                "sha": "b" * 40,
            },
            agent="owner",
            ring=0,
        )
    )
    asyncio.run(
        reg.handle_github(
            {
                "action": "bot_publier_arbre",
                "role": "publieur",
                "depot": "Nokido-labs/nokido",
                "branche": "main",
                "depot_git": str(depot_local),
                "sha_local": "c" * 40,
                "message": "release",
            },
            agent="owner",
            ring=0,
        )
    )
    assert enregistres == ["commit_signe", "creer_ref", "publier_arbre_signe"]


@pytest.mark.parametrize("bad_role", [None, "", "   ", "inconnu", "admin", "owner"])
def test_verifier_portee_github_bot_refuse_role_absent_ou_inconnu(bad_role):
    ok, statut, motif = for_mod.verifier_portee_github_bot(
        bad_role,
        "Nokido-labs/nokido-private",
        "tache/x",
    )
    assert ok is False
    assert statut == 403
    assert "role inconnu" in motif


def test_verifier_portee_github_bot_refuse_escalade_ring_ou_depot():
    ok_pub_ring1, st1, _ = for_mod.verifier_portee_github_bot(
        "publieur", "Nokido-labs/nokido", "main", ring=1
    )
    assert ok_pub_ring1 is False and st1 == 403

    ok_ag_main, st2, _ = for_mod.verifier_portee_github_bot(
        "agents", "Nokido-labs/nokido", "main", ring=1
    )
    assert ok_ag_main is False and st2 == 403


def test_filtre_detail_retire_motifs_jetons(monkeypatch: pytest.MonkeyPatch):
    tok_ghs = "ghs_" + "TokenFactice123"
    tok_ghp = "ghp_" + "AutreJeton456"
    tok_pem = "-----" + "BEGIN RSA PRIVATE KEY-----\nMIIBOgIBAAJ\n-----" + "END RSA PRIVATE KEY-----"
    tok_jwt = "eyJ" + "hbGciOiJSUzI1NiJ9." + "eyJpc3MiOiIxIn0." + "signature"

    def _boom(*a, **kw):
        raise gha.GitHubAppError(f"echec {tok_ghs} {tok_ghp} {tok_pem} {tok_jwt}")

    fake_gh = types.SimpleNamespace(
        GitHubAppError=gha.GitHubAppError,
        GitHubAppGuardError=gha.GitHubAppGuardError,
        HeadDivergedError=gha.HeadDivergedError,
        PrivateKeyUnreadableError=gha.PrivateKeyUnreadableError,
        GitHubAppAPIError=gha.GitHubAppAPIError,
        commit_signe=_boom,
    )
    monkeypatch.setattr(fmr, "_module_github_app", lambda: fake_gh)
    monkeypatch.setattr(fmr, "_module_oauth_route", lambda: for_mod)

    reg = _creer_registry_minimal()
    raw = asyncio.run(
        reg.handle_github(
            {
                "action": "bot_commit",
                "role": "agents",
                "depot": "Nokido-labs/nokido-private",
                "branche": "tache/x",
                "tete_attendue": "a" * 40,
                "message": "m",
            },
            agent="claude",
            ring=1,
        )
    )
    rep = json.loads(raw)
    assert rep["ok"] is False
    detail = rep["detail"]
    assert "[REDACTED]" in detail
    for marqueur in (
        "ghs_",
        "ghp_",
        "-----BEGIN",
        "eyJ",
        "TokenFactice123",
        "AutreJeton456",
        "MIIBOgIBAAJ",
        "hbGciOiJSUzI1NiJ9",
        "signature",
    ):
        assert marqueur not in detail


def test_racines_incluent_depots_locaux_de_la_config(tmp_path: Path):
    """02/12 (revue lot 3) : le dist du publieur (config `depots_locaux`) doit etre une racine autorisee."""
    (tmp_path / "config").mkdir()
    dist = tmp_path / "dist_publieur"
    dist.mkdir()
    (tmp_path / "config" / "nokido_bot.json").write_text(
        json.dumps({"depots_locaux": [str(dist)]}), encoding="utf-8")
    reg = fmr.ToolRegistry.__new__(fmr.ToolRegistry)
    reg.root = tmp_path
    assert dist.resolve() in reg._racines_depot_git_autorisees()


# --- 02/12 « Resserrer » (livrable AGY f37fd0051) : depot_git = toplevel git, racine declaree ou worktree enregistre ---

def _git_nr(cwd: Path, *args: str) -> None:
    import subprocess
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=str(cwd), check=True, capture_output=True,
    )


@pytest.fixture
def _depots_nr(tmp_path: Path):
    nokido = tmp_path / "Nokido"
    nokido.mkdir()
    _git_nr(nokido, "init", "-q")
    _git_nr(nokido, "commit", "-q", "--allow-empty", "-m", "init")
    (nokido / "sous_dossier").mkdir()
    (nokido / "sandbox" / "depot").mkdir(parents=True)
    _git_nr(nokido / "sandbox" / "depot", "init", "-q")
    wt_dir = tmp_path / "nokido_worktrees"
    wt_dir.mkdir()
    _git_nr(nokido, "worktree", "add", "-q", str(wt_dir / "enregistre"), "-b", "wt-nr")
    (wt_dir / "pas_worktree").mkdir()
    reg = fmr.ToolRegistry.__new__(fmr.ToolRegistry)
    reg.root = nokido
    return reg, tmp_path


def test_depot_git_racine_exacte_acceptee(_depots_nr):
    reg, _ = _depots_nr
    assert reg._motif_depot_git_refuse(reg.root.resolve()) is None


def test_depot_git_worktree_enregistre_accepte(_depots_nr):
    reg, tmp = _depots_nr
    assert reg._motif_depot_git_refuse((tmp / "nokido_worktrees" / "enregistre").resolve()) is None


@pytest.mark.parametrize("rel", [
    "Nokido/sous_dossier",            # sous-dossier non-toplevel de la racine
    "Nokido/sandbox/depot",           # depot git cree sous sandbox/
    "nokido_worktrees/pas_worktree",  # sous nokido_worktrees mais non enregistre
])
def test_depot_git_refuse(_depots_nr, rel):
    reg, tmp = _depots_nr
    assert reg._motif_depot_git_refuse((tmp / rel).resolve())


def test_depot_git_hors_racines_motif(_depots_nr):
    reg, tmp = _depots_nr
    (tmp / "externe").mkdir()
    _git_nr(tmp / "externe", "init", "-q")
    assert reg._motif_depot_git_refuse((tmp / "externe").resolve())


def test_depot_git_appels_git_avec_safe_directory(_depots_nr, monkeypatch):
    """Sous le compte du hub, un depot de l'owner est « dubious ownership » : sans -c safe.directory=*, rev-parse
    echoue et TOUT depot_git est refuse (« pas un depot git »)."""
    import subprocess
    vus = []
    vrai = subprocess.run

    def espion(cmd, *a, **kw):
        if cmd and cmd[0] == "git":
            vus.append(list(cmd))
        return vrai(cmd, *a, **kw)

    monkeypatch.setattr(subprocess, "run", espion)
    reg, tmp = _depots_nr
    reg._motif_depot_git_refuse((tmp / "nokido_worktrees" / "enregistre").resolve())
    assert vus and all("safe.directory=*" in c for c in vus), vus
