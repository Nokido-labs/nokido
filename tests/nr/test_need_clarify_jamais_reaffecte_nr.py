"""NR 16/12 : une delegation qui rend NEED_CLARIFY / NEED_HUMAN_APPROVAL demande au MANDANT ; elle n'est jamais
reaffectee a un autre agent (qui butera sur le meme manque). Mesure : job_0aff9de1 (AGY bloque sans egress, rendu
preserve sandbox/rendus_delegues/...__ANTIGRAVITY__1.txt) reaffecte a MISTRAL « NON LIVRE apres delegation ».
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as te

EFFET_NUL = "[effet observe] commits produits : 0 (265f9b29d..265f9b29d) ; fichiers non commites : 0"


@pytest.mark.parametrize("intent", ["NEED_CLARIFY", "NEED_HUMAN_APPROVAL"])
def test_demande_au_mandant_jamais_reaffectee(intent):
    rendu = 'Bloque etape 1.\n\n{"intent":"%s","pointer_ref":"app/forge_a2ui_validateur.py"}' % intent
    assert te._motif_reaffectation_apres(False, EFFET_NUL, rendu) is None


def test_intent_echappe_reconnu():
    rendu = 'resultat : {\\"intent\\": \\"NEED_CLARIFY\\", \\"pointer_ref\\": \\"x.md\\"}'
    assert te._motif_reaffectation_apres(False, EFFET_NUL, rendu) is None


def test_echec_sans_livraison_reste_reaffecte():
    rendu = 'rien fait\n{"intent":"ERR_INTERNAL","pointer_ref":"x"}'
    assert te._motif_reaffectation_apres(False, EFFET_NUL, rendu).startswith("NON LIVRE")


def test_dernier_intent_fait_foi():
    """Un NEED_CLARIFY CITE puis un intent final d'echec : c'est le dernier qui compte."""
    rendu = 'la consigne dit {"intent":"NEED_CLARIFY"} mais\n{"intent":"ERR_INTERNAL","pointer_ref":"x"}'
    assert te._motif_reaffectation_apres(False, EFFET_NUL, rendu).startswith("NON LIVRE")
