# -*- coding: utf-8 -*-
"""NR 16/11 (choix owner « basculer L sur Hydrogen ») : une tache AGY de taille L n'attend plus une preuve
que PERSONNE n'emet.

Mesure du 16/11 (logs/supervisor/NokidoTaskExecutorAntigravity.log) : la tache job_5774fca5 (taille L) a ete
laissee en attente a chaque tour -- « aucune preuve recente que gemini-3.8-flash-medium est sain ». Or S/M passent
sur gemini-4-hydrogen-low depuis 60955771e : aucune delegation n'ecrit plus jamais la preuve de flash-medium, donc
toute tache L attendait indefiniment (garde branche sur un signal sans emetteur).
Contrat : L = Gemini 4 Hydrogen effort haut ; un `ok` frais sur un modele de la MEME famille (gemini-4-hydrogen-*)
prouve la sante de la famille ; un quota_reached sur le modele exact l'emporte toujours.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as te  # noqa: E402
import forge_quota_tracker as qt  # noqa: E402

pytestmark = pytest.mark.timeout(60)


@pytest.fixture(autouse=True)
def registre(tmp_path, monkeypatch):
    sb = tmp_path / "sandbox"
    sb.mkdir(parents=True, exist_ok=True)
    f = sb / "surfaces_indisponibles.json"
    f.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(te, "_FICHIER_INDISPO", f)
    monkeypatch.setattr(te, "_SURFACES_INDISPONIBLES", {})
    monkeypatch.setattr(te, "_L_ATTENTE_DEPUIS", {})
    monkeypatch.setattr(qt, "ROOT", tmp_path)
    return f


def test_L_part_sur_hydrogen_quand_la_famille_est_prouvee():
    """Le succes routinier d'une tache S/M (hydrogen-low) suffit a lancer une L."""
    assert te._noter_succes_agy("gemini-4-hydrogen-low") is True
    m = te._modele_agy("taille: L", maintenant=time.time())
    assert m is not None and m.startswith("gemini-4-hydrogen"), m


def test_L_attend_encore_sans_aucune_preuve():
    assert te._modele_agy("taille: L", maintenant=time.time()) is None


def test_quota_epuise_sur_le_modele_exact_l_emporte(registre):
    maintenant = time.time()
    te._noter_succes_agy("gemini-4-hydrogen-low")
    m_L = te._modele_agy("taille: L", maintenant=maintenant)
    registre.write_text(json.dumps({
        "AGY:GEMINI-4-HYDROGEN-LOW": {"status": "ok", "marque": maintenant, "jusqu_a": 0},
        "AGY:%s" % m_L.upper(): {"status": "quota_reached", "marque": maintenant, "jusqu_a": maintenant + 3600},
    }), encoding="utf-8")
    te._SURFACES_INDISPONIBLES.clear()
    assert te._modele_agy("taille: L", maintenant=maintenant) != m_L
