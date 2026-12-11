"""NR 02/12 : la table et les replis AGY ne visent que des modeles que les slots servent.

Relecture externe : REPLIS S/M commencaient par gemini-3.8-flash-low, retire des efforts supportes le 01/12 ; un repli
vers un modele que le CLI refuse n'aboutit jamais. Livrable OPENCODE_GLM 797137820, reporte avec ce NR.
"""
import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RACINE), os.path.join(str(RACINE), "tools")]

import forge_palier_effort as pe  # noqa: E402
import forge_task_executor as te  # noqa: E402


def _modeles(obj):
    if isinstance(obj, str):
        return {obj} if obj.startswith(("gemini-", "claude-")) else set()
    if isinstance(obj, dict):
        return set().union(*(_modeles(v) for v in obj.values())) if obj else set()
    if isinstance(obj, (tuple, list, set, frozenset)):
        return set().union(*(_modeles(v) for v in obj)) if obj else set()
    return set()


def test_replis_agy_dans_la_liste_blanche_d_un_slot():
    servis = set(te._MODELES_AGY_ABONNEMENT) | set(getattr(te, "_MODELES_VERTEX_AGY_GCP", ()))
    vises = _modeles(pe.REPLIS.get("agy", {}))
    assert vises, "REPLIS agy vide : le test ne prouverait rien"
    assert not (vises - servis), sorted(vises - servis)


def test_plus_aucun_gemini_3_8_flash_dans_l_abonnement_ni_les_replis():
    assert not [m for m in te._MODELES_AGY_ABONNEMENT if m.startswith("gemini-3.8-flash")]
    assert not [m for m in _modeles(pe.REPLIS) if m.startswith("gemini-3.8-flash")]
