"""NR audit Cloudflare 18/12, F-3158d39e51 (controle Mammouth check-002, confirme sur alpha, derogation owner app.py) :
le pied de page de /ui/generate inserait render_name (derive du schema produit par le modele), model_used, confidence
et latency_ms sans echappement. Cliquet AST : dans render_link et meta, toute valeur interpolee passe par escape()."""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app" / "web_hub" / "app.py"


def _interpolations(noeud):
    for n in ast.walk(noeud):
        if isinstance(n, ast.FormattedValue):
            yield n.value


def _est_echappe(expr) -> bool:
    return isinstance(expr, ast.Call) and getattr(expr.func, "attr", getattr(expr.func, "id", "")) == "escape"


def test_pied_de_page_ui_generate_echappe():
    arbre = ast.parse(APP.read_text(encoding="utf-8"))
    vus = 0
    for n in ast.walk(arbre):
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") in ("render_link", "meta") for t in n.targets):
            for expr in _interpolations(n.value):
                if isinstance(expr, ast.Name) and expr.id == "render_link":
                    continue  # deja construit et echappe
                vus += 1
                assert _est_echappe(expr), f"valeur non echappee ligne {expr.lineno} : {ast.unparse(expr)}"
    assert vus >= 4, "pied de page introuvable : le cliquet ne verifie plus rien"
