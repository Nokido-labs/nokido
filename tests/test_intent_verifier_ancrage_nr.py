"""NR P0-L2 -- durcissement du juge d'ancrage memoire (diagnostic P0-L1, 750/750 ANCRE = faux positifs).

Donnees SYNTHETIQUES uniquement. Criteres :
  1. metadonnees RAG seules (episodic_memory, node_type, modified) -> jamais ANCRE ;
  2. terme present seulement dans CHANGELOG.md ou une archive figee -> jamais ANCRE ;
  3. identifiant (_RE_IDENT) absent DU FICHIER ancrant -> jamais ANCRE ;
  4. regle reelle -> ANCRE ; regle fictive -> ABSENT/PARTIEL.
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
for _p in (str(RACINE), str(RACINE / "tools"), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_intent_verifier as V  # noqa: E402


def _corpus(**extra) -> dict:
    d = {"docs/neutre_%d.md" % i: "texte neutre numero %d sans rapport" % i for i in range(12)}
    d.update(extra)
    return d


def _verdict(texte: str, fichiers: dict) -> str:
    regles = [{"source": "memory:fiche_synthetique", "texte": texte}]
    return V.ancrage_memoire(regles, fichiers)["verdicts"][0]["verdict"]


def test_metadonnees_rag_seules_n_ancrent_jamais():
    fichiers = _corpus(**{"app/rag_export.py": "episodic_memory node_type modified episodic_memory"})
    assert _verdict("episodic_memory node_type modified", fichiers) != "ANCRE"


def test_metadonnees_rag_ne_comptent_pas_dans_une_regle_reelle():
    # La regle reelle reste ancree par son vocabulaire propre ; les metadonnees d'un autre fichier ne l'aident pas.
    fichiers = _corpus(**{"app/bruit.py": "episodic_memory node_type modified"})
    assert _verdict("episodic_memory node_type modified zorbulation_quantique", fichiers) != "ANCRE"


def test_terme_seulement_dans_le_changelog_n_ancre_pas():
    fichiers = _corpus(**{"CHANGELOG.md": "zorbulation_quantique flimbarde gorbulage"})
    assert _verdict("zorbulation_quantique flimbarde gorbulage", fichiers) != "ANCRE"


def test_terme_seulement_dans_une_archive_figee_n_ancre_pas():
    fichiers = _corpus(**{"docs/archive/vieux.md": "zorbulation_quantique flimbarde gorbulage"})
    assert _verdict("zorbulation_quantique flimbarde gorbulage", fichiers) != "ANCRE"


def test_identifiant_absent_du_fichier_ancrant_n_ancre_pas():
    # A porte la prose (>= seuil) mais PAS l'identifiant ; B porte l'identifiant seul. Aucun fichier ne prouve.
    fichiers = _corpus(**{"docs/prose.md": "flimbarde gorbulage",
                          "app/ident.py": "zorbulation_quantique"})
    assert _verdict("zorbulation_quantique flimbarde gorbulage", fichiers) != "ANCRE"


def test_regle_reelle_ancre():
    fichiers = _corpus(**{"app/zorbulation.py": "zorbulation_quantique flimbarde gorbulage"})
    assert _verdict("zorbulation_quantique flimbarde gorbulage", fichiers) == "ANCRE"


_CATALOGUES = ("docs/wiki/20-Modules-Reference.md", "docs/wiki/20-Modules-Reference.fr.md",
               "tools/forge_card_summaries.json")
_REGLE = "zorbulation_quantique flimbarde gorbulage"


def test_catalogue_genere_seul_n_ancre_pas():
    for cat in _CATALOGUES:
        assert _verdict(_REGLE, _corpus(**{cat: _REGLE})) != "ANCRE", cat


def test_catalogue_genere_plus_vrai_code_ancre():
    for cat in _CATALOGUES:
        fichiers = _corpus(**{cat: _REGLE, "app/zorbulation.py": _REGLE})
        assert _verdict(_REGLE, fichiers) == "ANCRE", cat


def test_regle_fictive_absente_ou_partielle():
    fichiers = _corpus(**{"app/zorbulation.py": "zorbulation_quantique flimbarde gorbulage"})
    assert _verdict("blargonique_xylophone trumpelage", fichiers) in ("ABSENT", "PARTIEL")
