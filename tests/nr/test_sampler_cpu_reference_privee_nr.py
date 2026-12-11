"""NR 24/11 : le CPU du sampler se calcule sur SA PROPRE reference (ecarts de cpu_times), insensible aux autres
appelants de psutil.cpu_percent dans le meme process.

Mesure 24/11 : resource_state.json publiait cpu_pct 99,7 (sampler = hub pid 23848) quand l'owner voyait 7-47 % ;
l'admission refusait tout spawn du bac (« RISQUE EMBOLIE CPU 98,8 % »). Cause : psutil.cpu_percent(interval=None)
mesure depuis le DERNIER appel du process, tous appelants confondus (forge_novelty_organ, forge_homeostasis_orchestrator,
forge_pillar_arbiter, forge_worktree... dans le hub) : le sampler lisait une fenetre de quelques ms, celle de son thread.
"""
import collections
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE))
from app import forge_resource_manager as RM  # noqa: E402

T = collections.namedtuple("T", "user system idle")


def test_reference_privee_ignore_les_autres_appelants(monkeypatch):
    seq = iter([T(10, 0, 90), T(15, 5, 170)])  # total 100 -> 190 ; idle 90 -> 170 : occupe 10/90 = 11,1 %
    monkeypatch.setattr(RM.psutil, "cpu_times", lambda percpu=False: next(seq))
    monkeypatch.setattr(RM, "_CPU_TIMES_PREC", None)
    assert RM._cpu_pct_prive() is None  # amorce : pas de mesure inventee
    monkeypatch.setattr(RM.psutil, "cpu_percent", lambda *a, **k: 99.7)  # un autre appelant : sans effet
    assert RM._cpu_pct_prive() == pytest.approx(11.1, abs=0.1)


def test_ecart_nul_rend_inconnu(monkeypatch):
    seq = iter([T(10, 0, 90), T(10, 0, 90)])
    monkeypatch.setattr(RM.psutil, "cpu_times", lambda percpu=False: next(seq))
    monkeypatch.setattr(RM, "_CPU_TIMES_PREC", None)
    RM._cpu_pct_prive()
    assert RM._cpu_pct_prive() is None
