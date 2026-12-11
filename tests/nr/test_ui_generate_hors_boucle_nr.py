"""NR EMBOLIE 08/12 14:22 (logs/loop_lag.log, lag=24516ms) : la route async `ui_generate_route`
appelait `route_ui_generate` en direct ; celle-ci attend la cascade LLM (`future.result`) et
gelait toute la boucle du web hub :7400. Regle : dans cette route, l'appel passe UNIQUEMENT
par `run_in_threadpool` (jamais un appel nu)."""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app" / "web_hub" / "app.py"


def _route():
    arbre = ast.parse(APP.read_text(encoding="utf-8"))
    return next(n for n in ast.walk(arbre)
                if isinstance(n, ast.AsyncFunctionDef) and n.name == "ui_generate_route")


def test_route_ui_generate_jamais_appelee_nue_dans_la_route_async():
    route = _route()
    nus, deportes = 0, 0
    for n in ast.walk(route):
        if not isinstance(n, ast.Call):
            continue
        nom = getattr(n.func, "id", None) or getattr(n.func, "attr", None)
        if nom == "route_ui_generate":
            nus += 1
        if nom == "run_in_threadpool" and any(getattr(a, "id", None) == "route_ui_generate" for a in n.args):
            deportes += 1
    assert nus == 0, "route_ui_generate appelee dans la boucle async : elle bloque :7400 (embolie 08/12)"
    assert deportes == 1, "route_ui_generate doit passer par run_in_threadpool"
