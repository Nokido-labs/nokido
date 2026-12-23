# -*- coding: utf-8 -*-
"""NR - /api/opsec/set accepte la session verifiee, pas seulement le jeton admin (decision owner du 13/11).

Revue du 13/11 (lot webhub_serveur_1) : depuis la liste fermee, la route exige une session, mais le gestionnaire ne
tenait pour authentifie que le jeton admin brut. L'owner connecte a distance recevait un 401 sans issue (la page
lui proposait de se connecter, deja connecte) ; en local son geste etait journalise « loopback_anonyme ».
Patron repris des decisions ACP : jeton admin, sinon session verifiee si l'authentification est active.
"""
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

AUTH = pytest.importorskip("app.web_hub.auth", reason="webhub non importable")


class _Cfg:
    def __init__(self, enabled):
        self.enabled = enabled


@pytest.fixture
def doublures(monkeypatch):
    monkeypatch.setattr(AUTH, "admin_token_ok", lambda cfg, j: j == "jeton-admin")
    monkeypatch.setattr(AUTH, "verify_token", lambda cfg, j: {"sub": "owner"} if j == "session-ok" else None)


@pytest.mark.parametrize("enabled, jeton, attendu", [
    (True, "", False),
    (True, None, False),
    (True, "jeton-admin", True),
    (True, "session-ok", True),
    (True, "session-forgee", False),
    (False, "session-ok", False),       # authentification coupee : une « session » ne prouve rien
    (False, "jeton-admin", True),
])
def test_jeton_ou_session_valide(doublures, enabled, jeton, attendu):
    assert AUTH.jeton_ou_session_valide(_Cfg(enabled), jeton) is attendu


def test_le_gestionnaire_opsec_utilise_la_regle():
    import re

    # Source lu dans le fichier, sans importer l'application (meme parti que test_webhub_auth_asgi_pur_nr).
    texte = (RACINE / "app" / "web_hub" / "app.py").read_text(encoding="utf-8")
    # Le controle a migre dans `_resoudre_identite_opsec` (partage par /api/opsec/set et /lock) et son message est
    # devenu « ...pour modifier l'etat opsec » ; l'appel est multi-ligne (CI 681179b23 du 20/12).
    debut = texte.index("Token admin requis pour modifier l'etat opsec")
    zone = texte[max(0, debut - 900):debut]
    assert re.search(r"jeton_ou_session_valide\(\s*AUTH_CFG", zone), "la regle session-ou-jeton n'est plus appliquee"
    assert "bool(admin_token_ok(AUTH_CFG" not in zone, "le jeton admin seul ne doit plus etre la seule preuve"
    i_set = texte.index("async def opsec_set_api")
    assert "_resoudre_identite_opsec(request)" in texte[i_set:i_set + 3000], "/api/opsec/set ne passe plus par la regle"
