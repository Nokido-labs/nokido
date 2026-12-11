#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""forge_claude_otel.py : cout reel (jetons) des surfaces Claude Code, par OpenTelemetry.

`claude` emet lui-meme les spans `claude_code.llm_request` ; ici seulement le REGLAGE de l'export vers le
collecteur existant (OpenObserve :5080, aucun second collecteur) et l'AGREGAT surface x modele x jour UTC.
Compteurs seuls : liste blanche d'attributs, contenus coupes a la source. Aucun span ou source muette =
ILLISIBLE, jamais 0. NR tests/nr/test_cout_reel_otel_claude_code_nr.py.

Doc : code.claude.com/docs/en/monitoring-usage.md. `input_tokens` du span EXCLUT le cache ;
`gen_ai.usage.input_tokens` (convention GenAI) l'INCLUT.
"""
from __future__ import annotations

import base64
import calendar
import json
import logging
import os
import time
import urllib.request

logger = logging.getLogger("forge_claude_otel")

MESURE, ILLISIBLE = "MESURE", "ILLISIBLE"
SPAN = "claude_code.llm_request"
_OO_EMAIL = "root@nokido.local"
_TAILLE_MAX = 10000
#: interrupteurs de contenu de Claude Code, tous poses a "0"
VARS_CONTENU = ("OTEL_LOG_USER_PROMPTS", "OTEL_LOG_ASSISTANT_RESPONSES", "OTEL_LOG_TOOL_DETAILS",
                "OTEL_LOG_TOOL_CONTENT", "OTEL_LOG_RAW_API_BODIES")


def _base_oo() -> str:
    return os.environ.get("LAFORGE_OO_URL", "http://127.0.0.1:5080/api/default").rstrip("/")


def _secret() -> str | None:
    try:
        from nokido_agent.app.forge_secrets import get_secret

        return get_secret("OPENOBSERVE_ROOT_PASSWORD") or None
    except Exception:  # noqa: BLE001 - coffre illisible : pas d'export, mesure ILLISIBLE
        logger.debug("secret OpenObserve illisible", exc_info=True)
        return None


def _basic(secret: str) -> str:
    return "Basic " + base64.b64encode(("%s:%s" % (_OO_EMAIL, secret)).encode()).decode("ascii")


def collecteur_present() -> bool:
    """Sonde TCP courte (celle de forge_otel_export) : collecteur eteint = on n'active pas l'export."""
    from nokido_agent.tools.forge_otel_export import _collector_present

    return _collector_present(_base_oo())


def env_telemetrie(surface: str, secret: str | None) -> dict:
    """Variables a poser dans le SEUL processus enfant `claude`. Sans secret : {} (rien n'est active).

    L'en-tete d'authentification ne vit que dans l'environnement de l'enfant, jamais sur disque."""
    if not secret:
        return {}
    env = {
        "CLAUDE_CODE_ENABLE_TELEMETRY": "1",
        "CLAUDE_CODE_ENHANCED_TELEMETRY_BETA": "1",
        "OTEL_TRACES_EXPORTER": "otlp",
        "OTEL_METRICS_EXPORTER": "none",
        "OTEL_LOGS_EXPORTER": "none",
        "OTEL_EXPORTER_OTLP_TRACES_PROTOCOL": "http/protobuf",
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT": _base_oo() + "/v1/traces",
        "OTEL_EXPORTER_OTLP_TRACES_HEADERS": "Authorization=" + _basic(secret),
        "OTEL_RESOURCE_ATTRIBUTES": "nokido.surface=%s" % surface,
    }
    env.update({k: "0" for k in VARS_CONTENU})
    return env


def _premier(span: dict, *noms):
    for n in noms:
        v = span.get(n)
        if v not in (None, ""):
            return v
    return None


def _entier(span: dict, *noms):
    try:
        return int(float(_premier(span, *noms)))
    except (TypeError, ValueError):  # muet-ok : None = attribut illisible, le span est compte comme tel
        return None


def _jetons(span: dict):
    """(entree_hors_cache, cache_lecture, cache_creation, sortie) ou None si un compteur manque."""
    lu = _entier(span, "cache_read_tokens", "gen_ai_usage_cache_read_input_tokens")
    cree = _entier(span, "cache_creation_tokens", "gen_ai_usage_cache_write_input_tokens",
                   "gen_ai_usage_cache_creation_input_tokens")
    sortie = _entier(span, "output_tokens", "gen_ai_usage_output_tokens")
    if lu is None or cree is None or sortie is None:
        return None
    hors = _entier(span, "input_tokens")
    if hors is None:
        total = _entier(span, "gen_ai_usage_input_tokens")
        if total is None or total < lu + cree:
            return None
        hors = total - lu - cree
    return hors, lu, cree, sortie


def agreger_spans(spans) -> dict:
    """Agregat surface x modele x jour UTC. `spans` : dicts aplatis (noms OpenObserve) ; None = source muette."""
    if spans is None:
        return {"etat": ILLISIBLE, "raison": "source des spans illisible"}
    lignes: dict = {}
    illisibles = 0
    for s in spans:
        modele = _premier(s, "gen_ai_response_model", "gen_ai_request_model", "model")
        jetons = _jetons(s)
        ts = _entier(s, "_timestamp")
        if modele is None or jetons is None or ts is None:
            illisibles += 1
            continue
        surface = str(_premier(s, "nokido_surface", "service_nokido_surface") or "inconnue")
        jour = time.strftime("%Y-%m-%d", time.gmtime(ts / 1e6))
        l = lignes.setdefault((surface, str(modele), jour), {
            "surface": surface, "modele": str(modele), "jour_utc": jour, "appels": 0, "entree_totale": 0,
            "entree_hors_cache": 0, "cache_lecture": 0, "cache_creation": 0, "sortie": 0})
        hors, lu, cree, sortie = jetons
        l["appels"] += 1
        l["entree_totale"] += hors + lu + cree
        l["entree_hors_cache"] += hors
        l["cache_lecture"] += lu
        l["cache_creation"] += cree
        l["sortie"] += sortie
    if not lignes:
        return {"etat": ILLISIBLE, "spans_illisibles": illisibles,
                "raison": "aucun span exploitable" if illisibles else "aucun span recu"}
    return {"etat": MESURE, "source": "otel:%s" % SPAN, "spans_illisibles": illisibles, "complet": not illisibles,
            "lignes": [lignes[k] for k in sorted(lignes)]}


_DEFAUT = object()


def mesurer_jour(jour: str | None = None, secret=_DEFAUT, ouvrir=None, timeout_s: float = 3.0) -> dict:
    """Agregat du jour UTC lu dans OpenObserve (flux de traces `default`). Bloquant : jamais dans la boucle.

    Panne, refus ou reponse TRONQUEE = ILLISIBLE (un total partiel n'est pas un total)."""
    jour = jour or time.strftime("%Y-%m-%d", time.gmtime())
    secret = _secret() if secret is _DEFAUT else secret
    if not secret:
        return {"etat": ILLISIBLE, "jour_utc": jour, "raison": "secret OpenObserve absent"}
    debut = calendar.timegm(time.strptime(jour, "%Y-%m-%d"))
    corps = json.dumps({"query": {
        "sql": "SELECT * FROM \"default\" WHERE operation_name = '%s'" % SPAN,
        "start_time": debut * 1_000_000, "end_time": (debut + 86400) * 1_000_000 - 1,
        "from": 0, "size": _TAILLE_MAX}}).encode()
    req = urllib.request.Request(_base_oo() + "/_search?type=traces", data=corps, method="POST",
                                 headers={"Authorization": _basic(secret), "Content-Type": "application/json"})
    try:
        with (ouvrir or urllib.request.urlopen)(req, timeout=timeout_s) as r:
            data = json.loads(r.read() or b"{}")
        hits = data["hits"]
        total = int(data.get("total") or len(hits))
    except Exception as e:  # noqa: BLE001 - OO eteint, refus, delai : ILLISIBLE, cause dite
        return {"etat": ILLISIBLE, "jour_utc": jour, "raison": "OpenObserve illisible (%s)" % type(e).__name__}
    if total > len(hits) or len(hits) >= _TAILLE_MAX:
        return {"etat": ILLISIBLE, "jour_utc": jour, "raison": "reponse tronquee (%d spans lus)" % len(hits)}
    return {**agreger_spans(hits), "jour_utc": jour}


def main(argv: list[str]) -> int:
    """`--emit-headers` : sortie attendue par `otelHeadersHelper` (surfaces owner). Sinon : agregat [jour UTC]."""
    if "--emit-headers" in argv:
        secret = _secret()
        if not secret:
            print("secret OpenObserve absent du coffre", file=__import__("sys").stderr)
            return 1
        print(json.dumps({"Authorization": _basic(secret)}))
        return 0
    print(json.dumps(mesurer_jour(argv[0] if argv else None), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    raise SystemExit(main(sys.argv[1:]))
