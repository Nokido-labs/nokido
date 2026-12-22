"""NR 21/12 -- CI-RUN-001..003 (docs/ci/CONTRAT_ORDRE_CI_RUN_2026-12-21.md) : annuler / relancer un run par l'ordre
`ci-lancer` valide au tray, au lieu d'une commande `gh` tapee par l'owner (3 dans la journee du 21/12)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_ci_check as cc  # noqa: E402


def _espion():
    vus = []

    def agir(repo, verbe, run_id):
        vus.append((repo, verbe, run_id))
        return {"ok": True, "http": 202 if verbe == "cancel" else 201}
    return vus, agir


def _jamais(*a, **k):
    raise AssertionError("aucun dispatch attendu : %r %r" % (a, k))


def test_cancel_rerun_et_rerun_failed_passent_par_l_ordre():
    for verbe in ("cancel", "rerun", "rerun-failed"):
        vus, agir = _espion()
        res = cc.decideur_ci("%s:50853801308" % verbe, True, declencher_fn=_jamais, agir_fn=agir)
        assert vus == [(cc.DEFAULT_REPO, verbe, "50853801308")], (verbe, vus)
        assert isinstance(res, dict) and res.get("etat") == "ACCEPTE", (verbe, res)


def test_depot_prefixe_en_liste_blanche():
    depot = sorted(cc.DEPOTS_CI_AUTORISES)[0]
    vus, agir = _espion()
    cc.decideur_ci("%s:rerun-failed:42" % depot, True, declencher_fn=_jamais, agir_fn=agir)
    assert vus == [(depot, "rerun-failed", "42")]


def test_refus_sans_appel_si_depot_hors_liste_ou_id_non_numerique():
    for cible in ("tiers/depot:cancel:42", "cancel:42/../../x", "cancel:", "rerun:abc", "rerun:4 2"):
        vus, agir = _espion()
        res = cc.decideur_ci(cible, True, declencher_fn=_jamais, agir_fn=agir)
        assert vus == [], (cible, vus)
        assert not (isinstance(res, dict) and res.get("etat") == "ACCEPTE"), (cible, res)


def test_refus_owner_n_appelle_rien():
    vus, agir = _espion()
    res = cc.decideur_ci("cancel:42", False, declencher_fn=_jamais, agir_fn=agir)
    assert vus == [] and "refuse" in str(res)


def test_le_dispatch_de_workflow_reste_intact():
    vus = []
    cc.decideur_ci("release.yml@mesure/x", True,
                   declencher_fn=lambda repo, wf, ref: vus.append((wf, ref)) or {"http": 204},
                   agir_fn=lambda *a: (_ for _ in ()).throw(AssertionError("agir sur un dispatch")))
    assert vus == [("release.yml", "mesure/x")]
