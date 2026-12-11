"""NR 05/12 (P0 point 5, lot C « couverture », Reliable Deep Research) : le theme de la veille est decoupe en <= 8
questions SANS voir les preuves ; chaque question est dite COUVERTE / PARTIELLE / NON_COUVERTE par les seules
affirmations CERTIFIEES, par le meme jury (minimum des juges). COUVERTE ou PARTIELLE sans affirmation citee = NON
couverte. Juge ou decomposeur en panne = ILLISIBLE, jamais couverte. Choix owner 04/12 : DITE, NON BLOQUANTE
(section COUVERTURE + ligne au manifeste ; la promotion ne change pas)."""
import json

from nokido_agent.app import forge_watch_agent as W

JOB = "wj_abcdef0123"
PREUVE = "The tournament selection keeps the best 4 programs of each generation."
BROUILLON = (f"# Brouillon Pipeline B — colonies ({JOB})\n\n> Veille : `{JOB}`\n\n"
             "## 0. MATIERE (fragments complets, selectionner_matiere)\n\n"
             f"[E1 0123abcd https://ex/a] {PREUVE}\n\n"
             "## 1. PATTERNS\n\n| x | y |\n\n## 2. NOKIDO_EXISTING\n- a\n")
# contrat de promotion (deja en place) : NOKIDO_EXISTING cite un fichier:ligne reel, DECISION porte sa valeur
_SPECIAL = {"NOKIDO_EXISTING": "- app/module_vivant.py:2 porte deja un extracteur",
            "DECISION": f"- valeur: NOUVEAU ({JOB})"}
SECTIONS = "\n".join(f"## {s}\n{_SPECIAL.get(s, '- ' + JOB)}" for s in W.SECTIONS_PIPELINE_B if s != "EVIDENCE")
FICHE = SECTIONS + "\n## EVIDENCE\n- [DECLARED] tournament selection keeps the best 4 programs (preuve: E1)\n"
CERTIF = ["tournament selection keeps the best 4 programs"]


def _br(tmp_path):
    p = tmp_path / "docs" / "veilles" / "brouillons" / f"brouillon_{JOB}_colonies_2026-12-04.md"
    p.parent.mkdir(parents=True)
    p.write_text(BROUILLON, encoding="utf-8")
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "module_vivant.py").write_text("x = 1\ny = 2\nz = 3\n", encoding="utf-8")
    return p


def _juge_preuves(prompt, **_k):
    return '[{"n": 1, "verdict": "SUPPORTED", "preuves": ["E1"], "raison": "ok"}]'


def _decomp(questions, vus=None):
    def fn(prompt, **_k):
        if vus is not None:
            vus.append(prompt)
        return json.dumps(questions)
    return fn


def _couv(statuts):
    """Faux juge de couverture : statuts = [(statut, [n...])] dans l'ordre des questions."""
    def fn(prompt, **_k):
        return json.dumps([{"q": i + 1, "statut": s, "affirmations": a, "raison": "r"}
                           for i, (s, a) in enumerate(statuts)])
    return fn


def _candidat(tmp_path, decomp, juges):
    return W.candidat_depuis_brouillon(_br(tmp_path), racine=tmp_path, contexte_fn=lambda t: [],
                                       llm_fn=lambda p, **k: FICHE, juge_fn=_juge_preuves,
                                       decomposer_fn=decomp, couverture_juges=juges)


def test_decomposition_ne_voit_pas_les_preuves(tmp_path):
    vus = []
    _candidat(tmp_path, _decomp(["Comment la selection est-elle faite ?"], vus), [_couv([("COUVERTE", [1])])])
    assert len(vus) == 1 and "colonies" in vus[0] and "tournament" not in vus[0], vus


def test_couverture_dite_dans_candidat_et_manifeste(tmp_path):
    r = _candidat(tmp_path, _decomp(["Q selection ?", "Q cout ?"]),
                  [_couv([("COUVERTE", [1]), ("NON_COUVERTE", [])])])
    assert r["statut"] == "CANDIDAT", r
    txt = open(r["candidat"], encoding="utf-8").read()
    assert "couverture: 1/2 couvertes, 0 partielles, 1 non couvertes, 0 illisibles" in txt, txt
    assert "## COUVERTURE" in txt and "- [NON_COUVERTE] Q cout ?" in txt, txt


def test_section_couverture_ne_casse_pas_la_promotion(tmp_path):
    r = _candidat(tmp_path, _decomp(["Q selection ?"]), [_couv([("COUVERTE", [1])])])
    corps = open(r["candidat"], encoding="utf-8").read().split("\n---\n", 1)[1]
    assert W.valider_contenu_fiche_pipeline_b(corps, job_id=JOB)[0] and not W._controles_promotion(corps, tmp_path)


def test_non_bloquante_meme_sans_rien_de_couvert(tmp_path):
    r = _candidat(tmp_path, _decomp(["Q1 ?", "Q2 ?"]), [_couv([("NON_COUVERTE", []), ("NON_COUVERTE", [])])])
    assert r["statut"] == "CANDIDAT", r


def test_decomposition_illisible_dite_non_bloquante(tmp_path):
    r = _candidat(tmp_path, lambda p, **k: "pas du json", [_couv([])])
    assert r["statut"] == "CANDIDAT", r
    assert "couverture: ILLISIBLE" in open(r["candidat"], encoding="utf-8").read()


def test_couverte_sans_citation_degradee():
    c = W.evaluer_couverture(["Q ?"], CERTIF, [_couv([("COUVERTE", [])])])
    assert c[0]["statut"] == "NON_COUVERTE", c


def test_citation_hors_bornes_degradee():
    c = W.evaluer_couverture(["Q ?"], CERTIF, [_couv([("COUVERTE", [7])])])
    assert c[0]["statut"] == "NON_COUVERTE", c


def test_jury_prend_le_minimum():
    c = W.evaluer_couverture(["Q ?"], CERTIF, [_couv([("COUVERTE", [1])]), _couv([("PARTIELLE", [1])])])
    assert c[0]["statut"] == "PARTIELLE", c


def test_juge_en_panne_illisible():
    def panne(prompt, **_k):
        raise TimeoutError("muet")
    c = W.evaluer_couverture(["Q ?"], CERTIF, [_couv([("COUVERTE", [1])]), panne])
    assert c[0]["statut"] == "ILLISIBLE", c


def test_question_oubliee_par_un_juge_illisible():
    c = W.evaluer_couverture(["Q1 ?", "Q2 ?"], CERTIF, [_couv([("COUVERTE", [1])])])
    assert [x["statut"] for x in c] == ["COUVERTE", "ILLISIBLE"], c


def test_sans_affirmation_certifiee_aucun_appel():
    appels = []
    c = W.evaluer_couverture(["Q ?"], [], [lambda p, **k: appels.append(p) or "[]"])
    assert not appels and c[0]["statut"] == "NON_COUVERTE", c


def test_borne_a_huit_questions():
    qs = W.decomposer_theme("colonies", _decomp(["Q%d ?" % i for i in range(12)] + ["Q1 ?"]))
    assert len(qs) == 8 and len(set(qs)) == 8, qs


def test_defaut_branche_en_production():
    import inspect
    src = inspect.getsource(W.candidat_depuis_brouillon)
    assert "_decomposeur_defaut" in src and "jury_par_defaut()" in src
