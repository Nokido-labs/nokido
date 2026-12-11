"""NR (08/12) : un lancement « {python} C:/tmp/... » RESTE un contexte d'EXECUTION pour l'audit des copies hors depot.

L'enquete docs/audits/ENQUETE_TMP_QUI_ECRIT_OU_2026-12-08.md (7ffb9fc5b) affirmait un angle mort sur
config/bancs_amelioration.json:50 ; mesure job_2b2295014e1e : FAUX, la ligne est classee LANCE (\\bPY\\b matche
l'extension .py). Ce NR garde l'etat mesure : qu'un resserrement futur de _CONTEXTE_EXEC ne cree pas l'angle mort.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT.parent), str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_audit_copies_hors_depot as audit  # noqa: E402


def test_gabarit_python_est_un_contexte_d_execution():
    ligne = '      "commande": "{python} C:/tmp/laforge_jobs/invsqrt/juge_invsqrt.py --n 8",'
    assert audit._CONTEXTE_EXEC.search(ligne), "gabarit {python} non reconnu comme lancement"


def test_simple_citation_reste_citee():
    assert not audit._CONTEXTE_EXEC.search("# voir le rapport sous C:/tmp/laforge_jobs/invsqrt/rapport.md")
