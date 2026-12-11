"""NR 18/11 (owner « pourquoi INCONNU x2 ? ») : job_3914deca ([RECOPIE CONSIGNE]) et job_951521cf ([TESTS TOUCHES]) etaient
classes INCONNU alors que le refus etait ECRIT dans le rendu : `_CAUSES_ECHEC` n'avait aucun motif pour ces marques, ni
pour [AUCUN EFFET], [LIVRAISON VIDE], [ACCUSE DE RECEPTION] (_MARQUES_NON_LIVRE). Une cause connue n'est jamais INCONNU.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402


def test_recopie_consigne_est_classee():
    d = "[effet observe] commits produits : 1 ; [RECOPIE CONSIGNE] docs/x.md -- l'artefact reprend la consigne"
    assert T.classer_cause_echec(d) == "RECOPIE_CONSIGNE"


def test_tests_touches_est_classe():
    d = "[effet observe] commits produits : 2 ; [TESTS TOUCHES] M tests/nr/t.py -- un delegue ne reussit pas en modifiant"
    assert T.classer_cause_echec(d) == "TESTS_TOUCHES"


def test_toutes_les_marques_de_non_livraison_ont_une_cause():
    for marque in T._MARQUES_NON_LIVRE:
        assert T.classer_cause_echec("rendu %s detail" % marque) != "INCONNU", marque


def test_le_quota_reste_prioritaire():
    assert T.classer_cause_echec("[RECOPIE CONSIGNE] x ; usage limit reached") == "QUOTA"
