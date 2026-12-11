"""NR -- cycle de vie d'une delegation par GOAP symbolique (owner 08/12). Horloge, processus, git, merge gate factices."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from nokido_agent.tools import forge_goap_cycle_vie as cv
except ImportError:  # pragma: no cover
    from tools import forge_goap_cycle_vie as cv

T = 10_000.0
D = {"id": "job_x", "agent": "OPENCODE_GLM"}


class Monde:
    """Observateurs ET effecteurs factices ; `actes` garde l'ordre des gestes."""

    def __init__(self, **faits):
        self.f = {"livre": False, "contrat_verifie": False, "integre": False,
                  "session": {"vivante": True, "rc": None},
                  "progres": {"worktree": T, "journal": T, "commits": T},
                  "refus_fournisseur": False, "surface_disponible": True, "en_vol": ["job_x"],
                  "gate": {"decision": "INTEGRE"}}
        self.f.update(faits)
        self.actes = []
        self.lignes = []

    def livre(self, d):
        return self.f["livre"]

    def contrat_verifie(self, d):
        return self.f["contrat_verifie"]

    def integre(self, d):
        return self.f["integre"]

    def session(self, d):
        return self.f["session"]

    def progres(self, d):
        return self.f["progres"]

    def refus_fournisseur(self, d):
        return self.f["refus_fournisseur"]

    def surface_disponible(self, agent):
        return self.f["surface_disponible"]

    def en_vol(self):
        return self.f["en_vol"]

    def integrer(self, d):
        self.actes.append("integrer")
        return self.f["gate"]

    def renvoyer(self, d, rouges):
        self.actes.append(("renvoyer", tuple(rouges)))

    def clore(self, d, motif):
        self.actes.append("clore")
        self.f["en_vol"] = []

    def arreter(self, d):
        self.actes.append("arreter")

    def reaffecter(self, d, motif):
        self.actes.append("reaffecter")

    def suspendre(self, agent, motif):
        self.actes.append("suspendre")
        self.f["surface_disponible"] = False

    def deleguer(self, d):
        self.actes.append("deleguer")


def _tick(m, d=D, maintenant=T, **kw):
    return cv.tick(d, m, m, maintenant=maintenant, journal=m.lignes.append, **kw)


def test_a_livree_contrat_vert_integre_clot_jamais_redeleguee():
    m = Monde(livre=True, contrat_verifie=True, session={"vivante": False, "rc": 0})
    r = _tick(m)
    assert m.actes == ["integrer", "clore"]
    assert r["plan"] == ["integrer", "clore"]
    assert cv.creneau_libre(m.en_vol(), 2, "job_x") is True
    assert cv.decider_delegation(D, m, capacite=2)["deleguer"] is False


def test_a_bis_session_encore_vivante_est_arretee_avant_cloture():
    m = Monde(livre=True, contrat_verifie=True)
    _tick(m)
    assert m.actes == ["integrer", "arreter", "clore"]


def test_b_rouge_au_merge_gate_renvoye_avec_les_rouges():
    m = Monde(livre=True, contrat_verifie=True, session={"vivante": False, "rc": 0},
              gate={"decision": "REJET : tests rouges", "rouges": ["FAILED t.py::t"]})
    _tick(m)
    assert m.actes == ["integrer", ("renvoyer", ("FAILED t.py::t",))]


def test_b_bis_abandon_du_gate_ne_clot_ni_ne_renvoie():
    m = Monde(livre=True, contrat_verifie=True, session={"vivante": False, "rc": 0},
              gate={"decision": "ABANDON : canonique hors alpha"})
    _tick(m)
    assert m.actes == ["integrer"]


def test_c_refus_429_suspend_au_premier_refus_et_reaffecte():
    m = Monde(refus_fournisseur=True)
    _tick(m)
    assert m.actes == ["suspendre", "arreter", "reaffecter"]


def test_d_session_sortie_en_erreur_est_morte_en_un_tick():
    m = Monde(session={"vivante": False, "rc": 1})
    r = _tick(m)
    assert r["etat"]["morte"] is True
    assert m.actes == ["reaffecter"]


def test_e_silence_sans_signal_est_figee():
    vieux = T - 301
    m = Monde(progres={"worktree": vieux, "journal": vieux, "commits": vieux})
    r = _tick(m)
    assert r["etat"]["figee"] is True
    assert m.actes == ["arreter", "reaffecter"]


def test_e_un_seul_observateur_qui_avance_pas_figee():
    vieux = T - 3000
    m = Monde(progres={"worktree": vieux, "journal": T - 10, "commits": vieux})
    r = _tick(m)
    assert r["etat"]["figee"] is False
    assert m.actes == []


def test_e_un_observateur_muet_ne_prouve_pas_le_gel():
    vieux = T - 3000
    m = Monde(progres={"worktree": vieux, "journal": None, "commits": vieux})
    r = _tick(m)
    assert r["etat"]["figee"] == cv.INCONNU
    assert m.actes == []


def test_f_faits_inconnus_attendre_rien_tue():
    m = Monde(livre=None, contrat_verifie=None, integre=None, session=None, progres=None,
              refus_fournisseur=None, surface_disponible=None, en_vol=None)

    def casse(d):
        raise OSError("source muette")

    m.livre = casse
    r = _tick(m)
    assert r["plan"] == ["attendre"]
    assert m.actes == []


def test_g_surface_a_sec_deleguer_impossible():
    m = Monde(surface_disponible=False, en_vol=[])
    r = cv.decider_delegation(D, m, capacite=2)
    assert r["deleguer"] is False
    assert Monde(en_vol=[]).surface_disponible("x") is True
    assert cv.decider_delegation(D, Monde(en_vol=[]), capacite=2)["deleguer"] is True
    assert cv.decider_delegation(D, Monde(en_vol=["a", "b"]), capacite=2)["deleguer"] is False


def test_g_suspension_au_premier_refus_lue_par_l_essai_rsi(tmp_path, monkeypatch):
    """L'essai RSI refuse un bras dont `_executeur_suspendu` rend un motif : la suspension doit y etre visible."""
    monkeypatch.setenv("LAFORGE_OPENCODE_COUPE_CIRCUIT_FILE", str(tmp_path / "cc.json"))
    try:
        from nokido_agent.tools import forge_task_executor as te
    except ImportError:  # pragma: no cover
        from tools import forge_task_executor as te
    assert not te._executeur_suspendu("OPENCODE_GLM", maintenant=T)
    cv.suspendre_surface(te, "OPENCODE_GLM", "429 Too Many Requests", maintenant=T)
    assert te._executeur_suspendu("OPENCODE_GLM", maintenant=T + 1)  # ce que lit le tirage de l'essai


def _te():
    try:
        from nokido_agent.tools import forge_task_executor as te
    except ImportError:  # pragma: no cover
        from tools import forge_task_executor as te
    return te


@pytest.fixture
def reel(tmp_path, monkeypatch):
    """Executeur reel sur une base et un coupe-circuit jetables."""
    import sqlite3

    te = _te()
    base = tmp_path / "tasks.db"
    c = sqlite3.connect(base)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, description TEXT, status TEXT)")
    c.executemany("INSERT INTO tasks VALUES (?,?,?,?)",
                  [("a", "OPENCODE_GLM", "x", "completed"), ("b", "OPENCODE_GLM", "x", "running")])
    c.commit()
    c.close()
    monkeypatch.setattr(te, "TASKS_DB", base)
    monkeypatch.setenv("LAFORGE_OPENCODE_COUPE_CIRCUIT_FILE", str(tmp_path / "cc.json"))
    return te


def test_creneau_d_une_tache_close_en_base_est_libere(reel, monkeypatch):
    monkeypatch.setattr(reel, "_taches_en_vol_ids", {"a", "b"})
    monkeypatch.setattr(reel, "_delegations_en_vol", 2)
    assert cv.creneaux_occupes(reel) == 1


def test_succes_consigne_la_livraison(reel):
    assert not cv.deja_livree(reel, "a")
    cv.noter_cloture(reel, "a", True, "SUCCESS", "ok")
    assert cv.deja_livree(reel, "a")


@pytest.mark.parametrize("sortie,refus", [
    ("429 Too Many Requests", True), ("401 Unauthorized", True), ("SilenceACP : silence de l'agent", False),
    ("NR rouges : 2 failed", False)])
def test_refus_fournisseur_429_quota_auth_seulement(reel, sortie, refus):
    cv.noter_refus(reel, "OPENCODE_GLM", sortie)
    assert bool(reel._executeur_suspendu("OPENCODE_GLM")) is refus


def test_livraison_au_contrat_vert_jamais_relancee_par_la_revue():
    """job_6fad10ff : livre 01:40:36, relance 01:41:16 par l'avis A_CORRIGER du conseiller."""
    te = _te()
    vert = '[LIVRABLE_CONTRAT] {"livrable": {"type": "tests_verts", "chemins": ["tests/nr/t.py"]}}'
    assert cv.relance_permise(te, True, vert) is False
    assert cv.relance_permise(te, False, vert) is True
    assert cv.relance_permise(te, True, "sans contrat") is True


def test_h_aucun_appel_llm_et_journal_une_ligne_par_acte(monkeypatch):
    def interdit(*a, **k):
        raise AssertionError("appel LLM pendant le tick")

    monkeypatch.setattr(cv.gb, "_conseiller_nokido", interdit)
    import nokido_agent.app.forge_goap_intuition as gi

    monkeypatch.setattr(gi, "intuition_rank", interdit)
    monkeypatch.setattr(gi, "make_default_providers", interdit)
    m = Monde(livre=True, contrat_verifie=True, session={"vivante": False, "rc": 0})
    _tick(m)
    assert m.actes == ["integrer", "clore"]
    assert len(m.lignes) == 3  # le plan puis les deux actes
    assert all("job_x" in ligne and "preuve=" in ligne for ligne in m.lignes)


def test_mode_observe_planifie_sans_agir():
    m = Monde(livre=True, contrat_verifie=True, refus_fournisseur=False)
    r = _tick(m, appliquer=False)
    assert r["plan"] == ["integrer", "arreter_session", "clore"]
    assert m.actes == []


@pytest.mark.parametrize("en_vol,attendu", [([], True), (["a"], True), (["a", "b"], False), (None, cv.INCONNU)])
def test_creneau_compte_depuis_l_etat(en_vol, attendu):
    assert cv.creneau_libre(en_vol, 2) == attendu
