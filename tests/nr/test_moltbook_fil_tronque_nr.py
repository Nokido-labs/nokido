"""NR 07/12 (owner « go », point 3 ; limites collees : 100 commentaires par requete au plus) : capter lisait les
commentaires sans `limit` (defaut de l'API) et `_lire` plafonnait a 50 ; un fil plus long etait tronque SANS le dire.
Correctif : capter demande 100, `_lire` l'accepte pour `comments` ; un fil probablement tronque (100 commentaires de
premier niveau, ou indicateur de suite) est dit ILLISIBLE -- la pagination reste a mesurer, jamais inventee."""
import json

from nokido_agent.tools import forge_moltbook as M

_PID = "2bd863b1-ac46-453f-bd0c-db6645b61ec7"


class _Garde:
    def pre_flight(self, t, **k):
        return type("P", (), {"ok": True, "safe_task": t})()

    def post_flight(self, t, **k):
        return type("P", (), {"ok": True, "response": t, "tag": ""})()


def _fil(n, **extra):
    d = {"comments": [{"id": "c%03d" % i, "content": "x", "author": {"name": "tiers"}} for i in range(n)]}
    d.update(extra)
    return {"ok": True, "donnees": json.dumps(d)}


def setup_function(_f):
    M._reinitialiser_debit()


def test_lire_comments_accepte_limit_100():
    urls = []
    M.lire("comments", post_id=_PID, limit=100, _ouvrir=lambda u, h, t: urls.append(u) or (200, "{}"),
           _secret=lambda n: "cle-factice", _pare_feu=_Garde(), _analyser=lambda c: {"ok": True},
           _journal=lambda e: None)
    assert urls and "limit=100" in urls[0], urls


def test_capter_demande_100(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "REPONSES", tmp_path)
    vus = []
    M.capter([_PID], _lire=lambda op, **k: vus.append(k) or _fil(1))
    assert vus and vus[0].get("limit") == 100, vus


def test_fil_plein_dit_tronque(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "REPONSES", tmp_path)
    r = M.capter([_PID], _lire=lambda op, **k: _fil(100))
    assert any("TRONQUE" in i["raison"] for i in r["illisibles"]), r["illisibles"]


def test_indicateur_de_suite_dit_tronque(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "REPONSES", tmp_path)
    r = M.capter([_PID], _lire=lambda op, **k: _fil(3, has_more=True))
    assert any("TRONQUE" in i["raison"] for i in r["illisibles"]), r["illisibles"]


def test_fil_court_sans_alerte(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "REPONSES", tmp_path)
    r = M.capter([_PID], _lire=lambda op, **k: _fil(3))
    assert not any("TRONQUE" in i["raison"] for i in r["illisibles"]), r["illisibles"]
