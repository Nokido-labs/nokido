"""NR 05/12 (promotion du candidat colonies v3) : INCOMPLET « aucune affirmation citee par identifiant de preuve »
alors que ses 24 puces d'EVIDENCE citent (preuve: E<n>) -- chacune finit par un POINT apres la parenthese, et
_RE_LIGNE_PREUVE exigeait la parenthese en fin de ligne. Ponctuation finale toleree, affirmation intacte."""
from nokido_agent.app import forge_watch_agent as W


def test_point_final_apres_la_citation():
    a = W.affirmations_citees("- [DECLARED] AEvo depasse cinq baselines (preuve: E1, E2).\n"
                              "- [DECLARED] SLA detient l'etat (preuve: E6);\r\n")
    assert [x["ids"] for x in a] == [["E1", "E2"], ["E6"]], a
    assert a[0]["affirmation"] == "AEvo depasse cinq baselines"


def test_sans_ponctuation_inchange():
    assert len(W.affirmations_citees("- [DECLARED] x (preuve: E3)\n")) == 1
