"""NR 04/12 (P0 geste 3, branchement) : la voie d'analyse exige des affirmations CITÉES par identifiant de preuve
(E<n> de la section MATIERE) et jugées par verifier_preuves_citees ; aucune affirmation soutenue = INCOMPLET dit,
jamais un candidat. Le prompt l'exige, permet NO_ACTIONABLE_DELTA, et le candidat porte son manifeste de rejeu."""
from nokido_agent.app import forge_watch_agent as W

JOB = "wj_abcdef0123"
BROUILLON = (f"# Brouillon Pipeline B — colonies ({JOB})\n\n> Veille : `{JOB}`\n\n"
             "## 0. MATIERE (fragments complets, selectionner_matiere)\n\n"
             "[E1 0123abcd https://ex/a] The tournament selection keeps the best 4 programs of each generation.\n\n"
             "## 1. PATTERNS\n\n| x | y |\n\n## 2. NOKIDO_EXISTING\n- a\n")
SECTIONS = "\n".join(f"## {s}\n- {JOB}" for s in W.SECTIONS_PIPELINE_B if s != "EVIDENCE")


def _br(tmp_path):
    p = tmp_path / "docs" / "veilles" / "brouillons" / f"brouillon_{JOB}_colonies_2026-12-04.md"
    p.parent.mkdir(parents=True)
    p.write_text(BROUILLON, encoding="utf-8")
    return p


def test_affirmations_non_soutenues_incomplet(tmp_path):
    vus = []
    fiche = SECTIONS + "\n## EVIDENCE\n- [OBSERVED] the method doubles accuracy to 90 percent (preuve: E1)\n"
    juge = lambda p, **k: '[{"n": 1, "verdict": "NOT_SUPPORTED", "preuves": [], "raison": "rien sur 90"}]'  # noqa: E731
    r = W.candidat_depuis_brouillon(_br(tmp_path), racine=tmp_path, contexte_fn=lambda t: [],
                                    llm_fn=lambda p, **k: vus.append(p) or fiche, juge_fn=juge)
    assert r["statut"] == "INCOMPLET" and "soutenue" in r["raison"], r
    assert "(preuve: E" in vus[0] and "NO_ACTIONABLE_DELTA" in vus[0]


def test_sans_citation_par_identifiant_incomplet(tmp_path):
    fiche = SECTIONS + "\n## EVIDENCE\n- [DECLARED] tournament selection keeps the best programs (source: x)\n"
    r = W.candidat_depuis_brouillon(_br(tmp_path), racine=tmp_path, contexte_fn=lambda t: [],
                                    llm_fn=lambda p, **k: fiche)
    assert r["statut"] == "INCOMPLET" and "identifiant de preuve" in r["raison"], r
