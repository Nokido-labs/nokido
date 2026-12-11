"""NR 05/12 (1re promotion reelle, job_59cacf557bfb) : le jure gemini a rendu 20 verdicts complets puis a ete COUPE
au 21e par le plafond de 900 jetons (taille des petits modeles locaux) ; la liste JSON non fermee etait illisible en
bloc et les 26 affirmations tombaient au secours lexical -- 0 certification, jury « indisponible » alors qu'il avait
juge. (1) Une liste tronquee garde ses objets COMPLETS (le manquant reste en secours) ; (2) le jure grand modele
recoit un plafond a la taille d'un jugement de veille (dizaines d'affirmations argumentees)."""
from nokido_agent.app import forge_watch_agent as W

TRONQUEE = ('```json\n[\n  {"n": 1, "verdict": "SUPPORTED", "preuves": ["E1"], "raison": "ok"},\n'
            '  {"n": 2, "verdict": "CONTRADICTED", "preuves": ["E2"], "raison": "non"},\n'
            '  {"n": 3, "verdict": "SUPPORTED", "preuves": ["E3"], "raison": "Reduc')


def test_liste_tronquee_garde_ses_objets_complets():
    v = W._extraire_json_liste(TRONQUEE)
    assert isinstance(v, list) and [o["n"] for o in v] == [1, 2], v


def test_liste_complete_inchangee():
    assert W._extraire_json_liste('voir [E1] puis [{"n": 1}] et [E2]') == [{"n": 1}]


def test_illisible_reste_none():
    assert W._extraire_json_liste("aucun json ici [E1]") is None


def test_jure_grand_modele_plafond_a_la_taille_du_jugement(monkeypatch):
    vu = {}
    monkeypatch.setattr(W, "_llm_grand_modele", lambda prompt, **k: vu.update(k) or "[]")
    W._juge_grand_modele("p", meta={}, fournisseurs=("gemini",))
    assert 4000 <= vu["num_predict"] <= 4096, vu  # 4096 = sortie max cohere (400 « too many tokens » a 6000, 05/12)
