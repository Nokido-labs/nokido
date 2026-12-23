"""NR -- revue du lot C3 (17/12) : le push signe du miroir public ne publie que si GitHub dit verified is True.

`publier_arbre_signe` ne pose `verified` que si la reponse porte un bloc `verification` ; absent, la cle manque
et `res_gh.get("verified")` vaut None. Le lot livre testait `is False` : une verification ILLISIBLE passait pour
un commit signe Verified (liste noire, contraire a la constitution)."""
import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "tools" / "launch_public_mirror.py"


def _comparaisons_verified():
    arbre = ast.parse(SRC.read_text(encoding="utf-8"))
    vus = []
    for n in ast.walk(arbre):
        if isinstance(n, ast.Compare) and isinstance(n.left, ast.Call):
            f = n.left.func
            if isinstance(f, ast.Attribute) and f.attr == "get" and n.left.args \
                    and isinstance(n.left.args[0], ast.Constant) and n.left.args[0].value == "verified":
                vus.append((type(n.ops[0]).__name__, getattr(n.comparators[0], "value", None)))
    return vus


def test_push_signe_exige_verified_is_true():
    vus = _comparaisons_verified()
    assert vus, "plus aucune verification de `verified` dans phase_push : le controle REL-SIGN a disparu"
    assert ("IsNot", True) in vus, vus


def test_aucune_liste_noire_is_false():
    assert ("Is", False) not in _comparaisons_verified(), "`is False` laisse passer verified=None (illisible)"
