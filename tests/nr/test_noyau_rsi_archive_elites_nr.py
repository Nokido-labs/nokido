"""NR lot R2 -- archive d'elites GENERIQUE du noyau RSI (docs/R_NOYAU_RSI_CONCEPTION.md).

Une meme archive sert deux especes (metrique MIN et MAX) ; seule une evaluation PASS est admise ; l'elite d'une
cellule n'est remplacee que si STRICTEMENT meilleure dans le sens de sa metrique ; ecriture atomique.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import forge_autonomous_loops as AL  # noqa: E402


def _ev(statut, nom, val, sens):
    return {"statut": statut, "metriques": {nom: (val, sens)}}


def test_deux_especes_meme_archive_min_et_max(tmp_path):
    path = tmp_path / "elites.json"
    arch = {}
    arch, adm, prog = AL.archive_admettre(arch, ("valu", 13), _ev("PASS", "cycles", 955, "MIN"), {"c": "v1"}, "cycles", path=path)
    assert adm and prog
    arch, adm, prog = AL.archive_admettre(arch, ("valu", 13), _ev("PASS", "cycles", 960, "MIN"), {"c": "v2"}, "cycles", path=path)
    assert adm and not prog and arch["valu|13"]["entree"]["c"] == "v1"
    arch, adm, prog = AL.archive_admettre(arch, ("routage", "cheap"), _ev("PASS", "taux", 0.8, "MAX"), {"c": "r1"}, "taux", path=path)
    arch, adm, prog = AL.archive_admettre(arch, ("routage", "cheap"), _ev("PASS", "taux", 0.9, "MAX"), {"c": "r2"}, "taux", path=path)
    assert prog and arch["routage|cheap"]["entree"]["c"] == "r2"
    relu = AL.archive_charger(path)
    assert set(relu) == {"valu|13", "routage|cheap"}, relu


def test_seul_pass_est_admis(tmp_path):
    for statut in ("FAIL", "ERROR", "TIMEOUT", "UNKNOWN"):
        arch, adm, prog = AL.archive_admettre({}, ("x", 1), _ev(statut, "cycles", 1, "MIN"), {}, "cycles",
                                              path=tmp_path / "e.json")
        assert not adm and not prog and arch == {}, statut


def test_egalite_ne_remplace_pas_et_selection_parent(tmp_path):
    path = tmp_path / "e.json"
    arch, _, _ = AL.archive_admettre({}, ("a", 1), _ev("PASS", "cycles", 900, "MIN"), {"c": "p"}, "cycles", path=path)
    arch, adm, prog = AL.archive_admettre(arch, ("a", 1), _ev("PASS", "cycles", 900, "MIN"), {"c": "q"}, "cycles", path=path)
    assert adm and not prog and arch["a|1"]["entree"]["c"] == "p"
    assert AL.archive_selectionner_parent(arch, rng=random.Random(0))["entree"]["c"] == "p"
    assert AL.archive_selectionner_parent({}) is None
