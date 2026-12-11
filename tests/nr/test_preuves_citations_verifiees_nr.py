"""NR 04/12 (décision owner « moelle des veilles », P0 geste 3, inspiré de Reliable Deep Research
src/open_deep_research/claim_validation.py ingéré le 04/12) : une citation doit SOUTENIR son affirmation.
_controles_promotion ne vérifiait que l'existence d'un fichier et d'une ligne (test_controles_promotion_stricts_nr :
« a, b, c » suffisait). Chaque preuve de la matière porte un identifiant E<n> ; une ligne d'EVIDENCE qui cite une
preuve est jugée de façon déterministe (recouvrement des mots de contenu, nombres, négation) ; une preuve externe
est au plus DECLARED, jamais OBSERVED (elle dit, Nokido n'a rien observé)."""
from nokido_agent.app import forge_watch_agent as W

PREUVES = {
    "E1": "The tournament selection keeps the best 4 programs of each generation and discards the others.",
    "E2": "Evaluation runs are cached by content hash so a replay never recomputes a finished task.",
}


def test_section_matiere_numerote_les_preuves():
    s = W._section_matiere([("c1", "https://ex/a", PREUVES["E1"]), ("c2", "https://ex/b", PREUVES["E2"])],
                           budget=5000)
    assert "[E1 " in s and "[E2 " in s, s
    assert W.preuves_de_matiere(s) == {"E1": PREUVES["E1"], "E2": PREUVES["E2"]}


def test_juge_deterministe():
    j = W.juger_affirmation
    assert j("tournament selection keeps the best 4 programs of each generation", ["E1"], PREUVES)[0] == "SUPPORTED"
    assert j("tournament selection keeps the best 7 programs of each generation", ["E1"], PREUVES)[0] != "SUPPORTED"
    assert j("replay recomputes every finished task from scratch", ["E9"], PREUVES)[0] == "NOT_SUPPORTED"
    assert j("tournament selection does not keep the best 4 programs of each generation", ["E1"],
             PREUVES)[0] == "CONTRADICTED"


def test_lignes_evidence_verifiees_et_requalifiees():
    corps = ("## EVIDENCE\n"
             "- [OBSERVED] tournament selection keeps the best 4 programs of each generation (preuve: E1)\n"
             "- [DECLARED] replay never recomputes a finished task thanks to content hash caching (preuve: E2)\n"
             "- [DECLARED] the method improves accuracy by 40 percent (preuve: E2)\n")
    # 04/12 revue owner n°4 : le juge PRINCIPAL est le LLM (assaini) ; ici il certifie les trois, à tort pour la
    # troisième -- le veto déterministe du nombre absent (« 40 ») la refuse quand même.
    def juge(p, **k):
        return ('[{"n": 1, "verdict": "SUPPORTED", "preuves": ["E1"], "raison": "a"},'
                ' {"n": 2, "verdict": "SUPPORTED", "preuves": ["E2"], "raison": "b"},'
                ' {"n": 3, "verdict": "SUPPORTED", "preuves": ["E2"], "raison": "c"}]')
    r = W.verifier_preuves_citees(corps, PREUVES, juge_fn=juge)
    assert r["requalifiees"] == 1                    # OBSERVED sur preuve externe -> DECLARED
    assert r["non_soutenues"] == 1                   # « 40 percent » : rien dans E2
    assert "[DECLARED] tournament" in r["corps"]
    # sans juge : secours lexical SIGNALÉ, rien n'est certifié ni gardé comme acquis
    s = W.verifier_preuves_citees(corps, PREUVES)
    assert s["certifiees"] == 0 and s["secours"] == 3 and "[DECLARED] tournament" not in s["corps"], s
