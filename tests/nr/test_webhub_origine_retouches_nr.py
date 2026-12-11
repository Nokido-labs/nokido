# -*- coding: utf-8 -*-
"""NR des retouches de relecture sur la verification d'origine du web hub (audit externe v0.21.0).

La livraison deleguee posait la regle ; la relecture du 2026-11-13 a corrige quatre points :
1. mode strict (ecriture ACP) : Origin EXIGE, Sec-Fetch-Site seul ne suffit pas ;
2. valeur inconnue de LAFORGE_WEBHUB_ORIGINE : enforce (fail-closed), jamais un laisser-passer ;
3. terminateur TLS declare (LAFORGE_WEBHUB_TLS) : l'origine https devient l'origine attendue ;
4. chaque refus laisse une ligne de journal.
"""
import logging

import pytest
from starlette.testclient import TestClient

from app.web_hub.auth import origine_ecriture

ETRANGERE = {"Origin": "http://127.0.0.1:7401"}


@pytest.fixture()
def client():
    from app.web_hub.app import app
    return TestClient(app)


def _refus_origine(reponse) -> bool:
    return reponse.status_code == 403 and "origine refusee" in reponse.text


def test_strict_exige_origin_meme_avec_sec_fetch_site():
    entetes = {"sec-fetch-site": "same-origin", "host": "127.0.0.1:7400"}
    ok, motif = origine_ecriture("POST", entetes, "http", "127.0.0.1:7400", strict=True)
    assert ok is False and "strict" in motif
    ok, _ = origine_ecriture("POST", entetes, "http", "127.0.0.1:7400", strict=False)
    assert ok is True


def test_valeur_inconnue_de_l_interrupteur_vaut_enforce(client, monkeypatch):
    monkeypatch.setenv("LAFORGE_WEBHUB_ORIGINE", "enforced")  # faute de frappe : jamais un laisser-passer
    assert _refus_origine(client.post("/api/opsec/set", headers=ETRANGERE, json={}))
    monkeypatch.setenv("LAFORGE_WEBHUB_ORIGINE", "observe")
    assert not _refus_origine(client.post("/api/opsec/set", headers=ETRANGERE, json={}))


def test_terminateur_tls_declare_admet_l_origine_https(client, monkeypatch):
    monkeypatch.setenv("LAFORGE_WEBHUB_ORIGINE", "enforce")
    https = {"Origin": "https://testserver"}
    monkeypatch.delenv("LAFORGE_WEBHUB_TLS", raising=False)
    assert _refus_origine(client.post("/api/opsec/set", headers=https, json={}))
    monkeypatch.setenv("LAFORGE_WEBHUB_TLS", "1")
    assert not _refus_origine(client.post("/api/opsec/set", headers=https, json={}))


def test_un_refus_laisse_une_ligne_de_journal(client, monkeypatch):
    monkeypatch.setenv("LAFORGE_WEBHUB_ORIGINE", "enforce")
    recus = []

    class _Capteur(logging.Handler):
        def emit(self, record):
            recus.append(record.getMessage())

    journal = logging.getLogger("nokido.hub.auth")
    capteur = _Capteur(level=logging.WARNING)
    ancien = journal.level
    journal.addHandler(capteur)
    journal.setLevel(logging.WARNING)
    try:
        assert _refus_origine(client.post("/api/opsec/set", headers=ETRANGERE, json={}))
    finally:
        journal.removeHandler(capteur)
        journal.setLevel(ancien)
    assert any("origine etrangere" in ligne for ligne in recus)
