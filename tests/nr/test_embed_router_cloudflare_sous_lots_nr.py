"""NR : un lot trop gros pour la fenetre Workers AI (60 000 tokens) est DECOUPE.

Mesure 17/11 job_820e7025b107 : « estimated number of input and maximum output tokens
(187957) exceeded this model context window limit (60000) » -- le lot entier tombait sur
Modal (quota mensuel) alors que Cloudflare (allocation quotidienne gratuite) etait joignable.
"""

import json

from nokido_agent.app import forge_embed_router as fer
from nokido_agent.app import forge_secrets


class _Rep:
    def __init__(self, data):
        self._b = json.dumps(data).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _brancher(monkeypatch, echoue_au=None):
    envois = []

    class _Opener:
        def open(self, req, timeout=None):
            textes = json.loads(req.data)["text"]
            envois.append(textes)
            if echoue_au is not None and len(envois) == echoue_au:
                raise OSError("panne simulee")
            # vecteur dont la 1re composante encode la longueur du texte : verifie l'ORDRE
            return _Rep({"success": True,
                         "result": {"data": [[float(len(t))] + [0.0] * 1023 for t in textes]}})

    monkeypatch.setattr(forge_secrets, "get_secret", lambda k: "x")
    monkeypatch.setattr(fer, "masquer_pour_cloud", lambda t, s: list(t))
    monkeypatch.setattr(fer, "_opener_ipv4", lambda: _Opener())
    return envois


def test_gros_lot_decoupe_sous_le_budget_et_ordre_conserve(monkeypatch):
    envois = _brancher(monkeypatch)
    textes = ["a" * (7000 + i) for i in range(20)]  # ~145 000 caracteres
    out = fer._cloudflare_call(textes)
    assert out is not None and len(out) == 20
    assert len(envois) > 1
    assert all(sum(len(t) for t in lot) <= fer.CLOUDFLARE_CARS_PAR_REQUETE for lot in envois)
    assert [v[0] for v in out] == [float(len(t)) for t in textes]


def test_petit_lot_une_seule_requete(monkeypatch):
    envois = _brancher(monkeypatch)
    assert fer._cloudflare_call(["court", "aussi"]) is not None
    assert len(envois) == 1


def test_un_sous_lot_en_echec_rend_none(monkeypatch):
    _brancher(monkeypatch, echoue_au=2)
    assert fer._cloudflare_call(["a" * 7000 for _ in range(20)]) is None
