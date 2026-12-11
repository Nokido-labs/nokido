"""NR : push_to_edge valide le chemin distant ADB TOUJOURS, y compris le chemin par defaut.

Trou ferme (audit externe v0.21.0, relecture de la livraison edge ADB) : la validation
ne jouait que si `remote_path` etait fourni. Le chemin par defaut est bati sur le nom du
fichier du staging OTA : un nom portant un metacaractere shell partait tel quel dans
`adb shell mkdir` / `adb shell sha256sum`.
"""
import os
import sys

import pytest

_APP = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "app")
if _APP not in sys.path:
    sys.path.insert(0, _APP)

import forge_edge_fleet as fleet  # noqa: E402


class _FauxAdb:
    def __init__(self):
        self.appels = []

    def _run(self, args):
        self.appels.append(list(args))
        return 0, "", ""


@pytest.fixture
def banc(tmp_path, monkeypatch):
    adb = _FauxAdb()
    monkeypatch.setattr(fleet, "_ota_source_dir", lambda: str(tmp_path))
    monkeypatch.setattr(fleet, "list_edges",
                        lambda: [{"id": "e1", "name": "tel", "url": "adb://SERIAL1"}])
    monkeypatch.setattr(fleet, "_adb", lambda: adb)
    return tmp_path, adb


def _poser(tmp_path, nom):
    (tmp_path / nom).write_bytes(b"x")
    return nom


@pytest.mark.parametrize("nom", ["a;reboot.bin", "a b.bin", "a$(id).bin", "a&b.bin"])
def test_nom_hostile_refuse_sans_remote_path(banc, nom):
    tmp_path, adb = banc
    _poser(tmp_path, nom)
    r = fleet.push_to_edge("e1", nom)
    assert r == {"ok": False, "error": "remote_path refuse"}
    assert adb.appels == [], "aucune commande adb ne doit partir sur un chemin refuse"


def test_nom_sain_passe_par_le_chemin_par_defaut(banc):
    tmp_path, adb = banc
    _poser(tmp_path, "modele-1.2_q4.bin")
    r = fleet.push_to_edge("e1", "modele-1.2_q4.bin")
    assert r["ok"] is True
    assert r["remote"] == "/sdcard/nokido_ota/modele-1.2_q4.bin"
    assert any(a[2] == "push" for a in adb.appels)


@pytest.mark.parametrize("remote", ["/sdcard/../data/x", "/system/x", "/sdcard/a;b", "relatif/x"])
def test_remote_path_fourni_hostile_refuse(banc, remote):
    tmp_path, adb = banc
    _poser(tmp_path, "ok.bin")
    r = fleet.push_to_edge("e1", "ok.bin", remote_path=remote)
    assert r == {"ok": False, "error": "remote_path refuse"}
    assert adb.appels == []
