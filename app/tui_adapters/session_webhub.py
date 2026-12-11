"""Session du web hub :7400 pour les clients locaux non navigateurs (TUI).

Un jeton de session court, obtenu par POST /auth/login avec le jeton d'admission lu au coffre, garde en memoire
jusqu'a son expiration (moins une marge). Revue du 13/11 : depuis la liste fermee, le middleware n'accepte qu'une
session VERIFIEE. L'adaptateur d'evenements envoyait le jeton d'admission brut en Bearer (401, panneau vide sans le
dire) et le verrou OPSEC du TUI (Ctrl+L) n'envoyait rien (401). Un refus se DIT : `derniere_raison`, journal.
Une connexion refusee n'est pas retentee avant _ATTENTE_APRES_ECHEC_S : /auth/login est limite a 5 essais par
minute et par IP, partages avec les autres outils locaux.
"""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)

WEBHUB = "http://127.0.0.1:7400"
_MARGE_S = 30
_ATTENTE_APRES_ECHEC_S = 60
_cache = {"jeton": None, "expire": 0.0, "pas_avant": 0.0}
derniere_raison = ""


def _jeton_admission():
    """Jeton d'admission du web hub, lu au coffre (jamais dans un fichier .env, jamais journalise)."""
    for nom in ("forge_secrets", "app.forge_secrets", "nokido_agent.app.forge_secrets"):
        try:
            module = __import__(nom, fromlist=["get_secret"])
        except Exception:  # muet-ok : module absent sous ce nom, on essaie le suivant
            continue
        try:
            return module.get_secret("LAFORGE_ADMIN_TOKEN") or None
        except Exception as exc:  # noqa: BLE001 - coffre illisible : dit par l'appelant, jamais une valeur
            logger.debug("[tui] coffre illisible (%s)", type(exc).__name__)
            return None
    return None


def _dire(raison: str) -> None:
    """Retient la raison et la journalise UNE fois tant qu'elle ne change pas (pas de rafale dans le journal)."""
    global derniere_raison
    if raison != derniere_raison:
        logger.warning("[tui] session web hub : %s", raison)
    derniere_raison = raison


def _reussite() -> None:
    """Session ouverte : la raison d'echec precedente ne vaut plus (rien a journaliser)."""
    global derniere_raison
    derniere_raison = ""


def oublier() -> None:
    """Oublie la session (un 401 ou un 403 du web hub la rend caduque)."""
    _cache.update(jeton=None, expire=0.0)


def jeton_session(base: str = WEBHUB, maintenant=time.time, ouvrir=urllib.request.urlopen):
    """Jeton de session du web hub, ou None ; la raison d'un echec est dans `derniere_raison`."""
    t = maintenant()
    if _cache["jeton"] and t < _cache["expire"] - _MARGE_S:
        return _cache["jeton"]
    if t < _cache["pas_avant"]:
        return None  # echec recent : pas de nouvelle tentative, derniere_raison le dit deja
    admission = _jeton_admission()
    if not admission:
        _cache["pas_avant"] = t + _ATTENTE_APRES_ECHEC_S
        _dire("aucun jeton d'admission lisible au coffre")
        return None
    corps = urllib.parse.urlencode({"admin_token": admission, "redirect_to": "/"}).encode()
    requete = urllib.request.Request(base + "/auth/login", data=corps, method="POST",
                                     headers={"Accept": "application/json",
                                              "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with ouvrir(requete, timeout=4) as reponse:
            donnees = json.loads(reponse.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        _cache["pas_avant"] = t + _ATTENTE_APRES_ECHEC_S
        _dire("connexion refusee par le web hub (HTTP %s)" % exc.code)
        return None
    except Exception as exc:  # noqa: BLE001 - injoignable ou reponse illisible : dit
        _cache["pas_avant"] = t + _ATTENTE_APRES_ECHEC_S
        _dire("web hub injoignable ou reponse illisible (%s)" % type(exc).__name__)
        return None
    jeton = (donnees or {}).get("token") if isinstance(donnees, dict) else None
    if not jeton:
        _cache["pas_avant"] = t + _ATTENTE_APRES_ECHEC_S
        _dire("reponse de connexion sans jeton")
        return None
    try:
        duree = float(donnees.get("expires_in") or 300)
    except (TypeError, ValueError):
        duree = 300.0
    _cache.update(jeton=jeton, expire=t + duree, pas_avant=0.0)
    _reussite()
    return jeton


def entetes(base: str = WEBHUB):
    """En-tetes d'authentification d'une requete au web hub, ou None si aucune session n'a pu s'ouvrir."""
    jeton = jeton_session(base)
    return {"Authorization": "Bearer " + jeton} if jeton else None
