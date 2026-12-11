"""NR jalon 2 (owner 02/12) : faux amis dans le top-k du banc de rappel. Aucun reseau ni base.

La localisation de la perte par etage (lexical, dense, fusion, rerank) EXISTE deja : tools/bancs/banc_rappel_lexical.py
(attribuer_etape_pipeline, --sidecar) -- pas de second systeme ici (anti-dup 02/12)."""
import pytest

try:
    from nokido_agent.tools import forge_golden_rappel as G
except ImportError:  # pragma: no cover
    from tools import forge_golden_rappel as G

Q = [{"id": "q1", "question": "noyau vliw", "sources_attendues": ["c_attendu"], "faux_amis": ["bruit_"]},
     {"id": "q2", "question": "autre", "sources_attendues": ["c_autre"]}]


def _chercheur(resultats):
    return lambda question: list(resultats.get(question, []))


def test_faux_amis_part_et_detail():
    r = G.mesurer_rappel(Q, None, _chercheur({"noyau vliw": [{"id": "x1", "source": "bruit_repo/a.md"},
                                                             {"id": "c_attendu", "source": "doc_vliw"}],
                                              "autre": [{"id": "c_autre", "source": "s"}]}), k=10)
    assert r["part_faux_amis_topk"] == pytest.approx(0.5)  # seule q1 declare des faux amis
    assert r["faux_amis_rendus"] == {"q1": ["bruit_repo/a.md"]}
    assert r["rappel_id"] == pytest.approx(1.0)


def test_faux_ami_reconnu_par_la_source_de_l_id():
    r = G.mesurer_rappel(Q[:1], None, _chercheur({"noyau vliw": [{"id": "bruit_repo#3"}, {"id": "c_attendu"}]}), k=10)
    assert r["faux_amis_rendus"] == {"q1": ["bruit_repo"]}


def test_sans_faux_amis_comportement_inchange():
    r = G.mesurer_rappel(Q[1:], None, _chercheur({"autre": [{"id": "c_autre", "source": "s"}]}), k=10)
    assert r["part_faux_amis_topk"] is None and r["faux_amis_rendus"] == {}
    assert r["rappel_id"] == pytest.approx(1.0)


def test_recherche_muette_n_entre_pas_dans_les_faux_amis():
    def _muet(question):
        raise RuntimeError("canal injoignable")
    r = G.mesurer_rappel(Q[:1], None, _muet, k=10)
    assert r["inconnues"] == 1 and r["part_faux_amis_topk"] is None
