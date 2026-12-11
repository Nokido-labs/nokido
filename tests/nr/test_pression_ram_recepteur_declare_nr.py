# -*- coding: utf-8 -*-
"""NR -- le recepteur du palier de pression RAM se DECLARE au capteur de couplage (lecture + transduction).

18/11 (B1b, owner « instrumenter + diagnostiquer ») : forge_signal_coupling comptait 23 686 emissions de
NORADRENALINE_PRESSION_RAM et 0 lecture / 0 transduction -- forge_task_executor._palier_pression lisait read_full sans
le dire, l'effet du recepteur etait INVISIBLE (pas absent). Exigences : chaque consultation = une lecture declaree ;
chaque effet (gel, degel, reclamation retenue, ralentissement) = une transduction ; capteur en panne = le palier
est rendu quand meme (l'observabilite ne casse jamais le recepteur). Aucun changement de comportement.
"""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def ex(monkeypatch):
    sys.path.insert(0, str(ROOT))
    from nokido_agent.app import forge_endocrine as EN
    from nokido_agent.app import forge_signal_coupling as SC
    spec = importlib.util.spec_from_file_location("forge_task_executor_nr_pression", ROOT / "tools" / "forge_task_executor.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    vu = {"lecture": [], "transduction": []}
    monkeypatch.setattr(SC, "observe_signal", lambda s, c=None: vu["lecture"].append((s, c)) or True)
    monkeypatch.setattr(SC, "transduce_signal", lambda s, c=None: vu["transduction"].append((s, c)) or True)
    monkeypatch.setattr(EN, "read_full", lambda h: SimpleNamespace(expired=False, age_s=5, fresh_level=0.99))
    return m, vu, SC


def test_chaque_consultation_du_palier_est_une_lecture_declaree(ex):
    m, vu, _sc = ex
    palier = m._palier_pression()
    assert palier != "INCONNU"
    assert vu["lecture"] == [(m._HORMONE_PRESSION_RAM, "forge_task_executor._palier_pression")]
    assert vu["transduction"] == []


def test_un_effet_du_palier_est_une_transduction_declaree(ex):
    m, vu, _sc = ex
    m._coupler_pression("transduction", "forge_task_executor.reclamation_retenue")
    assert vu["transduction"] == [(m._HORMONE_PRESSION_RAM, "forge_task_executor.reclamation_retenue")]


def test_capteur_en_panne_ne_casse_pas_le_recepteur(ex, monkeypatch):
    m, _vu, sc = ex

    def panne(*a, **k):
        raise RuntimeError("capteur en panne")
    monkeypatch.setattr(sc, "observe_signal", panne)
    assert m._palier_pression() != "INCONNU"
