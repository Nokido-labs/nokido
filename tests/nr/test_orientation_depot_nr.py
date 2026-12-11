# -*- coding: utf-8 -*-
"""NR -- 26/11, audit z.ai d'orientabilite du miroir (v0.21.0) : ce qu'un agent froid lit d'abord doit exister et
dire vrai. Chaque test nomme le point de l'audit qu'il verrouille."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _lire(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_a2_agents_md_declare_la_hierarchie_et_le_clone_froid():
    t = _lire("AGENTS.md")
    assert "Hiérarchie des points d'entrée" in t
    assert "Clone froid" in t


def test_d1_contributing_unique_et_juste():
    assert not (ROOT / "docs" / "CONTRIBUTING.md").exists(), "homonyme : docs/COMMIT_MESSAGES.md"
    assert (ROOT / "docs" / "COMMIT_MESSAGES.md").exists()
    assert "cd Nokido\n" not in _lire("CONTRIBUTING.md"), "le clone cree le repertoire nokido"


def test_d2_mirror_md_dit_la_provenance():
    t = _lire("MIRROR.md")
    assert "Curated snapshot of source" in t and "github.com/Nokido-labs/nokido" in t


def test_a6_wiki_19_ne_dit_plus_aucun_pack_publie():
    assert "no pack has been published yet" not in _lire("docs/wiki/19-Knowledge-Pack.md")
    assert "aucun pack n'a encore été publié" not in _lire("docs/wiki/19-Knowledge-Pack.fr.md")


def test_d7_adr_ranges_et_indexes():
    assert not list((ROOT / "docs").glob("ADR-*.md")), "les ADR vivent dans docs/adr/"
    index = _lire("docs/adr/README.md")
    for f in (ROOT / "docs" / "adr").glob("[0-9][0-9][0-9]-*.md"):
        assert f.name in index, f.name


def test_d8_editorconfig_120_colonnes():
    assert "max_line_length = 120" in _lire(".editorconfig")


def test_a1_a4_d5_d6_livrables_presents():
    for rel in ("llms.txt", "llms-full.txt", "docs/INDEX.md", "docs/README.md",
                "tests/README.md", "app/README.md", "tools/README.md"):
        assert (ROOT / rel).is_file(), rel


def _generateur(nom):
    import importlib
    import sys
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    return importlib.import_module(nom)


def test_a1_llms_txt_a_jour():
    assert _generateur("forge_llms_txt").main(["--check"]) == 0


def test_a4_index_docs_a_jour_et_liens_resolus():
    assert _generateur("forge_docs_index").main(["--check"]) == 0
    import re
    for cible in re.findall(r"\]\(([^)]+)\)", _lire("docs/INDEX.md")):
        assert (ROOT / "docs" / cible).exists(), cible


def test_a3_glossaire():
    glossaire = ROOT / "docs" / "GLOSSAIRE.md"
    assert glossaire.exists(), "docs/GLOSSAIRE.md cite par AGENTS.md doit exister"
    lignes_table = []
    for raw in glossaire.read_text(encoding="utf-8").splitlines():
        s = raw.strip()
        if not s.startswith("|") or not s.endswith("|"):
            continue
        cellules = [c.strip() for c in s.strip("|").split("|")]
        if len(cellules) != 4:
            continue
        if cellules[0].lower() == "terme" or all(set(c) <= {"-", ":"} and c for c in cellules):
            continue
        lignes_table.append(cellules)
    assert len(lignes_table) >= 60, f"glossaire trop court : {len(lignes_table)} < 60"
    manquants = []
    for terme, definition, ssot_cell, piege in lignes_table:
        assert terme and definition and piege, f"ligne incomplete pour {terme!r}"
        chemin = ssot_cell.strip("`").strip()
        assert chemin and not chemin.startswith("/") and ":" not in chemin, (
            f"chemin SSoT non relatif pour {terme!r}: {chemin!r}"
        )
        if not (ROOT / chemin).exists():
            manquants.append((terme, chemin))
    assert not manquants, f"chemins SSoT absents du depot : {manquants}"
    assert "GLOSSAIRE.md" in _lire("docs/FAQ.md"), "docs/FAQ.md doit renvoyer vers GLOSSAIRE.md"

