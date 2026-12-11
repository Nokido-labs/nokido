"""NR 26/11 : quotas lus par GET a 0 token (technique owner), trois etats, aucune cle qui fuit.

Consigne sandbox/consignes/quota_get_zero_token_20261126.md. Aucun reseau reel : l'ouverture HTTP est simulee.
"""
import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for p in (str(RACINE), str(RACINE / "app")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_quota_tracker as qt  # noqa: E402

CANARI = "sk-CANARI-0f1e2d3c4b5a"


class _Reponse(io.BytesIO):
    def __init__(self, corps: bytes, status: int = 200):
        super().__init__(corps)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _cles(monkeypatch, presentes=("DEEPSEEK_API_KEY", "MAMMOUTH_API_TOKEN", "OPENCODE_API_KEY")):
    monkeypatch.setattr(qt, "_gs", lambda n: CANARI if n in presentes else "")


def test_ok_quota_lu_sans_fuite_de_cle(monkeypatch):
    _cles(monkeypatch)
    vu = {}

    def ouvrir(req, timeout):
        vu["auth"] = req.get_header("Authorization")
        vu["timeout"] = timeout
        return _Reponse(json.dumps({"usage": 3, "label": CANARI}).encode())

    r = qt.fetch_quota_get("mammouth", _ouvrir=ouvrir)
    assert r["etat"] == qt.ETAT_OK and r["ok"] is True
    assert vu["auth"] == "Bearer " + CANARI and vu["timeout"] <= 10
    assert CANARI not in json.dumps(r)  # la reponse qui ECHOIT la cle est caviardee


@pytest.mark.parametrize("code", [402, 429])
def test_epuise_sur_402_429(monkeypatch, code):
    _cles(monkeypatch)

    def ouvrir(req, timeout):
        raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(b"{}"))

    r = qt.fetch_quota_get("deepseek", _ouvrir=ouvrir)
    assert r["etat"] == qt.ETAT_EPUISE and r["ok"] is False and r["http"] == code


def test_deepseek_indisponible_prouve_epuise(monkeypatch):
    _cles(monkeypatch)
    r = qt.fetch_quota_get("deepseek", _ouvrir=lambda req, timeout: _Reponse(b'{"is_available": false}'))
    assert r["etat"] == qt.ETAT_EPUISE


def test_cle_absente_est_unknown_jamais_zero(monkeypatch):
    _cles(monkeypatch, presentes=())

    def ouvrir(req, timeout):  # pragma: no cover - ne doit jamais etre appele
        raise AssertionError("appel reseau sans cle")

    r = qt.fetch_quota_get("minimax", _ouvrir=ouvrir)
    assert r["etat"] == qt.ETAT_UNKNOWN and r["ok"] is False


@pytest.mark.parametrize("panne", ["401", "json", "reseau"])
def test_illisible_est_unknown(monkeypatch, panne):
    _cles(monkeypatch)

    def ouvrir(req, timeout):
        if panne == "401":
            raise urllib.error.HTTPError(req.full_url, 401, "x", {}, io.BytesIO(b""))
        if panne == "reseau":
            raise OSError("injoignable " + CANARI)
        return _Reponse(b"<html>pas du json</html>")

    r = qt.fetch_quota_get("opencode", _ouvrir=ouvrir)
    assert r["etat"] == qt.ETAT_UNKNOWN and r["ok"] is False
    assert CANARI not in json.dumps(r)


def test_get_quota_branche_les_fournisseurs_get(monkeypatch):
    monkeypatch.setattr(qt, "fetch_quota_get", lambda f, **kw: {"etat": qt.ETAT_OK, "fournisseur": f})
    monkeypatch.setattr(qt, "_local_usage_today", lambda provider_filter=None: {})
    monkeypatch.setattr(qt, "_provider_score", lambda provider=None: {})
    assert qt.get_quota("mammouth", fetch_live=True)["live"]["fournisseur"] == "mammouth"
