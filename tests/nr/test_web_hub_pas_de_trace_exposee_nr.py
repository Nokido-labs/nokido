"""NR : aucune réponse HTTP du web_hub ne doit exposer le texte d'une exception.

Cliquet AST sur :
- app/web_hub/*.py
- app/forge_graph_explorer.py
- tools/hub_swarm_patch.py
"""

from __future__ import annotations

import ast
import logging
from pathlib import Path

from app.web_hub import erreur_publique

ROOT = Path(__file__).resolve().parents[2]


def _est_appel_erreur_publique(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "erreur_publique"
    )


def _est_appel_traceback_format_exc(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "format_exc"
        and isinstance(func.value, ast.Name)
        and func.value.id == "traceback"
    )


_ATTRIBUTS_SURS = ("code", "status_code", "tables")


def _contient_trace_exposee(node: ast.AST, exc_name: str) -> bool:
    """Vrai si le sous-arbre rend le message ou la trace de l'exception `exc_name`. Surs (liste blanche) :
    erreur_publique(exc), type(exc) (nom de classe seul), exc.code / exc.status_code / exc.tables."""
    if _est_appel_erreur_publique(node):
        return False
    if isinstance(node, ast.Raise):
        # `raise X from exc` chaine la cause cote serveur : seul X part au client.
        return node.exc is not None and _contient_trace_exposee(node.exc, exc_name)
    if _est_appel_traceback_format_exc(node):
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "type":
        return False
    if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == exc_name
            and node.attr in _ATTRIBUTS_SURS):
        return False
    if isinstance(node, ast.Name) and node.id == exc_name:
        return True
    return any(_contient_trace_exposee(c, exc_name) for c in ast.iter_child_nodes(node))


def _est_reponse_client(node: ast.AST) -> bool:
    """Détecte return / yield / raise HTTPException(...) dans un bloc except."""
    if isinstance(node, (ast.Return, ast.Yield)):
        return node.value is not None
    if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
        func = node.exc.func
        if isinstance(func, ast.Name) and func.id == "HTTPException":
            return True
    return False


def _scanner_source(source: str, filename: str = "<mem>") -> list[str]:
    """Retourne la liste des violations 'filename:lineno'."""
    tree = ast.parse(source, filename=filename)
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.name:
            exc_name = node.name
            for stmt in node.body:
                for sub in ast.walk(stmt):
                    if _est_reponse_client(sub) and _contient_trace_exposee(sub, exc_name):
                        violations.append(f"{filename}:{sub.lineno}")
    return violations


def test_cliquet_ast_forme_fautive_et_saine():
    fautif = """
def route():
    try:
        1 / 0
    except Exception as e:
        return {"error": str(e)}
"""
    assert _scanner_source(fautif, "fautif.py"), "Le cliquet doit détecter return {'error': str(e)}"

    sain = """
def route():
    try:
        1 / 0
    except Exception as e:
        return {"error": erreur_publique(e, "Erreur interne")}
"""
    assert _scanner_source(sain, "sain.py") == []


def test_helper_erreur_publique_masque_exception_et_journalise(caplog):
    secret_msg = "DETAIL_INTERNE_SECRET_12345"  # gitleaks:allow (factice)
    with caplog.at_level(logging.WARNING, logger="app.web_hub"):
        rendu = erreur_publique(RuntimeError(secret_msg), "Erreur service")
    assert secret_msg not in rendu
    assert "Erreur service (ref " in rendu
    assert any(secret_msg in rec.message for rec in caplog.records)


def test_aucune_trace_exposee_dans_web_hub():
    cibles = sorted((ROOT / "app" / "web_hub").glob("*.py"))
    cibles.append(ROOT / "app" / "forge_graph_explorer.py")
    cibles.append(ROOT / "tools" / "hub_swarm_patch.py")

    toutes_violations: list[str] = []
    for path in cibles:
        if not path.exists():
            continue
        rel = path.relative_to(ROOT).as_posix()
        toutes_violations.extend(_scanner_source(path.read_text(encoding="utf-8"), rel))

    assert toutes_violations == [], f"Traces exposées détectées : {toutes_violations}"


def test_cliquet_nom_de_classe_et_code_http_surs():
    sain = ("def r():\n    try:\n        f()\n    except Exception as e:\n"
            "        return {\"error\": type(e).__name__, \"code\": e.code}\n"
            "    except KeyError as e:\n        raise HTTPException(503, detail=\"x\") from e\n")
    fautif = ("def r():\n    try:\n        f()\n    except Exception as e:\n"
              "        return {\"error\": f\"{type(e).__name__}: {e}\"}\n")
    assert _scanner_source(sain, "sain.py") == []
    assert _scanner_source(fautif, "fautif.py"), "le message de l'exception doit rester detecte"
