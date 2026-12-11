"""Non-regression : voie hub owner `run action=integrer` pour forge_merge_gate (consigne 23/11).

Preuve par le chemin reel :
  ToolRegistry.dispatch("run", {"action": "integrer", ...})
    -> validation liste blanche stricte (sha, fichiers, tests sous tests/, sujet <= 120)
    -> garde ring <= 1 (et allow_critical strictement ring 0)
    -> forge_sandbox_exec.run_argv_as_owner -> tools/forge_merge_gate.py --depot ... --apply
    -> tests joues + commit sur alpha verifie par git rev-parse HEAD.
"""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent.parent
for _p in (RACINE, RACINE / "app", RACINE / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def _git(args: list[str], cwd: Path) -> str:
    r = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return (r.stdout or "").strip()


def _init_depot(tmp_path: Path, fichier_mod: str = "app_demo.py", critical: bool = False) -> dict:
    """Cree un depot git isole sur branche alpha + une branche tache/livrable."""
    depot = tmp_path / "depot"
    depot.mkdir()
    _git(["init", "-b", "alpha"], depot)
    _git(["config", "user.name", "Test Owner"], depot)
    _git(["config", "user.email", "owner@nokido.local"], depot)
    (depot / "pytest.ini").write_text("[pytest]\ntestpaths = tests\n", encoding="utf-8")
    (depot / "tests").mkdir()
    (depot / "tests" / "test_demo.py").write_text(
        "def test_ok():\n    assert 1 + 1 == 2\n",
        encoding="utf-8",
    )
    cible = depot / fichier_mod
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_text("VAL = 1\n", encoding="utf-8")
    if critical:
        _git(["add", "pytest.ini", "tests/test_demo.py", fichier_mod], depot)
    else:
        _git(["add", "pytest.ini", "tests/test_demo.py", fichier_mod], depot)
    _git(["commit", "-m", "base"], depot)
    base_sha = _git(["rev-parse", "HEAD"], depot)

    _git(["checkout", "-b", "tache/demo"], depot)
    cible.write_text("VAL = 2\n", encoding="utf-8")
    _git(["add", fichier_mod], depot)
    _git(["commit", "-m", "feat: VAL=2"], depot)
    feat_sha = _git(["rev-parse", "HEAD"], depot)

    _git(["checkout", "alpha"], depot)
    return {"depot": depot, "base_sha": base_sha, "feat_sha": feat_sha, "fichier": fichier_mod}


def _make_registry(tmp_path: Path, depot: Path, monkeypatch, min_ring_run_db: int | None = None):
    """Instancie le vrai ToolRegistry sans services externes, avec db locale."""
    import nokido_agent.app.forge_mcp_registry as reg_mod
    import nokido_agent.app.forge_sandbox_exec as sbx_mod

    db_path = tmp_path / "tools.db"
    if min_ring_run_db is not None:
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS forge_tools "
            "(tool_name TEXT PRIMARY KEY, min_ring INTEGER, is_active INTEGER)"
        )
        conn.execute(
            "INSERT OR REPLACE INTO forge_tools(tool_name, min_ring, is_active) VALUES (?, ?, 1)",
            ("run", int(min_ring_run_db)),
        )
        conn.commit()
        conn.close()

    monkeypatch.setattr(reg_mod, "evaluate_intent", lambda *_a, **_k: {"status": "safe"})
    monkeypatch.setattr("nokido_agent.app.forge_corrigibility.corrigibility_gate", lambda *_a, **_k: (True, ""))
    monkeypatch.setenv("NOKIDO_MOTIVATION_RESULTATS", str(tmp_path / "motivation.jsonl"))

    appels_owner: list[list[str]] = []

    def _fake_run_argv_as_owner(argv, timeout=300.0, cwd=None):
        appels_owner.append(list(argv))
        env = dict(os.environ)
        env["NOKIDO_MOTIVATION_RESULTATS"] = str(tmp_path / "motivation.jsonl")
        p = subprocess.run(
            argv,
            cwd=cwd or str(depot),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        return {"ok": p.returncode == 0, "rc": p.returncode, "timed_out": False, "sandbox_user": "OWNER_TEST"}

    monkeypatch.setattr(sbx_mod, "run_argv_as_owner", _fake_run_argv_as_owner)

    obj = reg_mod.ToolRegistry.__new__(reg_mod.ToolRegistry)
    obj.root = depot
    obj.db_path = db_path
    obj._unicode_meta_clean = set()
    return obj, appels_owner


def _dispatch(reg, args: dict, agent: str = "CLAUDE", ring: int = 0) -> dict:
    raw = asyncio.run(reg.dispatch("run", args, agent=agent, ring=ring))
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except ValueError:
            return {"applique": False, "raw": raw}
    return {"applique": False, "raw": raw}


def test_integrer_chemin_reel_applique_commit_et_verifie_rev_parse(tmp_path, monkeypatch):
    info = _init_depot(tmp_path)
    reg, appels = _make_registry(tmp_path, info["depot"], monkeypatch)

    res = _dispatch(
        reg,
        {
            "action": "integrer",
            "sha": info["feat_sha"],
            "fichiers": [info["fichier"]],
            "tests": ["tests/test_demo.py"],
            "sujet": "demo voie hub owner",
        },
        agent="CLAUDE",
        ring=0,
    )
    assert len(appels) == 1
    assert "--apply" in appels[0]
    assert "--tests" in appels[0] and "tests/test_demo.py" in appels[0]
    assert res["applique"] is True
    assert res["decision"] == "INTEGRE"
    assert "plan" in res and res["plan"]["a_integrer"] == [info["fichier"]]
    assert "1 passed" in res.get("tests", "")
    head_alpha = _git(["rev-parse", "HEAD"], info["depot"])
    assert res.get("commit_sha") == head_alpha
    assert head_alpha != info["base_sha"]
    assert "VAL = 2" in (info["depot"] / info["fichier"]).read_text(encoding="utf-8")


def test_integrer_refuse_tests_vides_ou_hors_tests(tmp_path, monkeypatch):
    info = _init_depot(tmp_path)
    reg, appels = _make_registry(tmp_path, info["depot"], monkeypatch)
    (info["depot"] / "tests" / "test_dir.py").mkdir()

    for mauvais_tests in (
        None,
        [],
        ["app_demo.py"],
        ["tests/../app_demo.py"],
        ["-k"],
        ["tests/"],
        ["tests/conftest.py"],
        ["tests/helper.py"],
        ["tests/.py"],
        ["tests/README.md"],
        ["tests/-bad.py"],
        ["tests//test_demo.py"],
        ["tests/test_dir.py"],
    ):
        payload = {
            "action": "integrer",
            "sha": info["feat_sha"],
            "fichiers": [info["fichier"]],
            "sujet": "doit refuser",
        }
        if mauvais_tests is not None:
            payload["tests"] = mauvais_tests
        res = _dispatch(reg, payload, agent="CLAUDE", ring=1)
        assert res["applique"] is False
        assert "REFUS" in res.get("decision", "")
    assert appels == []


def test_integrer_refuse_arguments_hors_liste_blanche(tmp_path, monkeypatch):
    info = _init_depot(tmp_path)
    reg, appels = _make_registry(tmp_path, info["depot"], monkeypatch)

    cas_invalides = [
        {"sha": "not-hex!", "fichiers": [info["fichier"]], "tests": ["tests/test_demo.py"]},
        {"sha": info["feat_sha"][:6], "fichiers": [info["fichier"]], "tests": ["tests/test_demo.py"]},
        {"sha": info["feat_sha"], "fichiers": ["../dehors.py"], "tests": ["tests/test_demo.py"]},
        {"sha": info["feat_sha"], "fichiers": ["C:/abs.py"], "tests": ["tests/test_demo.py"]},
        {"sha": info["feat_sha"], "fichiers": [info["fichier"]], "tests": ["tests/test_demo.py"], "sujet": "x" * 121},
        {"sha": info["feat_sha"], "fichiers": [info["fichier"]], "tests": ["tests/test_demo.py"], "sujet": "a & b"},
        {"sha": info["feat_sha"], "fichiers": [info["fichier"]], "tests": ["tests/test_demo.py"], "code": "whoami"},
        {"sha": info["feat_sha"], "fichiers": [info["fichier"]], "tests": ["tests/test_demo.py"], "mode": "shell"},
    ]
    for extra in cas_invalides:
        res = _dispatch(reg, {"action": "integrer", **extra}, agent="CLAUDE", ring=0)
        assert res["applique"] is False
        assert "REFUS" in res.get("decision", "")
    assert appels == []


def test_integrer_garde_ring_et_allow_critical_ring0_uniquement(tmp_path, monkeypatch):
    info = _init_depot(tmp_path, fichier_mod="app/forge_rbac.py", critical=True)
    reg, appels = _make_registry(tmp_path, info["depot"], monkeypatch, min_ring_run_db=2)

    # Ring 2 refuse meme si la table forge_tools donne min_ring=2 a run
    res_r2 = _dispatch(
        reg,
        {"action": "integrer", "sha": info["feat_sha"], "fichiers": [info["fichier"]], "tests": ["tests/test_demo.py"]},
        agent="CLAUDE",
        ring=2,
    )
    assert res_r2["applique"] is False
    assert "ring" in str(res_r2).lower()
    assert appels == []

    # Ring 1 + allow_critical=True : jamais la porte ; depuis b41f3fcca (choix owner 25/11) la derogation part au
    # tray (Oui/Non de l'owner). 26/11 : ce test deposait un VRAI ordre au tray (ordre-4c7d030c5443, sha fictif) --
    # le depot est intercepte ici.
    from nokido_agent.app import forge_ordres_bureau as _ob
    deposes = []
    monkeypatch.setattr(_ob, "deposer_integrer_critique",
                        lambda *a, **k: deposes.append(k) or {"etat": _ob.DEPOSE, "ordre": "ordre-test"})
    res_r1_crit = _dispatch(
        reg,
        {
            "action": "integrer",
            "sha": info["feat_sha"],
            "fichiers": [info["fichier"]],
            "tests": ["tests/test_demo.py"],
            "allow_critical": True,
        },
        agent="CLAUDE",
        ring=1,
    )
    assert res_r1_crit["applique"] is False
    assert res_r1_crit.get("decision") == "EN_ATTENTE_TRAY", res_r1_crit
    assert len(deposes) == 1 and deposes[0].get("sha") == info["feat_sha"]
    assert appels == []

    # Ring 1 sans allow_critical : la porte tourne et CRITICAL_FILE REFUSE
    res_r1 = _dispatch(
        reg,
        {
            "action": "integrer",
            "sha": info["feat_sha"],
            "fichiers": [info["fichier"]],
            "tests": ["tests/test_demo.py"],
        },
        agent="CLAUDE",
        ring=1,
    )
    assert len(appels) == 1
    assert res_r1["applique"] is False
    assert res_r1.get("decision", "").startswith("CRITICAL_FILE REFUSE")

    # Ring 0 avec allow_critical=True : integration reussie
    res_r0 = _dispatch(
        reg,
        {
            "action": "integrer",
            "sha": info["feat_sha"],
            "fichiers": [info["fichier"]],
            "tests": ["tests/test_demo.py"],
            "allow_critical": True,
            "sujet": "derogation ring 0",
        },
        agent="OWNER",
        ring=0,
    )
    assert res_r0["applique"] is True
    assert res_r0["decision"] == "INTEGRE"
    assert res_r0.get("derogation_critique") is True


def test_integrer_applique_false_si_sha_factice_sans_commit(tmp_path, monkeypatch):
    info = _init_depot(tmp_path)
    reg, appels = _make_registry(tmp_path, info["depot"], monkeypatch)

    res = _dispatch(
        reg,
        {
            "action": "integrer",
            "sha": "0123456789abcdef0123456789abcdef01234567",
            "fichiers": [info["fichier"]],
            "tests": ["tests/test_demo.py"],
        },
        agent="CLAUDE",
        ring=0,
    )
    assert len(appels) == 1
    assert res["applique"] is False
    assert _git(["rev-parse", "HEAD"], info["depot"]) == info["base_sha"]


def test_motif_git_refus_droits_cite_la_voie_hub():
    import forge_merge_gate as mg

    msg = mg._motif_git("error: unable to unlink old 'app/x.py': Invalid argument")
    assert msg.startswith("REFUS DE DROITS")
    assert "run action=integrer" in msg
    assert "cherry-pick owner" not in msg
    assert "app/x.py" in msg


def test_run_argv_as_owner_durcit_arguments_et_quote_windows(monkeypatch):
    import nokido_agent.app.forge_sandbox_exec as sbx

    cmds: list[str] = []

    def _fake_spawn(cmd_str: str, cwd=None):
        cmds.append(cmd_str)
        return {"ok": True, "pid": 42, "sandbox_user": "OWNER_TEST", "_job": 1, "_proc": 2}

    monkeypatch.setattr(sbx, "spawn_as_interactive_jobbed", _fake_spawn)
    monkeypatch.setattr(sbx, "_wait_interactive_jobbed", lambda _sp, _t: (False, 0))

    for bad_argv in (
        [],
        ["cmd.exe", "/c", "whoami"],
        ["C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe", "-Command", "id"],
        ["C:/tmp/run.bat", "arg"],
        ["python.exe", "arg1\narg2"],
        ["python.exe", "a & whoami"],
        ["python.exe", "a|b"],
        ["python.exe", "%TEMP%"],
    ):
        with pytest.raises(ValueError):
            sbx.run_argv_as_owner(bad_argv)
    assert cmds == []

    res = sbx.run_argv_as_owner([
        r"C:\Program Files\Python\python.exe",
        "tools/forge_merge_gate.py",
        "--sujet",
        "demo voie hub owner",
    ])
    assert res["ok"] is True
    assert len(cmds) == 1
    assert '"C:\\Program Files\\Python\\python.exe"' in cmds[0]
    assert '"demo voie hub owner"' in cmds[0]
    assert "'C:\\Program Files" not in cmds[0]


def test_schema_mcp_run_expose_integrer(tmp_path, monkeypatch):
    import nokido_agent.app.forge_mcp_registry as reg_mod

    monkeypatch.setenv("LAFORGE_TOOLS_LIST_ROLESCOPE", "0")
    reg = reg_mod.ToolRegistry.__new__(reg_mod.ToolRegistry)
    reg.root = tmp_path
    reg.db_path = tmp_path / "tools.db"
    reg._unicode_meta_clean = set()
    tools = reg.get_tool_list(ring=0, agent="TEST")
    run_tool = next((t for t in tools if t.get("name") == "run"), None)
    assert run_tool is not None
    actions = run_tool.get("inputSchema", {}).get("properties", {}).get("action", {}).get("enum", [])
    assert "integrer" in actions
