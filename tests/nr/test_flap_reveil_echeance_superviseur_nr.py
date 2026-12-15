"""NR 15/12 : un dormeur CYCLIQUE que le superviseur reveille a l'echeance de son cycle (supervisor.ts, REVEIL A
ECHEANCE, owner 07/12) puis rendort a la sortie n'est pas un service qui flappe.

Mesure 14/12 (coagulation.log, job_c9025e5cde10) : NokidoEpistemicSoif 42 et NokidoCommWatch 41 « flaps », 3-4/h de
09 h a 23 h, synchrones, tous des sommeils/reveils voulus (status « sleeping », pid null, job_8caab45e0f7c) : alerte
owner « 25 services ont flappe » et escalades « service degrade ». Le registre des sommeils
(sandbox/regulation_sommeils.json) n'est ecrit que par la regulation RAM : les deux services y etaient ABSENTS
(job_fef2573113a7). Le statut du superviseur, lui, dit le sommeil : une transition qui passe par `sleeping` est un
sommeil ou un reveil, jamais un redemarrage. Un redemarrage entre deux releves `running` reste un flap.
"""
import sys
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


def _etat(up, r=0, status="running"):
    return {"restarts": r, "uptime_s": up, "status": status}


def _grand(extra_prev, extra_cur):
    # 20 services stables : un seul mouvant ne doit pas ressembler a un reboot du superviseur
    prev = {f"S{i}": _etat(1000) for i in range(20)}
    cur = {f"S{i}": _etat(1100) for i in range(20)}
    prev.update(extra_prev)
    cur.update(extra_cur)
    return prev, cur


def test_rendormi_par_le_superviseur_pas_un_flap(monkeypatch, tmp_path):
    prev, cur = _grand({"Cyclique": _etat(40)}, {"Cyclique": _etat(0, status="sleeping")})
    ev = _cycle(monkeypatch, tmp_path, prev, cur)
    fj.run_cycle()
    assert "flap:Cyclique" not in ev, ev


def test_reveil_a_echeance_pas_un_flap(monkeypatch, tmp_path):
    prev, cur = _grand({"Cyclique": _etat(0, status="sleeping")}, {"Cyclique": _etat(5, 1)})
    ev = _cycle(monkeypatch, tmp_path, prev, cur)
    fj.run_cycle()
    assert "flap:Cyclique" not in ev, ev


def test_redemarrage_entre_deux_releves_running_reste_un_flap(monkeypatch, tmp_path):
    prev, cur = _grand({"Crash": _etat(1000)}, {"Crash": _etat(3, 1)})
    ev = _cycle(monkeypatch, tmp_path, prev, cur)
    fj.run_cycle()
    assert "flap:Crash" in ev, ev


def test_la_baseline_retient_le_statut(monkeypatch, tmp_path):
    # sans le statut en baseline, le releve suivant ne saurait pas que le service dormait
    prev, cur = _grand({}, {"Cyclique": _etat(0, status="sleeping")})
    _cycle(monkeypatch, tmp_path, prev, cur)
    sauve = {}
    monkeypatch.setattr(fj, "_save_baseline", lambda o: sauve.update(o))
    fj.run_cycle()
    assert sauve.get("Cyclique", {}).get("status") == "sleeping", sauve.get("Cyclique")
