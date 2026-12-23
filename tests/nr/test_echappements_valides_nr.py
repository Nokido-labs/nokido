"""NR 20/12 : la publication (ast.parse) emettait SyntaxWarning « "\\w" is an invalid escape sequence » a <unknown>:58 :
tests/nr/test_import_all_nr.py, gabarit _LAFORGE_IMPORT_SCRIPT non brut. Futur Python = SyntaxError. Cliquet : ce fichier
compile sans avertissement d'echappement."""
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_gabarit_import_all_sans_echappement_invalide():
    src = (ROOT / "tests" / "nr" / "test_import_all_nr.py").read_text(encoding="utf-8")
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        compile(src, "test_import_all_nr.py", "exec")
    assert not [x for x in w if issubclass(x.category, SyntaxWarning) and "escape" in str(x.message)]


def test_valeur_du_gabarit_inchangee():
    """Le gabarit rendu porte toujours UN antislash : r'from (forge_\\w+) import' (meme regex qu'avant le correctif)."""
    import ast
    src = (ROOT / "tests" / "nr" / "test_import_all_nr.py").read_text(encoding="utf-8")
    val = next(n.value.value for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Assign)
               and getattr(n.targets[0], "id", "") == "_LAFORGE_IMPORT_SCRIPT")
    assert "r'from (forge_" + "\\" + "w+) import'" in val
