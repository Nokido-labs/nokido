"""NR 16/11 (choix owner « Claude écrit le test, AGY code ») : request_resources vide le working set des
processus SOI INACTIFS, et d'eux seuls.

Trou mesuré : request_resources porte déjà ~10 leviers (caches, Ollama, llama-server, services lourds,
Hamilton, exécuteurs oisifs, Docker, pilier), mais AUCUN ne rend la mémoire des démons Python de Nokido au
repos (46 python = 9,2 Go privé, mesure du 9/11). Or EmptyWorkingSet passe leurs pages en liste « standby »,
que Windows compte comme DISPONIBLE : de la RAM rendue sans rien tuer, relue à la demande (doc MS Working
Set, veille du 16/11). La primitive existe déjà : tools/forge_docker_keeper._vider_ws_processus(pid), mais
elle ne sert qu'à qdrant.

Contrat :
  - SOI = processus dont la ligne de commande cite le dépôt Nokido ;
  - INACTIF = temps CPU inchangé entre deux lectures ;
  - jamais un processus actif, jamais un non-soi (Firefox) ;
  - le levier passe par `_vider_ws_processus` (primitive existante), et le gain se lit sur `_free_now`.
Les autres leviers sont neutralisés : seul le comportement visé décide du verdict.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_resource_manager as rm  # noqa: E402

pytestmark = pytest.mark.timeout(60)
GO = 1024 ** 3


class _FauxProc:
    def __init__(self, pid, name, cmdline, rss_go, actif):
        self.pid, self._name, self._cmd, self._rss, self._actif, self._cpu = pid, name, cmdline, rss_go, actif, 10.0
        # fidele a psutil.process_iter(attrs) : `info` porte aussi cpu_times (instantane au moment de l'iteration)
        self.info = {"pid": pid, "name": name, "cmdline": cmdline,
                     "memory_info": SimpleNamespace(rss=int(rss_go * GO), vms=int(rss_go * GO)),
                     "cpu_times": SimpleNamespace(user=self._cpu, system=0.0)}

    def name(self):
        return self._name

    def cmdline(self):
        return list(self._cmd)

    def memory_info(self):
        return self.info["memory_info"]

    def cpu_times(self):
        if self._actif:
            self._cpu += 5.0  # travaille : son temps CPU avance a chaque lecture
        return SimpleNamespace(user=self._cpu, system=0.0)

    def cpu_percent(self, interval=None):
        return 40.0 if self._actif else 0.0

    def is_running(self):
        return True


@pytest.fixture
def corps(monkeypatch):
    depot = str(ROOT / "tools" / "forge_demon.py")
    procs = [
        _FauxProc(101, "python.exe", ["python.exe", depot, "--a"], 0.8, actif=False),
        _FauxProc(102, "python.exe", ["python.exe", depot, "--b"], 0.7, actif=False),
        _FauxProc(103, "python.exe", ["python.exe", depot, "--c"], 0.9, actif=True),
        _FauxProc(201, "firefox.exe", ["C:/Program Files/Mozilla Firefox/firefox.exe"], 1.6, actif=False),
    ]
    par_pid = {p.pid: p for p in procs}
    etat = {"libre": 5.0, "vides": [], "refuser": False}

    def faux_vider(pid):
        if etat["refuser"]:  # compte different / droits insuffisants : rien n'est rendu
            return False, "OpenProcess refuse (test)"
        etat["vides"].append(pid)
        etat["libre"] += 0.6
        return True, "test"

    for nom in ("nokido_agent.tools.forge_docker_keeper", "forge_docker_keeper", "tools.forge_docker_keeper"):
        try:
            monkeypatch.setattr(importlib.import_module(nom), "_vider_ws_processus", faux_vider)
        except Exception:  # noqa: BLE001 - alias absent : l'autre suffit
            pass
    monkeypatch.setattr(rm.psutil, "process_iter", lambda *a, **k: iter(procs))
    monkeypatch.setattr(rm.psutil, "Process", lambda pid: par_pid[pid])
    monkeypatch.setattr(rm.psutil, "virtual_memory",
                        lambda: SimpleNamespace(percent=50.0, available=int(etat["libre"] * GO), total=32 * GO))
    monkeypatch.setattr(rm, "_free_now", lambda: etat["libre"])
    monkeypatch.setattr(rm, "get_snapshot", lambda: {})
    monkeypatch.setattr(rm.time, "sleep", lambda _s: None)
    # autres leviers neutralises : seul le levier vise peut rendre de la RAM
    monkeypatch.setattr(rm, "run_reclaimers", lambda _n: {"ok": False, "action": []})
    monkeypatch.setattr(rm, "_evincer_ollama_lru", lambda *_a, **_k: [])
    monkeypatch.setattr(rm, "get_active_intents", lambda: {})
    monkeypatch.setattr(rm, "llamacpp_native_status", lambda: {"verdict": "MORT"})
    monkeypatch.setattr(rm, "_heavy_evictable_services", lambda *a, **k: [])
    monkeypatch.setattr(rm, "endormir_executeurs_inactifs", lambda *a, **k: [])
    monkeypatch.setattr(rm, "docker_pause_all", lambda: 0)
    monkeypatch.setattr(rm, "docker_release_prothese", lambda: {"fait": False, "raison": "test"})
    monkeypatch.setattr(rm, "_bloated_recoverable_pillars", lambda _g: [])
    monkeypatch.setattr(rm, "attribuer_pression", lambda: {"verdict": "SOI"})
    monkeypatch.setattr(rm, "_audit_lifecycle", lambda *a, **k: None)
    return etat


def test_vide_le_working_set_des_soi_inactifs(corps):
    res = rm.request_resources(needed_ram_gb=6.0, allow_evict=True, deleguer=False)
    assert set(corps["vides"]) >= {101, 102}, corps["vides"]
    assert res["ok"] is True and res["freed_gb"] >= 1.0, res


def test_jamais_un_actif_ni_un_non_soi(corps):
    rm.request_resources(needed_ram_gb=6.0, allow_evict=True, deleguer=False)
    assert 103 not in corps["vides"], "processus soi ACTIF vide"
    assert 201 not in corps["vides"], "processus NON-SOI (firefox) vide"


def test_vidage_refuse_n_est_pas_declare_fait(corps):
    """REQUESTED != ACHIEVED : un vidage refuse ne s'ecrit pas « ws_trim » et ne compte aucun gain."""
    corps["refuser"] = True
    res = rm.request_resources(needed_ram_gb=6.0, allow_evict=True, deleguer=False)
    faits = [a for a in (res.get("action") or []) if isinstance(a, str) and a.startswith("ws_trim:")]
    assert faits == [], faits
    assert res["ok"] is False


def test_ws_trim_avant_toute_mise_en_sommeil(corps, monkeypatch):
    """Choix owner 16/11 : ws_trim ne tue ni n'endort rien -> il passe AVANT le sommeil des services lourds,
    Hamilton et les executeurs (plus petit perimetre d'abord). Si vider les demons au repos suffit, aucun
    service n'est endormi."""
    endormis = []

    def faux_verdict(service):
        endormis.append(service)
        corps["libre"] += 1.5
        return True, "test"

    monkeypatch.setattr(rm, "_heavy_evictable_services",
                        lambda *a, **k: [{"service": "NokidoServiceLourd", "ram_gb": 1.5, "pid": 301}])
    monkeypatch.setattr(rm, "_sleep_service_verdict", faux_verdict)
    monkeypatch.setattr(rm, "_publish_evict_trace", lambda *a, **k: None)
    res = rm.request_resources(needed_ram_gb=6.0, allow_evict=True, deleguer=False)
    assert set(corps["vides"]) >= {101, 102}, corps["vides"]
    assert endormis == [], "service endormi alors que ws_trim suffisait : %s" % endormis
    assert res["ok"] is True


def test_rien_quand_la_ram_suffit(corps):
    corps["libre"] = 8.0
    res = rm.request_resources(needed_ram_gb=6.0, allow_evict=True, deleguer=False)
    assert corps["vides"] == [] and res["action"] == "noop"
