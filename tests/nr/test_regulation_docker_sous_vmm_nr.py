"""NR 16/11 (owner : « ne pas perdre l'autoregulation de docker avec VMM ») : apres la bascule Docker Desktop vers
Docker VMM (EngineTypeWindows=docker-vmm), la VM n'est plus `vmmemWSL` mais `com.docker.sailor.exe` (2,16 Go prive
mesure). La regulation, ecrite sous WSL2, la voyait mal :
  * forge_resource_manager._DOCKER_PROCS l'ignorait -> la surface RAM de Docker etait sous-comptee ;
  * le keeper ne la reconnaissait ni comme presence Docker ni dans le recyclage ;
  * mesurer_surcout_vm rendait 0 (somme vide) au lieu de None quand aucune VM vmmem n'existe : levier muet ;
  * _vider_cache_wsl aurait lance `wsl -d docker-desktop` sous VMM, reveillant WSL pour rien.
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import forge_docker_keeper as k  # noqa: E402
from nokido_agent.app import forge_resource_manager as frm  # noqa: E402

Gio = 1024 ** 3


class _P:
    def __init__(self, nom, octets):
        self.info = {"name": nom, "memory_info": types.SimpleNamespace(rss=octets)}


def _psutil(procs):
    m = types.ModuleType("psutil")
    m.process_iter = lambda attrs=None: iter(procs)
    return m


def test_ressources_comptent_la_vm_vmm():
    assert "com.docker.sailor" in frm._DOCKER_PROCS, "la VM Docker VMM n'est pas comptee dans la surface Docker"


def test_keeper_reconnait_la_vm_vmm():
    assert "com.docker.sailor.exe" in k._DOCKER_PROC_NAMES


def test_mesure_vm_sous_vmm(monkeypatch):
    monkeypatch.setitem(sys.modules, "psutil", _psutil([_P("com.docker.sailor.exe", 2 * Gio), _P("python.exe", Gio)]))
    monkeypatch.setattr(k, "_docker_cli", lambda args: (1, ""))
    vm, _ct = k.mesurer_surcout_vm()
    assert vm is not None and abs(vm - 2048) < 1, "VM VMM non mesuree : %r" % vm


def test_aucune_vm_est_illisible_pas_zero(monkeypatch):
    monkeypatch.setitem(sys.modules, "psutil", _psutil([_P("python.exe", Gio)]))
    monkeypatch.setattr(k, "_docker_cli", lambda args: (1, ""))
    vm, _ct = k.mesurer_surcout_vm()
    assert vm is None, "aucune VM : la mesure doit etre ILLISIBLE (None), pas %r" % vm


def test_vidage_wsl_neutralise_sous_vmm(monkeypatch):
    monkeypatch.setitem(sys.modules, "psutil", _psutil([_P("com.docker.sailor.exe", 2 * Gio)]))

    appels = []  # ENREGISTRER, pas lever : _vider_cache_wsl avale les exceptions et le test passait a tort (16/11)
    monkeypatch.setattr(k.subprocess, "run", lambda *a, **kw: appels.append(("run", a)))
    monkeypatch.setattr(k, "_launch_in_user_session", lambda *a, **kw: appels.append(("session", a)), raising=False)
    monkeypatch.setattr(k, "_active_console_session_id", lambda: 1, raising=False)
    rc, detail = k._vider_cache_wsl()
    assert appels == [], "wsl lance sous Docker VMM (reveille WSL pour rien) : %s" % appels
    assert rc != 0 and "VMM" in detail
