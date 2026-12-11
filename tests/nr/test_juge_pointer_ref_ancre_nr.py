"""NR : le juge pointer_ref doit accepter les ancres Markdown avec tiret (#ancre-cible)."""
from pathlib import Path

from tools.forge_task_executor import _ref_declare_absent


def test_ancre_tiret_presente_retourne_none(tmp_path: Path):
    md = tmp_path / "fichier.md"
    md.write_text("# Introduction\n\n## Ancre cible\n\nTexte.\n", encoding="utf-8")

    assert _ref_declare_absent("fichier.md#ancre-cible", str(tmp_path)) is None


def test_ancre_inexistante_retourne_ancre_absente(tmp_path: Path):
    md = tmp_path / "fichier.md"
    md.write_text("# Introduction\n\n## Ancre cible\n", encoding="utf-8")

    res = _ref_declare_absent("fichier.md#ancre-inexistante", str(tmp_path))
    assert res is not None
    assert res.startswith("ancre ABSENTE")
    assert "fichier declare absent" not in res


def test_fichier_absent_avec_ancre_retourne_fichier_absent(tmp_path: Path):
    res = _ref_declare_absent("chemin-absent.md#ancre", str(tmp_path))
    assert res is not None
    assert "fichier declare absent" in res
