"""NR 16/11 (owner : « corrige ») : aucune forme Monitor ne suivait une chaine de veille approfondie
(wj_...). bash_guard refusait tout sauf forge_job_watch_cli --job/--task/--pair/--delegations/--hub-restart,
et le CLI n'avait pas de mode veille : 7 veilles RAM du 16/11 lancees sans veilleur gratuit.
Forme : `--veille wj_a[,wj_b...]`, identifiants seulement ; verdict = forge_watch_agent.verdict_chaine
(pas de second systeme). Chemin reel : bash_guard en sous-processus, CLI par son drapeau sur une base factice.
"""
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GUARD = ROOT / "tools" / "bash_guard.py"
CLI_PY = ROOT / "tools" / "forge_job_watch_cli.py"
CLI = '"%USERPROFILE%/miniforge3/python.exe" "%NOKIDO_ROOT%/tools/forge_job_watch_cli.py"'


def _verdict(cmd: str) -> int:
    evt = {"tool_name": "Monitor", "tool_input": {"command": cmd}}
    return subprocess.run([sys.executable, str(GUARD)], input=json.dumps(evt), capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=30).returncode


def test_veille_admise_par_bash_guard():
    assert _verdict(CLI + " --veille wj_835409b9ad") == 0
    assert _verdict(CLI + " --veille wj_835409b9ad,wj_4de2944cce --max-s 1700") == 0


def test_veille_forme_close():
    assert _verdict(CLI + " --veille wj_abc; whoami") != 0
    assert _verdict(CLI + " --veille C:/Windows") != 0
    assert _verdict(CLI + " --veille wj_../x") != 0
    assert _verdict(CLI + " --veille job_abc") != 0


def _base(tmp_path, statut_noeud, n_stored):
    db = tmp_path / "watch.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE watch_jobs (id TEXT, theme TEXT, step TEXT, status TEXT, n_ingested INT, "
              "n_stored INT, agent TEXT, created_at TEXT, updated_at TEXT, error TEXT)")
    c.execute("CREATE TABLE agent_chain_nodes (id TEXT, chain_id TEXT, step_index INT, step_name TEXT, "
              "agent_role TEXT, llm_preferred TEXT, output_key TEXT, status TEXT, created_at TEXT)")
    c.execute("INSERT INTO watch_jobs VALUES ('wj_aa11','t','store','completed',3,?,'X','','','')", (n_stored,))
    for i, s in enumerate(("keywords", "verify_kw", "search", "refine", "crawl", "ingest", "store")):
        c.execute("INSERT INTO agent_chain_nodes VALUES (?, 'wj_aa11', ?, ?, '', '', '', ?, '')",
                  ("n%d" % i, i, s, statut_noeud))
    c.commit()
    c.close()
    return db


def _cli(*args):
    return subprocess.run([sys.executable, str(CLI_PY), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=60)


def test_veille_terminee_rend_le_verdict(tmp_path):
    db = _base(tmp_path, "done", 3)
    p = _cli("--veille", "wj_aa11", "--db", str(db), "--intervalle", "1", "--max-s", "10")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "wj_aa11" in p.stdout and "completed" in p.stdout


def test_veille_inachevee_expire_sans_verdict(tmp_path):
    db = _base(tmp_path, "pending", 0)
    p = _cli("--veille", "wj_aa11", "--db", str(db), "--intervalle", "1", "--max-s", "2")
    assert p.returncode != 0
    assert "en_cours" in p.stdout and "EXPIRE" in p.stdout
