"""21/11 (lot G de l'essaim, rapport docs/rapports/autopsie_taches_ollama_20261121.md) : `handle_task_result` gardait le
PLUS LONG entre le resultat deja ecrit par l'executeur et l'accuse M2M (~100 car., pointer_ref vers la tache
elle-meme). Un livrable COURT (tri du LLM local, job_36212257) ou un message d'echec court (« Tous providers echoue :
['ollama'] », job_ccf0cd65) etait ECRASE par l'accuse : tache `done` sans texte, cause d'echec effacee. Un accuse pur
ne remplace jamais un resultat non vide ; un vrai resultat plus riche remplace toujours.
"""
# pylint: disable=wrong-import-position,protected-access,import-error
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import forge_mcp_registry as R  # noqa: E402

TID = "job_36212257_1795293402_oauth_nkc_nb_cvt_handoff_next"
ACCUSE = json.dumps({"intent": "OK_DONE", "status_code": "SUCCESS", "pointer_ref": "tasks.db:" + TID})


def test_accuse_pur_ne_remplace_pas_un_livrable_court():
    """Le tri du LLM local (court) survit a l'accuse plus long."""
    assert R._resultat_a_garder(ACCUSE, "[ollama] | 1 | A | defaut |", TID) == "[ollama] | 1 | A | defaut |"


def test_accuse_pur_ne_remplace_pas_une_cause_d_echec():
    """La cause reelle d'un echec court reste lisible."""
    assert R._resultat_a_garder(ACCUSE, "Tous providers échoué: ['ollama']", TID).startswith("Tous providers")


def test_accuse_seul_reste_ecrit_quand_rien_avant():
    """Sans resultat prealable, l'accuse est ecrit (comportement inchange)."""
    assert R._resultat_a_garder(ACCUSE, "", TID) == ACCUSE


def test_resultat_reel_plus_long_remplace_toujours():
    """Un vrai rendu plus riche que l'existant le remplace (regle du 26/07 conservee)."""
    riche = "rendu complet de l'agent " * 20
    assert R._resultat_a_garder(riche, "court", TID) == riche
