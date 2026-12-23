"""NR release-notes@vX.Y.Z (owner 12/12 : notes 0.22.0 en tete du corps, ecrites par nokido-agent[bot]).

Le TRAY execute l'ordre mais n'a pas la cle de l'App (ordre-b4bb369ee3bd : « jeton illisible ») : il lit le texte a un
chemin FIXE et delegue l'ecriture a l'action hub `github action=bot_release_notes`, cote hote (jeton d'installation).
Hermetique : publication, HTTP et jeton factices.
"""
import inspect
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "app"))
import forge_github_app as gh  # noqa: E402
import forge_release_chaine as rc  # noqa: E402


def _notes(tmp_path, texte="## Synthese\nBloc."):
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "v0.22.0.md").write_text(texte, encoding="utf-8")
    return tmp_path


# --- cote ordre (tray) ---------------------------------------------------------------------------------------------
def test_cible_dans_la_liste_fermee():
    assert rc.analyser_cible("release-notes@v0.22.0") == ("release-notes", "v0.22.0")
    assert rc.analyser_cible("release-notes@v0.22.0 ; rm") is None
    assert rc.analyser_cible("release-notes") is None
    assert rc.EXECUTEURS["release-notes"] is rc.prefixer_notes


def test_delegue_au_hub_le_texte_du_fichier(tmp_path):
    vu = []
    r = rc.prefixer_notes("v0.22.0", publier=lambda d, v, n: vu.append((d, v, n)) or {"ecrit": True},
                          lot=_notes(tmp_path))
    assert r["ok"] and r["ecrit"]
    assert vu == [("Nokido-labs/nokido", "v0.22.0", "## Synthese\nBloc.")]


def test_fichier_absent_ou_vide_rien_delegue(tmp_path):
    vu = []
    pub = lambda *a: vu.append(a)  # noqa: E731
    assert not rc.prefixer_notes("v0.22.0", publier=pub, lot=tmp_path)["ok"]
    assert not rc.prefixer_notes("v0.22.0", publier=pub, lot=_notes(tmp_path, "  "))["ok"]
    assert vu == []


def test_echec_du_hub_dit_son_motif(tmp_path):
    def pub(*_a):
        raise gh.GitHubAppError("ILLISIBLE : cle absente")
    r = rc.prefixer_notes("v0.22.0", publier=pub, lot=_notes(tmp_path))
    assert not r["ok"] and "ILLISIBLE" in r["motif"]


def _modules_github_app():
    """Les DEUX chemins d'import de forge_github_app (paquet et plat) : doubler les deux, jamais d'appel reel."""
    mods = [gh]
    try:
        import nokido_agent.app.forge_github_app as gh_pkg
        mods.append(gh_pkg)
    except Exception:  # noqa: BLE001 - hors paquet
        pass
    return mods


@pytest.fixture
def hote(monkeypatch):
    """Ecriture bot doublee : capte les appels ; l'auto-appel HTTP et tout jeton owner font echouer le test."""
    appels = []

    def _prefixer(depot, version, notes, **kw):
        appels.append((depot, version, notes, kw))
        return {"ecrit": True}

    def _interdit(*_a, **_k):
        raise AssertionError("chemin interdit emprunte (auto-appel HTTP ou jeton owner)")

    for m in _modules_github_app():
        monkeypatch.setattr(m, "prefixer_notes_release", _prefixer)
        monkeypatch.setattr(m, "bot_release_notes_via_hub", _interdit, raising=False)
    for nom in ("_jeton", "_creds", "_jeton_owner"):
        monkeypatch.setattr(rc, nom, _interdit, raising=False)
    return appels


def test_jamais_le_jeton_owner_dans_le_chemin_des_notes(hote, tmp_path):
    """Comportement (CI-HERM-SOURCE-002) : le chemin reel des notes n'appelle aucune source de jeton owner et ecrit
    avec le role `publieur` de l'App, sans jeton passe par l'appelant."""
    r = rc.prefixer_notes("v0.22.0", lot=_notes(tmp_path))
    assert r["ok"], r
    (depot, version, notes, kw) = hote[0]
    assert kw == {"role": "publieur"}


# --- cote hote (hub) -------------------------------------------------------------------------------------------------
class _Http:
    def __init__(self, corps):
        self.corps, self.appels = corps, []

    def __call__(self, methode, url, jeton, corps=None):
        self.appels.append((methode, url, jeton))
        if methode == "GET":
            return 200, {"id": 7, "body": self.corps}
        self.corps = corps["body"]
        return 200, {"id": 7}


def test_hote_prefixe_conserve_et_idempotent():
    h = _Http("Tracabilite d'origine")
    r = gh.prefixer_notes_release("Nokido-labs/nokido", "v0.22.0", "## Synthese", "publieur", jeton="BOT", http=h)
    assert r["ecrit"] and h.corps.startswith(gh.marqueur_notes("v0.22.0"))
    assert h.corps.rstrip().endswith("Tracabilite d'origine")
    r2 = gh.prefixer_notes_release("Nokido-labs/nokido", "v0.22.0", "## Synthese", "publieur", jeton="BOT", http=h)
    assert not r2["ecrit"] and sum(1 for a in h.appels if a[0] == "PATCH") == 1
    assert {a[2] for a in h.appels} == {"BOT"}


def test_hote_refuse_version_ou_notes_invalides():
    h = _Http("x")
    with pytest.raises(gh.GitHubAppError):
        gh.prefixer_notes_release("Nokido-labs/nokido", "main", "n", jeton="BOT", http=h)
    with pytest.raises(gh.GitHubAppError):
        gh.prefixer_notes_release("Nokido-labs/nokido", "v0.22.0", "   ", jeton="BOT", http=h)
    assert h.appels == []


@pytest.mark.parametrize("role, depot", [
    (None, "Nokido-labs/nokido"),                    # aucun role declare
    ("agents", "Nokido-labs/nokido"),                # role existant, mais pas pour ce depot
    ("publieur", "Nokido-labs/nokido-private"),      # l'App y est installee : le jeton y ecrirait
    ("inconnu", "Nokido-labs/nokido"),               # role hors liste
])
def test_hote_refuse_cible_hors_liste_avant_tout_appel(role, depot, monkeypatch):
    """Trou 15/12 : `role` etait recu puis IGNORE -- le PATCH de release partait sur tout depot ou l'App est
    installee. La liste blanche de config/nokido_bot.json juge (role, depot, refs/tags/<version>) AVANT le jeton
    et avant le moindre appel HTTP."""
    h = _Http("x")
    jetons = []

    def _jeton_espion(*_a, **_k):
        jetons.append(1)
        return "BOT"
    monkeypatch.setattr(gh, "get_installation_token", _jeton_espion)
    with pytest.raises(gh.GitHubAppGuardError):
        gh.prefixer_notes_release(depot, "v0.22.0", "## Synthese", role, http=h)
    assert h.appels == [] and jetons == []


def test_bilan_de_decision_garde_le_motif():
    """ordre-b4bb369ee3bd : le motif d'echec etait filtre du journal et du message au demandeur. Garde de STRUCTURE
    par AST (admise par la matrice R13, CI-HERM-SOURCE-002) : `decider` porte la cle « motif » dans une collection
    litterale de cles conservees. Un test de comportement exigerait le magasin d'ordres et un consommateur prouve."""
    import ast
    import textwrap
    import forge_ordres_bureau as ob
    arbre = ast.parse(textwrap.dedent(inspect.getsource(ob.decider)))
    cles = [{e.value for e in n.elts if isinstance(e, ast.Constant)}
            for n in ast.walk(arbre) if isinstance(n, (ast.Tuple, ast.List, ast.Set))]
    assert any("motif" in c and len(c) > 1 for c in cles), "aucune collection de cles conservees ne porte « motif »"


def test_decideur_ecrit_en_processus_sans_auto_appel_http(hote):
    """Comportement : le decideur (dans le hub) ecrit EN PROCESSUS ; l'auto-appel HTTP doublerait en echec."""
    res = rc._publier_notes_via_hub("Nokido-labs/nokido", "v0.22.0", "## Synthese")
    assert res == {"ecrit": True}
    assert [a[:3] for a in hote] == [("Nokido-labs/nokido", "v0.22.0", "## Synthese")]


def test_action_hub_declaree_et_routee(monkeypatch):
    """Comportement : l'action `bot_release_notes` du handler hub route vers prefixer_notes_release, portee verifiee."""
    import asyncio
    import types
    reg = pytest.importorskip("forge_mcp_registry")
    vus = []
    faux_gh = types.SimpleNamespace(
        prefixer_notes_release=lambda d, v, n, role=None: vus.append((d, v, n, role)) or {"ecrit": True},
        GitHubAppError=gh.GitHubAppError)
    faux_oauth = types.SimpleNamespace(verifier_portee_github_bot=lambda *a, **k: (True, 200, ""))
    monkeypatch.setattr(reg, "_module_github_app", lambda: faux_gh)
    monkeypatch.setattr(reg, "_module_oauth_route", lambda: faux_oauth)
    porteur = next(c for c in vars(reg).values() if isinstance(c, type) and hasattr(c, "_handle_github_bot"))
    sortie = asyncio.run(porteur._handle_github_bot(None, {
        "action": "bot_release_notes", "role": "publieur", "depot": "Nokido-labs/nokido",
        "version": "v0.22.0", "notes": "## Synthese"}, "AGT", 1))
    assert '"ok": true' in sortie and '"action": "bot_release_notes"' in sortie
    assert vus == [("Nokido-labs/nokido", "v0.22.0", "## Synthese", "publieur")]
