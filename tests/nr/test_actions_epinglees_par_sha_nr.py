"""SLSA-BUILD-PROC-001 : toute action `uses:` du workflow de release est epinglee par SHA."""
import re
from pathlib import Path

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows"
USES = re.compile(r"^\s*(?:-\s*)?uses:\s*(\S+)", re.M)
SHA = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")


def non_epinglees(texte):
    out = []
    for ref in USES.findall(texte):
        if ref.startswith("./") or ref.startswith("docker://"):
            continue
        if not SHA.match(ref):
            out.append(ref)
    return out


def test_release_actions_epinglees():
    assert non_epinglees((WF / "release.yml").read_text(encoding="utf-8")) == []


def test_negatif_tag_mobile_detecte():
    assert non_epinglees("steps:\n  - uses: actions/checkout@v4\n") == ["actions/checkout@v4"]
    assert non_epinglees("  - uses: a/b@" + "a" * 40 + " # v1\n") == []
