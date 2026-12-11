"""Tests NR pour le garde anti-recopie d'artefacts (refuser_si_recopie / servir_consignes_a_l_assignation)."""

from types import SimpleNamespace
from unittest.mock import patch

from tools.forge_task_executor import refuser_si_recopie, servir_consignes_a_l_assignation


def test_cas1_recopie_fichier_suivi_refusee_et_pointeur_nomme(tmp_path):
    ligne_longue = "def fonction_tres_specifique_de_demonstration_pour_le_test_anti_recopie():"
    assert len(ligne_longue) >= 60

    fake_proc = SimpleNamespace(
        returncode=0,
        stdout=f"app/exemple.py:42:{ligne_longue}\n",
        stderr="",
    )
    with patch("subprocess.run", return_value=fake_proc):
        desc, err = refuser_si_recopie(f"Merci de corriger :\n{ligne_longue}", racine=tmp_path)

    assert err is not None
    assert "app/exemple.py" in err
    assert "42" in err


def test_cas2_consigne_qui_pointe_acceptee(tmp_path):
    fake_proc = SimpleNamespace(returncode=1, stdout="", stderr="")
    with patch("subprocess.run", return_value=fake_proc):
        desc, err = refuser_si_recopie("Corriger app/exemple.py::fonction_cible sans recopier.", racine=tmp_path)
    assert err is None
    assert "app/exemple.py::fonction_cible" in desc

    with patch("tools.forge_task_executor.refuser_si_recopie", return_value=("Corriger app/exemple.py", None)):
        desc2, err2 = servir_consignes_a_l_assignation("Corriger app/exemple.py")
    assert err2 is None
    assert desc2 == "Corriger app/exemple.py"


def test_cas3_git_illisible_refus_illisible_sans_exception(tmp_path):
    ligne_longue = "x" * 65
    fake_proc = SimpleNamespace(returncode=128, stdout="", stderr="fatal: not a git repository")
    with patch("subprocess.run", return_value=fake_proc):
        desc, err = refuser_si_recopie(ligne_longue, racine=tmp_path)

    assert err is not None
    assert "ILLISIBLE" in err
    assert "pas de recopie" not in err.lower()

    with patch("subprocess.run", side_effect=OSError("git absent")):
        desc2, err2 = refuser_si_recopie(ligne_longue, racine=tmp_path)

    assert err2 is not None
    assert "ILLISIBLE" in err2
    assert "pas de recopie" not in err2.lower()
