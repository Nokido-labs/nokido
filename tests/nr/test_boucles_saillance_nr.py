# -*- coding: utf-8 -*-
"""NR -- boucles de SAILLANCE fermees (PPR-2, owner 20/11) : reward_salience et threat_salience.

Constat (physiologie_graphe_ppr_20261120, boucles 1-2) : reward_salience emise par forge_amygdala.publish sans recepteur
ni demi-vie declares ; threat_salience lue par FlowRegulator._endocrine_factor mais vue `consumers=[]` par le registre de
couplage. Decision owner : l'hormone module la SENSIBILITE d'un recepteur, jamais un ordre ; declare != prouve ; un
signal expire ou illisible ne module RIEN (UNKNOWN n'est pas CALME).
"""
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))
from nokido_agent.app import forge_amygdala as A  # noqa: E402
from nokido_agent.app import forge_endocrine as EN  # noqa: E402
from nokido_agent.app import forge_signal_coupling as SC  # noqa: E402


@pytest.fixture()
def bus(tmp_path, monkeypatch):
    monkeypatch.setattr(EN, "DB", tmp_path / "endocrine.db")
    return tmp_path / "endocrine.db"


def _verdict(tag, salience):
    return A.AmygdalaVerdict(valence=0.5 if tag == "reward" else -0.5, salience=salience, tag=tag, priority=2)


def _perimer(db, hormone):
    c = sqlite3.connect(db)
    c.execute("UPDATE endocrine_signals SET released_at='2000-01-01 00:00:00' WHERE hormone=?", (hormone,))
    c.commit()
    c.close()


def _facteur_menace():
    from nokido_agent.app.forge_homeostasis_orchestrator import FlowRegulator
    return FlowRegulator()._endocrine_factor()


# ── declaration ───────────────────────────────────────────────────────────────
def test_reward_salience_est_declaree_avec_un_recepteur():
    assert "reward_salience" in EN.DEFAULT_HALF_LIVES
    assert EN.receptors("reward_salience")
    assert "reward_salience" not in {o["hormone"] for o in EN.orphans()}


@pytest.mark.parametrize("nom", ["reward_salience", "threat_salience"])
def test_couplage_ne_classe_plus_orphelin(nom):
    d = {x["signal"]: x for x in SC.couplage()}
    assert d[nom]["verdict"] != "ORPHELIN_CONSOMMATEUR"
    assert d[nom]["consommateurs"] >= 1


# ── effet observe : reward ────────────────────────────────────────────────────
def test_reward_emise_est_lue_et_abaisse_le_plancher_de_recompense(bus):
    assert A.sensibilite_recompense() == 1.0
    faible = _verdict("reward", 0.35)  # sous le plancher 0.4
    assert A.publish(faible) is None
    assert A.publish(_verdict("reward", 0.9)) == "reward_salience"
    assert A.sensibilite_recompense() < 1.0
    assert A.publish(faible) == "reward_salience"  # meme verdict, desormais percu : effet observe


def test_reward_ne_baisse_pas_le_plancher_de_menace(bus):
    A.publish(_verdict("reward", 0.9))
    assert A.publish(_verdict("threat", 0.35)) is None


def test_reward_expiree_ne_module_rien(bus):
    A.publish(_verdict("reward", 0.9))
    _perimer(bus, "reward_salience")
    assert A.sensibilite_recompense() == 1.0
    assert A.publish(_verdict("reward", 0.35)) is None


def test_reward_illisible_ne_module_rien(bus, monkeypatch):
    A.publish(_verdict("reward", 0.9))

    def boom(*a, **k):
        raise sqlite3.OperationalError("base illisible")
    monkeypatch.setattr(EN, "read_full", boom)
    assert A.sensibilite_recompense() == 1.0


# ── effet observe : threat ────────────────────────────────────────────────────
def test_threat_emise_est_lue_et_releve_le_seuil(bus):
    base = _facteur_menace()
    assert A.publish(_verdict("threat", 0.9)) == "threat_salience"
    assert _facteur_menace() > base


def test_threat_expiree_ne_module_rien(bus):
    base = _facteur_menace()
    A.publish(_verdict("threat", 0.9))
    _perimer(bus, "threat_salience")
    assert _facteur_menace() == base


def test_read_d_une_hormone_expiree_rend_zero(bus):
    EN.release("threat_salience", 0.9, ttl_s=120, source="nr")
    assert EN.read("threat_salience") > 0.5
    _perimer(bus, "threat_salience")
    assert EN.read("threat_salience") == 0.0
