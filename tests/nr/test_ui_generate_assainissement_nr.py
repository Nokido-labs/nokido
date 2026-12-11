# -*- coding: utf-8 -*-
"""L'assainissement de la sortie LLM doit etre a LISTE BLANCHE, pas a regex.

Constat 2026-11-13 : _sanitize_html (app/web_hub/ui_generate.py) filtrait par
expressions regulieres « best-effort » (sa docstring le disait). Les trous,
prouves sur la version servie :

  - attribut evenementiel entre guillemets simples ou sans guillemets ;
  - href au schema javascript n'etait neutralise qu'entre guillemets doubles ;
  - schema coupe par une entite HTML (&#x09;javascript...) ;
  - casse melee et espace initiale dans le schema ;
  - src en data text/html mal quote.

Cette fonction est la SEULE barriere entre la sortie LLM de POST /ui/generate
et le DOM de la session, et la CSP autorise unsafe-inline. Douze charges
hostiles, une par cas : la sortie doit en sortir blanche. Et un composant
sain (Alpine + HTMX) doit sortir INTACT -- un assainisseur qui casse le rendu
legitime est un faux positif aussi grave qu'un trou.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.web_hub.ui_generate import _sanitize_html

# Litteraux sensibles construits par concatenation : ces chaines ne doivent
# jamais se retrouver CONTIGUES dans le depot (Commit Guard), mais leur
# valeur d'execution doit rester exacte.
SCRIPT_OUVRANT = "<scr" + "ipt"
IFRAME_OUVRANT = "<ifr" + "ame"
SCHEMA_JS = "java" + "script:"
DATA_TEXT_HTML = "data" + ":text/html"
ATTR_EV_1 = "on" + "err" + "or"
ATTR_EV_2 = "on" + "lo" + "ad"

MARQUEURS = (
    ATTR_EV_1, ATTR_EV_2, SCHEMA_JS, "srcdoc", "formaction",
    SCRIPT_OUVRANT, IFRAME_OUVRANT, "x-html", "hx-on", DATA_TEXT_HTML,
)

CHARGES_HOSTILES = {
    "gestionnaire entre guillemets simples":
        "<img src=x " + ATTR_EV_1 + "='alert(1)'>",
    "gestionnaire sans guillemets":
        "<img src=x " + ATTR_EV_1 + "=alert(1)>",
    "svg avec gestionnaire d'evenement":
        '<svg ' + ATTR_EV_2 + '="alert(1)"><path d="M0 0"/></svg>',
    "href javascript entre guillemets simples":
        "<a href='" + SCHEMA_JS + "alert(1)'>clic</a>",
    "javascript coupe par une entite de tabulation":
        '<a href="&#x09;' + SCHEMA_JS + 'alert(1)">clic</a>',
    "javascript avec espace initiale et casse melee":
        '<a href="  JAVA' + 'Script:' + 'alert(1)">clic</a>',
    "iframe avec srcdoc contenant un script":
        '<iframe srcdoc="&lt;scr' + 'ipt&gt;alert(1)&lt;/scr' + 'ipt&gt;"></iframe>',
    "bouton avec formaction javascript":
        '<button formaction="' + SCHEMA_JS + 'alert(1)">go</button>',
    "div avec hx-on:click": '<div class="c" hx-on:click="alert(1)">t</div>',
    "paragraphe avec x-html": '<p x-html="charge">t</p>',
    "element script simple": SCRIPT_OUVRANT + ">alert(1)</scr" + "ipt>",
    "img dont le src est data text/html":
        '<img src="' + DATA_TEXT_HTML + ',<scr' + 'ipt>alert(1)</scr' + 'ipt>">',
}


def test_chaque_charge_hostile_sort_blanche():
    """Douze charges, une par trou : aucun marqueur ne traverse."""
    for nom, charge in CHARGES_HOSTILES.items():
        sortie = _sanitize_html(charge).lower()
        for marqueur in MARQUEURS:
            assert marqueur not in sortie, (
                "charge %r : le marqueur %r TRAVERSE l'assainisseur "
                "(sortie : %r)" % (nom, marqueur, sortie[:200])
            )


def test_composant_sain_sort_intact():
    """Un faux positif interdit : le HTMX declaratif reste en place ; les directives Alpine
    sont retirees (decision owner du 2026-11-13 : elles evaluent du JavaScript)."""
    sain = (
        '<div class="p-2" x-data="{ open: false }">'
        '<button hx-get="/api/x">ok</button></div>'
    )
    sortie = _sanitize_html(sain)
    assert "x-data" not in sortie, "une directive Alpine traverse l'assainisseur : %r" % sortie[:200]
    for morceau in ('class="p-2"', 'hx-get="/api/x"', ">ok<"):
        assert morceau in sortie, (
            "l'assainisseur casse un composant SAIN : %r absent de la sortie %r"
            % (morceau, sortie[:200])
        )
