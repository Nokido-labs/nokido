"""NR — l'embedder critique n'est pas endormi au boot par evict_critique_inactif.

Consigne embedder_endormi_au_boot_20261126 : au boot, avant que l'intention ne se
soit declaree (aucune chaine active, aucune connexion), le regulateur ouvrait la
porte « candidat rechargeable » a NokidoLlamaEmbed. Garde de boot : dans les
N minutes suivant le demarrage, une capacite critique n'est pas candidate.
"""
from __future__ import annotations

import os
import sys
import types
import time

import psutil
import pytest

_APP = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "app")
if _APP not in sys.path:
    sys.path.insert(0, _APP)

import forge_resource_manager as rm  # noqa: E402


class _Mem:
    def __init__(self, gb):
        self.private = int(gb * (1024 ** 3))
        self.rss = self.private


class _Proc:
    def __init__(self, pid, name, gb):
        self.info = {"pid": pid, "name": name, "memory_info": _Mem(gb)}


def _wire(monkeypatch, procs, ports):
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: list(procs))
    pr = types.ModuleType("forge_port_reconcile")
    pr._supervisor_ports = lambda: dict(ports)
    pr._is_descendant = lambda pid, anc, d=3: False
    monkeypatch.setitem(sys.modules, "forge_port_reconcile", pr)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_port_reconcile", pr)
    wm = types.ModuleType("forge_body_world_model")
    wm.predict_impact = lambda svc, act: {"verdict": "safe"}
    monkeypatch.setitem(sys.modules, "forge_body_world_model", wm)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_body_world_model", wm)
    sc = types.ModuleType("forge_service_capabilities")
    sc.is_critical = lambda svc: svc == "NokidoLlamaEmbed"
    sc.why_critical = lambda svc: (svc + " porte embedding — capacite critique, ne pas evincer"
                                    if svc == "NokidoLlamaEmbed" else "")
    monkeypatch.setitem(sys.modules, "forge_service_capabilities", sc)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_service_capabilities", sc)
    monkeypatch.setenv("LAFORGE_EVICT_DYNAMIC", "1")
    monkeypatch.setattr(rm, "_evict_conditions_met", lambda: {"ok": True, "raison": "urgence (test)"})
    monkeypatch.setattr(rm, "get_active_intents", lambda: {
        "chains_active": 0, "docker_wanted": False, "llama_wanted": False,
        "lmstudio_wanted": False, "rerank_wanted": False, "embed_wanted": False,
    })
    # aucune connexion etablie
    class _P:
        def net_connections(self, kind="inet"):
            return []
    monkeypatch.setattr(psutil, "Process", lambda pid: _P())
    # grace de boot active (module fraichement charge)
    monkeypatch.setattr(rm, "_BOOT_TS", time.time())
    monkeypatch.setattr(rm, "_EVICT_BOOT_GRACE_S", 300.0)


def test_embedder_critique_pas_candidat_au_boot(monkeypatch):
    _wire(monkeypatch,
          [_Proc(42, "llama-server.exe", 4.65)],
          {8099: ("NokidoLlamaEmbed", 42)})
    assert rm._heavy_evictable_services() == []


def test_embedder_critique_pas_candidat_meme_sous_grace_longue(monkeypatch):
    _wire(monkeypatch,
          [_Proc(42, "llama-server.exe", 4.65)],
          {8099: ("NokidoLlamaEmbed", 42)})
    monkeypatch.setattr(rm, "_EVICT_BOOT_GRACE_S", 10_000.0)
    assert rm._heavy_evictable_services() == []
