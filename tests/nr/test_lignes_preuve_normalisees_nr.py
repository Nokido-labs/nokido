"""NR 06/12 (owner « corriger durablement l'ingestion de veille » ; preuve job_422af5bb4bb9).

Le grand modele CITAIT ses preuves, mais enrobait ses lignes d'EVIDENCE (« - `- [DECLARED] X (preuve: E1)` ») : le
format strict _RE_LIGNE_PREUVE n'en reconnaissait aucune -> « INCOMPLET aucune affirmation citee E<n> », travail du
grand modele jete (canari torpeur, et la redaction v22 du matin). Normalisation au point de passage unique
(affirmations_citees / verifier_preuves_citees) : les VARIANTES de forme reviennent au canonique ; rien n'est invente
(une ligne sans etiquette ni E<n> reste non reconnue).
"""
from __future__ import annotations

from nokido_agent.app import forge_watch_agent as W

SORTIE_REELLE = """## EVIDENCE
- `- [DECLARED] L'entree en torpeur est caracterisee par une suppression metabolique (preuve: E1)`
- `- [DECLARED] Le Mirabegron augmente transitoirement le metabolisme de base (preuve: E9, E10)`
"""


def test_la_sortie_reelle_enrobee_est_reconnue():
    affs = W.affirmations_citees(SORTIE_REELLE)
    assert [a["ids"] for a in affs] == [["E1"], ["E9", "E10"]], affs
    assert affs[0]["qual"] == "DECLARED" and affs[0]["affirmation"].startswith("L'entree en torpeur"), affs


def test_variantes_de_forme_courantes():
    corps = ("* **[OBSERVED]** une puce etoile en gras (preuves : E2 ; E3).\n"
             "  - [declared] une puce indentee en minuscules (preuve:E4 et E5)\n"
             "1. [UNKNOWN] une liste numerotee (preuve: E6)\n")
    affs = W.affirmations_citees(corps)
    assert [(a["qual"], a["ids"]) for a in affs] == [
        ("OBSERVED", ["E2", "E3"]), ("DECLARED", ["E4", "E5"]), ("UNKNOWN", ["E6"])], affs


def test_rien_n_est_invente():
    corps = ("- Modulation des rythmes ultradiens chez les rongeurs (preuve: E1)\n"  # sans etiquette : pattern
             "- [DECLARED] une affirmation sans preuve citee\n")
    assert W.affirmations_citees(corps) == []


def test_le_canonique_est_inchange_et_le_juge_reecrit_la_forme_normalisee():
    canon = "- [DECLARED] deja au format (preuve: E1)"
    assert W.normaliser_lignes_preuve(canon) == canon
    v = W.verifier_preuves_citees(SORTIE_REELLE, {"E1": "torpeur suppression metabolique", "E9": "a", "E10": "b"},
                                  juge_fn=lambda *a, **k: None)
    assert len(v["verdicts"]) == 2, v
    assert "`" not in v["corps"], v["corps"]
