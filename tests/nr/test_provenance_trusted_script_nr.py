"""NR (18/11, GO owner) : run trusted_script transmet l'identite authentifiee de l'appelant (canal HUB_TRUSTED).

Preuve reelle du defaut : la reconciliation cf9ac8859, lancee par trusted_script, notait `GIT:user|RECONCILE`
(repli git) au lieu de l'identite OAuth : _handle_trusted_script ne posait aucune provenance, et
spawn_as_trusted n'avait pas d'env_extra. Appelant non identifiable -> rien pose (UNKNOWN conserve).
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_sandbox_exec as sx  # noqa: E402
from nokido_agent.app.forge_mcp_registry import ToolRegistry  # noqa: E402


def test_spawn_as_trusted_transmet_env_extra(monkeypatch):
    vu = {}

    def _faux(command, **kw):
        vu.update(kw)
        return {"exit_code": 0}

    monkeypatch.setattr(sx, "spawn_as_sandbox", _faux)
    sx.spawn_as_trusted("echo x", timeout=5, env_extra={"LAFORGE_AGENT": "A"})
    # La provenance passe intacte ; le PYTHONPATH racine s'y ajoute depuis le 04/12 (test_trusted_pythonpath_racine_nr).
    assert vu["env_extra"]["LAFORGE_AGENT"] == "A"
    assert set(vu["env_extra"]) <= {"LAFORGE_AGENT", "PYTHONPATH"}
    assert vu["user"] == sx.USER_TRUSTED


def _lancer(monkeypatch, agent):
    vu = {}

    def _faux_trusted(cmd, timeout=120, classe="NORMAL", env_extra=None):
        vu["env_extra"] = env_extra
        return {"exit_code": 0, "timed_out": False, "sandbox_user": "T", "stdout": "", "stderr": ""}

    monkeypatch.setattr(sx, "spawn_as_trusted", _faux_trusted)
    monkeypatch.setattr(sx, "trusted_ready", lambda: (True, ""))
    # La porte de confiance (suivi + propre vs HEAD) n'est pas l'objet du test, et depend du compte
    # (job bac a sable : git refuse le depot sans safe.directory -> faux rouge, job_fbb3bd7c852c).
    import subprocess as _sp
    _vrai_run = _sp.run

    def _run(cmd, *a, **k):
        if isinstance(cmd, list) and cmd and cmd[0] == "git":
            return _sp.CompletedProcess(cmd, 0, "", "")
        return _vrai_run(cmd, *a, **k)

    monkeypatch.setattr(_sp, "run", _run)
    reg = ToolRegistry.__new__(ToolRegistry)
    reg.root = ROOT
    out = asyncio.run(reg._handle_trusted_script({"path": "tools/forge_merge_gate.py", "script_args": "--help"},
                                                 agent, 0))
    assert not out.startswith("ERR"), out
    return vu


def test_trusted_script_pose_identite_et_canal(monkeypatch):
    vu = _lancer(monkeypatch, "oauth_client_x")
    assert vu["env_extra"] == {"LAFORGE_AGENT": "OAUTH_CLIENT_X", "LAFORGE_AGENT_CHANNEL": "HUB_TRUSTED"}


def test_trusted_script_appelant_inconnu_ne_pose_rien(monkeypatch):
    vu = _lancer(monkeypatch, "")
    assert vu["env_extra"] is None
