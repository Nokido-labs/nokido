# -*- coding: utf-8 -*-
"""NR 16/11 -- la veille des CLI reingere la doc quand le CLI CHANGE, pas seulement quand l'index bouge.

Mesure du 16/11 : CLI 2.1.319 -> 2.1.325, platform 916 pages publiees contre 568 ingerees. La reingestion ne
partait que sur « <cle>: DOC changee » (empreinte de l'index llms.txt) ; une nouvelle version change le CONTENU
de changelog.md sans toucher l'index -> rien ne repartait. Et le flux Atom d'AGY rend 404 (flux mort).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_cli_version_watch as w  # noqa: E402


def _domaines(changements):
    return sorted(d for _c, _u, d in w.domaines_a_reingerer(changements))


def test_version_du_binaire_claude_reingere_api_et_claude_code():
    assert _domaines(["claude: VERSION '2.1.319' -> '2.1.325'"]) == ["claude_code_docs", "claude_docs"]


def test_version_agy_et_doc_changee_et_flux_natif():
    assert _domaines(["antigravity: VERSION '1.2' -> '1.3'"]) == ["antigravity_docs"]
    assert _domaines(["mcp: DOC changee (a -> b, 10 -> 12 pages)"]) == ["mcp_docs"]
    assert _domaines(["claude_code: NOUVELLE VERSION v2.1.325"]) == ["claude_code_docs"]


def test_un_flux_illisible_ne_declenche_rien():
    assert _domaines(["opencode: flux illisible", "claude_code: flux illisible"]) == []


def test_flux_atom_agy_mort_retire():
    assert "antigravity" not in w.SOURCES_NATIVES
