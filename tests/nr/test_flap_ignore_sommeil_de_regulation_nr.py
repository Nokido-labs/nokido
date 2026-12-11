"""NR : un sommeil DEMANDE par la regulation n'est pas un flap (DISABLED_BY_POLICY != instabilite)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import forge_flap_journal as fj  # noqa: E402


def _cycle(monkeypatch, tmp_path, prev, cur):
    ev = []
    monkeypatch.setattr(fj, "SOMMEIL_TRACE", tmp_path / "sommeils.json", raising=False)
    monkeypatch.setattr(fj, "_fetch_status", lambda: {"services": cur})
    monkeypatch.setattr(fj, "_load_baseline", lambda: prev)
    monkeypatch.setattr(fj, "_save_baseline", lambda o: None)
    monkeypatch.setattr(fj, "_persist", lambda k, s, p: ev.append(k))
    return ev


def _etat(up, r=0):
    return {"restarts": r, "uptime_s": up}


def _grand(extra_prev, extra_cur):
    prev = {f"S{i}": _etat(1000) for i in range(20)}
    cur = {f"S{i}": _etat(1100) for i in range(20)}
    prev.update(extra_prev)
    cur.update(extra_cur)
    return prev, cur


def test_sommeil_demande_pas_un_flap(monkeypatch, tmp_path):
    prev, cur = _grand({"Dormeur": _etat(1000)}, {"Dormeur": _etat(0)})
    ev = _cycle(monkeypatch, tmp_path, prev, cur)
    fj.noter_sommeil("Dormeur")
    r = fj.run_cycle()
    assert "flap:Dormeur" not in ev and r["events"] == 0


def test_reveil_apres_sommeil_pas_un_flap(monkeypatch, tmp_path):
    prev, cur = _grand({"Dormeur": _etat(0)}, {"Dormeur": _etat(5, 1)})
    ev = _cycle(monkeypatch, tmp_path, prev, cur)
    fj.noter_sommeil("Dormeur", time.time() - 100)
    fj.run_cycle()
    assert "flap:Dormeur" not in ev


def test_vrai_crash_reste_un_flap(monkeypatch, tmp_path):
    prev, cur = _grand({"Crash": _etat(1000)}, {"Crash": _etat(3, 1)})
    ev = _cycle(monkeypatch, tmp_path, prev, cur)
    fj.run_cycle()
    assert "flap:Crash" in ev


def test_sommeil_ancien_ne_masque_pas_un_crash(monkeypatch, tmp_path):
    prev, cur = _grand({"Crash": _etat(1000)}, {"Crash": _etat(3, 1)})
    ev = _cycle(monkeypatch, tmp_path, prev, cur)
    fj.noter_sommeil("Crash", time.time() - 99999)
    fj.run_cycle()
    assert "flap:Crash" in ev
