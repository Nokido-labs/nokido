from __future__ import annotations

from pathlib import Path

from tools.forge_test_coverage_matrix import chemins_test_cites_manquants


def test_referenced_test_files_exist_nr(tmp_path: Path) -> None:
    """Verifie OK, MANQUANT et INCERTAIN sur des documents factices dans tmp_path."""
    existing = tmp_path / "tests" / "nr" / "test_present_nr.py"
    existing.parent.mkdir(parents=True, exist_ok=True)
    existing.write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    doc_md = tmp_path / "docs" / "guide.md"
    doc_md.parent.mkdir(parents=True, exist_ok=True)
    doc_md.write_text(
        "Voir tests/nr/test_present_nr.py et tests/nr/test_absent_nr.py.\n",
        encoding="utf-8",
    )

    consigne_md = tmp_path / "sandbox" / "consignes" / "item.md"
    consigne_md.parent.mkdir(parents=True, exist_ok=True)
    consigne_md.write_text(
        "Motif glob: tests/nr/test_*.py et ellipsis tests/.../test_autre.py.\n",
        encoding="utf-8",
    )

    roadmap_vals = ["tests/unit/test_roadmap_missing.py"]

    res = chemins_test_cites_manquants([doc_md, consigne_md, *roadmap_vals], root=tmp_path)

    assert res["ok"] == ["tests/nr/test_present_nr.py"]
    assert res["manquant"] == [
        "tests/nr/test_absent_nr.py",
        "tests/unit/test_roadmap_missing.py",
    ]
    assert res["incertain"] == [
        "tests/.../test_autre.py",
        "tests/nr/test_*.py",
    ]
