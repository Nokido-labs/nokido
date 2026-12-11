"""Adapter Events — tail EventBus via web_hub :7400/api/events/history."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

logger = logging.getLogger(__name__)

WEBHUB = "http://127.0.0.1:7400"


# Revue du 13/11 : l'adaptateur envoyait le jeton d'ADMISSION brut en Bearer ; le middleware n'accepte qu'une
# session verifiee -> 401, et le panneau restait vide sans le dire. La session vient de session_webhub
# (POST /auth/login) ; un refus se dit.
from . import session_webhub  # noqa: E402


def _get(url: str, timeout: float):
    """GET authentifie par la session du web hub : (donnees, None) ou (None, raison)."""
    auth = session_webhub.entetes()
    if not auth:
        return None, "session web hub impossible : " + session_webhub.derniere_raison
    req = urllib.request.Request(url, headers=auth)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read()), None
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            session_webhub.oublier()
        return None, "refus du web hub (HTTP %s)" % e.code
    except Exception as e:  # noqa: BLE001 - injoignable ou reponse illisible : dit, pas tu
        return None, "web hub injoignable ou reponse illisible (%s)" % type(e).__name__


def fetch_events(topics: str = "*", limit: int = 30, since: Optional[str] = None, timeout: float = 4.0) -> list[dict]:
    """GET /api/events/history?topics=...&limit=N&since=ISO."""
    params = {"topics": topics, "limit": str(max(1, min(int(limit), 1000)))}
    if since:
        params["since"] = since
    url = f"{WEBHUB}/api/events/history?{urllib.parse.urlencode(params)}"
    data, raison = _get(url, timeout)
    if raison:
        logger.info("[tui] evenements non lus : %s", raison)
        return []
    return data if isinstance(data, list) else []


def event_stats(timeout: float = 4.0) -> dict:
    """GET /api/events/stats — totaux + by_prefix + by_agent."""
    data, raison = _get(f"{WEBHUB}/api/events/stats", timeout)
    if raison:
        logger.info("[tui] statistiques d'evenements non lues : %s", raison)
        return {}
    return data if isinstance(data, dict) else {}
