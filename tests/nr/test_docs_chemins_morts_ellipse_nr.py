"""NR 01/12 : forge_docs_chemins_morts sans argument PLANTAIT (audit Option 4, job_5f1d46b28265).

Un chemin de doc ecrit avec une ellipse (`.../brain/...`) : sous Windows `exists()` ignore les points finaux et repond
vrai, puis `iterdir()` leve WinError 3 sur le chemin litteral -> traceback, aucun rapport. Attendu : l'ellipse est un
EXEMPLE ; un dossier parent illisible donne ILLISIBLE (trois etats), jamais un plantage ni MORT par defaut.
"""
import importlib.util
import pathlib
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE.parent, RACINE):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))
_spec = importlib.util.spec_from_file_location("chemins_morts_nr", RACINE / "tools" / "forge_docs_chemins_morts.py")
cm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cm)


def test_ellipse_est_un_exemple(tmp_path):
    (tmp_path / "sandbox" / "agy_1" / "brain").mkdir(parents=True)
    etat, _ = cm.classer("sandbox/agy_1/brain/.../plan.md", tmp_path)
    assert etat == "EXEMPLE"


def test_dossier_parent_illisible_est_illisible(tmp_path, monkeypatch):
    (tmp_path / "docs_x").mkdir()

    def refuse(self):
        raise PermissionError("acces refuse")

    monkeypatch.setattr(pathlib.Path, "iterdir", refuse)
    etat, precision = cm.classer("docs_x/fiche_absente_nr.md", tmp_path)
    assert etat == "ILLISIBLE" and "PermissionError" in precision
