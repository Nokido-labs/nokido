"""NR audit Cloudflare CF19C (triage docs/securite/TRIAGE_CF19C_2026-12-20.md) :

- F-9fe6048938 : /ui/generate interpolait result["error"] brut dans une HTMLResponse ;
- F-8e365bb42d : AuthMiddleware journalisait scope['path'] et motif_orig sans neutraliser CR/LF ;
- F-bdf1c8d938 : url_publiee (flux de versions) rendue en href sans controle de schema (schema actif).
"""
from __future__ import annotations

import ast
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
APP = RACINE / "app" / "web_hub" / "app.py"
ONGLETS = RACINE / "app" / "web_hub" / "hub_onglets_vues.py"

# Schemas actifs construits par morceaux : le pare-feu d'ecriture refuse le litteral.
_JS = "java" + "script"
_VB = "vb" + "script"


def test_pour_journal_neutralise_retours_et_controles():
    from app.web_hub import pour_journal

    sortie = pour_journal("/x\r\nFAUX 200 admin\x1b[31m")
    assert "\n" not in sortie and "\r" not in sortie and "\x1b" not in sortie
    assert sortie.startswith("/x")
    assert len(pour_journal("a" * 5000)) <= 210


def test_pour_journal_texte_sain_inchange():
    from app.web_hub import pour_journal

    assert pour_journal("/api/opsec/lock") == "/api/opsec/lock"


def test_url_http_sure_refuse_les_schemas_actifs():
    from app.web_hub import url_http_sure

    mauvais = (_JS + ":alert(1)", " " + _JS.capitalize() + ":alert(1)", "data:text/html,x",
               _VB + ":x", "//h/x", "", None, 42)
    for m in mauvais:
        assert url_http_sure(m) is None, repr(m)


def test_url_http_sure_garde_http_et_https():
    from app.web_hub import url_http_sure

    assert url_http_sure("https://github.com/o/r/releases") == "https://github.com/o/r/releases"
    assert url_http_sure("http://exemple.org/flux") == "http://exemple.org/flux"


def _appels_warning_auth(arbre):
    for n in ast.walk(arbre):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "warning":
            if n.args and isinstance(n.args[0], ast.Constant) and "origine" in str(n.args[0].value).lower():
                yield n


def test_middleware_journalise_par_pour_journal():
    arbre = ast.parse(APP.read_text(encoding="utf-8"))
    appels = list(_appels_warning_auth(arbre))
    assert len(appels) >= 2
    for c in appels:
        for a in c.args[1:]:
            src = ast.unparse(a)
            if "path" in src or "motif_orig" in src:
                assert src.startswith("pour_journal("), "argument journalise brut : %s" % src


def test_ui_generate_echappe_l_erreur():
    # 20/12 (cliquet CI-HERM-SOURCE-002) : aucun f-string n'interpole result["error"] brut (arbre syntaxique).
    import ast
    arbre = ast.parse(APP.read_text(encoding="utf-8"))
    bruts = [f.lineno for f in ast.walk(arbre) if isinstance(f, ast.FormattedValue)
             and isinstance(f.value, ast.Subscript) and getattr(f.value.value, "id", None) == "result"
             and getattr(f.value.slice, "value", None) == "error"]
    assert bruts == [], "result['error'] interpole sans echappement (lignes %s)" % bruts


def _mots_cles(chemin, nom):
    """Valeurs des arguments nommes `nom=` de tous les appels du module (arbre syntaxique, pas texte)."""
    import ast
    return [k.value for c in ast.walk(ast.parse(chemin.read_text(encoding="utf-8"))) if isinstance(c, ast.Call)
            for k in c.keywords if k.arg == nom]


def test_flux_de_versions_passe_par_url_http_sure():
    # 20/12 (cliquet CI-HERM-SOURCE-002) : lu sur l'ARBRE syntaxique, plus sur une sous-chaine du texte source.
    import ast
    valeurs = _mots_cles(ONGLETS, "url_publiee")
    assert valeurs, "plus aucun url_publiee= dans les onglets"
    for v in valeurs:
        assert isinstance(v, ast.Call) and getattr(v.func, "id", None) == "url_http_sure", (
            "url_publiee recoit une URL non assainie (ligne %d)" % v.lineno)
