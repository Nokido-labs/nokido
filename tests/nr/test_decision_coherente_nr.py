# -*- coding: utf-8 -*-
"""NR canari 06/12 (wj_85270bf503, critique externe) : fiche passee par tous les jurys avec DECISION LACUNE_COMBLEE
alors que ses 2 lacunes etaient tombees en UNKNOWN (recherche non probante) et son experience CONTRADICTED. Une valeur
operationnelle doit etre PORTEE par ce qui a survecu aux jurys : LACUNE_COMBLEE exige une lacune non UNKNOWN,
EXPERIENCE une experience non UNKNOWN ; sinon controle (4), jamais une promotion."""
from nokido_agent.app import forge_watch_agent as W

_GAP_UNK = "- [UNKNOWN] absence de TTL (recherche: TTL dans app/) -- recherche non probante : 0 occurrence"
_GAP_OK = "- [OBSERVED] le type de cache KV n'est pas regle dans les appels llama.cpp (recherche: cache-type-k dans app/)"
_EXP_UNK = "- [UNKNOWN] Ajouter ctk/ctv (preuve: E9 -- CONTRADICTED : jury)"
_EXP_OK = "- [DECLARED] Mesurer la RAM avec cache-type-k q8_0 sur un modele de 7B (preuve: E9)"


def _fiche(valeur, gap, exp):
    return ("## NOKIDO_EXISTING\n- app/m.py:1 x\n\n## EVIDENCE\n- [DECLARED] q8_0 divise le cache par 2 (preuve: E3)\n\n"
            "## GAPS\n%s\n\n## MINIMAL_EXPERIMENT\n%s\n\n## DECISION\nvaleur: %s\n" % (gap, exp, valeur))


def _refus4(m):
    return [x for x in m if x.startswith("(4)") and "portee" in x]


def test_lacune_comblee_sans_lacune_survivante_refusee(tmp_path):
    assert _refus4(W._controles_promotion(_fiche("LACUNE_COMBLEE", _GAP_UNK, _EXP_OK), tmp_path))


def test_lacune_comblee_avec_lacune_survivante_admise(tmp_path):
    assert not _refus4(W._controles_promotion(_fiche("LACUNE_COMBLEE", _GAP_OK, _EXP_UNK), tmp_path))


def test_experience_sans_experience_survivante_refusee(tmp_path):
    assert _refus4(W._controles_promotion(_fiche("EXPERIENCE", _GAP_OK, _EXP_UNK), tmp_path))
    assert not _refus4(W._controles_promotion(_fiche("EXPERIENCE", _GAP_UNK, _EXP_OK), tmp_path))
