"""cla.yml est declenche par du contenu de tiers (issue_comment, pull_request_target) avec GITHUB_TOKEN en ecriture :
il ne garde QUE les permissions requises par l'action CLA (audit docs/ci/AUDIT_WORKFLOWS_2026-12-18.md, revue externe
18/12) : contents (signatures dans ce depot, branche cla-signatures), pull-requests (commentaires), statuses (statut de
commit). `actions: write` n'est pas utilise par l'action et est retire ; toute permission ajoutee doit l'etre ici."""
from __future__ import annotations

from pathlib import Path

import yaml

_WF = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "cla.yml"
_ADMISES = {"contents": "write", "pull-requests": "write", "statuses": "write"}


def test_cla_permissions_exactement_les_requises():
    wf = yaml.safe_load(_WF.read_text(encoding="utf-8"))
    assert wf["permissions"] == _ADMISES
    for job in wf["jobs"].values():
        assert "permissions" not in job or set(job["permissions"].items()) <= set(_ADMISES.items())
