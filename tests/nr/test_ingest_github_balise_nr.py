"""NR 09/12 : forge_ingest_github_repo --ref accepte une BALISE sous la forme refs/tags/<nom>.

Paye le 09/12 : `--ref v1.2` (balise SLSA) construisait .../tar.gz/refs/heads/v1.2 -> HTTP 404, l'ingestion de la
spec normative echouait. Branche et commit epingle gardent leur forme.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _module():
    spec = importlib.util.spec_from_file_location("ingest_github_balise_nr",
                                                  RACINE / "tools" / "forge_ingest_github_repo.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_une_balise_se_telecharge_comme_une_balise():
    m = _module()
    assert m.url_tarball("slsa-framework", "slsa", "refs/tags/v1.2") == (
        "https://codeload.github.com/slsa-framework/slsa/tar.gz/refs/tags/v1.2")


def test_branche_et_commit_inchanges():
    m = _module()
    sha = "19e4e2f005f871270c4f555fc47afecfb37f3efe"
    assert m.url_tarball("o", "r", sha) == "https://codeload.github.com/o/r/tar.gz/" + sha
    assert m.url_tarball("o", "r", "main") == "https://codeload.github.com/o/r/tar.gz/refs/heads/main"
