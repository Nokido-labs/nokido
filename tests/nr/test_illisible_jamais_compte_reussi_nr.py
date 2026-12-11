"""21/11 (fiche de reprise, ecart 1) : une livraison dont le contrat `tests_verts` est [ILLISIBLE] garde ok=True dans
_juger_livraison (UNKNOWN != NO : jamais failed), finit `done`, et le classeur CANONIQUE `_statut_livraison` -- lu par
le guet (forge_job_watch_cli) et la proprioception -- la rendait SUCCESS : `[ILLISIBLE]` n'etait pas dans
_MARQUES_NON_LIVRE. Constitution : un agregat ne range JAMAIS UNKNOWN du cote sain. ILLISIBLE -> A_REVOIR (ni succes
ni echec). Seule la tete de l'effet (avant « | ») est le constat de l'executeur : une marque citee par l'agent ne
frappe pas.
"""
# pylint: disable=wrong-import-position,protected-access,import-error
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as T  # noqa: E402

LIVRE = "commits produits : 1 (abc1234) ; fichiers non commites : 0"


def test_temoin_livraison_prouvee_reste_success():
    """Temoin : une livraison prouvee reste SUCCESS."""
    assert T._statut_livraison(True, LIVRE) == "SUCCESS"


def test_contrat_illisible_n_est_jamais_success():
    """Contrat tests_verts ILLISIBLE : A_REVOIR."""
    effet = LIVRE + " ; %s contrat livrable tests_verts : rejeu impossible (delai depasse)" % T._MARQUE_ILLISIBLE
    assert T._statut_livraison(True, effet) == "A_REVOIR"


def test_nr_apportes_illisibles_jamais_success_meme_si_ok_force():
    """NR apportes non determinables : jamais SUCCESS."""
    effet = LIVRE + " ; %s NR apportes non determinables (git illisible)" % T._MARQUE_ILLISIBLE
    assert T._statut_livraison(True, effet) != "SUCCESS"


def test_marque_citee_par_l_agent_ne_frappe_pas():
    """La marque citee apres « | » par l'agent ne frappe pas."""
    effet = LIVRE + " | compte rendu de l'agent qui cite %s dans son texte" % T._MARQUE_ILLISIBLE
    assert T._statut_livraison(True, effet) == "SUCCESS"
