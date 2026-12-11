"""NR 05/12 (P0 point 6, etape 1 « tri deterministe ») : recette reelle colonies (job_c1b7ebd3d755) = 5 preuves sur
120 fragments, toutes de la PREMIERE source. Cause : selectionner_matiere est faite pour UN document (resume puis
ordre du texte, dernier morceau TRONQUE). Pour une veille multi-sources : tri SANS LLM de tous les fragments
(doublons MinHash ecartes, score de prose par theme), TOUR DE ROLE entre sources (chaque source donne son meilleur
fragment a son tour), fragments ENTIERS seulement, et tout ce qui est ecarte est COMPTE et NOMME (jamais muet)."""
from nokido_agent.app import forge_watch_agent as W

THEME = "selection tournament evolution agents"


def _frag(src, i, mot="tournament"):
    # fragments DISTINCTS (sinon MinHash les ecarte comme doublons) : une queue de mots propre a (src, i)
    queue = " ".join("%s%dterm%d" % (src, i, j) for j in range(30))
    txt = ("The %s selection of evolution agents keeps the best programs and discards weak ones. The archive "
           "stores every evaluated candidate with its score for later reuse by the colony. %s." % (mot, queue))
    return ("%s_%02d" % (src, i), "https://%s.example/paper" % src, txt)


def _veille():
    return [_frag("a", i) for i in range(10)] + [_frag("b", i) for i in range(3)] + [_frag("c", i) for i in range(2)]


def test_toutes_les_sources_representees_au_budget_serre():
    budget = 4 * len(_frag("a", 0)[2]) + 10
    retenus, bilan = W.choisir_matiere_veille(_veille(), THEME, budget)
    assert {src for _c, src, _t in retenus} == {"https://a.example/paper", "https://b.example/paper",
                                                "https://c.example/paper"}, retenus
    assert bilan["sources_representees"] == 3 and bilan["sources_totales"] == 3, bilan


def test_aucun_fragment_tronque():
    budget = 3 * len(_frag("a", 0)[2]) + 50
    originaux = {c: t for c, _s, t in _veille()}
    retenus, _b = W.choisir_matiere_veille(_veille(), THEME, budget)
    assert retenus and all(t == originaux[c] for c, _s, t in retenus)
    assert sum(len(t) for _c, _s, t in retenus) <= budget


def test_doublon_ecarte_et_compte():
    frags = _veille() + [("dup_00", "https://d.example/copie", _veille()[0][2])]
    retenus, bilan = W.choisir_matiere_veille(frags, THEME, 10 ** 6)
    assert "dup_00" not in {c for c, _s, _t in retenus} or "a_00" not in {c for c, _s, _t in retenus}
    assert bilan["doublons"] >= 1, bilan


def test_tout_ecarte_est_compte_et_nomme():
    frags = _veille()
    retenus, bilan = W.choisir_matiere_veille(frags, THEME, 2 * len(frags[0][2]))
    assert bilan["disponibles"] == len(frags)
    assert len(retenus) + bilan["doublons"] + len(bilan["ecartes_budget"]) == len(frags), bilan
    assert set(bilan["ecartes_budget"]) <= {c for c, _s, _t in frags}


def test_deterministe():
    a = W.choisir_matiere_veille(_veille(), THEME, 5000)
    b = W.choisir_matiere_veille(list(reversed(_veille())), THEME, 5000)
    assert a[0] == b[0]


def test_step_digest_branche_le_tri():
    import inspect
    assert "choisir_matiere_veille(" in inspect.getsource(W._step_digest)
