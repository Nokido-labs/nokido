"""NR : tout job de workflow declenche par pull_request_target reste sur.

Un tel job tourne avec le contexte de la base (secrets, jeton en ecriture) :
il ne doit jamais recuperer le code de la PR, doit declarer ses permissions
et epingler ses actions par SHA de 40 hex. Lecture seule, aucun reseau.
"""
import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
SHA40 = re.compile(r"^[0-9a-f]{40}$")
PR_REF = re.compile(r"github\.(event\.pull_request\.head|head_ref)|refs/pull/", re.I)


def _triggers(doc):
    on = doc.get("on", doc.get(True))
    if isinstance(on, str):
        return {on}
    if isinstance(on, list):
        return set(on)
    return set(on or {})


def _prt_jobs():
    for wf in sorted(WORKFLOWS.glob("*.y*ml")):
        doc = yaml.safe_load(wf.read_text(encoding="utf-8")) or {}
        if "pull_request_target" not in _triggers(doc):
            continue
        for name, job in (doc.get("jobs") or {}).items():
            yield wf.name, doc, name, job or {}


def _violations():
    out = []
    for fname, doc, name, job in _prt_jobs():
        where = f"{fname}:{name}"
        if "permissions" not in job and "permissions" not in doc:
            out.append(f"{where}: pas de bloc permissions explicite")
        for step in job.get("steps") or []:
            uses = str(step.get("uses", ""))
            if uses:
                if uses.startswith("./"):
                    out.append(f"{where}: action locale (code de la PR) {uses}")
                    continue
                ref = uses.partition("@")[2]
                if not SHA40.match(ref):
                    out.append(f"{where}: action non epinglee par SHA: {uses}")
                if uses.startswith("actions/checkout"):
                    w = step.get("with") or {}
                    for key in ("ref", "repository"):
                        if PR_REF.search(str(w.get(key, ""))):
                            out.append(f"{where}: checkout d'une ref de PR ({key})")
    return out


def test_pull_request_target_jobs_sains():
    assert WORKFLOWS.is_dir()
    assert _violations() == []


def test_cla_est_bien_couvert():
    """Garde : cla.yml est detecte comme pull_request_target."""
    assert "cla.yml" in {f for f, *_ in _prt_jobs()}
