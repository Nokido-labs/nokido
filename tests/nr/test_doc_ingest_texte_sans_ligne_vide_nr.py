"""NR 20/11 -- forge_doc_ingest decoupe aussi un texte SANS ligne vide ni titre (texte extrait d'un PDF).

Mesure du jour : l'article arXiv 2611.13960 (107 076 car., recupere par le MCP Docker) a ete ecrit en UN SEUL fragment :
`_chunk_markdown` ne redecoupait un bloc trop grand que par paragraphes (`\\n\\n`), absents d'un texte de PDF. Contrats :
  1. aucun fragment ne depasse la borne ;
  2. rien n'est perdu (chaque ligne du texte se retrouve dans un fragment) ;
  3. une ligne geante sans retour se coupe au dernier espace.
"""
import importlib.util
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_spec = importlib.util.spec_from_file_location("doc_ingest_nr", RACINE / "tools" / "forge_doc_ingest.py")
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)


def test_texte_de_pdf_sans_ligne_vide_est_decoupe_sans_perte():
    lignes = ["ligne %03d " % i + "mot " * 20 for i in range(400)]
    morceaux = D._chunk_markdown("\n".join(lignes), max_chars=1200)
    assert len(morceaux) > 10
    assert all(len(m) <= 1200 for m in morceaux)
    joint = "\n".join(morceaux)
    assert all(("ligne %03d" % i) in joint for i in range(400))


def test_ligne_geante_coupee_au_dernier_espace():
    texte = " ".join("mot%04d" % i for i in range(800))
    morceaux = D._chunk_markdown(texte, max_chars=1200)
    assert len(morceaux) > 1 and all(len(m) <= 1200 for m in morceaux)
    assert " ".join(morceaux).split() == texte.split()
