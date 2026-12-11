"""NR 05/12 (promotion du candidat colonies v3) : NON_CONFORME « marqueur de brouillon » sur une LIMITE CITEE des
auteurs (« des editions dont l'effet est difficile a verifier (preuve: E2) ») -- motif insensible a la casse, la
prose valait marqueur. Marqueur = forme MAJUSCULE, ou entre crochets / parentheses quelle que soit la casse."""
from nokido_agent.app import forge_watch_agent as W

RX = W._BROUILLON_MARQUEURS_RE


def test_prose_citee_n_est_pas_un_marqueur():
    assert not RX.search("des éditions dont l'effet est difficile à vérifier (preuve: E2)")
    assert not RX.search("reste a verifier par la mesure du banc")


def test_marqueurs_toujours_vus():
    for m in ("À VÉRIFIER", "A VERIFIER", "[à vérifier]", "(a verifier)", "BROUILLON — NON VALIDÉ",
              "brouillon - non valide"):
        assert RX.search("ligne %s ici" % m), m
