"""NR 06/12 (canari apres a9880a229 : analyses refusees en serie) : la consigne d'analyse envoyee au grand modele se
contredisait avec les controles de l'organe.
- son exemple de format etait `- [OBSERVED] <affirmation tiree des extraits> (source: wj_...)` : une affirmation de
  VEILLE observee, sourcee a la veille entiere -- le trou de la fiche Letta ; le jury exige `(preuve: E<n>)`
  (refus « aucune affirmation citee par identifiant de preuve ») ;
- rien ne disait que GAPS = ce qui manque a NOKIDO (DeepSeek listait les lacunes de la SOURCE) ni que A_ECARTER
  exclut toute lacune (refus (4) en serie : sickness behavior, sleep stages) ;
- rien ne disait que `(preuve: E<n>)` termine la ligne (_RE_LIGNE_PREUVE)."""
import re

from nokido_agent.app import forge_watch_agent as W


def _consigne(tmp_path):
    rep = tmp_path / "docs" / "veilles" / "brouillons"
    rep.mkdir(parents=True)
    br = rep / "brouillon_wj_ab12cd34ef_theme_2026-12-06.md"
    br.write_text("# Brouillon pipeline B — theme\nveille wj_ab12cd34ef\n## 0. MATIERE\n"
                  "[E1 0123abcd https://exemple.org] un fragment\n## 1. PATTERNS\n- motif\n", encoding="utf-8")
    vus = []

    def llm(prompt, **kw):
        vus.append(prompt)
        return ""

    W.candidat_depuis_brouillon(br, racine=tmp_path, llm_fn=llm, contexte_fn=lambda t: [])
    assert vus, "la consigne n'a pas ete envoyee"
    return vus[0]


def test_exemple_ne_source_plus_la_veille_en_observed(tmp_path):
    p = _consigne(tmp_path)
    assert not re.search(r"\[OBSERVED\] <affirmation tiree des extraits> \(source:", p), p[:1500]
    assert "(preuve: E" in p


def test_gaps_sont_les_manques_de_nokido_et_a_ecarter_les_exclut(tmp_path):
    p = _consigne(tmp_path)
    assert re.search(r"GAPS[^.]{0,160}manque[^.]{0,40}Nokido", p), p[:2500]
    assert re.search(r"A_ECARTER[^.]{0,200}GAPS", p), p[:2500]


def test_la_preuve_termine_la_ligne(tmp_path):
    assert re.search(r"(?i)\(preuve: E\d[^)]*\)[^.]{0,60}termine la ligne", _consigne(tmp_path))
