"""NR : le merge gate ne prend pas un motif de NEGATION .gitignore pour une exclusion.

Mesure 18/12 : integrer a91e0b7ee -> ABANDON « tests/nr/test_secrets_hors_tmp_nr.py ignore -- regle
.gitignore:113:!tests/nr/test_secrets_*_nr.py ». Or `git check-ignore -v` affiche AUSSI les motifs
negatifs (« ! » = le chemin est RE-INCLUS) : le gate les comptait comme ignores.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_merge_gate as mg  # noqa: E402


def _depot(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text("tests/nr/test_*\n!tests/nr/test_ok_*_nr.py\n", encoding="utf-8")
    return tmp_path


def test_negation_n_est_pas_une_exclusion(tmp_path):
    root = _depot(tmp_path)
    assert mg._fichiers_ignores(["tests/nr/test_ok_a_nr.py"], root) == []


def test_exclusion_reelle_toujours_detectee(tmp_path):
    root = _depot(tmp_path)
    ign = mg._fichiers_ignores(["tests/nr/test_autre.py"], root)
    assert [c for c, _ in ign] == ["tests/nr/test_autre.py"]


def test_melange_seule_l_exclusion_remonte(tmp_path):
    root = _depot(tmp_path)
    ign = mg._fichiers_ignores(["tests/nr/test_ok_b_nr.py", "tests/nr/test_x.py"], root)
    assert [c for c, _ in ign] == ["tests/nr/test_x.py"]
