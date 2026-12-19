# -*- coding: utf-8 -*-
"""NR : forge_provision_clients n'ecrit les jetons en clair (OUT) que sur --emettre explicite.

CodeQL py/clear-text-storage-sensitive-data (public, 19/12) : sans mode cible, l'emission par DEFAUT deposait
les jetons de tous les agents en clair dans OUT (C:\\tmp, lisible par des comptes de bac a sable, audit ACL 28/09).
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _affectation_emettre() -> str:
    arbre = ast.parse((ROOT / "tools" / "forge_provision_clients.py").read_text(encoding="utf-8"))
    vus = [ast.unparse(n.value) for n in ast.walk(arbre) if isinstance(n, ast.Assign)
           and any(isinstance(t, ast.Name) and t.id == "emettre" for t in n.targets)]
    assert len(vus) == 1, vus
    return vus[0]


def test_emission_exige_le_drapeau():
    expr = _affectation_emettre()
    assert "'--emettre' in sys.argv" in expr
    assert " or " not in expr, "aucune voie d'emission implicite : %s" % expr


def test_ecriture_out_gardee_par_emettre():
    src = (ROOT / "tools" / "forge_provision_clients.py").read_text(encoding="utf-8")
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.If) and any("write_text" in ast.unparse(s) and "OUT" in ast.unparse(s) for s in n.body):
            assert ast.unparse(n.test) == "emettre"
