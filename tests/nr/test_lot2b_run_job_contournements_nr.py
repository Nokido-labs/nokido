"""NR securite lot 2b : run_job -- le cwd n'est pas une borne.

Un delegue (provenance portant LAFORGE_WORKTREE) ne peut ni lancer un script hors de son worktree, ni passer un chemin
absolu hors worktree, ni `git -C <hors>`, ni rediriger vers l'exterieur. L'owner (sans LAFORGE_WORKTREE) n'est pas touche.
LIMITE : un script Python lance peut ouvrir n'importe quel chemin a l'execution ; la frontiere restante est le compte du
bac a sable (compte sandbox Windows de spawn_as_sandbox_detached).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import forge_job_runner as jr  # noqa: E402


@pytest.fixture()
def env(tmp_path, monkeypatch):
    racine = tmp_path / "Nokido"
    wt = tmp_path / "nokido_worktrees" / "taches" / "claude_abc"
    wt.mkdir(parents=True)
    racine.mkdir()
    (wt / "ok.py").write_text("print('ok')\n", encoding="utf-8")
    (racine / "hors.py").write_text("print('x')\n", encoding="utf-8")
    externe = tmp_path / "externe"
    externe.mkdir()
    monkeypatch.setattr(jr, "_root", lambda: racine)
    monkeypatch.setattr(jr, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(jr, "admettre_lancement", lambda *a, **kw: {"ok": True, "lane": "default"})
    import nokido_agent.app.forge_sandbox_exec as sx
    monkeypatch.setattr(sx, "spawn_as_sandbox_detached", lambda *a, **kw: {"ok": True, "pid": 1})
    prov = {"LAFORGE_AGENT": "claude", "LAFORGE_WORKTREE": str(wt)}
    return wt, racine, externe, prov


def test_script_hors_worktree_refuse(env):
    wt, racine, _ext, prov = env
    r = jr.launch_job(str(racine / "hors.py"), provenance=prov)
    assert r["ok"] is False and "hors_worktree" in r["error"]


def test_argument_absolu_hors_worktree_refuse(env):
    wt, _r, ext, prov = env
    r = jr.launch_job(str(wt / "ok.py"), script_args=f'--out "{ext / "x.txt"}"', provenance=prov)
    assert r["ok"] is False and "chemin_absolu_hors_worktree" in r["error"] and "x.txt" in r["error"]


def test_git_C_hors_worktree_refuse(env):
    wt, _r, ext, prov = env
    r = jr.launch_job(str(wt / "ok.py"), script_args=f'git -C "{ext}" status', provenance=prov)
    assert r["ok"] is False and "git_C_hors_worktree" in r["error"]


@pytest.mark.parametrize("forme", ["> {c}", ">{c}", ">> {c}", "2>{c}"])
def test_redirection_hors_worktree_refusee(env, forme):
    wt, _r, ext, prov = env
    cible = str(ext / "r.txt")
    r = jr.launch_job(str(wt / "ok.py"), script_args=forme.format(c=cible), provenance=prov)
    assert r["ok"] is False and "redirection_hors_worktree" in r["error"]


def test_script_du_worktree_accepte(env):
    wt, _r, _e, prov = env
    # Cible de redirection ENTRE GUILLEMETS : un chemin a espaces non cite (tmp_path sous « Script python IA ») est
    # coupe par shlex et la garde le refuse a raison (ambigu = refus). Mesure 20/11 job_fa05e92e50f1.
    r = jr.launch_job(str(wt / "ok.py"), script_args=f'--in "{wt / "a.txt"}" --n 3 > "{wt / "o.txt"}"', provenance=prov)
    assert r["ok"] is True, r


def test_owner_accepte(env):
    _wt, racine, ext, _p = env
    r = jr.launch_job(str(racine / "hors.py"), script_args=f'--out "{ext / "x.txt"}"', provenance={"LAFORGE_AGENT": "owner"})
    assert r["ok"] is True, r
    r2 = jr.launch_job(str(racine / "hors.py"), script_args=f'--out "{ext / "x.txt"}"')
    assert r2["ok"] is True, r2
