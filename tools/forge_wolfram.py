"""Requete Wolfram Alpha LLM API gouvernee (savoir mathematique et scientifique pour les agents de Nokido).

__FORGE_COLOR__ = "metabolisme/savoir externe : requete Wolfram Alpha LLM API, cle au coffre, pare-feu avant egress"

Pourquoi ce module (owner 28/11 « il faut relier a du savoir mathematique », choix « outil hub natif ») : aucune
integration Wolfram n'existait (introspect + forge_retrieval_sweep 28/11 : rien hors veille). Le serveur MCP retenu
(bgreene2/wolfram-alpha-mcp-server, sans licence) ne fait qu'UN appel HTTP ; il lisait la cle en variable
d'environnement, n'avait aucun delai et renvoyait `str(e)` -- l'URL, donc l'appid, partait vers le LLM. Repris ici :
cle au coffre (forge_secrets.get_secret), SemanticFirewall.pre_flight AVANT tout egress puis post_flight, delai
toujours passe, appid caviarde dans toute erreur. NR : tests/nr/test_forge_wolfram_nr.py.

  run action=trusted_script path=tools/forge_wolfram.py script_args="<question>" network=true
"""
from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

URL_LLM_API = "https://www.wolframalpha.com/api/v1/llm-api"
NOM_SECRET = "WOLFRAM_APP_ID"
DELAI_S = 30


def _ouvrir_http(url: str, timeout: float) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "nokido-wolfram/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _secret_coffre(nom: str):
    from nokido_agent.app.forge_secrets import get_secret
    return get_secret(nom)


def _pare_feu_defaut():
    from nokido_agent.app.forge_semantic_firewall import get_firewall
    return get_firewall()


def _caviarder(texte: str, appid: str) -> str:
    t = str(texte or "")
    if appid:
        for forme in {appid, urllib.parse.quote(appid), urllib.parse.quote_plus(appid)}:
            t = t.replace(forme, "[CAVIARDE]")
    return t


def interroger(question: str, *, timeout: float = DELAI_S, _ouvrir=None, _secret=None, _pare_feu=None) -> dict:
    """{ok, texte, raison} : pre_flight -> cle au coffre -> GET llm-api (delai) -> post_flight. Jamais d'appid rendu."""
    garde = _pare_feu or _pare_feu_defaut()
    pf = garde.pre_flight(str(question or ""), ring=1, provider="wolfram")
    if not getattr(pf, "ok", False) or not str(getattr(pf, "safe_task", "") or "").strip():
        return {"ok": False, "texte": "", "raison": "REFUS pre_flight : %s" % (getattr(pf, "reason", "") or "vide")}
    appid = (_secret or _secret_coffre)(NOM_SECRET)
    if not appid:
        return {"ok": False, "texte": "", "raison": "%s absent du coffre (ILLISIBLE, aucun appel)" % NOM_SECRET}
    url = URL_LLM_API + "?" + urllib.parse.urlencode({"input": pf.safe_task, "appid": appid})
    try:
        brut = (_ouvrir or _ouvrir_http)(url, timeout=timeout)
    except Exception as e:  # noqa: BLE001 -- toute erreur est rendue NOMMEE et caviardee, jamais avalee
        return {"ok": False, "texte": "", "raison": _caviarder("%s: %s" % (type(e).__name__, e), appid)}
    post = garde.post_flight(str(brut or ""), task=pf.safe_task)
    if not getattr(post, "ok", True):
        return {"ok": False, "texte": "", "raison": "REFUS post_flight : %s" % getattr(post, "reason", "")}
    return {"ok": True, "texte": _caviarder(getattr(post, "response", "") or str(brut or ""), appid), "raison": ""}


def main(argv=None) -> int:
    question = " ".join(sys.argv[1:] if argv is None else argv).strip()
    if not question:
        print('usage : forge_wolfram.py "<question>"')
        return 2
    r = interroger(question)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
