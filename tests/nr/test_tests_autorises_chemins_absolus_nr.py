"""NR 18/11 (job_9155933e, AGY) : refus [TESTS TOUCHES] malgre `tests_autorises:` dans la consigne. La voie AGY absolutise
la consigne (forge_task_executor.py:4773, 74c3e1d9b du 30/10 : read_file d'AGY refuse les relatifs) AVANT de lire
l'autorisation (l.4920) : `C:\\...\\tests\\nr\\t.py` ne correspondait jamais au chemin relatif du statut git -> pour AGY
l'autorisation n'a JAMAIS marche. Une autorisation se compare en chemin RELATIF au depot, quelle que soit sa forme.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402

REL = "tests/nr/test_pair_journal_alpha_filtre_nr.py"


def test_relatif_inchange():
    assert T._tests_autorises("taille: S.\ntests_autorises: %s\nsuite" % REL) == [REL]


def test_absolutise_par_la_voie_agy_redevient_relatif():
    desc = T._absolutiser_chemins("taille: S.\ntests_autorises: %s\n" % REL,
                                  r"C:\Users\x\nokido_worktrees\taches\antigravity_9155933e1880")
    assert "C:" in desc
    assert T._tests_autorises(desc) == [REL]


def test_absolu_windows_ecrit_a_la_main():
    desc = "tests_autorises: C:\\Users\\x\\Nokido\\tests\\nr\\a_nr.py, tests/nr/b_nr.py"
    assert T._tests_autorises(desc) == ["tests/nr/a_nr.py", "tests/nr/b_nr.py"]


def test_sans_ligne_aucune_autorisation():
    assert T._tests_autorises("taille: S. rien") == []
