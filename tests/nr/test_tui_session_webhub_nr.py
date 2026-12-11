# -*- coding: utf-8 -*-
"""NR - le TUI parle au web hub avec une VRAIE session, jamais avec le jeton d'admission (revue du 13/11).

Depuis la liste fermee, le middleware n'accepte qu'une session verifiee. L'adaptateur d'evenements envoyait le
jeton d'admission brut en Bearer (401, panneau vide sans le dire) et Ctrl+L (verrou OPSEC) n'envoyait rien (401).
session_webhub ouvre une session par POST /auth/login, la garde jusqu'a expiration, dit ses refus et ne retente
pas une connexion refusee a chaque appel (/auth/login : 5 essais par minute et par IP). Aucun reseau ici.
"""
import sys
import urllib.error
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

SW = pytest.importorskip("app.tui_adapters.session_webhub", reason="adaptateurs du TUI non importables")
EA = pytest.importorskip("app.tui_adapters.events_adapter", reason="adaptateurs du TUI non importables")


class _Rep:
    def __init__(self, corps):
        self.corps = corps

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self.corps


@pytest.fixture
def propre(monkeypatch):
    SW.oublier()
    SW._cache["pas_avant"] = 0.0
    monkeypatch.setattr(SW, "_jeton_admission", lambda: "ADMISSION-X")
    yield
    SW.oublier()
    SW._cache["pas_avant"] = 0.0


def test_ouvre_une_session_par_auth_login(propre):
    vus = []

    def ouvrir(req, timeout=None):
        vus.append(req)
        return _Rep(b'{"token": "jwt-1", "expires_in": 900}')

    assert SW.jeton_session(ouvrir=ouvrir, maintenant=lambda: 1000.0) == "jwt-1"
    req = vus[0]
    assert req.full_url.endswith("/auth/login") and req.get_method() == "POST"
    assert b"admin_token=ADMISSION-X" in req.data
    assert req.get_header("Accept") == "application/json"


def test_session_gardee_jusqu_a_expiration(propre):
    n = []

    def ouvrir(req, timeout=None):
        n.append(1)
        return _Rep(b'{"token": "jwt-%d", "expires_in": 100}' % len(n))

    assert SW.jeton_session(ouvrir=ouvrir, maintenant=lambda: 0.0) == "jwt-1"
    assert SW.jeton_session(ouvrir=ouvrir, maintenant=lambda: 50.0) == "jwt-1"
    assert len(n) == 1
    assert SW.jeton_session(ouvrir=ouvrir, maintenant=lambda: 80.0) == "jwt-2"  # marge de 30 s avant l'expiration


def test_sans_jeton_d_admission_aucun_appel(propre, monkeypatch):
    monkeypatch.setattr(SW, "_jeton_admission", lambda: None)

    def ouvrir(req, timeout=None):
        raise AssertionError("aucun appel attendu sans jeton d'admission")

    assert SW.jeton_session(ouvrir=ouvrir, maintenant=lambda: 0.0) is None
    assert "coffre" in SW.derniere_raison


def test_refus_dit_et_pas_de_rafale(propre):
    n = []

    def ouvrir(req, timeout=None):
        n.append(1)
        raise urllib.error.HTTPError(req.full_url, 401, "invalid token", {}, None)

    assert SW.jeton_session(ouvrir=ouvrir, maintenant=lambda: 0.0) is None
    assert "401" in SW.derniere_raison
    assert SW.jeton_session(ouvrir=ouvrir, maintenant=lambda: 10.0) is None
    assert len(n) == 1, "une connexion refusee ne doit pas etre retentee a chaque appel (5 essais/min/IP)"


def test_evenements_lus_avec_la_session(monkeypatch):
    monkeypatch.setattr(EA.session_webhub, "entetes", lambda base=None: {"Authorization": "Bearer jwt-1"})
    vus = []

    def urlopen(req, timeout=None):
        vus.append(req)
        return _Rep(b'[{"topic": "x"}]')

    monkeypatch.setattr(EA.urllib.request, "urlopen", urlopen)
    assert EA.fetch_events() == [{"topic": "x"}]
    assert vus[0].get_header("Authorization") == "Bearer jwt-1"


def test_un_refus_du_web_hub_oublie_la_session(monkeypatch):
    oublis = []
    monkeypatch.setattr(EA.session_webhub, "entetes", lambda base=None: {"Authorization": "Bearer jwt-perime"})
    monkeypatch.setattr(EA.session_webhub, "oublier", lambda: oublis.append(1))

    def urlopen(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, "expire", {}, None)

    monkeypatch.setattr(EA.urllib.request, "urlopen", urlopen)
    assert EA.event_stats() == {}
    assert oublis == [1]


def test_plus_aucun_jeton_d_admission_en_bearer():
    texte = (RACINE / "app" / "tui_adapters" / "events_adapter.py").read_text(encoding="utf-8")
    assert "LAFORGE_ADMIN_TOKEN" not in texte


def test_le_verrou_opsec_du_tui_passe_par_la_session():
    texte = (RACINE / "tools" / "nokido_tui.py").read_text(encoding="utf-8")
    debut = texte.index("def toggle_human_lock_via_webhub")
    fin = texte.index("\ndef ", debut + 1)
    corps = texte[debut:fin]
    assert "session_webhub" in corps and "entetes()" in corps
    assert "LAFORGE_ADMIN_TOKEN" not in corps
