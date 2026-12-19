"""NR C12 : le releve de reglages existe, est date, et est EXCLU de la distribution publique."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import forge_git_egress as E  # noqa: E402

DOC = "docs/ci/RELEVE_REGLAGES_GITHUB_2026-12-17.md"


def _public():
    m = json.loads((ROOT / ".git-publish-rules.json").read_text(encoding="utf-8"))
    return m["profiles"]["public"]["blocked_paths"]


def test_releve_present_date_et_dit_ses_limites():
    t = (ROOT / DOC).read_text(encoding="utf-8")
    assert re.search(r"2026-12-17", t) and "17/12/2026" in t
    assert "non re-mesur" in t.lower() or "pas re-mesur" in t.lower()
    for rid in ("REPO-ID", "ACCESS", "HISTORY", "PROTECTED-REFS"):
        assert f"SLSA-SRC-{rid}" in t


def test_releve_exclu_de_la_distribution_publique():
    assert E._path_blocked(DOC, _public()) is not None


def test_negatif_un_doc_publie_nomme_reste_libre():
    assert E._path_blocked("docs/FAQ.md", _public()) is None
