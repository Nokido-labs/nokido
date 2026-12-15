"""NR — EXG-C15 (12/12) : TOUT chemin qui execute du code d'agent ou de modele passe par le compte sans secrets, et
aucun ne retombe en silence dans le processus du hub (compte owner).

Trous mesures/lus le 12/12 : `oracle_python_repl` (LaForgeSbxOffline, qui lit le coffre), `run shell` (compte par
defaut), outils forges (compte par defaut + repli in-process si bac KO ou `sandboxed=False`), `_sandbox_decision`
(variable SANDBOX_EXEC absente -> pool de workers du hub)."""
import ast
import sys
import types
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "app"))


def _fonction(rel, nom):
    src = (RACINE / rel).read_text(encoding="utf-8")
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == nom:
            return ast.get_source_segment(src, n)
    raise AssertionError(f"{nom} introuvable dans {rel}")


def test_chaque_lancement_de_code_non_fiable_nomme_le_compte_dedie():
    for rel, fn in (("app/forge_mcp_registry.py", "_run_sandboxed_shell"),
                    ("app/forge_mcp_registry.py", "_run_sandboxed_python"),
                    ("app/forge_mcp_registry.py", "_handle_oracle_python_repl"),
                    ("app/forge_tool_forger.py", "_call_sandboxed")):
        assert "user=compte_code_non_fiable(" in _fonction(rel, fn), f"{rel}::{fn} lance sous le compte par defaut"


def test_run_python_dit_son_code_de_sortie_non_nul():
    # 12/12 : python refuse dans le conteneur -> sortie VIDE, indiscernable d'un succes sans print.
    src = _fonction("app/forge_mcp_registry.py", "_run_sandboxed_python")
    assert 'r.get("exit_code")' in src and "code de sortie" in src


def test_dispatcher_de_trajectoire_run_python_passe_par_le_compte_dedie(monkeypatch, tmp_path):
    """Plans GOAP executes / execute_action / pont Ollama : le code PLANIFIE PAR UN MODELE tournait dans le pool de
    workers du hub (compte owner)."""
    import asyncio

    vus = {}
    sbx = types.ModuleType("nokido_agent.app.forge_sandbox_exec")
    sbx.WORKSPACE = tmp_path
    sbx.dossier_scripts_bac = lambda: tmp_path
    sbx.compte_code_non_fiable = lambda online, creds=None: "LaForgeSbxExec" if not online else "LaForgeSbxOnline"

    def _spawn(cmd, online=False, timeout=30, user=None, **k):
        vus.update(cmd=cmd, online=online, user=user)
        return {"exit_code": 0, "stdout": "ok", "stderr": ""}

    sbx.spawn_as_sandbox = _spawn
    sg = types.ModuleType("nokido_agent.app.forge_secret_guard")
    sg.sanitize_python_code = lambda code, agent, ring: None
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_sandbox_exec", sbx)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_secret_guard", sg)
    pool = types.ModuleType("nokido_agent.app.forge_python_runner")
    pool.get_runner = lambda: (_ for _ in ()).throw(AssertionError("pool du hub atteint"))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_python_runner", pool)
    import forge_dispatchers as fd
    r = asyncio.run(fd._run_python({"code": "print(1)"}))
    assert r["stdout"] == "ok" and vus["user"] == "LaForgeSbxExec" and vus["online"] is False
    assert not list(tmp_path.glob("_traj_*.py")), "script temporaire laisse sur le disque"


def test_le_bac_ne_depend_plus_d_une_variable_d_environnement():
    corps = _fonction("app/forge_mcp_registry.py", "_sandbox_decision")
    assert 'not in ("1", "true", "on")' not in corps, "SANDBOX_EXEC absent rendait encore « disabled »"
    assert "_mode_dev_atteste" in corps, "seul le mode dev atteste peut lever le bac"


def _faux_modules(monkeypatch, pret, dev=False, resultat=None):
    sec = types.ModuleType("nokido_agent.app.forge_mcp_security")
    sec._mode_dev_atteste = lambda: dev
    sbx = types.ModuleType("nokido_agent.app.forge_sandbox_exec")
    sbx.sandbox_ready = lambda: pret
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_mcp_security", sec)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_sandbox_exec", sbx)
    import forge_tool_forger as tf
    charges = []
    monkeypatch.setattr(tf, "_load_tool", lambda name: charges.append(name))
    monkeypatch.setattr(tf, "_call_sandboxed", lambda name, kw: resultat)
    monkeypatch.setattr(tf, "_wasm_arme", lambda: False)
    monkeypatch.setattr(tf, "_tool_path", lambda name: RACINE / "inexistant_outil.py")
    return tf, charges


def test_outil_forge_bac_indisponible_refuse_sans_repli(monkeypatch):
    tf, charges = _faux_modules(monkeypatch, pret=False)
    r = tf.forge_call_dynamic("outil_x")
    assert "NON execute" in r.get("error", "") and charges == [], "repli in-process interdit"


def test_outil_forge_resultat_vide_refuse_sans_repli(monkeypatch):
    tf, charges = _faux_modules(monkeypatch, pret=True, resultat=None)
    assert "NON execute" in tf.forge_call_dynamic("outil_x").get("error", "") and charges == []


def test_outil_forge_sandboxed_false_sans_dev_atteste_reste_en_bac(monkeypatch):
    tf, charges = _faux_modules(monkeypatch, pret=True, resultat={"result": 1})
    assert tf.forge_call_dynamic("outil_x", sandboxed=False) == {"result": 1} and charges == []


def test_outil_forge_en_bac_rend_son_resultat(monkeypatch):
    tf, charges = _faux_modules(monkeypatch, pret=True, resultat={"result": 42, "sandboxed": True})
    assert tf.forge_call_dynamic("outil_x")["result"] == 42 and charges == []
