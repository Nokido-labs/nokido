"""SLSA-BUILD-ISOL/EPHEM/CACHE : runner heberge ephemere, aucun cache modifiable lu par la release."""
import re
from pathlib import Path

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "release.yml"


def defauts(texte):
    d = []
    if re.search(r"self-hosted", texte, re.I):
        d.append("self-hosted")
    if re.search(r"uses:\s*actions/cache", texte):
        d.append("actions/cache")
    if re.search(r"enable-cache:\s*true", texte):
        d.append("uv-cache")
    if re.search(r"^\s*cache:\s*\S", texte, re.M):
        d.append("setup-cache")
    return d


def test_release_sans_selfhosted_ni_cache():
    t = WF.read_text(encoding="utf-8")
    assert defauts(t) == []
    assert "enable-cache: false" in t


def test_negatif_detection():
    assert defauts("runs-on: [self-hosted]\n") == ["self-hosted"]
    assert defauts("- uses: actions/cache@x\n  with:\n    cache: pip\n") == ["actions/cache", "setup-cache"]
