"""
app/web_hub/ - Hub FastAPI unifie Nokido.

Point d entree web unique (port 7400) qui :
- Sert le dashboard + navigation
- Proxy /recon/* vers recon_silo (port 7410)
- Proxy /graph/* vers forge_graph_explorer (port 7420)
- Heberge /ctf/* (nouvelle interface)
- Heberge /tui/* (websocket bridge xterm.js)

Plan valide par audit Gemini 2026-04-18 (sandbox/gemini_hub_web_advice.md).
"""

__version__ = "0.1.0"

# Ports par defaut (overridables via env)
import os

HUB_PORT = int(os.environ.get("LAFORGE_HUB_PORT", "7400"))
RECON_PORT = int(os.environ.get("LAFORGE_RECON_PORT", "7410"))
GRAPH_PORT = int(os.environ.get("LAFORGE_GRAPH_PORT", "7420"))
CTF_PORT = int(os.environ.get("LAFORGE_CTF_PORT", "7430"))
TUI_PORT = int(os.environ.get("LAFORGE_TUI_PORT", "7440"))

import logging as _logging
import uuid as _uuid

_logger_erreur = _logging.getLogger("app.web_hub")


def erreur_publique(exc, message="Erreur interne") -> str:
    eid = _uuid.uuid4().hex[:8]
    _logger_erreur.warning("%s [ref=%s]: %s", message, eid, exc, exc_info=True)
    return f"{message} (ref {eid})"


def pour_journal(valeur, limite: int = 200) -> str:
    """Valeur venue du client, rendue sure pour une ligne de journal (audit CF19C F-8e365bb42d).

    CR, LF et tout caractere non imprimable deviennent une sequence echappee visible : une
    entree ne peut pas forger une ligne de journal. Tronque a `limite` caracteres.
    """
    texte = str(valeur)[:limite]
    return "".join(c if c.isprintable() else "\\x%02x" % ord(c) if ord(c) < 256 else "\\u%04x" % ord(c)
                   for c in texte)


def url_http_sure(url):
    """URL rendue en lien seulement si son schema est http ou https avec un hote (audit CF19C F-bdf1c8d938).

    Toute autre valeur (schema actif, relatif au protocole, vide, non textuelle) rend None : l'appelant
    affiche alors le texte sans lien.
    """
    if not isinstance(url, str):
        return None
    from urllib.parse import urlsplit

    propre = url.strip()
    try:
        parts = urlsplit(propre)
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        return None
    return propre
