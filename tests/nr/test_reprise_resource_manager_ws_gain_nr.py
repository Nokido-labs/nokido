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
    def __init__(self, pid: int) -> None:
        self.pid = pid
        self.info = {
            "pid": pid,
            "cmdline": ["python.exe", str(ROOT / "tools" / "forge_demon.py")],
            "memory_info": SimpleNamespace(rss=800 * 1024**2),
            "cpu_times": SimpleNamespace(user=10.0, system=0.0),
        }

    def cpu_times(self):
        return SimpleNamespace(user=10.0, system=0.0)


def _patcher_vidage(monkeypatch, vider) -> None:
    """Patch strict : les deux chemins que request_resources importe (dans cet ordre).

    Seule ImportError est toleree (module absent) ; tout autre echec remonte, et
    aucun patch pose = echec explicite, jamais un vidage reel silencieux.
    """
    poses = []
    for nom in ("nokido_agent.tools.forge_docker_keeper", "forge_docker_keeper"):
        try:
            module = importlib.import_module(nom)
        except ImportError:
            continue
        monkeypatch.setattr(module, "_vider_ws_processus", vider)
        poses.append(nom)
    if not poses:
        pytest.fail("_vider_ws_processus non patche : aucun module forge_docker_keeper importable")


@pytest.mark.parametrize("gain", [0.0, -0.5, float("nan")])
def test_gain_nul_ou_negatif_ne_fait_aucune_action_ni_audit(monkeypatch, gain):
    libre = {"avant": 1.0}
    actions = []
    audits = []
    proc = _FauxProc(101)

    monkeypatch.setattr(rm.psutil, "process_iter", lambda *a, **k: iter([proc]))
    # _refresh_free est une fermeture locale de request_resources : elle appelle
    # _free_now apres time.sleep. Le gain se pilote donc par _free_now, que le
    # faux vidage fait varier.
    monkeypatch.setattr(rm, "_free_now", lambda: libre["avant"])
    monkeypatch.setattr(rm, "_audit_lifecycle", lambda *a, **k: audits.append((a, k)))

    def vider(pid):
        actions.append(("vider", pid))
        libre["avant"] = libre["avant"] + gain
        return True, "test"

    _patcher_vidage(monkeypatch, vider)

    monkeypatch.setattr(rm.time, "sleep", lambda _s: None)
    monkeypatch.setattr(rm, "get_snapshot", lambda: {})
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
    # Hermetique : sans ces deux patchs l'echelle interrogeait le VRAI superviseur
    # (audits sleep_refused HTTP 401 sur les services reels, mesure 17/12).
    monkeypatch.setattr(rm, "_sleep_service_verdict", lambda _s: (False, "test"))
    monkeypatch.setattr(rm, "plan_hamilton", lambda **_k: {"delester": []})

    res = rm.request_resources(needed_ram_gb=6.0, allow_evict=True, deleguer=False)

    ws_actions = [a for a in (res.get("action") or []) if isinstance(a, str) and a.startswith("ws_trim:")]
    assert ws_actions == [], ws_actions
    assert actions == [("vider", 101)]
    ws_audits = [x for x in audits if x[0] and x[0][0] == "ws_trim"]
    assert ws_audits == [], ws_audits


def test_gain_positif_declenche_action_et_audit(monkeypatch):
    libre = {"avant": 1.0}
    audits = []
    proc = _FauxProc(101)

    monkeypatch.setattr(rm.psutil, "process_iter", lambda *a, **k: iter([proc]))
    monkeypatch.setattr(rm, "_free_now", lambda: libre["avant"])
    monkeypatch.setattr(rm, "_audit_lifecycle", lambda *a, **k: audits.append((a, k)))

    def vider(pid):
        libre["avant"] = libre["avant"] + 0.75
        return True, "test"

    _patcher_vidage(monkeypatch, vider)

    monkeypatch.setattr(rm.time, "sleep", lambda _s: None)
    monkeypatch.setattr(rm, "get_snapshot", lambda: {})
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
    monkeypatch.setattr(rm, "_sleep_service_verdict", lambda _s: (False, "test"))
    monkeypatch.setattr(rm, "plan_hamilton", lambda **_k: {"delester": []})

    res = rm.request_resources(needed_ram_gb=6.0, allow_evict=True, deleguer=False)

    ws_actions = [a for a in (res.get("action") or []) if isinstance(a, str) and a.startswith("ws_trim:")]
    assert len(ws_actions) == 1, ws_actions
    ws_audits = [x for x in audits if x[0] and x[0][0] == "ws_trim"]
    assert len(ws_audits) == 1, ws_audits
    assert ws_audits[0][1].get("ram_gb") == 0.75
