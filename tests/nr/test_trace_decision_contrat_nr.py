"""NR 02/12 (jalon 4 owner) : une trace question -> decision n'entre au registre que COMPLETE."""
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RACINE.parent), str(RACINE)]
from nokido_agent.app import forge_autonomous_loops as al  # noqa: E402

COMPLETE = dict(preuve="profil 953", question="H2 ?", passages=["[rag_recherche:abc]"], decision_avant="campagne",
                decision_apres="geler", essai="code mort + temoin", verdict="H2 FERMEE", decision_suivante="jalons 2/4")


def test_trace_complete_ecrite_avec_kind_et_pointeurs():
    vus = []
    assert al.tracer_decision(enregistrer=lambda r: vus.append(r) or "id1", **COMPLETE) == "id1"
    r = vus[0]
    assert r["kind"] == "decision_trace" and r["verdict"] == "H2 FERMEE" and r["passages"] == ["[rag_recherche:abc]"]
    assert all(c in r for c in al.CHAMPS_TRACE_DECISION)


@pytest.mark.parametrize("champ", [c for c in al.CHAMPS_TRACE_DECISION if c != "passages"])
def test_champ_manquant_ou_vide_refuse(champ):
    d = dict(COMPLETE, **{champ: "  "})
    with pytest.raises(ValueError, match=champ):
        al.tracer_decision(enregistrer=lambda r: "x", **d)


def test_decision_sans_connaissance_se_dit_par_liste_vide():
    vus = []
    al.tracer_decision(enregistrer=lambda r: vus.append(r) or "x", **dict(COMPLETE, passages=[]))
    assert vus[0]["passages"] == []


def test_passages_non_liste_refuse():
    with pytest.raises(ValueError, match="liste"):
        al.tracer_decision(enregistrer=lambda r: "x", **dict(COMPLETE, passages="[rag_recherche:abc]"))
