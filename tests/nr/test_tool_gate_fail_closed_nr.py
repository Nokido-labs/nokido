"""NR — SPEC constitution rev2, EXG-C01 : une panne de forge_tool_gate n'est jamais une autorisation d'ecrire.

AVANT (mesure 12/12) : entree illisible -> `return 0` sans decision ; exception de `decide()` -> hook en erreur
non bloquante, que Claude Code traite comme un ALLOW, ecriture et shell compris.
"""
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(TOOLS))
import forge_tool_gate as gate  # noqa: E402


def _main_avec(monkeypatch, capsys, entree, decide_leve=True):
    if decide_leve:
        def panne(*a, **k):
            raise RuntimeError("import casse")
        monkeypatch.setattr(gate, "decide", panne)
    monkeypatch.setattr(sys, "stdin", io.StringIO(entree))
    assert gate.main() == 0
    # 19/12 (test_hooks_muets_sans_perte_nr) : une decision sans information n'emet plus rien -- sortie vide = aucune
    # decision (PreToolUse en 0 sans contenu laisse passer), exactement ce que portait le JSON vide d'avant.
    lignes = capsys.readouterr().out.strip().splitlines()
    return json.loads(lignes[-1]) if lignes else {"hookSpecificOutput": {}}


@pytest.mark.parametrize("outil", ["Write", "Edit", "MultiEdit", "NotebookEdit", "Bash", "PowerShell"])
def test_panne_du_gate_refuse_ecriture_et_shell_claude(monkeypatch, capsys, outil):
    out = _main_avec(monkeypatch, capsys, json.dumps({"cli": "claude", "tool_name": outil,
                                                      "tool_input": {"file_path": "x.py", "command": "echo"}}))
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "fail-closed" in out["hookSpecificOutput"]["permissionDecisionReason"]


@pytest.mark.parametrize("outil", ["write_file", "replace", "run_shell_command"])
def test_panne_du_gate_refuse_ecriture_et_shell_gemini(monkeypatch, capsys, outil):
    out = _main_avec(monkeypatch, capsys, json.dumps({"cli": "gemini", "tool_name": outil, "tool_input": {}}))
    assert out["status"] == "blocked"


@pytest.mark.parametrize("outil", ["Read", "Grep", "Glob"])
def test_panne_du_gate_laisse_lire(monkeypatch, capsys, outil):
    """Negatif : la lecture reste admise, sinon une panne du garde empeche de le diagnostiquer."""
    out = _main_avec(monkeypatch, capsys, json.dumps({"cli": "claude", "tool_name": outil, "tool_input": {}}))
    assert "permissionDecision" not in out["hookSpecificOutput"]


def test_entree_illisible_par_le_point_d_entree_reel_est_refusee():
    """Chemin reel : le script lance comme hook, stdin non JSON -> refus explicite, pas un silence."""
    r = subprocess.run([sys.executable, str(TOOLS / "forge_tool_gate.py")], input="pas du json",
                       capture_output=True, text=True, errors="replace", timeout=60)
    assert r.returncode == 0
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_sans_panne_la_decision_normale_est_inchangee(monkeypatch, capsys):
    """Negatif : le garde qui decide normalement n'est pas remplace par le repli."""
    vu = {}

    def decide(cli, agent, tool, args, ring, session):
        vu["tool"] = tool
        return {"action": "native", "target": None, "ring": ring, "enforce": "none", "reason": "ok"}
    monkeypatch.setattr(gate, "decide", decide)
    out = _main_avec(monkeypatch, capsys, json.dumps({"cli": "claude", "tool_name": "Write", "tool_input": {}}),
                     decide_leve=False)
    assert vu["tool"] == "Write" and "permissionDecision" not in out["hookSpecificOutput"]
