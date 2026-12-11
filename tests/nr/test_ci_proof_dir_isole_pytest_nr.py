"""NR P0-A3 : sous pytest, jamais d'ecriture dans le VRAI repertoire de preuve."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import ci_local  # noqa: E402


def test_conftest_force_un_repertoire_temporaire_de_session():
    # 09/12 : sous le bac a sable du hub, TEMP = <depot>/sandbox/workspace/tmp (ignore par git) ; « hors depot »
    # echouait la (job_7fd1d2420d14). La propriete exigee : repertoire TEMPORAIRE de session, jamais celui du lanceur.
    import tempfile
    d = Path(os.environ["NOKIDO_PROOF_DIR"]).resolve()
    assert Path(tempfile.gettempdir()).resolve() in d.parents
    assert os.environ.get("NOKIDO_PROOF_DIR_SESSION") == os.environ["NOKIDO_PROOF_DIR"]
    lanceur = os.environ.get("NOKIDO_PROOF_DIR_LANCEUR")
    assert not lanceur or Path(lanceur).resolve() != d


def test_ecrivain_refuse_le_repertoire_reel_du_lanceur(tmp_path, monkeypatch, capsys):
    reel = tmp_path / "reel"
    reel.mkdir()
    monkeypatch.setenv("NOKIDO_PROOF_DIR_LANCEUR", str(reel))
    monkeypatch.setenv("NOKIDO_PROOF_DIR", str(reel))
    ci_local._ecrire_ci_proof({})
    assert "NON ECRIT" in capsys.readouterr().out
    assert not any(reel.iterdir())


def test_ecrivain_refuse_le_proof_dir_reel_par_defaut(tmp_path, monkeypatch, capsys):
    reel = tmp_path / "defaut"
    reel.mkdir()
    import tempfile
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path / "autre_tmp"))
    monkeypatch.setattr(ci_local, "_PROOF_DIR", str(reel))
    monkeypatch.delenv("NOKIDO_PROOF_DIR", raising=False)
    # Hermetique : un bloc de suite pure pose NOKIDO_PYTEST_BASETEMP (CI-PROOF-BASETEMP) ; herite, il ferait
    # prendre ce tmp_path pour un dossier temporaire legitime (rejeu 8, 11/12).
    monkeypatch.delenv("NOKIDO_PYTEST_BASETEMP", raising=False)
    ci_local._ecrire_ci_proof({})
    assert "NON ECRIT" in capsys.readouterr().out
    assert not any(reel.iterdir())


def test_le_test_du_defaut_est_hermetique_au_basetemp_de_bloc_herite(tmp_path, monkeypatch, capsys):
    # Conditions de la suite pure : le basetemp du bloc (qui contient tmp_path) est dans l'environnement herite.
    # Sans le delenv du test, l'ecrivain ecrit dans tmp_path/defaut (rejeu 8 : « NON ECRIT » absent).
    monkeypatch.setenv("NOKIDO_PYTEST_BASETEMP", str(tmp_path.parent))
    test_ecrivain_refuse_le_proof_dir_reel_par_defaut(tmp_path, monkeypatch, capsys)
