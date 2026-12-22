"""NR A30-2 (audit z.ai v2) : gitleaks + semgrep BLOQUANTS dans le depot public. Deux audits ont releve « aucune
occurrence » ; ce test empeche le retour du trou (workflow absent du dist, continue-on-error, binaire non verifie)."""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

_RACINE = Path(__file__).resolve().parents[2]
_WF = _RACINE / ".github" / "workflows" / "scan-securite.yml"
if str(_RACINE / "tools") not in sys.path:
    sys.path.insert(0, str(_RACINE / "tools"))


def _wf() -> dict:
    return yaml.safe_load(_WF.read_text(encoding="utf-8"))


def test_workflow_part_dans_le_dist():
    import forge_dist_publish as D
    assert ".github/workflows/scan-securite.yml" in D.WORKFLOWS_DIST


def test_declencheurs_push_et_pr():
    on = _wf().get(True) or _wf().get("on")  # PyYAML lit la cle `on` comme le booleen True
    assert "push" in on and "pull_request" in on


def test_aucun_pas_non_bloquant():
    for nom, job in _wf()["jobs"].items():
        assert not job.get("continue-on-error"), nom
        for pas in job["steps"]:
            assert not pas.get("continue-on-error"), (nom, pas.get("name"))


def test_gitleaks_figee_et_verifiee_sur_l_arbre():
    src = _WF.read_text(encoding="utf-8")
    assert 'GL_VERSION: "' in src and "sha256sum -c" in src
    assert "dir . --config .gitleaks.toml" in src and "--redact" in src


def test_semgrep_regles_securite_en_erreur():
    src = _WF.read_text(encoding="utf-8")
    assert "--config .semgrep/securite_bloquante.yml --error" in src
    assert (_RACINE / ".semgrep" / "securite_bloquante.yml").exists()
