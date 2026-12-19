"""SLSA-BUILD-HOSTED : release.yml ne tourne que sur runner heberge GitHub, jamais self-hosted."""
import re
from pathlib import Path

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows"
RUNS = re.compile(r"^\s*runs-on:\s*(.+?)\s*$", re.M)


def runners_non_herberges(texte):
    return [r for r in RUNS.findall(texte)
            if "self-hosted" in r.lower()
            or not (r.startswith("ubuntu-") or r.startswith("${{ matrix.os"))]


def test_release_runners_herberges():
    assert runners_non_herberges((WF / "release.yml").read_text(encoding="utf-8")) == []


def test_negatif_selfhosted_detecte():
    assert runners_non_herberges("    runs-on: [self-hosted]\n") == ["[self-hosted]"]
    assert runners_non_herberges("    runs-on: ubuntu-24.04\n") == []
