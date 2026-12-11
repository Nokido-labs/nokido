"""NR 10/12 : docs/INDEX.md ne liste que les docs SUIVIS par git.

L'index commite le 08/12 (3b9c3b8a1) avait ete genere depuis un arbre de travail sale : 1251 liens vers des docs non
suivis, irresolubles dans le clone propre du rejeu certifiant (test_a4_index_docs_a_jour_et_liens_resolus rouge), et
`--check` changeait de verdict selon le disque. Depot git jetable : un doc suivi, un non suivi.
"""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import forge_docs_index as DI  # noqa: E402


def _git(depot, *args):
    subprocess.run(["git", "-c", "safe.directory=*", "-C", str(depot), *args], check=True, capture_output=True)


@pytest.fixture()
def depot(tmp_path, monkeypatch):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "SUIVI_20261210.md").write_text("# suivi\n", encoding="utf-8")
    (tmp_path / "docs" / "BROUILLON_NON_SUIVI.md").write_text("# local\n", encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "docs/SUIVI_20261210.md")
    monkeypatch.setattr(DI, "ROOT", tmp_path)
    return tmp_path


def test_index_liste_le_doc_suivi(depot):
    assert "SUIVI_20261210.md" in DI.generer()


def test_index_ignore_le_doc_non_suivi(depot):
    assert "BROUILLON_NON_SUIVI.md" not in DI.generer()


def test_sans_git_repli_sur_le_disque(tmp_path, monkeypatch):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "ARCHIVE_SANS_GIT.md").write_text("# x\n", encoding="utf-8")
    monkeypatch.setattr(DI, "ROOT", tmp_path)
    # le tmp_path du bac vit DANS le depot Nokido : sans ceci git remonterait au depot parent
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "pas_de_depot"))
    assert DI._docs_suivis() is None
    assert "ARCHIVE_SANS_GIT.md" in DI.generer()
