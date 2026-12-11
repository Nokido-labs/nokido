# -*- coding: utf-8 -*-
"""NR 16/11 : score 81 -> 61 sur « 613850 chunks EN ATTENTE de vecteur (sur 19891 sans embedding) ».
PENDING est un sous-ensemble des sans-embedding : pending > non_vectorized = deux mesures qui se contredisent
(instantane forge_memory_availability vs compte frais). Contrat : ILLISIBLE dit (-5), jamais une dette de -20."""
from app import forge_health_diagnostic as fhd


def _audit(pending, non_vect):
    return {"rag_chunks": {"total": 11_733_304, "non_vectorized": non_vect, "vector_pending": pending,
                           "vector_refused": 7_117_139, "lexical_available": None, "ventilation": "perime"}}


def test_pending_superieur_a_la_fenetre_reste_une_dette_reelle():
    """RETRACTATION 16/11 ~22 h 20 : non_vectorized compte une FENETRE (20 000 derniers rowid,
    _audit_rag_chunks_mesure), pas un total. 613 850 en attente > 19 891 n'est PAS une incoherence : c'est la dette
    reelle (ventilation). 5e17361c8 la masquait en ILLISIBLE -5 ; elle doit peser -20."""
    pen, gaps = fhd._penalite_vecteur(_audit(613_850, 19_891)["rag_chunks"])
    assert pen == 20, (pen, gaps)
    assert not any("INCOHERENT" in g for g in gaps), gaps


def test_dette_coherente_reste_signalee():
    pen, gaps = fhd._penalite_vecteur(_audit(300_000, 900_000)["rag_chunks"])
    assert pen == 20 and any("EN ATTENTE de vecteur" in g for g in gaps), (pen, gaps)
