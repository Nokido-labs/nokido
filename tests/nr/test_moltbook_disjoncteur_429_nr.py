"""NR 07/12 (owner « go » : limites Moltbook collees -- 429 + Retry-After jusqu'a 300 s, refus repetes =
suspension) : un 429 etait rendu comme une erreur quelconque et le battement (60 s) retapait aussitot. Disjoncteur :
le 429 ouvre une PAUSE (Retry-After, defaut 60 s, plafond 900 s) ; pendant la pause, AUCUN appel reseau."""
import urllib.error
from email.message import Message

from nokido_agent.tools import forge_moltbook as M

_ID = "2bd863b1-ac46-453f-bd0c-db6645b61ec7"


class _Garde:
    def pre_flight(self, t, **k):
        return type("P", (), {"ok": True, "safe_task": t})()

    def post_flight(self, t, **k):
        return type("P", (), {"ok": True, "response": t, "tag": ""})()


def _lire(ouvrir):
    """Le verdict va au JOURNAL (contrat de `lire` : `_verdict` n'est jamais rendu a l'appelant) ; recopie ici."""
    vus = []
    r = M.lire("post", post_id=_ID, _ouvrir=ouvrir, _secret=lambda n: "cle-factice", _pare_feu=_Garde(),
               _analyser=lambda c: {"ok": True}, _journal=vus.append)
    r["_verdict"] = vus[-1]["verdict"]
    return r


def _http_429(retry):
    h = Message()
    if retry is not None:
        h["Retry-After"] = str(retry)

    def ouvrir(url, headers, timeout):
        raise urllib.error.HTTPError(url, 429, "Too Many Requests", h, None)
    return ouvrir


def setup_function(_f):
    M._reinitialiser_debit()


def test_429_ouvre_une_pause_et_bloque_l_appel_suivant():
    r = _lire(_http_429(120))
    assert r["ok"] is False and r.get("_verdict") == "LIMITE_429", r
    appels = []
    r2 = _lire(lambda u, h, t: appels.append(u) or (200, "{}"))
    assert appels == [], "un appel est parti pendant la pause"
    assert r2.get("_verdict") == "PAUSE_429" and "Retry-After" in r2["raison"], r2


def test_pause_bornee_et_defaut_sans_en_tete():
    _lire(_http_429(None))
    assert 0 < M._pause_restante() <= 60
    M._reinitialiser_debit()
    _lire(_http_429(99999))
    assert M._pause_restante() <= 900


def test_statut_429_rendu_sans_exception_ouvre_aussi_la_pause():
    r = _lire(lambda u, h, t: (429, '{"retry_after": 30}'))
    assert r.get("_verdict") == "LIMITE_429" and 0 < M._pause_restante() <= 30, r


def test_hors_pause_la_lecture_passe():
    r = _lire(lambda u, h, t: (200, '{"post": {}}'))
    assert r["ok"] is True and M._pause_restante() == 0
