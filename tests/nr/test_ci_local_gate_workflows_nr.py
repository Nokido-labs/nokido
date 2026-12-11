from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

TOOLS_DIR = Path(__file__).resolve().parents[2] / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ci_local  # noqa: E402


def _make_fake_bin(bin_dir: Path, name: str, exit_code: int, stdout: str = "", stderr: str = "") -> Path:
    """Create a cross-platform fake executable in bin_dir."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        script = bin_dir / f"{name}.cmd"
        lines = ["@echo off"]
        if stdout:
            for line in stdout.splitlines():
                lines.append(f"echo {line}")
        if stderr:
            for line in stderr.splitlines():
                lines.append(f"echo {line} 1>&2")
        lines.append(f"exit /b {exit_code}")
        script.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
        return script
    script = bin_dir / name
    body = ["#!/bin/sh"]
    if stdout:
        body.append(f"cat <<'EOF'\n{stdout}\nEOF")
    if stderr:
        body.append(f"cat <<'EOF' 1>&2\n{stderr}\nEOF")
    body.append(f"exit {exit_code}")
    script.write_text("\n".join(body) + "\n", encoding="utf-8")
    script.chmod(0o755)
    return script


def _setup_workflows(tmp_path: Path) -> Path:
    wf_dir = tmp_path / ".github" / "workflows"
    wf_dir.mkdir(parents=True, exist_ok=True)
    (wf_dir / "ci.yml").write_text("name: CI\non: workflow_dispatch\n", encoding="utf-8")
    return tmp_path


def test_binaire_absent_rend_illisible(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _setup_workflows(tmp_path)
    empty_bin = tmp_path / "empty_bin"
    empty_bin.mkdir()
    monkeypatch.setenv("NOKIDO_BIN", str(empty_bin))
    monkeypatch.setenv("PATH", str(empty_bin))

    rc = ci_local.run_workflows_gate(root=root)
    assert rc == ci_local.RC_ILLISIBLE
    assert rc != 0


def test_zizmor_high_rend_rouge(tmp_path: Path) -> None:
    root = _setup_workflows(tmp_path)
    bin_dir = tmp_path / "bin"
    _make_fake_bin(bin_dir, "actionlint", exit_code=0)
    # Format REEL de zizmor 1.33.1 --format=json : la severite vit sous `determinations` (mesure 02/12,
    # C:/tmp/ci_lint_20261201/zizmor_prive.json). Une fixture a `severity` en racine rendait le gate
    # toujours vert : 0 bloquant lu quoi que dise zizmor.
    zizmor_out = json.dumps([
        {"ident": "excessive-permissions", "desc": "too broad",
         "determinations": {"severity": "High", "confidence": "High"}}
    ])
    _make_fake_bin(bin_dir, "zizmor", exit_code=1, stdout=zizmor_out)

    env = {"NOKIDO_BIN": str(bin_dir), "PATH": str(bin_dir)}
    rc = ci_local.run_workflows_gate(root=root, env=env)
    assert rc == 1


def test_zizmor_low_only_et_actionlint_ok_rend_vert(tmp_path: Path) -> None:
    root = _setup_workflows(tmp_path)
    bin_dir = tmp_path / "bin"
    _make_fake_bin(bin_dir, "actionlint", exit_code=0)
    zizmor_out = json.dumps([
        {"ident": "minor-note", "desc": "informational",
         "determinations": {"severity": "Low", "confidence": "High"}}
    ])
    _make_fake_bin(bin_dir, "zizmor", exit_code=0, stdout=zizmor_out)

    env = {"NOKIDO_BIN": str(bin_dir), "PATH": str(bin_dir)}
    rc = ci_local.run_workflows_gate(root=root, env=env)
    assert rc == 0


def test_severite_illisible_rend_illisible(tmp_path: Path) -> None:
    """Liste BLANCHE : un constat dont la severite ne se lit pas n'est jamais compte sain."""
    root = _setup_workflows(tmp_path)
    bin_dir = tmp_path / "bin"
    _make_fake_bin(bin_dir, "actionlint", exit_code=0)
    zizmor_out = json.dumps([{"ident": "inconnu", "severity": "High", "desc": "format inattendu"}])
    _make_fake_bin(bin_dir, "zizmor", exit_code=1, stdout=zizmor_out)

    env = {"NOKIDO_BIN": str(bin_dir), "PATH": str(bin_dir)}
    assert ci_local.run_workflows_gate(root=root, env=env) == ci_local.RC_ILLISIBLE


def test_zero_constat_rend_vert(tmp_path: Path) -> None:
    root = _setup_workflows(tmp_path)
    bin_dir = tmp_path / "bin"
    _make_fake_bin(bin_dir, "actionlint", exit_code=0)
    _make_fake_bin(bin_dir, "zizmor", exit_code=0, stdout="[]")

    env = {"NOKIDO_BIN": str(bin_dir), "PATH": str(bin_dir)}
    rc = ci_local.run_workflows_gate(root=root, env=env)
    assert rc == 0
