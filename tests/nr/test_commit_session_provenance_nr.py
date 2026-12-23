"""GRC-004 (docs/specs_grille/SPEC_GRILLE_COGNITIVE_2026-12-15.md §4) : un commit se relie a la session CLI qui l'a
produit. Source PROUVEE = `session_id` de l'entree du hook PreToolUse (jamais une variable d'environnement non
demontree) ; destination = note git LOCALE refs/notes/laforge-agent (jamais un trailer : il partirait au push)."""
import ast
import io
import json
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

from nokido_agent.tools import forge_git_gate as gg

_RACINE = Path(__file__).resolve().parents[2]


def _payload(sid, cmd='git -c safe.directory=* -C "x" commit -F m.txt -- a.py'):
    return {"session_id": sid, "cwd": "C:/x", "tool_input": {"command": cmd}}


def test_un_depot_frais_donne_la_session_puis_est_consomme(tmp_path):
    gg.noter_session_commit(_payload("abc123"), depot=tmp_path, maintenant=1000.0)
    assert gg.session_du_commit(depot=tmp_path, maintenant=1010.0) == "abc123"
    assert gg.session_du_commit(depot=tmp_path, maintenant=1011.0) == "", "depot consomme : pas relu au commit suivant"


def test_un_depot_perime_ne_vaut_rien(tmp_path):
    gg.noter_session_commit(_payload("vieux"), depot=tmp_path, maintenant=1000.0)
    assert gg.session_du_commit(depot=tmp_path, maintenant=1000.0 + 600) == ""


def test_deux_sessions_fraiches_donnent_incertain(tmp_path):
    gg.noter_session_commit(_payload("s_b"), depot=tmp_path, maintenant=1000.0)
    gg.noter_session_commit(_payload("s_a"), depot=tmp_path, maintenant=1001.0)
    assert gg.session_du_commit(depot=tmp_path, maintenant=1005.0) == "INCERTAIN s_a,s_b"


def test_une_commande_qui_n_est_pas_un_commit_ne_depose_rien(tmp_path):
    for cmd in ("git status", "git log --grep commit", "echo git commit"):
        gg.noter_session_commit(_payload("x", cmd), depot=tmp_path, maintenant=1000.0)
    assert gg.session_du_commit(depot=tmp_path, maintenant=1001.0) == ""


def test_sans_session_id_rien_n_est_invente(tmp_path):
    gg.noter_session_commit({"tool_input": {"command": "git commit -m x"}}, depot=tmp_path, maintenant=1000.0)
    assert gg.session_du_commit(depot=tmp_path, maintenant=1001.0) == ""


def test_la_session_va_dans_la_note_jamais_dans_le_message(tmp_path, monkeypatch):
    # 1) _prepare_msg ne doit jamais injecter la session dans le message de commit
    monkeypatch.setattr(gg, "_DEPOT_SESSION", tmp_path)
    monkeypatch.setattr(gg, "_git", lambda *_a, **_kw: SimpleNamespace(returncode=0, stdout=""))
    gg.noter_session_commit(_payload("sess-note-42"), depot=tmp_path, maintenant=1000.0)
    msg = tmp_path / "COMMIT_EDITMSG"
    msg.write_text("feat(test): message propre\n", encoding="utf-8")
    assert gg._prepare_msg(str(msg)) == 0
    contenu = msg.read_text(encoding="utf-8")
    assert "sess-note-42" not in contenu
    assert "session" not in contenu.lower(), "aucune session dans le message (trailer public au push)"

    # 2) .githooks/post-commit appelle session_du_commit() pour la note laforge-agent (AST)
    tree = ast.parse((_RACINE / ".githooks" / "post-commit").read_text(encoding="utf-8"))
    appels = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert "session_du_commit" in appels, "le post-commit doit poser la session dans la note laforge-agent"


def test_la_session_ne_sort_jamais_vers_un_pair_externe():
    src = (_RACINE / "tools" / "forge_pair_mcp.py").read_text(encoding="utf-8")
    assert src.count('split("|session=")') + src.count("split('|session=')") >= 2, \
        "forge_pair_mcp sert la note au pair : la session doit en etre retiree (note ET note du parent de merge)"


def test_bash_guard_depose_la_session_du_commit(tmp_path, monkeypatch):
    import pytest

    monkeypatch.syspath_prepend(str(_RACINE / "tools"))
    import forge_git_gate as gg_tools

    depot = tmp_path / "sessions"
    monkeypatch.setattr(gg, "_DEPOT_SESSION", depot)
    monkeypatch.setattr(gg_tools, "_DEPOT_SESSION", depot)

    # 1) git commit -> bash_guard depose le fichier de session
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps({"tool_name": "Bash", "session_id": "sess-bg-99", "tool_input": {"command": 'git commit -m "ok"'}})),
    )
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(_RACINE / "tools" / "bash_guard.py"), run_name="__main__")
    assert exc.value.code == 0
    assert (depot / "sess-bg-99.json").is_file()

    # 2) hors commit -> aucun nouveau depot
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps({"tool_name": "Bash", "session_id": "sess-status", "tool_input": {"command": "git status"}})),
    )
    with pytest.raises(SystemExit):
        runpy.run_path(str(_RACINE / "tools" / "bash_guard.py"), run_name="__main__")
    assert not (depot / "sess-status.json").exists()
