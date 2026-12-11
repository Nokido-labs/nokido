"""NR 28/11 (choix owner : outil hub natif plutot que bgreene2 tel quel) : requete Wolfram Alpha LLM API gouvernee.
Cle lue au coffre, jamais en variable d'environnement ; pre_flight AVANT tout egress (refus = aucun appel) ;
delai toujours passe ; l'appid ne sort JAMAIS dans une erreur ; post_flight sur la reponse."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE, RACINE / "app", RACINE / "tools"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import forge_wolfram as W  # noqa: E402

APPID = "ABCD-1234XY"


class _PareFeu:
    def __init__(self, ok=True):
        self.ok, self.vu = ok, []

    def pre_flight(self, task, **kw):
        self.vu.append(("pre", task, kw))
        return SimpleNamespace(ok=self.ok, reason="" if self.ok else "DLP", safe_task=task if self.ok else "")

    def post_flight(self, response, **kw):
        self.vu.append(("post", response))
        return SimpleNamespace(ok=True, reason="", response=response)


def test_nominal_passe_le_delai_et_la_requete_filtree():
    appels = []

    def ouvrir(url, timeout):
        appels.append((url, timeout))
        return "Result: x = -1"

    r = W.interroger("Solve x^2+2x+1=0", timeout=12, _ouvrir=ouvrir, _secret=lambda k: APPID, _pare_feu=_PareFeu())
    assert r["ok"] is True and r["texte"] == "Result: x = -1"
    assert appels and appels[0][1] == 12 and "llm-api" in appels[0][0] and "input=Solve" in appels[0][0]


def test_erreur_reseau_ne_fuit_jamais_l_appid():
    def ouvrir(url, timeout):
        raise OSError("HTTP 500 for url %s" % url)

    r = W.interroger("2+2", _ouvrir=ouvrir, _secret=lambda k: APPID, _pare_feu=_PareFeu())
    assert r["ok"] is False and APPID not in r["raison"] and APPID not in str(r)


def test_refus_du_pare_feu_aucun_appel_reseau():
    appels = []
    r = W.interroger("secret interne", _ouvrir=lambda u, timeout: appels.append(u),
                     _secret=lambda k: APPID, _pare_feu=_PareFeu(ok=False))
    assert r["ok"] is False and not appels and "pre_flight" in r["raison"]


def test_cle_absente_du_coffre_aucun_appel():
    appels = []
    r = W.interroger("2+2", _ouvrir=lambda u, timeout: appels.append(u), _secret=lambda k: None,
                     _pare_feu=_PareFeu())
    assert r["ok"] is False and not appels and "WOLFRAM_APP_ID" in r["raison"]


def test_cle_jamais_lue_dans_l_environnement():
    src = (RACINE / "tools" / "forge_wolfram.py").read_text(encoding="utf-8")
    assert "os.environ" not in src and "getenv" not in src
