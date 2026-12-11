"""NR 02/12 (owner « non le processeur est a 20 % ») : refus d'un run_job trivial sur « RISQUE EMBOLIE CPU (97.6% > 90.0%,
mesure sur tick du sampler via sampler+contre_mesure) ». La contre-mesure du 25/11 (0,5 s) lisait le MEME pic de
lancement que le tick (AGY demarrait deux taches) : deux instants d'accord ne font pas une charge. Comme la RAM
(plancher 60 s), le CPU se juge sur une FENETRE : le sampler publie le minimum des dernieres secondes, et
l'admission ne refuse que si la saturation a tenu toute la fenetre."""
import time

import psutil

from nokido_agent.app import forge_lane_admission as la
from nokido_agent.app import forge_resource_manager as rm


def _snap(cpu, plancher=None, couverture=None):
    def f():
        s = {"ts": time.time(), "cpu_pct": cpu}
        if plancher is not None:
            s["cpu_pct_plancher_fenetre"] = plancher
            s["cpu_fenetre_couverture_s"] = couverture
        return s
    return f


def test_pic_isole_admis_par_la_fenetre(monkeypatch):
    monkeypatch.setattr(rm, "get_snapshot", _snap(97.6, plancher=22.0, couverture=12.0))
    monkeypatch.setattr(psutil, "cpu_percent", lambda interval=None, percpu=False: 97.6)
    h = la._get_system_health()
    assert h["cpu_pct"] == 22.0
    assert "fenetre" in h["source"] and h.get("cpu_plancher_fenetre_pct") == 22.0


def test_charge_soutenue_reste_saturee(monkeypatch):
    monkeypatch.setattr(rm, "get_snapshot", _snap(97.6, plancher=95.0, couverture=12.0))
    monkeypatch.setattr(psutil, "cpu_percent", lambda interval=None, percpu=False: 97.0)
    assert la._get_system_health()["cpu_pct"] >= 95.0


def test_fenetre_trop_courte_ignoree(monkeypatch):
    monkeypatch.setattr(rm, "get_snapshot", _snap(97.6, plancher=22.0, couverture=2.0))
    monkeypatch.setattr(psutil, "cpu_percent", lambda interval=None, percpu=False: 97.6)
    assert la._get_system_health()["cpu_pct"] == 97.6


def test_sampler_publie_le_plancher_cpu(monkeypatch):
    monkeypatch.setattr(rm, "_CPU_FENETRE", rm.collections.deque(maxlen=64))
    t = time.time()
    for dt, cpu in ((-12.0, 20.0), (-6.0, 25.0), (0.0, 98.0)):
        snap = {"ts": t + dt, "cpu_pct": cpu}
        rm._noter_cpu_fenetre(snap)
    assert snap["cpu_pct_plancher_fenetre"] == 20.0
    assert snap["cpu_fenetre_couverture_s"] == 12.0


def test_motif_de_refus_dit_la_fenetre(monkeypatch):
    monkeypatch.setattr(rm, "get_snapshot", _snap(97.6, plancher=95.0, couverture=12.0))
    monkeypatch.setattr(psutil, "cpu_percent", lambda interval=None, percpu=False: 97.0)
    h = la._get_system_health()
    assert "15" in str(h.get("fenetre_s")) or "fenetre" in str(h.get("fenetre_s"))
