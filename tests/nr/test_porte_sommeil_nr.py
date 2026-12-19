"""NR BUS-C03 lot L3 : en sommeil la porte attenue le routage, le journal reste identique ; graines PPR."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import forge_critical_events as fce  # noqa: E402


class _FauxAmygdale:
    def __init__(self, s):
        self.s = s

    def appraise(self, texte):
        return SimpleNamespace(salience=self.s)

    def _habituer(self, cle):
        return 1.0


@pytest.fixture
def porte(tmp_path, monkeypatch):
    monkeypatch.setattr(fce, "DB_PATH", tmp_path / "critical.db")
    s = min(1.0, fce._SEUIL_PORTE * 1.5)
    monkeypatch.setattr(fce, "_amygdale_porte", lambda: _FauxAmygdale(s))
    return fce


def _ecrire(f):
    a = f.journaliser("info_x", "prod", {"severity": "info"}, target_id="mod_a")
    b = f.journaliser("boom", "prod", {"severity": "critical"}, target_id="mod_b")
    return a, b


def test_eveille_routage_complet(porte):
    a, b = _ecrire(porte)
    assert {m["seq"] for m in porte.monter_vers_cognition(sommeil=False)} == {a, b}


def test_sommeil_journal_identique_routage_attenue(porte):
    a, b = _ecrire(porte)
    avant = porte.lire_journal(apres_seq=0, limit=100)
    montes = porte.monter_vers_cognition(sommeil=True)
    assert {m["seq"] for m in montes} == {b}  # alarme passe, info attenuee sous le seuil
    assert porte.lire_journal(apres_seq=0, limit=100) == avant  # journal intact
    assert [e["seq"] for e in avant] == [a, b]


def test_graines_ppr_ponderees_et_cible_absente(porte):
    a, b = _ecrire(porte)
    montes = porte.monter_vers_cognition(sommeil=False)
    r = porte.graines_porte({"mod_a": ["mod_b"], "mod_b": []}, montes)
    assert r["etat"] == "OK" and r["scores"]["mod_a"] > 0
    inconnu = porte.graines_porte({"autre": []}, montes)
    assert inconnu["etat"] == "UNKNOWN" and inconnu["scores"] == {}
