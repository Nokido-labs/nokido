"""NR : `liberer_ram` et le garde d'admission de run_job doivent decider sur la MEME mesure.

Mesure 20/11 : le garde refusait (sampler publie, 3,28 Go < reserve 4) pendant que l'actionneur
(psutil instantane, 4,13 Go) rendait `noop`. Etat machine FACTICE, chemin reel `liberer_ram_pour_hub`."""
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))

import forge_resource_manager as rm  # noqa: E402

LIVE = 4.13
SAMPLER = 3.28


def _installer(monkeypatch, age_s=2.0):
    monkeypatch.setattr(rm.psutil, "virtual_memory",
                        lambda: SimpleNamespace(percent=70.0, available=LIVE * 1024 ** 3,
                                                total=16 * 1024 ** 3))
    monkeypatch.setattr(rm, "_free_now", lambda: LIVE)
    monkeypatch.setattr(rm.time, "sleep", lambda *_a, **_k: None)
    monkeypatch.setattr(rm, "_ADMISSION_RESERVE_GB", 4.0, raising=False)
    monkeypatch.setattr(rm, "get_snapshot",
                        lambda: {"ram_free_gb": SAMPLER, "ram_pct": 80.0, "ts": time.time() - age_s})
    monkeypatch.setattr(rm, "run_reclaimers", lambda *_a, **_k: {"ok": False})
    monkeypatch.setattr(rm, "_evincer_ollama_lru", lambda *_a, **_k: [])
    monkeypatch.setattr(rm, "get_active_intents", lambda: {})
    monkeypatch.setattr(rm, "llamacpp_native_status", lambda: {"verdict": "ABSENT"})
    monkeypatch.setattr(rm, "_heavy_evictable_services", lambda *_a, **_k: [])
    monkeypatch.setattr(rm, "endormir_executeurs_inactifs", lambda *_a, **_k: [])
    monkeypatch.setattr(rm, "docker_pause_all", lambda: 0)
    monkeypatch.setattr(rm, "docker_release_prothese", lambda: {"fait": False, "raison": "nr"})
    monkeypatch.setattr(rm, "_bloated_recoverable_pillars", lambda *_a, **_k: [])
    monkeypatch.setattr(rm, "_audit_lifecycle", lambda *_a, **_k: None)
    monkeypatch.setattr(rm, "_publish_evict_trace", lambda *_a, **_k: None)
    monkeypatch.setattr(rm, "attribuer_pression", lambda *_a, **_k: {"verdict": "INCERTAIN"})
    monkeypatch.setattr(rm, "vetos_sommeil_actifs", lambda *_a, **_k: {})
    monkeypatch.setattr(rm, "plan_hamilton", lambda *_a, **_k: {"delester": []})


def test_a_sampler_frais_bas_actionneur_ne_rend_pas_noop_ok(monkeypatch):
    _installer(monkeypatch)
    out = rm.liberer_ram_pour_hub(2, True)
    assert not (out.get("ok") is True and out.get("action") == ["noop"]), out
    assert out["before_free"] == SAMPLER, out  # meme mesure que le garde


def test_b_noop_dit_ce_qui_reste_et_pourquoi_rien_dormi(monkeypatch):
    _installer(monkeypatch)
    out = rm.liberer_ram_pour_hub(2, True)
    assert out.get("ok") is False and out.get("missing_gb", 0) > 0, out
    texte = " | ".join(str(a) for a in out["action"]) + " " + str(out.get("raison", ""))
    assert "reste" in texte and "rien endormi" in texte, out


def test_c_sampler_perime_ne_gouverne_pas(monkeypatch):
    _installer(monkeypatch, age_s=60.0)
    out = rm.liberer_ram_pour_hub(2, True)
    assert out["ok"] is True and out["before_free"] == LIVE, out
