"""NR (16/12, revue du pairdoc:mcp_processus_20261216) -- le code parle l'API v1 du SDK MCP (FastMCP, mcp.server,
mcp.types) mais pyproject declarait `mcp>=1.30.0` sans borne haute : une installation fraiche du paquet publie pouvait
resoudre une 2.x. Toute declaration `mcp` du pyproject porte une borne `<2` tant que la migration v2 n'est pas faite
(decision distincte). Plancher 1.30.0 garde : GHSA-84m7-p3x7-pcfv."""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _declarations_mcp():
    data = tomllib.loads((RACINE / "pyproject.toml").read_text(encoding="utf-8"))
    projet = data.get("project", {})
    listes = [projet.get("dependencies", [])] + list(projet.get("optional-dependencies", {}).values())
    return [d for liste in listes for d in liste if re.match(r"mcp\s*[<>=~!\[]", d)]


def test_au_moins_une_declaration_mcp():
    assert _declarations_mcp(), "aucune declaration mcp lue dans pyproject : le NR ne prouverait rien"


def test_chaque_declaration_mcp_est_bornee_sous_2():
    for d in _declarations_mcp():
        assert "<2" in d.replace(" ", ""), "declaration mcp sans borne <2 : %r" % d


def test_plancher_securite_garde():
    for d in _declarations_mcp():
        assert ">=1.30.0" in d.replace(" ", ""), "plancher GHSA-84m7-p3x7-pcfv perdu : %r" % d
