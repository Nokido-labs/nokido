# -*- coding: utf-8 -*-
"""NR — une commande ADB part sur l'appareil DEMANDE, jamais sur l'actif par accident.

Avant, `sendAdb` (edge_maison.html) n'envoyait que {cmd, confirm} : le serial choisi
dans l'interface etait perdu, et le serveur executait `adb.device()` — l'appareil
actif global. Avec deux telephones branches, la commande partait sur le mauvais,
sans aucune erreur.

Ce NR fige le contrat : un serial inconnu est refuse SANS execution ; un serial
enregistre (url adb://<serial> ou capacite adb_serial) recoit la commande avec
`-s <serial>` ; sans serial, l'appareil actif est cible comme avant. Il fige aussi
la validation de `remote_path` de `push_to_edge` (metacaracteres, `..`, hors
/sdcard/ et /data/local/tmp/) et la transmission de `device` par le client.

Aucun adb reel, aucun reseau : `forge_adb` est simule.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_edge_fleet as ef  # noqa: E402

SERIAL = "SER123"
ACTIF = "ACTIF0"


class _FauxAdb:
    """Double de tools/forge_adb : enregistre les appels, ne lance rien."""

    def __init__(self, actif=ACTIF):
        self.actif = actif
        self.appels = []

    def device(self):
        return self.actif

    def _run(self, args, timeout=30):  # noqa: ARG002 - signature de forge_adb
        self.appels.append(list(args))
        return (0, "sortie", "")


@pytest.fixture
def flotte(tmp_path, monkeypatch):
    monkeypatch.setattr(ef, "DB", tmp_path / "edge_fleet.db")
    faux = _FauxAdb()
    monkeypatch.setattr(ef, "_adb", lambda: faux)
    return ef, faux


# ── adb_readonly : ciblage par serial ────────────────────────────────────────
def test_serial_inconnu_refuse_sans_execution(flotte):
    fleet, faux = flotte
    res = fleet.adb_readonly("uptime", serial="FANTOME")
    assert res == {"ok": False, "error": "appareil inconnu"}
    assert faux.appels == []  # ni commande ni meme `devices`


def test_serial_connu_commande_ciblee(flotte):
    fleet, faux = flotte
    fleet.register_edge("tel", f"adb://{SERIAL}", capabilities={"adb_serial": SERIAL})
    res = fleet.adb_readonly("uptime", serial=SERIAL)
    assert res["ok"] is True and res["device"] == SERIAL
    assert faux.appels[-1] == ["-s", SERIAL, "shell", "uptime"]


def test_serial_connu_par_capacite_seule(flotte):
    fleet, faux = flotte
    fleet.register_edge("tel", "http://192.0.2.5", capabilities={"adb_serial": SERIAL})
    res = fleet.adb_control("input keyevent 3", serial=SERIAL)
    assert res["ok"] is True and res["device"] == SERIAL
    assert faux.appels[-1][:2] == ["-s", SERIAL]


def test_id_d_edge_resolu_vers_le_serial(flotte):
    # le client envoie l'id de l'edge selectionne, pas le serial : le serveur le traduit
    fleet, faux = flotte
    eid = fleet.register_edge("tel", f"adb://{SERIAL}", capabilities={"adb_serial": SERIAL})
    res = fleet.adb_readonly("uptime", serial=eid)
    assert res["ok"] is True and res["device"] == SERIAL
    assert faux.appels[-1] == ["-s", SERIAL, "shell", "uptime"]


def test_control_serial_inconnu_refuse_sans_execution(flotte):
    fleet, faux = flotte
    res = fleet.adb_control("input keyevent 3", serial="FANTOME")
    assert res == {"ok": False, "error": "appareil inconnu"}
    assert faux.appels == []


def test_sans_serial_appareil_actif_comme_avant(flotte):
    fleet, faux = flotte
    res = fleet.adb_readonly("uptime")
    assert res["ok"] is True and res["device"] == ACTIF
    assert faux.appels[-1] == ["-s", ACTIF, "shell", "uptime"]


# ── push_to_edge : validation de remote_path ────────────────────────────────
def _staging(tmp_path, monkeypatch):
    d = tmp_path / "ota"
    d.mkdir()
    (d / "a.bin").write_bytes(b"x" * 16)
    monkeypatch.setattr(ef, "_ota_source_dir", lambda: str(d))
    return d


@pytest.mark.parametrize(
    "mauvais",
    ["/sdcard/x;rm -rf /", "/sdcard/../etc/x", "/system/x"],
)
def test_remote_path_dangereux_refuse(flotte, tmp_path, monkeypatch, mauvais):
    fleet, faux = flotte
    _staging(tmp_path, monkeypatch)
    fleet.register_edge("tel", f"adb://{SERIAL}")
    res = fleet.push_to_edge("tel", "a.bin", mauvais)
    assert res == {"ok": False, "error": "remote_path refuse"}
    assert faux.appels == []  # refus avant toute execution


def test_remote_path_sous_sdcard_admis(flotte, tmp_path, monkeypatch):
    fleet, faux = flotte
    _staging(tmp_path, monkeypatch)
    fleet.register_edge("tel", f"adb://{SERIAL}")
    res = fleet.push_to_edge("tel", "a.bin", "/sdcard/Download/a.bin")
    assert res.get("method") == "adb"
    assert res.get("remote") == "/sdcard/Download/a.bin"
    assert any(a[:2] == ["-s", SERIAL] and "push" in a for a in faux.appels)


# ── client edge_maison.html ─────────────────────────────────────────────────
def _page():
    return (ROOT / "app" / "web_hub" / "edge_maison.html").read_text(encoding="utf-8")


def _bloc_sendadb(src):
    debut = src.index("async function sendAdb")
    fin = src.index("document.querySelectorAll('.btn-adb')", debut)
    return src[debut:fin]


def test_sendadb_transmet_le_device_du_corps_au_serveur():
    bloc = _bloc_sendadb(_page())
    assert "JSON.stringify" in bloc
    assert "device: deviceId" in bloc


def test_le_terminal_n_affiche_plus_de_newline_litteral():
    src = _page()
    assert "appareil.\\n<" not in src
    assert "appareil.\\n" not in src
