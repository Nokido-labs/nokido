"""NR: provenance (LAFORGE_AGENT, LAFORGE_AGENT_CHANNEL) propagee par launch_job."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import forge_job_runner as jr  # noqa: E402


def _patch_launch_env(monkeypatch, tmp_path: Path, captured: list[dict]):
    script = tmp_path / "dummy_job.py"
    script.write_text("print('ok')\n", encoding="utf-8")

    monkeypatch.setattr(jr, "_root", lambda: tmp_path)
    monkeypatch.setattr(jr, "admettre_lancement", lambda *a, **kw: {"ok": True, "lane": "default"})

    def fake_spawn(cmd, log_f, err_f, online=False, env_extra=None):
        captured.append({"cmd": cmd, "online": online, "env_extra": env_extra})
        return {"ok": True, "pid": 12345}

    import nokido_agent.app.forge_sandbox_exec as sb_exec
    monkeypatch.setattr(sb_exec, "spawn_as_sandbox_detached", fake_spawn)
    return script


def test_launch_job_provenance_fusionnee_avec_jeton(monkeypatch, tmp_path):
    captured = []
    script = _patch_launch_env(monkeypatch, tmp_path, captured)

    res = jr.launch_job(
        str(script),
        jeton_factory=lambda jid, script="": f"tok-{jid}",
        provenance={"LAFORGE_AGENT": "CLAUDE", "LAFORGE_AGENT_CHANNEL": "HUB_JOB"},
    )
    assert res["ok"] is True
    assert len(captured) == 1
    env_extra = captured[0]["env_extra"]
    assert env_extra["NOKIDO_JOB_SUBJECT_TOKEN"].startswith("tok-")
    assert "NOKIDO_JOB_ID" in env_extra
    assert env_extra["LAFORGE_AGENT"] == "CLAUDE"
    assert env_extra["LAFORGE_AGENT_CHANNEL"] == "HUB_JOB"


def test_launch_job_provenance_none_aucune_cle_laforge(monkeypatch, tmp_path):
    captured = []
    script = _patch_launch_env(monkeypatch, tmp_path, captured)

    res = jr.launch_job(
        str(script),
        jeton_factory=lambda jid, script="": f"tok-{jid}",
        provenance=None,
    )
    assert res["ok"] is True
    env_extra = captured[0]["env_extra"]
    assert not any(k.startswith("LAFORGE_") for k in env_extra)


def test_launch_job_provenance_filtre_cles_non_autorisees(monkeypatch, tmp_path):
    captured = []
    script = _patch_launch_env(monkeypatch, tmp_path, captured)

    res = jr.launch_job(
        str(script),
        jeton_factory=lambda jid, script="": f"tok-{jid}",
        provenance={
            "LAFORGE_AGENT": "AGY",
            "NOKIDO_JOB_SUBJECT_TOKEN": "ECRASE_INTERDIT",
            "AUTRE_CLE": "interdit",
        },
    )
    assert res["ok"] is True
    env_extra = captured[0]["env_extra"]
    assert env_extra["LAFORGE_AGENT"] == "AGY"
    assert env_extra["NOKIDO_JOB_SUBJECT_TOKEN"].startswith("tok-")
    assert "AUTRE_CLE" not in env_extra
