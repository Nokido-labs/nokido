"""NR (lot 2-A3) : la cause d'un echec se classe d'abord sur le VERDICT DU CORPS (tasks.verdict_effet), passe
explicitement en argument, et la sortie brute du delegue n'est consultee que si le verdict ne porte aucune marque connue.
Appel a un seul argument : comportement inchange.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402


def test_composition_reelle_le_verdict_du_corps_prime():
    # Composition mesuree (job_099d0784) : verdict du corps + jonction barre verticale + prose SANS ligne vide
    # qui cite la marque des tests touches. La cause doit venir du verdict : NON_LIVRE.
    verdict = "[effet observe] commits produits : 0 ; artefact ABSENT docs/x.md"
    sortie = "Je n'ai pas pu finir. J'ai modifie [TESTS TOUCHES] M tests/nr/t.py pour passer le test."
    detail = verdict + " | " + sortie
    assert T.classer_cause_echec(detail, verdict=verdict) == "NON_LIVRE"


def test_verdict_sans_marque_laisse_la_sortie_decider_quota():
    verdict = "[effet observe] commits produits : 0"
    assert T.classer_cause_echec("usage limit reached", verdict=verdict) == "QUOTA"


def test_verdict_portant_tests_touches_donne_tests_touches():
    verdict = "[effet observe] commits produits : 2 ; [TESTS TOUCHES] M tests/nr/t.py"
    assert T.classer_cause_echec("rendu sans rapport", verdict=verdict) == "TESTS_TOUCHES"


def test_appel_a_un_argument_inchange():
    assert T.classer_cause_echec("[RECOPIE CONSIGNE] docs/x.md") == "RECOPIE_CONSIGNE"
    assert T.classer_cause_echec("rien de connu ici") == "INCONNU"


# ---- lot 2-A4 : _clore_delegation reçoit le verdict de L'ESSAI EN COURS, jamais une relecture en base ----

_VERDICT_PERIME = "[effet observe] commits produits : 0 ; artefact ABSENT docs/x.md"


class _CurseurFactice:
    def fetchone(self):
        return (_VERDICT_PERIME,)   # la base porte encore le verdict de l'essai PRECEDENT


class _ConnFactice:
    def execute(self, *_a, **_k):
        return _CurseurFactice()

    def close(self):
        pass


def _cause_de_cloture(monkeypatch, detail, **kw):
    causes = []
    monkeypatch.setattr(T, "_db", lambda: _ConnFactice())
    monkeypatch.setattr(T, "_mark_done", lambda *a, **k: None)
    monkeypatch.setattr(T, "_noter_cause_echec", lambda _conn, _tid, cause: causes.append(cause))
    monkeypatch.setattr(T, "_hub_call", lambda *a, **k: None)
    # 10/12 : depuis la reaffectation de surface (09/12) un QUOTA est un echec de SURFACE ; sans executeur DISPONIBLE la
    # cause devient SURFACE (et lit la base factice). Ce NR ne porte que la classification sur le detail : on neutralise
    # la reaffectation (couverte par test_reaffectation_sur_echec_auth_nr), l'invariant « pas de verdict perime » reste.
    monkeypatch.setattr(T, "_est_echec_surface", lambda *a, **k: False)
    T._clore_delegation("tache_test_2a4", "jeton", False, detail, **kw)
    return causes[-1]


def test_cloture_precoce_quota_ne_relit_pas_le_verdict_perime(monkeypatch):
    # Cloture PRECOCE (aucun verdict ecrit pour cet essai) : la cause se classe sur le detail seul -> QUOTA,
    # et non NON_LIVRE tire du verdict périmé de l'essai précédent.
    assert _cause_de_cloture(monkeypatch, "usage limit reached") == "QUOTA"


def test_cloture_avec_verdict_explicite_non_livre_et_autre_marque(monkeypatch):
    # Verdict explicite de non-livraison ; le detail cite une autre marque -> NON_LIVRE.
    detail = "rendu sans rapport [TESTS TOUCHES] M tests/nr/t.py"
    assert _cause_de_cloture(monkeypatch, detail, verdict=_VERDICT_PERIME) == "NON_LIVRE"
