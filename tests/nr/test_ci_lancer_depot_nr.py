"""NR -- l'ordre tray ci-lancer peut viser le depot PUBLIC (owner 15/12 « lance le test installation complete 3 OS »).

Regression prouvee : ordre-b2e0c5f4d31b (cible installation-complete.yml@main) rendu 422 « Workflow does not have
'workflow_dispatch' trigger » : decideur_ci visait TOUJOURS DEFAULT_REPO (nokido-private), ou ce workflow n'a pas de
lancement manuel sur main. Le test d'installation complete vit sur le depot public Nokido-labs/nokido.
Forme : cible = [<depot>:]<workflow>.yml@<ref> ; depot en LISTE BLANCHE (prive, public), tout autre refuse sans appel.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import forge_ci_check as cc  # noqa: E402


def _espion():
    appels = []

    def fn(repo, wf, ref="alpha", entrees=None):
        appels.append((repo, wf, ref))
        return {"ok": True, "http": 204}
    return appels, fn


def test_sans_depot_le_prive_par_defaut():
    appels, fn = _espion()
    cc.decideur_ci("ci.yml@alpha", True, declencher_fn=fn)
    assert appels == [(cc.DEFAULT_REPO, "ci.yml", "alpha")]


def test_depot_public_nomme_est_vise():
    appels, fn = _espion()
    res = cc.decideur_ci("Nokido-labs/nokido:installation-complete.yml@main", True, declencher_fn=fn)
    assert appels == [("Nokido-labs/nokido", "installation-complete.yml", "main")]
    assert res["etat"] == "ACCEPTE"


def test_depot_hors_liste_blanche_refuse_sans_appel():
    appels, fn = _espion()
    res = cc.decideur_ci("quelquun/autre:ci.yml@main", True, declencher_fn=fn)
    assert appels == []
    assert isinstance(res, dict) and res.get("ok") is False and "liste blanche" in res.get("error", "")


def test_refus_owner_n_appelle_rien():
    appels, fn = _espion()
    assert "refuse" in cc.decideur_ci("Nokido-labs/nokido:ci.yml@main", False, declencher_fn=fn)
    assert appels == []
