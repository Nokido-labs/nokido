"""NR 19/11 : un livrable ecrit dans un worktree de TACHE (nokido_worktrees/taches/<agent>_<tache>/...) n'est pas
« artefact ABSENT ».

Mesure : tache AGY job_449a2dd4 (marqueur `fake` ligne 111) jugee `failed` -- « fichier declare absent :
antigravity_1eb1ec25e38d/tests/nr/... » -- alors que la ligne etait modifiee : `_chemin_existe` ne cherchait que dans le
workdir de l'executeur (nokido_worktrees/antigravity) et le depot partage, jamais sous nokido_worktrees/taches.
Un chemin qui sort de toutes les racines (`..`) reste absent.
"""
import importlib.util
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]


@pytest.fixture()
def executeur(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("forge_task_executor_nr_wt_tache", RACINE / "tools" / "forge_task_executor.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    depot = tmp_path / "depot"
    depot.mkdir()
    base = tmp_path / "nokido_worktrees"
    (base / "antigravity").mkdir(parents=True)
    livrable = base / "taches" / "antigravity_1eb1ec25e38d" / "tests" / "nr" / "test_x_nr.py"
    livrable.parent.mkdir(parents=True)
    livrable.write_text("# livrable\n", encoding="utf-8")
    monkeypatch.setattr(mod, "ROOT", depot)
    monkeypatch.setattr(mod, "_racine_worktrees_taches", lambda: base / "taches")
    return mod, str(base / "antigravity"), tmp_path


def test_livrable_dans_le_worktree_de_tache_existe(executeur):
    mod, workdir, _ = executeur
    assert mod._chemin_existe(Path("antigravity_1eb1ec25e38d/tests/nr/test_x_nr.py"), workdir) is True
    assert mod._ref_declare_absent("antigravity_1eb1ec25e38d/tests/nr/test_x_nr.py", workdir) is None


def test_chemin_vraiment_absent_reste_absent(executeur):
    mod, workdir, _ = executeur
    assert mod._chemin_existe(Path("antigravity_1eb1ec25e38d/tests/nr/inexistant_nr.py"), workdir) is False


def test_sortie_par_points_reste_absente(executeur):
    mod, workdir, tmp = executeur
    (tmp / "hors.py").write_text("x", encoding="utf-8")
    assert mod._chemin_existe(Path("../../hors.py"), workdir) is False
