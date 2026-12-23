# -*- coding: utf-8 -*-
"""NR : la validation amont de l'ordre ci-lancer accepte `<owner>/<depot>:<workflow>.yml@<ref>`.

19/12 : decideur_ci servait le depot public depuis le 15/12 (test_ci_lancer_depot_nr), mais demander_ordre refusait
encore la cible prefixee (« ci-lancer exige `cible` de forme <workflow>.yml@<ref> ») : la suite pure publique sur
`next` etait impossible a lancer par le tray. La liste blanche des depots reste appliquee par decideur_ci.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_ordres_bureau as ob  # noqa: E402


def test_cible_prefixee_par_depot_acceptee():
    assert ob.cible_ci_valide("Nokido-labs/nokido:suite-pure.yml@next")
    assert ob.cible_ci_valide("suite-pure.yml@alpha")


def test_formes_invalides_toujours_refusees():
    for c in ["", "ci.yml", "ci.yml@", "@alpha", "bad cible@ref", "ci.txt@alpha", "Nokido-labs:ci.yml@main",
              "a/b/c:ci.yml@main", "Nokido-labs/nokido:@main", "Nokido-labs/nokido:ci.yml", "x/y:ci.yml@m;rm"]:
        assert not ob.cible_ci_valide(c), c


def test_demander_ordre_refuse_sans_deposer_une_forme_invalide():
    res = asyncio.run(ob.demander_ordre("agt_test", "ci-lancer", cible="a/b/c:ci.yml@main"))
    assert res.get("etat") == ob.REFUSE
    assert "<owner>/<depot>:<workflow>.yml@<ref>" in res.get("raison", "")
