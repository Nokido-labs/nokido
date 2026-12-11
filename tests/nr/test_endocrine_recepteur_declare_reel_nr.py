"""NR 02/12 : une hormone emise avec un lecteur REEL ne doit pas etre rapportee « sans recepteur ».

Mammouth (etat_corps, ring 2) rapportait ADRENALINE_HUB_PRESSURE parmi les `emises_sans_recepteur` alors que
forge_subjective_time la lit par scan() (tout nom contenant « adrenaline » nourrit l'arousal). Le registre RECEPTORS
avait un angle mort de declaration. Le test exige le lecteur declare ET la preuve dans son code qu'il la lit.
"""
import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RACINE), os.path.join(str(RACINE), "app")]

import forge_endocrine as fe  # noqa: E402


def test_adrenaline_hub_pressure_a_son_lecteur_reel():
    lecteurs = fe.receptors("ADRENALINE_HUB_PRESSURE")
    assert "app/forge_subjective_time.py" in lecteurs
    source = (RACINE / "app" / "forge_subjective_time.py").read_text(encoding="utf-8")
    # le lecteur filtre par sous-chaine en minuscules : « adrenaline » doit figurer dans ce filtre
    assert '"adrenaline"' in source and "r.name.lower()" in source


def test_plus_rangee_dans_les_absences_assumees():
    assert "ADRENALINE_HUB_PRESSURE" not in fe.NO_RECEPTOR_REASON
    assert "ADRENALINE_HUB_PRESSURE" not in {o["hormone"] for o in fe.orphans()}


class _Lecture:
    def __init__(self, name, level):
        self.name, self.level = name, level


def test_melatonine_nourrit_la_fatigue_du_temps_subjectif(monkeypatch):
    """Owner 02/12 « lui cabler un vrai lecteur » : melatonin (forge_glymphatic_gc, entree en sommeil) module la
    FATIGUE du tempo subjectif -- une sensibilite bornee, jamais un ordre ; l'humeur ne l'ecrase pas."""
    from nokido_agent.app import forge_endocrine as fe_pkg
    from nokido_agent.app import forge_subjective_time as st
    monkeypatch.setattr(fe_pkg, "scan", lambda: [_Lecture("melatonin", 0.6)])
    inp = st._live_inputs()
    assert inp["fatigue"] >= 0.6
    assert any(r.startswith("melatonine=") for r in inp["reasons"])
    assert "app/forge_subjective_time.py" in fe.receptors("melatonin")
    assert "melatonin" not in fe.NO_RECEPTOR_REASON


def test_melatonine_absente_ne_fabrique_pas_de_fatigue(monkeypatch):
    from nokido_agent.app import forge_endocrine as fe_pkg
    from nokido_agent.app import forge_subjective_time as st
    monkeypatch.setattr(fe_pkg, "scan", lambda: [])
    assert not any(r.startswith("melatonine=") for r in st._live_inputs()["reasons"])


def test_chaque_lecteur_declare_existe():
    """Un recepteur declare qui n'existe pas est un faux calme : le fichier doit exister."""
    absents = sorted({m for mods in fe.RECEPTORS.values() for m in mods if not (RACINE / m).exists()})
    assert not absents, absents
