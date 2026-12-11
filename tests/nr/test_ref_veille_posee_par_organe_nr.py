"""NR 05/12 (P0 point 6, recette reelle colonies job_a6dcd230446f) : le redacteur local (qwen2.5-coder) a omis
l'identifiant de veille -> candidat INCOMPLET au controle de FORME, avant tout jugement des preuves. L'organe connait
la veille EXACTEMENT (brouillon identifie) : il pose la reference lui-meme et le DIT au manifeste
(`ref_veille: posee_par_organe`) au lieu d'exiger une recopie du modele. Une autre veille citee a la place reste
un echec (jamais deux veilles melangees)."""
from nokido_agent.app import forge_watch_agent as W

JOB = "wj_abcdef0123"
PREUVE = "The tournament selection keeps the best 4 programs of each generation."
BROUILLON = (f"# Brouillon Pipeline B — colonies ({JOB})\n\n> Veille : `{JOB}`\n\n"
             "## 0. MATIERE (fragments complets, selectionner_matiere)\n\n"
             f"[E1 0123abcd https://ex/a] {PREUVE}\n\n"
             "## 1. PATTERNS\n\n| x | y |\n\n## 2. NOKIDO_EXISTING\n- a\n")
_SPECIAL = {"NOKIDO_EXISTING": "- app/module_vivant.py:2 porte deja un extracteur", "DECISION": "- valeur: NOUVEAU"}


def _fiche(ref=""):
    s = "\n".join(f"## {x}\n{_SPECIAL.get(x, '- motif ' + ref)}" for x in W.SECTIONS_PIPELINE_B if x != "EVIDENCE")
    return s + "\n## EVIDENCE\n- [DECLARED] tournament selection keeps the best 4 programs (preuve: E1)\n"


def _juge(prompt, **_k):
    return '[{"n": 1, "verdict": "SUPPORTED", "preuves": ["E1"], "raison": "ok"}]'


def _candidat(tmp_path, fiche):
    p = tmp_path / "docs" / "veilles" / "brouillons" / f"brouillon_{JOB}_colonies_2026-12-04.md"
    p.parent.mkdir(parents=True)
    p.write_text(BROUILLON, encoding="utf-8")
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "module_vivant.py").write_text("x = 1\ny = 2\nz = 3\n", encoding="utf-8")
    return W.candidat_depuis_brouillon(p, racine=tmp_path, contexte_fn=lambda t: [],
                                       llm_fn=lambda pr, **k: fiche, juge_fn=_juge)


def test_reference_omise_posee_par_l_organe_et_dite(tmp_path):
    r = _candidat(tmp_path, _fiche())
    assert r["statut"] == "CANDIDAT", r
    txt = open(r["candidat"], encoding="utf-8").read()
    assert "ref_veille: posee_par_organe" in txt and JOB in txt.split("\n---\n", 1)[1], txt


def test_reference_citee_par_le_modele(tmp_path):
    r = _candidat(tmp_path, _fiche(JOB))
    assert r["statut"] == "CANDIDAT" and "ref_veille: citee_par_le_modele" in open(r["candidat"], encoding="utf-8").read()


def test_autre_veille_citee_reste_un_echec(tmp_path):
    r = _candidat(tmp_path, _fiche("wj_0000000000"))
    assert r["statut"] == "INCOMPLET" and "wj_0000000000" in r["raison"], r
