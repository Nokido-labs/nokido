"""NR 18/11 : appel reel `journal_commits` apres redemarrage -> `"sha": "<redige>"`, `sha_lu` aussi. Le filtre
`\\b[0-9a-fA-F]{40,}\\b` (forge_pair_mcp.py:81, jetons hex) caviardait tout SHA git complet : le pair ne pouvait
verifier AUCUN commit (lire_vivant et carte_organes aussi). Un SHA sous une cle `sha`/`sha_lu` sort ABREGE (12) ;
toute autre suite hex >= 40 reste caviardee.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_pair_mcp as P  # noqa: E402

SHA = "0123456789abcdef0123456789abcdef01234567"


def test_sha_sous_sa_cle_sort_abrege_non_caviarde():
    out = P.rediger({"ok": True, "sha": SHA, "sha_lu": SHA, "commits": [{"sha": SHA}]}, "journal_commits")["contenu"]
    assert out.count(SHA[:12]) == 3 and SHA not in out and "<redige>" not in out, out


def test_hex_long_hors_cle_sha_reste_caviarde():
    out = P.rediger({"ok": True, "jeton": SHA}, "journal_commits")["contenu"]
    assert SHA not in out and SHA[:12] not in out and "<redige>" in out, out
