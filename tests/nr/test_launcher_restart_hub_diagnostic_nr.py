# -*- coding: utf-8 -*-
"""NR - diagnostic du restart du hub SEUL, injectable (2026-11-13).

Avant : `_action_restart_hub` n'etait testable qu'a coups d'effets reels
(urlopen vers :8765, time.sleep, sonde HTTP) -- les 4 chemins du diagnostic
(restez muet, hub revenu par sonde, refus HTTP du superviseur) etaient
inprouvables en NR. La fonction expose trois points d'injection NOMMES
(`requete_http`, `sonde`, `pause`) et ce NR substitue `input` : aucun reseau,
aucune attente reelle, aucun redemarrage.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

L = pytest.importorskip("nokido_launcher")


def _sans_effets(monkeypatch):
    """Neutralise le jeton du coffre, le statut du hub et l'input interactif."""
    monkeypatch.setattr(L, "_supervisor_token", lambda: "jeton-nr")
    monkeypatch.setattr(L, "_hub_status", lambda: {"up": True})
    monkeypatch.setattr(L, "_wait_hub", lambda *_a, **_k: True)
    monkeypatch.setattr(L, "input", lambda *_a, **_k: "")


# --- (a) stop OK, start muet 3 fois, sonde vraie : 3 appels, hub de retour ----

def test_stop_ok_start_leve_relances_puis_sonde_vraie(monkeypatch, capsys):
    _sans_effets(monkeypatch)
    starts = []
    pauses = []

    def requete_http(etape):
        if etape == "start":
            starts.append(etape)
            raise RuntimeError("start sans reponse (simule)")

    def sonde():
        return True  # le hub est deja revenu quand on sonde

    L._action_restart_hub(requete_http=requete_http, sonde=sonde,
                          pause=pauses.append)
    assert len(starts) == 3, "1re tentative + 2 nouvelles seulement"
    assert pauses == [2, 3, 3], "pause(2) apres le stop, puis relances espacees de 3 s"
    out = capsys.readouterr().out
    assert "Hub de retour (start sans reponse" in out


# --- (b) idem, sonde toujours fausse : 30 sondes au plus, hub toujours muet ---

def test_start_leve_sonde_toujours_fausse_30_sondes_max(monkeypatch, capsys):
    _sans_effets(monkeypatch)
    starts = []
    sondes = []

    def requete_http(etape):
        if etape == "start":
            starts.append(etape)
            raise RuntimeError("start sans reponse (simule)")

    def sonde():
        sondes.append(1)
        return False  # le hub ne revient JAMAIS

    L._action_restart_hub(requete_http=requete_http, sonde=sonde, pause=lambda _s: None)
    assert len(starts) == 3
    assert len(sondes) == 30, "la sonde tourne 30 s au plus, pas plus"
    out = capsys.readouterr().out
    assert "hub toujours muet" in out
    assert "stop fait" in out


# --- (c) stop muet : message « Superviseur :8765 muet » inchangé, 0 start -----

def test_stop_leve_message_muet_inchange_aucun_start(monkeypatch, capsys):
    _sans_effets(monkeypatch)
    etapes = []

    def requete_http(etape):
        etapes.append(etape)
        raise ConnectionError("superviseur muet (simule)")

    L._action_restart_hub(requete_http=requete_http, sonde=lambda: True, pause=lambda _s: None)
    assert etapes == ["stop"], "un superviseur muet au stop ne doit pas tenter 'start'"
    out = capsys.readouterr().out
    assert "Superviseur :8765 muet" in out
    assert "Restart full-stack" in out  # le geste owner reste nomme


# --- (d) start refuse en HTTP 401 : le hub est ARRETE, non relance ------------

def test_start_refuse_401_dit_le_hub_arrete_non_relance(monkeypatch, capsys):
    _sans_effets(monkeypatch)
    starts = []

    def requete_http(etape):
        if etape == "start":
            starts.append(etape)
            raise L.urllib.error.HTTPError(
                "http://127.0.0.1:8765/supervisor/service/start/NokidoMCP", 401, "refus", {}, None)

    L._action_restart_hub(requete_http=requete_http, sonde=lambda: True, pause=lambda _s: None)
    assert len(starts) == 1, "un refus HTTP n'est pas un silence : pas de relance borgne"
    out = capsys.readouterr().out
    assert "REFUSE" in out and "401" in out
    assert "ARRETE et n'a pas ete relance" in out
