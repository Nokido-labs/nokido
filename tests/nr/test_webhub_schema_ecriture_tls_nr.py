# -*- coding: utf-8 -*-
"""NR - schema attendu des ecritures : une regle unique, terminateur TLS et acces local direct (revue du 13/11).

La regle LAFORGE_WEBHUB_TLS ne jouait que dans AuthMiddleware : la page ACP calculait l'origine avec le schema
recu (http) et refusait en 403 chaque decision de permission derriere un terminateur TLS. Et le middleware forcait
https meme pour un acces DIRECT en boucle locale, refusant connexion et ecritures en http://127.0.0.1:7400.
"""
import sys
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

AUTH = pytest.importorskip("app.web_hub.auth", reason="webhub non importable")
ACP = pytest.importorskip("app.web_hub.acp_views", reason="webhub non importable")


@pytest.mark.parametrize("tls, hote, attendu", [
    (None, "hub.exemple", "http"),
    ("0", "hub.exemple", "http"),
    ("1", "hub.exemple", "https"),
    ("1", "hub.exemple:8443", "https"),
    ("on", "machine.tailnet.ts.net", "https"),
    ("1", "127.0.0.1:7400", "http"),
    ("1", "localhost:7400", "http"),
    ("1", "[::1]:7400", "http"),
    ("1", "::1", "http"),
])
def test_schema_ecriture(monkeypatch, tls, hote, attendu):
    if tls is None:
        monkeypatch.delenv("LAFORGE_WEBHUB_TLS", raising=False)
    else:
        monkeypatch.setenv("LAFORGE_WEBHUB_TLS", tls)
    assert AUTH.schema_ecriture("http", hote) == attendu


def _requete(netloc, origine):
    return types.SimpleNamespace(method="POST", headers={"origin": origine, "host": netloc},
                                 url=types.SimpleNamespace(scheme="http", netloc=netloc))


def test_acp_suit_la_regle_derriere_un_terminateur(monkeypatch):
    monkeypatch.setenv("LAFORGE_WEBHUB_TLS", "1")
    assert ACP._meme_origine(_requete("hub.exemple", "https://hub.exemple"))
    assert not ACP._meme_origine(_requete("hub.exemple", "http://hub.exemple"))
    assert not ACP._meme_origine(_requete("hub.exemple", "https://ailleurs.exemple"))


def test_acp_acces_local_direct_admis(monkeypatch):
    monkeypatch.setenv("LAFORGE_WEBHUB_TLS", "1")
    assert ACP._meme_origine(_requete("127.0.0.1:7400", "http://127.0.0.1:7400"))


def test_le_middleware_utilise_la_regle_unique():
    # Source lu dans le fichier, sans importer l'application (meme parti que test_webhub_auth_asgi_pur_nr).
    texte = (RACINE / "app" / "web_hub" / "app.py").read_text(encoding="utf-8")
    debut = texte.index("class AuthMiddleware")
    fin = texte.find("\nclass ", debut + 1)
    source = texte[debut:fin if fin > 0 else len(texte)]
    assert "schema_ecriture(" in source
    assert "LAFORGE_WEBHUB_TLS" not in source, "la regle TLS ne doit vivre qu'a un endroit (auth.schema_ecriture)"
