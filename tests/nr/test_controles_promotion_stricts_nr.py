"""NR 01/12 : le premier CANDIDAT voie 1 (wj_d373f634a0) passait les 4 controles avec une fiche FAUSSE.

Mesure : NOKIDO_EXISTING sans aucune citation fichier:ligne (le controle (1) ne verifiait que les citations
PRESENTES : zero citation = zero manque) ; EVIDENCE = l'exemple du prompt recopie mot pour mot (« le crawl decrit
une matrice de contradictions »), preuve fabriquee. Regles : (1) au moins une citation fichier:ligne VALIDE ;
une ligne EVIDENCE qui reprend l'exemple du prompt est refusee."""
from nokido_agent.app import forge_watch_agent as wa

BASE = """## PATTERNS
- motif
## NOKIDO_EXISTING
{existing}
## EVIDENCE
{evidence}
## GAPS
- g
## MINIMAL_EXPERIMENT
- e
## NR
- n
## DECISION
valeur: NOUVEAU
"""


def _ctrl(existing, evidence, racine):
    return wa._controles_promotion(BASE.format(existing=existing, evidence=evidence), racine)


def test_sans_aucune_citation_du_vivant_refuse(tmp_path):
    m = _ctrl("- les approches existantes reposent sur des API fixes", "- [OBSERVED] fait reel (source: wj_x)", tmp_path)
    assert any(x.startswith("(1)") for x in m), m


def test_exemple_du_prompt_recopie_refuse(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "m.py").write_text("a\nb\nc\n", encoding="utf-8")
    ev = "- [OBSERVED] The crawl decrit une matrice de contradictions (source: wj_x)"
    m = _ctrl("- couvert par app/m.py:2", ev, tmp_path)
    assert any("exemple" in x for x in m), m


def test_gabarit_affirmation_recopie_refuse(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "m.py").write_text("a\nb\nc\n", encoding="utf-8")
    m = _ctrl("- couvert par app/m.py:2", "- [OBSERVED] <affirmation tiree des extraits> (source: wj_x)", tmp_path)
    assert any("exemple" in x for x in m), m


def test_fiche_confrontee_et_sourcee_passe(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "m.py").write_text("a\nb\nc\n", encoding="utf-8")
    m = _ctrl("- couvert par app/m.py:2", "- [OBSERVED] la source decrit X (source: wj_x)", tmp_path)
    assert m == [], m
