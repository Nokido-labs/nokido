"""NR lot B Clients OAuth : verification du CONTENU des fichiers interface (HTML + JS).

Aucune assertion ne porte sur une constante du test : tout est lu depuis
app/web_hub/static/clients_oauth.html et clients_oauth.js.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(120)

RACINE = Path(__file__).resolve().parents[2]
HTML = (RACINE / "app" / "web_hub" / "static" / "clients_oauth.html").read_text(encoding="utf-8")
JS = (RACINE / "app" / "web_hub" / "static" / "clients_oauth.js").read_text(encoding="utf-8")

# Puits interdits dans le JS (XSS / exécution de chaîne / secrets persistants).
PUITS_INTERDITS = (
    "innerHTML", "outerHTML", "insertAdjacentHTML", "document.write",
    "eval(", "new Function", "setTimeout(", "localStorage",
)


def _sans_commentaires_js(texte):
    """Retire /* ... */ et // ... (le JS de la page ne contient aucune URL a double barre)."""
    texte = re.sub(r"/\*.*?\*/", "", texte, flags=re.DOTALL)
    return re.sub(r"(?m)//.*$", "", texte)


def _sans_commentaires_html(texte):
    return re.sub(r"<!--.*?-->", "", texte, flags=re.DOTALL)


JS_CODE = _sans_commentaires_js(JS)
HTML_CODE = _sans_commentaires_html(HTML)


def _urls_chaines(texte):
    """Toutes les chaines de chemin/URL apparentes dans le texte (guillemets simples/doubles)."""
    return re.findall(r'["\']([^"\']+)["\']', texte)


def test_html_sans_script_en_ligne():
    # Le HTML ne doit contenir qu'un seul <script src="..."> sans code entre les balises.
    scripts = re.findall(r'<script\b[^>]*>(.*?)</script>', HTML_CODE, flags=re.DOTALL | re.IGNORECASE)
    en_ligne = [s for s in scripts if s.strip()]
    assert en_ligne == [], "aucun <script> avec code en ligne dans le HTML : %r" % en_ligne
    assert not re.search(r'\son[a-z]+\s*=', HTML_CODE, flags=re.IGNORECASE), "gestionnaire d'evenement en ligne"
    # Chaque balise script doit avoir un src externe (ici /static/clients_oauth.js).
    srcs = re.findall(r'<script\b[^>]*\bsrc=["\']([^"\']+)["\']', HTML, flags=re.IGNORECASE)
    assert srcs == ["/static/clients_oauth.js"], srcs


def test_js_sans_puits_interdits():
    # Sur le CODE (commentaires retires) : le commentaire d'en-tete qui enumere les puits interdits n'en est pas un.
    for puits in PUITS_INTERDITS:
        assert puits not in JS_CODE, "puits interdit present dans le JS : %s" % puits


def test_html_reference_laforge_tokens_css():
    assert 'laforge-tokens.css' in HTML
    assert re.search(r'<link\b[^>]*\bhref=["\'][^"\']*laforge-tokens\.css["\']', HTML, flags=re.IGNORECASE)


def test_seules_urls_admises():
    # URL REELLEMENT chargees ou appelees : attributs href/src/action du HTML et chaines du code JS.
    # Un `placeholder` (texte d'aide d'un champ) n'est pas une URL chargee.
    urls = re.findall(r'\b(?:href|src|action)\s*=\s*["\']([^"\']+)["\']', HTML_CODE, flags=re.IGNORECASE) \
        + _urls_chaines(JS_CODE)
    admises = ("/admin/clients", "/static/")
    for u in urls:
        if u.startswith("http") or u.startswith("//"):
            raise AssertionError("URL externe/interdite : %r" % u)
        if u.startswith("/") and not u.startswith(admises):
            raise AssertionError("chemin non admis : %r" % u)


def test_api_unique_et_fetch_unique():
    assert JS.count("function api(") == 1, "une seule fonction api() attendue"
    assert JS.count("fetch(") == 1, "fetch n'est appele que par api()"


def test_presence_inconnu_absence_never_date():
    # "INCONNU" est present (libellé de date nulle) ; "jamais" est absent comme libellé de date.
    # Date nulle -> libelle INCONNU, jamais « jamais » (UNKNOWN != NO). On lit la fonction qui formate la date.
    m = re.search(r"function formaterDerniereEmission\s*\([^)]*\)\s*\{(.*?)\n  \}", JS_CODE, flags=re.DOTALL)
    assert m, "fonction formaterDerniereEmission introuvable"
    corps = m.group(1)
    assert "INCONNU" in corps
    assert "jamais" not in corps.lower(), "le libelle 'jamais' est interdit pour derniere_emission null"


def test_html_contient_tableau_et_formulaires():
    for marqueur in ('<table', 'id="corps-tableau"', 'id="form-inscription"',
                     'id="form-perimetre"', 'id="dialog-revocation"', 'id="bandeau-accord"'):
        assert marqueur in HTML, "marqueur manquant dans le HTML : %s" % marqueur


def test_filtres_origine_et_etat_presents():
    for valeur in ("code", "dcr", "owner_page", "actif", "revoque", "expire", "INCONNU"):
        assert valeur in HTML, "filtre manquant : %s" % valeur
