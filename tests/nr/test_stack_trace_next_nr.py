"""NR CodeQL py/stack-trace-exposure 255/259/264/271 (triage docs/ci/TRIAGE_STACK_TRACE_NEXT_20dec.md) : le TEXTE d'une
exception n'atteint jamais une reponse HTTP ; seul son type sort. Cliquet AST sur les 4 sites : aucune f-string ni str()
d'une variable d'exception dans ces affectations."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

INTERDITS = {
    "app/web_hub/app.py": ["vitals_panels indispo: {e}", '"error": str(e)[:60]'],
    "app/forge_graph_explorer.py": ['result["stats_warning"] = str(e)'],
    "app/web_hub/mcp_lab.py": ['f"{type(e).__name__}: {e}"'],
}


def test_aucun_texte_d_exception_vers_le_client():
    for rel, motifs in INTERDITS.items():
        src = (ROOT / rel).read_text(encoding="utf-8")
        for m in motifs:
            assert m not in src, f"{rel} expose encore le texte d'exception : {m}"


def _type_nom(v):
    """`type(<x>).__name__` ?"""
    import ast
    return (isinstance(v, ast.Attribute) and v.attr == "__name__" and isinstance(v.value, ast.Call)
            and getattr(v.value.func, "id", None) == "type")


def test_le_type_reste_dit():
    # 20/12 (cliquet CI-HERM-SOURCE-002) : lu sur l'ARBRE syntaxique, plus sur une sous-chaine du texte source.
    import ast

    hub = ast.parse((ROOT / "app/web_hub/app.py").read_text(encoding="utf-8"))
    assert any(isinstance(j, ast.JoinedStr)
               and any(isinstance(p, ast.Constant) and "vitals_panels indispo:" in str(p.value) for p in j.values)
               and any(isinstance(p, ast.FormattedValue) and _type_nom(p.value) for p in j.values)
               for j in ast.walk(hub)), "le panneau vitals ne dit plus le TYPE de l'erreur"
    graphe = ast.parse((ROOT / "app/forge_graph_explorer.py").read_text(encoding="utf-8"))
    assert any(isinstance(a, ast.Assign) and _type_nom(a.value)
               and any(isinstance(t, ast.Subscript) and getattr(t.value, "id", None) == "result"
                       and getattr(t.slice, "value", None) == "stats_warning" for t in a.targets)
               for a in ast.walk(graphe)), "stats_warning ne porte plus le TYPE de l'erreur"
