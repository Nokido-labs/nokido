"""NR -- chantier actif cote hub (decision owner 12/12 « ACL + cablage ») : un worktree de CHANTIER declare
(`nokido_worktrees/<nom>`, branche `chantier/*`) est executable par run_job et ecrivable par governed_edit pour
l'owner, jamais pour un executeur delegue ; tout le reste garde son refus.

Paye le 12/12 : Lot 0a ecrit dans le worktree, mais run_job refusait d'en lancer le code (« un agent ne lance que
le code de SON worktree ») et governed_edit refusait tout chemin hors du depot principal -- un chantier ne pouvait ni
ecrire par la voie gouvernee ni tester ce qu'il ecrivait. Regle UNIQUE : forge_worktree.racine_chantier_declare.
Comportement observe par les points d'entree reels (refus_script, handle_governed_edit), jamais une sous-chaine.
"""
import asyncio
import importlib.util
import sys
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _d in ("app", "tools"):
    if str(RACINE / _d) not in sys.path:
        sys.path.insert(0, str(RACINE / _d))


def _charger(nom: str, chemin: Path):
    spec = importlib.util.spec_from_file_location(nom, chemin)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


FWT = _charger("forge_worktree_nr_chantier_hub", RACINE / "tools" / "forge_worktree.py")


@pytest.fixture
def regle_du_depot(monkeypatch):
    """Les modules importent `nokido_agent.tools.forge_worktree` : on y branche le forge_worktree DE CET ARBRE."""
    for nom in ("nokido_agent", "nokido_agent.tools"):
        if nom not in sys.modules:
            try:
                __import__(nom)
            except ImportError:
                monkeypatch.setitem(sys.modules, nom, types.ModuleType(nom))
    monkeypatch.setitem(sys.modules, "nokido_agent.tools.forge_worktree", FWT)
    monkeypatch.setattr(sys.modules["nokido_agent.tools"], "forge_worktree", FWT, raising=False)
    return FWT


def _poste(tmp_path: Path, nom: str, branche, fichier_git=True, gitdir_sous_nokido=True, sous_taches=False):
    base = tmp_path / "Script python IA"
    gitdir = (base / "Nokido" / ".git" / "worktrees" / nom) if gitdir_sous_nokido else (base / "Autre" / ".git" / nom)
    gitdir.mkdir(parents=True)
    (gitdir / "HEAD").write_text(("ref: refs/heads/%s\n" % branche) if branche else "0123456789abcdef\n",
                                 encoding="utf-8")
    wt = base / "nokido_worktrees" / (("taches/" + nom) if sous_taches else nom)
    (wt / "tools").mkdir(parents=True)
    if fichier_git:
        (wt / ".git").write_text("gitdir: %s\n" % gitdir.as_posix(), encoding="utf-8")
    (base / "Nokido" / "tools").mkdir(parents=True, exist_ok=True)
    cible = wt / "tools" / "outil.py"
    cible.write_text("print('ok')\n", encoding="utf-8")
    return base / "Nokido", wt, cible


# ── la regle unique ──────────────────────────────────────────────────────────────────────────────────────────────

def test_un_chantier_declare_est_reconnu(tmp_path):
    _, wt, cible = _poste(tmp_path, "chantier_x", "chantier/x")
    assert FWT.racine_chantier_declare(cible) == wt


@pytest.mark.parametrize("cas, kw", [
    ("tache deleguee", {"branche": "tache/codex/x"}),
    ("HEAD detache", {"branche": None}),
    ("copie sans .git", {"branche": "chantier/x", "fichier_git": False}),
    ("autre depot", {"branche": "chantier/x", "gitdir_sous_nokido": False}),
    ("sous taches/", {"branche": "chantier/x", "sous_taches": True}),
])
def test_ce_qui_n_est_pas_un_chantier_declare_ne_l_est_pas(tmp_path, cas, kw):
    _, _, cible = _poste(tmp_path, "wt", **kw)
    assert FWT.racine_chantier_declare(cible) is None, cas


def test_une_traversee_hors_du_chantier_n_est_pas_le_chantier(tmp_path):
    racine, wt, _ = _poste(tmp_path, "chantier_x", "chantier/x")
    assert FWT.racine_chantier_declare(str(wt) + "/../../Nokido/tools/forge_y.py") is None


@pytest.mark.parametrize("agent, executeur", [
    ("oauth_nkc_owner", False), ("CLAUDE", False), ("CLAUDE_HEADLESS", True), ("OPENCODE_GPTOSS", True),
    ("agt_mistral", True), ("INCONNU_HEADLESS", True)])
def test_qui_est_executeur(agent, executeur):
    assert FWT.est_surface_executeur(agent) is executeur


# ── run_job ──────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def J(regle_du_depot):
    return _charger("forge_job_runner_nr_chantier_hub", RACINE / "app" / "forge_job_runner.py")


def test_run_job_lance_le_code_d_un_chantier_pour_l_owner(tmp_path, J):
    racine, _, cible = _poste(tmp_path, "chantier_x", "chantier/x")
    assert J.refus_script(cible.resolve(), racine, {"LAFORGE_AGENT": "oauth_nkc_owner"}) is None


@pytest.mark.parametrize("prov", [{"LAFORGE_AGENT": "CLAUDE_HEADLESS"}, {"LAFORGE_AGENT": "OPENCODE_X"}, None])
def test_run_job_refuse_un_chantier_a_un_executeur_ou_un_anonyme(tmp_path, J, prov):
    racine, _, cible = _poste(tmp_path, "chantier_x", "chantier/x")
    assert J.refus_script(cible.resolve(), racine, prov), prov


def test_run_job_refuse_toujours_un_worktree_non_declare(tmp_path, J):
    racine, _, cible = _poste(tmp_path, "wt", "tache/codex/x")
    assert J.refus_script(cible.resolve(), racine, {"LAFORGE_AGENT": "oauth_nkc_owner"})


# ── governed_edit ────────────────────────────────────────────────────────────────────────────────────────────────

class _Registre:
    def __init__(self, root):
        self.root = root


class _Arret(Exception):
    pass


@pytest.fixture
def ecrivain_temoin(monkeypatch):
    """Remplace l'ecrivain gouverne : on observe le chemin qu'il recoit, sans ecrire ni toucher l'etat du poste."""
    import contextlib
    vus = []
    m = types.ModuleType("nokido_agent.tools.forge_governed_edit")

    @contextlib.contextmanager
    def verrou_chemin(p):
        vus.append(str(p))
        raise _Arret()
        yield  # pragma: no cover

    m.verrou_chemin = verrou_chemin
    m.governed_write = lambda *a, **k: (_ for _ in ()).throw(_Arret())
    monkeypatch.setitem(sys.modules, "nokido_agent.tools.forge_governed_edit", m)
    return vus


def _edit(regle_du_depot, racine, chemin, agent):
    from forge_mcp_registry import ToolRegistry
    try:
        return asyncio.run(ToolRegistry.handle_governed_edit(
            _Registre(racine), {"path": str(chemin), "content": "x = 2\n"}, agent, 0))
    except _Arret:
        return "ARRET_A_L_ECRIVAIN"


def test_governed_edit_ecrit_dans_un_chantier_pour_l_owner(tmp_path, regle_du_depot, ecrivain_temoin):
    racine, _, cible = _poste(tmp_path, "chantier_x", "chantier/x")
    res = _edit(regle_du_depot, racine, cible, "oauth_nkc_owner")
    assert ecrivain_temoin and Path(ecrivain_temoin[0]) == cible, (res, ecrivain_temoin)


def test_governed_edit_refuse_un_chantier_a_un_executeur(tmp_path, regle_du_depot, ecrivain_temoin):
    racine, _, cible = _poste(tmp_path, "chantier_x", "chantier/x")
    res = _edit(regle_du_depot, racine, cible, "OPENCODE_GPTOSS")
    assert res.startswith(("SECURITY", "GOVERNED EDIT BLOCKED")) and not ecrivain_temoin, res


def test_governed_edit_refuse_toujours_un_chemin_hors_projet_non_declare(tmp_path, regle_du_depot, ecrivain_temoin):
    racine, _, cible = _poste(tmp_path, "wt", "tache/codex/x")
    res = _edit(regle_du_depot, racine, cible, "oauth_nkc_owner")
    assert res.startswith("SECURITY: edit hors projet refuse"), res
