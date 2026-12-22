"""NR -- la ligne de provenance du CHANGELOG est posee par son GENERATEUR, pas seulement a la publication.

Rouge preexistant du 17/12 (test_pipeline_fraicheur_nr::test_d4) : `tools/forge_changelog.py --ecrire`
reecrivait l'en-tete sans « les SHA cites sont ceux du depot prive de developpement (MIRROR.md) » ; seule
`forge_dist_publish` la garantissait, au moment de publier. Le depot portait donc un CHANGELOG non conforme
entre deux publications.
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_changelog as fc  # noqa: E402


def _note_publication() -> str:
    arbre = ast.parse((ROOT / "tools" / "forge_dist_publish.py").read_text(encoding="utf-8"))
    for n in ast.walk(arbre):
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "NOTE_PROVENANCE_CHANGELOG" for t in n.targets):
            return n.value.value
    raise AssertionError("NOTE_PROVENANCE_CHANGELOG introuvable dans forge_dist_publish")


SECTION = "<!-- changelog: aaaa111..bbbb222 -->\n## 2026-12-17 -- alpha\n\n- x\n"


def test_meme_texte_que_la_publication():
    assert fc.NOTE_PROVENANCE == _note_publication(), "deux textes de provenance divergeraient"


def test_changelog_neuf_porte_la_note_en_tete():
    texte, ecrit = fc.inserer("", SECTION)
    assert ecrit
    assert fc.NOTE_PROVENANCE in "\n".join(texte.splitlines()[:10])


def test_changelog_existant_sans_note_la_recoit():
    ancien = "# Changelog\n\n<!-- changelog: 1111aaa..2222bbb -->\n## 2026-12-15 -- alpha\n\n- y\n"
    texte, _ = fc.inserer(ancien, SECTION)
    assert fc.NOTE_PROVENANCE in "\n".join(texte.splitlines()[:10])
    assert texte.count(fc.NOTE_PROVENANCE) == 1


def test_note_jamais_doublee():
    texte, _ = fc.inserer("", SECTION)
    texte2, _ = fc.inserer(texte, SECTION.replace("aaaa111..bbbb222", "cccc333..dddd444"))
    assert texte2.count(fc.NOTE_PROVENANCE) == 1


def test_changelog_du_depot_porte_la_note():
    entete = "\n".join((ROOT / "CHANGELOG.md").read_text(encoding="utf-8").splitlines()[:10])
    assert fc.NOTE_PROVENANCE in entete
