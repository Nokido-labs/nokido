"""NR : le slot Codex delegue doit etre CONNECTE au MCP nokido-oauth, pas seulement posseder ses fichiers.

20/12 (job_80bdb3ab, test owner cmd-eda3f4f176ec) : profil codex_1 avec .credentials.json present, mais
`codex mcp list` -> nokido-oauth « Not logged in ». _env_codex ne testait que l'EXISTENCE des magasins : faux vert,
Codex demarrait sans aucun outil du hub, ERR_INTERNAL sans livrable, 3 taches perdues. Trois etats, jamais deux :
connecte -> on lance ; Not logged in PROUVE -> refus SLOT_NON_AUTORISE ; illisible -> on lance en le disant.
"""
import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_task_executor as M  # noqa: E402

ENTETE = "Name          Url                        Bearer Token Env Var  Status   Auth\n"


def _faux_run(sortie):
    def _run(cmd, **kw):
        assert cmd[-2:] == ["mcp", "list"]
        assert kw["env"]["CODEX_HOME"].endswith("codex_1")
        return subprocess.CompletedProcess(cmd, 0, stdout=sortie, stderr="")
    return _run


def test_not_logged_in_prouve(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "_binaire_codex", lambda: "codex")
    monkeypatch.setattr(subprocess, "run", _faux_run(
        ENTETE + "nokido-oauth  http://127.0.0.1:8766/mcp  -                     enabled  Not logged in\n"))
    assert M._mcp_codex_connecte(tmp_path / "codex_1") is False


def test_connecte(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "_binaire_codex", lambda: "codex")
    monkeypatch.setattr(subprocess, "run", _faux_run(
        ENTETE + "nokido-oauth  http://127.0.0.1:8766/mcp  -                     enabled  OAuth\n"))
    assert M._mcp_codex_connecte(tmp_path / "codex_1") is True


def test_illisible_n_est_pas_non(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "_binaire_codex", lambda: "codex")

    def _absent(cmd, **kw):
        raise FileNotFoundError("codex")
    monkeypatch.setattr(subprocess, "run", _absent)
    assert M._mcp_codex_connecte(tmp_path / "codex_1") is None
    monkeypatch.setattr(subprocess, "run", _faux_run(ENTETE))  # serveur absent de la liste : illisible
    assert M._mcp_codex_connecte(tmp_path / "codex_1") is None


def test_delegation_consulte_la_connexion_mcp():
    arbre = ast.parse((ROOT / "tools" / "forge_task_executor.py").read_text(encoding="utf-8"))
    # 20/12 : _delegate_to_codex sonde le harness puis appelle _delegate_to_codex_corps -> la chaine entiere compte
    fns = [n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef)
           and n.name in ("_delegate_to_codex", "_delegate_to_codex_corps")]
    assert len(fns) == 2
    appels = {getattr(c.func, "id", "") for fn in fns for c in ast.walk(fn) if isinstance(c, ast.Call)}
    assert "_mcp_codex_connecte" in appels and "_delegate_to_codex_corps" in appels
