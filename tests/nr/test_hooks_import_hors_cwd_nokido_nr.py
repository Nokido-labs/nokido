"""NR 01/12 -- un hook Claude Code tourne avec le cwd du PROJET (« Script python IA »), pas celui de Nokido.

Paye le 01/12 : tools/claude_capture.py (hook UserPromptSubmit/Stop, cable le jour meme) importait
`nokido_agent.tools.cli_capture_lib` en tete de fichier ; `nokido_agent` (dossier de Nokido/) n'est importable que
si le cwd est Nokido/. Lance depuis le projet : `ModuleNotFoundError` a CHAQUE prompt (« UserPromptSubmit hook
failed », signale par l'owner), avant le try de main -- et aucun tour owner capture. Sonde job_7d64f41a837f.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_claude_capture_depuis_un_cwd_etranger(tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "claude_capture.py"), "--event", "Stop"],
                       cwd=str(tmp_path), input="", capture_output=True, text=True, errors="replace", timeout=60)
    assert "ModuleNotFoundError" not in r.stderr, r.stderr[-800:]
    assert r.returncode == 0, r.stderr[-800:]


def _est_import_nokido_agent(n: ast.AST) -> bool:
    if isinstance(n, ast.ImportFrom):
        return (n.module or "").split(".")[0] == "nokido_agent"
    return isinstance(n, ast.Import) and any(a.name.split(".")[0] == "nokido_agent" for a in n.names)


def _import_nokido_agent_en_tete(arbre: ast.Module):
    """(precedents, import) : premier import nokido_agent de tete (y compris dans un try de tete), et les
    instructions qui l'y precedent (module, puis debut du try)."""
    for i, noeud in enumerate(arbre.body):
        if _est_import_nokido_agent(noeud):
            return list(arbre.body[:i]), noeud
        if isinstance(noeud, ast.Try):
            for j, sous in enumerate(noeud.body):
                if _est_import_nokido_agent(sous):
                    return list(arbre.body[:i]) + list(noeud.body[:j]), sous
    return None


def _prepare_sys_path_avant(precedents) -> bool:
    """Une INSTRUCTION (pas un commentaire ni un docstring : faux vert du 01/12) touche sys.path avant l'import."""
    for noeud in precedents:
        for sous in ast.walk(noeud):
            if (isinstance(sous, ast.Attribute) and sous.attr == "path" and isinstance(sous.value, ast.Name)
                    and sous.value.id == "sys"):
                return True
    return False


def test_scripts_de_hook_preparent_sys_path_avant_nokido_agent():
    fautifs = []
    for f in sorted((ROOT / "tools").glob("claude_*.py")) + sorted((ROOT / "tools").glob("hook_*.py")):
        src = f.read_text(encoding="utf-8", errors="replace")
        try:
            arbre = ast.parse(src)
        except SyntaxError:
            continue
        trouve = _import_nokido_agent_en_tete(arbre)
        if trouve is not None and not _prepare_sys_path_avant(trouve[0]):
            fautifs.append("%s:%d" % (f.name, trouve[1].lineno))
    assert not fautifs, "import nokido_agent en tete sans sys.path prepare : %s" % fautifs
