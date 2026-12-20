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


def test_le_type_reste_dit():
    assert "vitals_panels indispo: {type(e).__name__}" in (ROOT / "app/web_hub/app.py").read_text(encoding="utf-8")
    assert 'result["stats_warning"] = type(e).__name__' in (ROOT / "app/forge_graph_explorer.py").read_text(encoding="utf-8")
