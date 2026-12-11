"""NR client TEI (Modal L4) de forge_embed_router -- bascule owner 17/11.

Contrat : POST <url>/embed, `Authorization: Bearer <cle coffre>`, corps TEI
{inputs, normalize, truncate} ; textes filtres par masquer_pour_cloud ; fail-closed
sans cle (endpoint jamais appele sans authentification) ou lot refuse.
"""

import json

from nokido_agent.app import forge_embed_router as fer


class _Rep:
    def __init__(self, data):
        self._b = json.dumps(data).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _brancher(monkeypatch, cle="k-test", masque=lambda t, s: list(t)):
    appels = []

    def _urlopen(req, timeout=None):
        appels.append(req)
        n = len(json.loads(req.data)["inputs"])
        return _Rep([[0.5] * 1024 for _ in range(n)])

    monkeypatch.setattr(fer, "_modal_tei_url", lambda: "https://ws--bge-m3-tei.modal.run")
    monkeypatch.setattr(fer, "_modal_tei_cle", lambda: cle)
    monkeypatch.setattr(fer, "masquer_pour_cloud", masque)
    monkeypatch.setattr(fer.urllib.request, "urlopen", _urlopen)
    return appels


def test_tei_forme_requete_et_reponse(monkeypatch):
    appels = _brancher(monkeypatch)
    out = fer._modal_tei_call(["a", "b"])
    assert out is not None and len(out) == 2 and len(out[0]) == 1024
    req = appels[0]
    assert req.full_url == "https://ws--bge-m3-tei.modal.run/embed"
    assert req.get_header("Authorization") == "Bearer k-test"
    corps = json.loads(req.data)
    assert corps == {"inputs": ["a", "b"], "normalize": True, "truncate": True}


def test_tei_sans_cle_n_appelle_pas(monkeypatch):
    appels = _brancher(monkeypatch, cle="")
    assert fer._modal_tei_call(["a"]) is None
    assert appels == []


def test_tei_lot_refuse_par_masque_n_appelle_pas(monkeypatch):
    appels = _brancher(monkeypatch, masque=lambda t, s: None)
    assert fer._modal_tei_call(["sujet prive"]) is None
    assert appels == []


def test_tei_reponse_incomplete_rendue_none(monkeypatch):
    _brancher(monkeypatch)

    def _court(req, timeout=None):
        return _Rep([[0.5] * 1024])  # 1 vecteur pour 2 textes

    monkeypatch.setattr(fer.urllib.request, "urlopen", _court)
    assert fer._modal_tei_call(["a", "b"]) is None
