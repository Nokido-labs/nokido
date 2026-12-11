"""NR -- port_reconcile ne termine qu'un ecouteur PROUVE notre : CONTROL != OWNERSHIP.

Mesure 2026-11-19 (sandbox/port_reconcile_registre.jsonl, alerte de coagulation 795) : sur le
port 8080 revendique par NokidoSearxng, le « doublon » termine trois fois (pid 23348, 5992,
5356) etait `svchost.exe -k NetSvcs -p -s iphlpsvc` -- le service Windows Assistance IP, qui
ecoute pour une regle portproxy. Windows le relance, il reecoute, le corps le retue : la
« recidive » escaladee disait « son redemarrage laisse un ecouteur orphelin », diagnostic FAUX,
et un service systeme etait tue a chaque cycle.

La boucle classait par liste NOIRE (tout ce qui n'est pas le revendique ni son descendant est
un zombie). Elle doit classer par liste BLANCHE : n'est termine que ce qui est prouve notre ;
un tiers ou un incertain est SIGNALE, jamais tue, et ne compte pas comme recidive du service.
"""

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

import forge_port_reconcile as pr  # noqa: E402

SVCHOST = ("svchost.exe", r"C:\WINDOWS\System32\svchost.exe",
           r"C:\WINDOWS\System32\svchost.exe -k NetSvcs -p -s iphlpsvc")


def test_service_systeme_windows_est_un_tiers():
    assert pr.classer_ecouteur(*SVCHOST) == "tiers"


def test_runtime_nokido_hors_systeme_est_notre():
    assert pr.classer_ecouteur("python.exe", r"C:\Users\x\miniforge3\python.exe",
                               "python.exe tools/forge_web_hub.py") == "notre"


def test_processus_inconnu_est_incertain():
    assert pr.classer_ecouteur("truc.exe", r"C:\Program Files\Truc\truc.exe", "truc.exe --serve") == "incertain"


def test_identite_illisible_est_incertaine_jamais_notre():
    assert pr.classer_ecouteur(None, None, None) == "incertain"


class _Proc:
    termines: list = []

    def __init__(self, pid):
        self.pid = pid

    def name(self):
        return SVCHOST[0] if self.pid == 5992 else "python.exe"

    def exe(self):
        return SVCHOST[1] if self.pid == 5992 else r"C:\Users\x\miniforge3\python.exe"

    def cmdline(self):
        return SVCHOST[2].split() if self.pid == 5992 else ["python.exe", "tools/forge_web_hub.py"]

    def ppid(self):
        return 1904

    def create_time(self):
        return 0.0

    def terminate(self):
        _Proc.termines.append(self.pid)

    def wait(self, timeout=None):
        return 0

    def kill(self):
        _Proc.termines.append(self.pid)


def _monter(monkeypatch, pids):
    import psutil

    _Proc.termines = []
    monkeypatch.setattr(pr, "_supervisor_ports", lambda: {8080: ("NokidoSearxng", 7468)})
    monkeypatch.setattr(pr, "_is_descendant", lambda p, legit: False)
    monkeypatch.setattr(pr, "consigner", lambda *a, **k: None)
    monkeypatch.setattr(psutil, "net_connections", lambda kind="tcp": [
        SimpleNamespace(status="LISTEN", pid=p, laddr=SimpleNamespace(port=8080)) for p in pids])
    monkeypatch.setattr(psutil, "Process", _Proc)


def test_le_cycle_ne_tue_pas_un_service_systeme(monkeypatch):
    _monter(monkeypatch, [7468, 5992])
    r = pr.run_cycle(kill=True)
    assert _Proc.termines == []
    assert r["reconciled"] == [] and r["zombies"] == []
    assert [t["pid"] for t in r["tiers"]] == [5992]
    assert r["tiers"][0]["classe"] == "tiers"


def test_le_cycle_termine_toujours_un_orphelin_prouve_notre(monkeypatch):
    _monter(monkeypatch, [7468, 6016])
    r = pr.run_cycle(kill=True)
    assert _Proc.termines == [6016]
    assert r["reconciled"] == [6016] and r["tiers"] == []
