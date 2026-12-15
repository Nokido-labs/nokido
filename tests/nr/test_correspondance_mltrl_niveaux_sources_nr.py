"""NR -- les niveaux MLTRL 0-9 de la correspondance sont les intitules EXACTS de la source primaire, et sources.

13/12 : le livrable AGY (9e72313c6) donnait des intitules de type TRL generique, sans source (marque NON SOURCE en
99a4492e0). Source primaire verifiee par un pair puis ingeree : Lavin et al., « Technology readiness levels for machine
learning systems », Nature Communications 13, 6039 (2022) ; preprint arXiv 2101.03989 (2021). L'article decrit aussi
des RETOURS EN ARRIERE (« switchbacks ») : MLTRL n'est pas monotone, NTP l'est -- les deux echelles ne se fondent pas.
"""
from __future__ import annotations

import re
from pathlib import Path

DOC = Path(__file__).resolve().parents[2] / "docs" / "maturite" / "CORRESPONDANCE_MLTRL_MODEL_CARD.md"

INTITULES = {
    0: "First principles",
    1: "Goal-oriented research",
    2: "Proof of Principle (PoP) development",
    3: "System development",
    4: "Proof of Concept (PoC) development",
    5: "Machine learning “capability”",
    6: "Application development",
    7: "Integrations",
    8: "Mission-ready",
    9: "Deployment",
}


def _section_niveaux() -> str:
    t = DOC.read_text(encoding="utf-8")
    debut = t.index("### 1.1 Niveaux MLTRL")
    fin = t.index("### 1.2", debut)
    return t[debut:fin]


def test_chaque_niveau_porte_son_intitule_exact():
    s = _section_niveaux()
    for n, titre in INTITULES.items():
        ligne = next((l for l in s.splitlines() if re.match(r"\|\s*Niveau %d\s*\|" % n, l)), None)
        assert ligne, "niveau %d absent du tableau" % n
        assert titre in ligne, "niveau %d : intitule exact %r absent" % (n, titre)


def test_la_source_primaire_est_citee_et_plus_rien_n_est_non_source():
    s = _section_niveaux()
    assert "Nature Communications" in s and "6039" in s and "2101.03989" in s
    assert "NON SOURC" not in s


def test_les_retours_en_arriere_sont_dits():
    s = _section_niveaux().lower()
    assert "switchback" in s and "monotone" in s
