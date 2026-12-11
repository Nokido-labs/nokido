"""21/11 (fiche de reprise, ecart 1, lecteur 2) : le guet en mode barriere comptait comme TERMINE avec succes tout
`done` hors gels et echecs -- liste NOIRE : seule une livraison FAILURE partait en echec, une livraison A_REVOIR ou
[ILLISIBLE] etait annoncee reussie a l'owner. Liste BLANCHE : n'est reussi que ce dont la livraison canonique est
SUCCESS ; le reste part dans `a_revoir` (ni succes ni echec, UNKNOWN != NO). La cle n'apparait que si elle est non vide.
"""
# pylint: disable=wrong-import-position,protected-access,import-error
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_job_watch_cli as W  # noqa: E402

OK = "[effet observe] commits produits : 1 (aaa..bbb) ; fichiers non commites : 0 | OK_DONE"
ILLISIBLE = ("[effet observe] commits produits : 1 (aaa..bbb) ; fichiers non commites : 0 ; [ILLISIBLE] contrat "
             "livrable tests_verts : rejeu impossible | OK_DONE")


def test_done_illisible_part_a_revoir_jamais_en_succes():
    """Un done ILLISIBLE n'est ni succes ni echec."""
    vue = [{"task_id": "a", "statut": "done", "result": OK},
           {"task_id": "b", "statut": "done", "result": ILLISIBLE},
           {"task_id": "c", "statut": "failed", "result": None},
           {"task_id": "d", "statut": "done", "result": OK},
           {"task_id": "e", "statut": "done", "result": None}]
    assert W._succes_et_a_revoir(vue, {"d"}, {"c"}) == (1, ["b", "e"])


def test_ligne_barriere_dit_a_revoir_seulement_si_non_vide():
    """Format inchange sans tache a revoir ; cle a_revoir sinon."""
    sans = json.loads(W._formater_ligne_barriere(1, [], [], False, "p"))
    assert "a_revoir" not in sans
    avec = json.loads(W._formater_ligne_barriere(1, [], [], False, "p", a_revoir=["b"]))
    assert avec["a_revoir"] == [W._id_court("b")]
