"""NR : un rouge du merge gate est toujours NOMME, seul son message peut etre masque.

Mesure 18/12 : integrer a91e0b7ee -> « 1 failed, 49 passed », rouges [] , rouges_ecartees 4 : la ligne
FAILED tests/nr/test_secrets_hors_tmp_nr.py::test_kaggle_sans_ecriture_persistante etait ecartee en entier
parce que le NOM du test contient « secret » (et le message « in »). Le filtre anti-fuite doit masquer les
VALEURS, jamais l'identite du test.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_merge_gate as mg  # noqa: E402


def test_nom_de_test_evoquant_un_secret_reste_nomme():
    sortie = ("FAILED tests/nr/test_secrets_x_nr.py::test_a - assert '\".kaggle\"' not in 'src'\n"
              "==== 1 failed, 49 passed in 3.97s ====\n")
    rouges, ecartees = mg._extraire_rouges(sortie)
    assert any("tests/nr/test_secrets_x_nr.py::test_a" in r for r in rouges), rouges
    assert not any(".kaggle" in r for r in rouges), rouges
    assert ecartees >= 1


def test_parametre_evoquant_un_secret_masque():
    sortie = "FAILED tests/t.py::test_b[token=abc123] - AssertionError: boom\n"
    rouges, _ = mg._extraire_rouges(sortie)
    assert any("tests/t.py::test_b" in r for r in rouges), rouges
    assert not any("abc123" in r for r in rouges), rouges


def test_valeur_secrete_dans_assert_toujours_ecartee():
    sortie = "E   assert 'Bearer xyz' == ''\n"
    rouges, ecartees = mg._extraire_rouges(sortie)
    assert rouges == [] and ecartees == 1


def test_rouge_ordinaire_inchange():
    sortie = "FAILED tests/nr/test_x.py::test_c - ValueError: valeur invalide\n"
    rouges, _ = mg._extraire_rouges(sortie)
    assert rouges == ["FAILED tests/nr/test_x.py::test_c - ValueError: valeur invalide"]
