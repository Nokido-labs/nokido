# -*- coding: utf-8 -*-
"""NR audit externe v0.21.0 (Z.ai, 2026-11-13) : deux textes qui mentaient.

1. app/forge_secrets.py : le message « secret introuvable » invitait a poser la cle dans
   Nokido.env, alors que la doctrine dit que le .env n'est pas une source de secrets
   (decision owner du 13/11 : message corrige tout de suite, fermeture apres mesure).
2. tools/nokido_hub.py : la page d'accueil du hub pointait vers /admin/providers, route
   retiree du hub ; la page des fournisseurs vit sur le web hub (/providers).
"""
import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _texte(rel: str) -> str:
    return (RACINE / rel).read_text(encoding="utf-8")


def test_le_message_d_erreur_n_invite_plus_a_poser_un_secret_dans_le_env():
    source = _texte("app/forge_secrets.py")
    assert "Ou dans Nokido.env" not in source
    assert "Nokido.env ne reçoit pas de secret" in source


def test_la_page_d_accueil_du_hub_ne_pointe_plus_vers_la_route_retiree():
    source = _texte("tools/nokido_hub.py")
    assert 'href="/admin/providers"' not in source
    assert ":7400/providers" in source


def test_la_page_d_accueil_porte_une_ANCRE_vers_les_fournisseurs_sur_l_hote_du_hub():
    """Owner 09/12 : verifier l'ANCRE elle-meme, pas une sous-chaine. Le lien vise le poste de commande
    :7400/providers sur le MEME nom d'hote que le hub : ancre sur la boucle locale, que le script de la page
    reecrit vers location.hostname (meme convention que le lien Portail ; firewall : pas de onclick)."""
    from html.parser import HTMLParser

    source = _texte("tools/nokido_hub.py")
    ancres = []

    class _P(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag == "a":
                ancres.append(dict(attrs))

    _P().feed(source)
    cibles = [a for a in ancres if (a.get("href") or "").endswith(":7400/providers")]
    assert len(cibles) == 1, cibles
    a = cibles[0]
    m = re.search(r"""querySelectorAll\('a\[href\^="(http://[^"]+:)"\]'\)\)a\.href=a\.href\.replace\('([^']+)',"""
                  r"""location\.hostname\)""", source)
    assert m, "le script de reecriture d'hote a disparu : le lien resterait sur la boucle locale"
    prefixe, ancien = m.group(1), m.group(2)
    assert a["href"].startswith(prefixe), (a, prefixe)
    assert a["href"].replace(ancien, "hub.lan") == "http://hub.lan:7400/providers"
    assert a.get("rel") == "noopener" and a.get("target") == "_blank", a
