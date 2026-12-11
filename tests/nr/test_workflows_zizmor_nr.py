"""Tests de non-regression zizmor sur les workflows GitHub Actions (Python pur)."""

from __future__ import annotations

from pathlib import Path
import re

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS_DIR = ROOT / ".github" / "workflows"
PUSH_RE = re.compile(r"\bgit\s+(push|commit|tag)\b")


def _iter_workflows() -> list[tuple[str, dict]]:
    """Charge tous les fichiers YAML de .github/workflows."""
    items: list[tuple[str, dict]] = []
    for path in sorted(WORKFLOWS_DIR.glob("*.yml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            items.append((path.name, data))
    return items


def _job_pushes(job: dict) -> bool:
    """Retourne True si un step du job execute git push/commit/tag."""
    for step in job.get("steps") or []:
        if not isinstance(step, dict):
            continue
        run_cmd = step.get("run")
        if isinstance(run_cmd, str) and PUSH_RE.search(run_cmd):
            return True
    return False


def test_no_expression_in_run() -> None:
    """(a) Aucune expression ${{ dans un run: d'aucun workflow."""
    offenders: list[str] = []
    for name, data in _iter_workflows():
        jobs = data.get("jobs") or {}
        for job_id, job in jobs.items():
            if not isinstance(job, dict):
                continue
            for idx, step in enumerate(job.get("steps") or []):
                if not isinstance(step, dict):
                    continue
                run_cmd = step.get("run")
                if isinstance(run_cmd, str) and "${{" in run_cmd:
                    offenders.append(f"{name}:{job_id}:step[{idx}]")
    assert not offenders, f"Expressions ${{{{ interdites dans run: {offenders}"


def test_checkout_persist_credentials_false_on_non_push_jobs() -> None:
    """(b) Tout actions/checkout d'un job qui ne pousse pas porte persist-credentials: false."""
    offenders: list[str] = []
    for name, data in _iter_workflows():
        jobs = data.get("jobs") or {}
        for job_id, job in jobs.items():
            if not isinstance(job, dict) or _job_pushes(job):
                continue
            for idx, step in enumerate(job.get("steps") or []):
                if not isinstance(step, dict):
                    continue
                uses = step.get("uses") or ""
                if isinstance(uses, str) and uses.startswith("actions/checkout@"):
                    with_cfg = step.get("with") or {}
                    if with_cfg.get("persist-credentials") is not False:
                        offenders.append(f"{name}:{job_id}:step[{idx}]")
    assert not offenders, f"actions/checkout sans persist-credentials: false: {offenders}"


def test_release_setup_uv_disable_cache() -> None:
    """(c) Le setup-uv de release.yml porte enable-cache: false."""
    release_path = WORKFLOWS_DIR / "release.yml"
    data = yaml.safe_load(release_path.read_text(encoding="utf-8"))
    found = False
    for job in (data.get("jobs") or {}).values():
        if not isinstance(job, dict):
            continue
        for step in job.get("steps") or []:
            if not isinstance(step, dict):
                continue
            uses = step.get("uses") or ""
            if isinstance(uses, str) and uses.startswith("astral-sh/setup-uv@"):
                found = True
                with_cfg = step.get("with") or {}
                assert with_cfg.get("enable-cache") is False, (
                    "astral-sh/setup-uv dans release.yml doit porter enable-cache: false"
                )
    assert found, "astral-sh/setup-uv introuvable dans release.yml"
