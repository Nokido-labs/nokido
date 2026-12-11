"""NR : l'URL de retour OAuth encode `code` et `state` (RFC 6749 4.1.2) et preserve la requete existante.

Mesure 17/11 : `accorder` recopiait `state` brut dans l'URL (« &state=%s ») ; un etat contenant +, /, =, &
ou un espace arrivait altere au client -- et ChatGPT affichait « Donnees de rappel OAuth manquantes ».
(Le lien entre les deux n'est pas prouve ; l'encodage, lui, est requis par la RFC.)
"""

from urllib.parse import parse_qs, urlsplit

from nokido_agent.tools.forge_bridge_oauth import emetteur_annonce, url_de_retour


def _q(url):
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


def test_state_avec_caracteres_reserves_relu_a_l_identique():
    etat = "a+b/c=d&e f"
    url = url_de_retour("https://chatgpt.com/connector/oauth/X", "CODE_1", etat)
    assert _q(url) == {"code": "CODE_1", "state": etat, "iss": emetteur_annonce()}


def test_sans_state_pas_de_parametre_vide():
    url = url_de_retour("https://chatgpt.com/connector/oauth/X", "CODE_1", None)
    assert _q(url) == {"code": "CODE_1", "iss": emetteur_annonce()}
    assert "state" not in url


def test_requete_existante_preservee():
    url = url_de_retour("https://exemple.test/cb?x=1", "C", "s")
    assert _q(url) == {"x": "1", "code": "C", "state": "s", "iss": emetteur_annonce()}
