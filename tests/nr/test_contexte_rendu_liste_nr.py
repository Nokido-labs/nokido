"""NR 19/12 : la mesure owner du contexte plantait (TypeError) sur une piece jointe dont `rendered[].content` est une
LISTE de blocs. Le rapport par source doit la lire comme du texte, chaine ou liste."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_contexte_par_source as C  # noqa: E402


def _entrees(contenu):
    return [{"type": "attachment", "attachment": {"type": "nested_memory", "path": "x/CLAUDE.md"},
             "rendered": [{"content": contenu}]}]


def test_contenu_rendu_en_liste_de_blocs_ne_plante_pas():
    C.analyser(_entrees([{"type": "text", "text": "bloc un"}, {"type": "text", "text": "bloc deux"}]))


def test_contenu_rendu_en_chaine_reste_lu():
    C.analyser(_entrees("texte simple"))
