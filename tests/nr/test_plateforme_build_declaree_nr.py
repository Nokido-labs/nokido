"""SLSA-BUILD-PLAT-001 : plateforme de build et niveau vise declares, sans revendication."""
import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
DOC = RACINE / "docs" / "ci" / "PLATEFORME_BUILD_DECLARATION.md"


def verifier(texte, runner):
    manque = []
    if "GitHub Actions" not in texte:
        manque.append("plateforme")
    if "Build L3" not in texte or "objectif" not in texte.lower():
        manque.append("niveau vise")
    if runner not in texte:
        manque.append("runner")
    return manque


def _runner():
    t = (RACINE / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    return re.search(r"^\s*runs-on:\s*(ubuntu-[\w.]+)", t, re.M).group(1)


def test_declaration_presente():
    assert verifier(DOC.read_text(encoding="utf-8"), _runner()) == []


def test_negatif_doc_vide():
    assert set(verifier("rien", "ubuntu-24.04")) == {"plateforme", "niveau vise", "runner"}
