# -*- coding: utf-8 -*-
"""NR canari 06/12 (wj_85270bf503, apres 160b8d942) : les grands modeles repondent ENFIN sur la tache, mais l'etape
couverture (questions) les rejetait tous comme « inexploitables » : cohere et flash_lite rendaient des objets SANS
tableau, mistral la cle « question » et des affirmations imbriquees ({"assertion": 1, ...}). Le prompt donne
desormais un exemple exact (une entree par question) ; la lecture accepte ces variantes sans rien inventer."""
import json

from nokido_agent.app import forge_watch_agent as W

Q = ["q un", "q deux"]
A = ["affirmation un", "affirmation deux"]


def test_prompt_donne_exemple_et_toutes_les_questions():
    vus = []
    W.evaluer_couverture(Q, A, [lambda p: vus.append(p) or "[]"])
    assert '"q": 1' in vus[0] and "une entree par question" in vus[0].lower()


def test_objets_sans_tableau_lus():
    sortie = ('{"q": 1, "statut": "COUVERTE", "affirmations": [1], "raison": "r"}\n'
              '{"q": 2, "statut": "PARTIELLE", "affirmations": [2], "raison": "r"}')
    r = W.evaluer_couverture(Q, A, [lambda p: sortie])
    assert [x["statut"] for x in r] == ["COUVERTE", "PARTIELLE"], r


def test_cle_question_et_affirmations_imbriquees_lues():
    sortie = "```json\n" + json.dumps([
        {"question": 1, "statut": "COUVERTE", "affirmations": [{"assertion": 2, "preuve": {"type": "x"}}]},
        {"question": 2, "statut": "NON_COUVERTE", "affirmations": []}]) + "\n```"
    r = W.evaluer_couverture(Q, A, [lambda p: sortie])
    assert r[0]["statut"] == "COUVERTE" and r[0]["affirmations"] == [2] and r[1]["statut"] == "NON_COUVERTE", r


def test_validateur_du_juge_accepte_la_variante(monkeypatch):
    vu = {}

    def faux(prompt, **kw):
        vu["ok"] = kw["valide"]('[{"question": 1, "statut": "COUVERTE", "affirmations": [1]}]')
        return ""

    monkeypatch.setattr(W, "_llm_grand_modele", faux)
    W._juge_grand_modele("p", fournisseurs=["x"], cles=("q", "statut"))
    assert vu["ok"] is True


def test_dictionnaire_indexe_par_question_lu():
    # canari 06/12 (relance) : cohere rendait {"q1": {...}, "q2": {...}}
    sortie = json.dumps({"q1": {"statut": "COUVERTE", "affirmations": [1], "raison": "r"},
                         "q2": {"statut": "PARTIELLE", "affirmations": [2], "raison": "r"}})
    r = W.evaluer_couverture(Q, A, [lambda p: sortie])
    assert [x["statut"] for x in r] == ["COUVERTE", "PARTIELLE"], r


def test_format_inconnu_reste_illisible():
    r = W.evaluer_couverture(Q, A, [lambda p: '{"statut": "SYNTHESE_TERMINEE", "donnees": []}'])
    assert all(x["statut"] == "ILLISIBLE" for x in r), r
