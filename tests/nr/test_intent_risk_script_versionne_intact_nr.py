"""NR owner 15/12 (« trop de demandes tray, ce genre de demande devrait passer direct ») : un script run_job SUIVI par
git dans le depot Nokido et IDENTIQUE a HEAD n'est plus scanne (il a franchi les gates de commit) ; le scan reste pour
un script hors depot, non suivi ou modifie. Mesure : `tools/forge_dist_publish.py` (rmtree de son clone C:/tmp)
renegociait a chaque rebuild du dist (3 Oui au tray pour un seul rebuild a blanc).

Securite : seule la racine du depot Nokido compte. Un script committe dans un AUTRE depot git (C:/tmp/x/.git) reste
scanne, sinon un depot jetable suffirait a contourner le garde. Toute incertitude (git en echec, delai) = scan.
"""
# pylint: disable=missing-function-docstring,redefined-outer-name,protected-access
import subprocess
from pathlib import Path

import pytest

from nokido_agent.app import forge_intent_risk as ir

ROOT = Path(ir.__file__).resolve().parents[1]


def _git(d, *a):
    subprocess.run(["git", "-C", str(d), *a], check=True, capture_output=True, text=True, errors="replace")


@pytest.fixture
def depot(tmp_path):
    d = tmp_path / "Nokido"
    d.mkdir()
    _git(d, "init", "-q")
    _git(d, "config", "user.email", "nr@exemple.invalid")
    _git(d, "config", "user.name", "nr")
    (d / "outil.py").write_text("import shutil\nshutil.rmtree('C:/tmp/clone')\n", encoding="utf-8")
    _git(d, "add", "outil.py")
    _git(d, "commit", "-q", "-m", "outil")
    return d


def test_suivi_et_intact_passe(depot):
    assert ir._script_versionne_intact(depot / "outil.py", racine=depot) is True


def test_modifie_est_scanne(depot):
    (depot / "outil.py").write_text("import shutil\nshutil.rmtree('C:/')\n", encoding="utf-8")
    assert ir._script_versionne_intact(depot / "outil.py", racine=depot) is False


def test_modifie_puis_indexe_est_scanne(depot):
    (depot / "outil.py").write_text("import shutil\nshutil.rmtree('C:/')\n", encoding="utf-8")
    _git(depot, "add", "outil.py")
    assert ir._script_versionne_intact(depot / "outil.py", racine=depot) is False


def test_non_suivi_est_scanne(depot):
    (depot / "nouveau.py").write_text("import shutil\nshutil.rmtree('C:/')\n", encoding="utf-8")
    assert ir._script_versionne_intact(depot / "nouveau.py", racine=depot) is False


def test_un_autre_depot_ne_compte_pas(depot, tmp_path):
    """Le contournement : un script committe dans un depot jetable, hors de la racine Nokido."""
    assert ir._script_versionne_intact(depot / "outil.py", racine=tmp_path / "ailleurs") is False


def test_git_illisible_est_scanne(depot, monkeypatch):
    def echec(*a, **k):
        raise OSError("git absent")
    monkeypatch.setattr(ir.subprocess, "run", echec)
    assert ir._script_versionne_intact(depot / "outil.py", racine=depot) is False


def test_chemin_reel_outil_versionne_du_depot_non_scanne():
    """Chemin REEL : un outil committe et intact de ce depot ne renvoie aucun contenu a scanner."""
    rel = "tools/forge_dist_publish.py"
    propre = subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", "HEAD", "--", rel]).returncode == 0
    if not propre:
        pytest.skip("forge_dist_publish.py modifie localement : le cas positif reel ne s'observe pas ici")
    assert ir._contenu_run_job("run", {"action": "run_job", "path": rel}) is None


def test_chemin_reel_script_hors_depot_toujours_scanne(tmp_path):
    s = tmp_path / "job.py"
    s.write_text("import shutil\nshutil.rmtree('C:/')\n", encoding="utf-8")
    assert "rmtree" in (ir._contenu_run_job("run", {"action": "run_job", "path": str(s)}) or "")
