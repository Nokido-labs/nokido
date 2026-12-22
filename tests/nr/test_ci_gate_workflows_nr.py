"""NR — gate workflows (actionlint + zizmor) dans la CI primaire (tools/ci_local.py)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS_DIR = Path(__file__).resolve().parents[2] / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ci_local  # noqa: E402


def _arbo_github(tmp_path: Path) -> Path:
    wf_dir = tmp_path / ".github" / "workflows"
    wf_dir.mkdir(parents=True, exist_ok=True)
    (wf_dir / "ci-selfhosted.yml").write_text(
        "name: CI\non: push\njobs:\n  gates:\n    runs-on: self-hosted\n",
        encoding="utf-8",
    )
    (tmp_path / ".github" / "zizmor.yml").write_text("rules: {}\n", encoding="utf-8")
    return tmp_path


class _FakePopen:
    def __init__(self, lines: list[str], returncode: int) -> None:
        self.stdout = iter(lines)
        self.pid = 12345
        self._returncode = returncode

    def wait(self) -> int:
        return self._returncode

    def kill(self) -> None:
        return None


@pytest.fixture()
def ci_isole(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    cible = tmp_path / "vitalite_gardes.json"
    monkeypatch.setattr(ci_local, "VITALITE", cible)
    monkeypatch.setattr(ci_local, "VITALITE_ATTENTE", cible)
    monkeypatch.setattr(ci_local, "_VITALITE_ETAT", "ABSENT")
    monkeypatch.setattr(ci_local, "_VITALITE_SOURCE", None)
    monkeypatch.setattr(ci_local, "_VITALITE_FRAICHEUR", "INCONNUE")
    monkeypatch.setattr(ci_local, "_VITALITE_PERIMETRE", "UNKNOWN")
    monkeypatch.setattr(ci_local, "_INCONCLUS", [])
    monkeypatch.setattr(ci_local, "_ONLY", [])
    monkeypatch.setattr(ci_local, "_CHRONO", [])
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setattr(ci_local, "_ecrire_ci_proof", lambda *a, **kw: None)
    monkeypatch.setattr(ci_local, "_inscrire_generation", lambda *a, **kw: None)
    monkeypatch.setattr(ci_local, "_ecrire_vitalite", lambda *a, **kw: None)
    return cible


def test_actionlint_absent_rend_illisible_avec_motif_et_jamais_vert(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _arbo_github(tmp_path)
    monkeypatch.setattr(
        ci_local,
        "which",
        lambda nom, path=None: None if nom == "actionlint" else "/fake/zizmor",
    )

    rc = ci_local.run_workflows_gate(root=root, env={"NOKIDO_BIN": "", "PATH": ""})
    out = capsys.readouterr().out
    assert rc == ci_local.RC_ILLISIBLE
    assert rc != 0
    assert "ILLISIBLE" in out
    assert "actionlint absent" in out


def test_zizmor_absent_rend_illisible_avec_motif(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _arbo_github(tmp_path)
    monkeypatch.setattr(
        ci_local,
        "which",
        lambda nom, path=None: "/fake/actionlint" if nom == "actionlint" else None,
    )

    rc = ci_local.run_workflows_gate(root=root, env={"NOKIDO_BIN": "", "PATH": ""})
    out = capsys.readouterr().out
    assert rc == ci_local.RC_ILLISIBLE
    assert rc != 0
    assert "ILLISIBLE" in out
    assert "zizmor absent" in out


def test_verdict_global_refuse_illisible_workflows_jamais_vert(
    ci_isole: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert ci_local._critique("workflows (actionlint + zizmor)") is True
    monkeypatch.setattr(
        ci_local.subprocess,
        "Popen",
        lambda *a, **kw: _FakePopen(
            ["ILLISIBLE : actionlint absent (NOKIDO_BIN/PATH)\n"],
            ci_local.RC_ILLISIBLE,
        ),
    )

    res = ci_local._run(
        "workflows (actionlint + zizmor)",
        ["fake"],
        blocking=True,
        rc_non_mesure=(ci_local.RC_ILLISIBLE,),
    )
    verdict = ci_local._summary([res])
    out = capsys.readouterr().out.lower()
    assert verdict == 1
    assert (
        ci_local.verdicts_pour_generation([res], ci_local._INCONCLUS)[
            "workflows (actionlint + zizmor)"
        ]
        == "NON_MESURE"
    )
    assert "non mesure" in out
    assert "workflows" in out


def test_rc_0_rend_vert_et_invoque_actionlint_puis_zizmor_sur_dot_github(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _arbo_github(tmp_path)
    monkeypatch.setattr(ci_local, "which", lambda nom, path=None: f"/fake/{nom}")
    appels: list[list[str]] = []

    def _fake_run(cmd, **kw):
        appels.append(list(cmd))
        stdout = "[]" if len(appels) == 2 else ""
        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

    monkeypatch.setattr(ci_local.subprocess, "run", _fake_run)

    rc = ci_local.run_workflows_gate(root=root, env={"NOKIDO_BIN": "", "PATH": ""})
    assert rc == 0
    assert len(appels) == 2
    assert appels[0][0] == "/fake/actionlint"
    assert str(root / ".github" / "workflows" / "ci-selfhosted.yml") in appels[0]
    assert appels[1][0] == "/fake/zizmor"
    assert "--offline" in appels[1]
    assert "--config" in appels[1]
    assert str(root / ".github" / "zizmor.yml") in appels[1]
    assert appels[1][-1] == str(root / ".github")


def test_actionlint_rc_1_rend_rouge_avec_diagnostic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _arbo_github(tmp_path)
    monkeypatch.setattr(ci_local, "which", lambda nom, path=None: f"/fake/{nom}")

    def _fake_run(cmd, **kw):
        if "actionlint" in str(cmd[0]):
            return subprocess.CompletedProcess(
                cmd,
                1,
                stdout=".github/workflows/ci-selfhosted.yml:12:5: unexpected key 'foo'\n",
                stderr="",
            )
        return subprocess.CompletedProcess(cmd, 0, stdout="[]", stderr="")

    monkeypatch.setattr(ci_local.subprocess, "run", _fake_run)

    rc = ci_local.run_workflows_gate(root=root, env={"NOKIDO_BIN": "", "PATH": ""})
    out = capsys.readouterr().out
    assert rc == 1
    assert "unexpected key 'foo'" in out


def test_zizmor_rc_1_bloquant_rend_rouge_avec_diagnostic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _arbo_github(tmp_path)
    monkeypatch.setattr(ci_local, "which", lambda nom, path=None: f"/fake/{nom}")
    zizmor_out = json.dumps(
        [
            {
                "ident": "template-injection",
                "desc": "code injection via github.head_ref",
                "determinations": {"severity": "High", "confidence": "High"},
            }
        ]
    )

    def _fake_run(cmd, **kw):
        if "actionlint" in str(cmd[0]):
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        return subprocess.CompletedProcess(cmd, 1, stdout=zizmor_out, stderr="")

    monkeypatch.setattr(ci_local.subprocess, "run", _fake_run)

    rc = ci_local.run_workflows_gate(root=root, env={"NOKIDO_BIN": "", "PATH": ""})
    out = capsys.readouterr().out
    assert rc == 1
    assert "template-injection" in out
    assert "code injection via github.head_ref" in out


def test_gate_workflows_enregistre_dans_mode_defaut_ci_primaire(
    ci_isole: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "argv", ["ci_local", "--no-tests", "--no-mutation"])
    monkeypatch.setenv("LAFORGE_UI_AUTO", "0")
    monkeypatch.setattr(ci_local, "_has", lambda mod: False)
    monkeypatch.setattr(ci_local, "which", lambda nom, path=None: None)
    monkeypatch.setattr(ci_local, "_ast_bunker", lambda: ("ast-bunker", True))
    monkeypatch.setattr(
        ci_local, "_mesure_archi_lint_deportee", lambda: (True, True, "mock")
    )
    monkeypatch.setattr(ci_local, "_mesure_pip_audit_deportee", lambda: (True, "mock"))
    monkeypatch.setattr(ci_local, "_webhub_repond", lambda: (False, "mock"))
    monkeypatch.setattr(ci_local, "_ui_doit_tourner", lambda *a, **kw: (False, "mock"))
    monkeypatch.setattr(ci_local, "_summary", lambda *a, **kw: 0)

    appels_gates: list[tuple[str, list[str], bool, tuple]] = []

    def _fake_run(
        name,
        cmd,
        blocking,
        env=None,
        rc_non_mesure=(),
        motifs_non_mesure=(),
        timeout_s=None,
        veilleur=None,
        veille_periode_s=30.0,
        cwd=None,
        rss_cap_mb=None,
        job_attacher=None,
        job_fermer=None,
        verifier_oom_job=None,
    ):
        appels_gates.append((name, list(cmd), bool(blocking), tuple(rc_non_mesure)))
        return (name, True)

    monkeypatch.setattr(ci_local, "_run", _fake_run)

    assert ci_local._main_impl() == 0
    wf_gates = [g for g in appels_gates if g[0].startswith("workflows")]
    assert len(wf_gates) == 1
    name, cmd, blocking, rc_non_mesure = wf_gates[0]
    assert blocking is True
    assert ci_local.RC_ILLISIBLE in rc_non_mesure
    assert "run_workflows_gate" in " ".join(str(c) for c in cmd)
    assert ci_local._critique(name) is True
    assert "workflows" not in ci_local._SUPPLEANTS
