# -*- coding: utf-8 -*-
"""NR -- consommateur DISTINCT de `reward_salience` (`forge_motivation.reward`).

Chantier `roadmap_physio_2_signalisation_20261121` : `reward_salience` n'etait lue que par son emetteur
(`forge_amygdala.sensibilite_recompense`, boucle autocrine). `forge_motivation.reward` devient consommateur
distinct : lecture declaree via `forge_signal_coupling.observe_signal`, decision explicite de renforcement,
modulation bornee de `DOPAMINE_LEVEL_BASE` (<= `DOPAMINE_LEVEL_MAX`), transduction constatee par
`transduce_signal`, sans toucher aux autorisations et sans activer l'allocation PUCT.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))

from nokido_agent.app import forge_amygdala as A  # noqa: E402
from nokido_agent.app import forge_endocrine as EN  # noqa: E402
from nokido_agent.app import forge_motivation as M  # noqa: E402
from nokido_agent.app import forge_signal_coupling as SC  # noqa: E402


@pytest.fixture()
def bus(tmp_path, monkeypatch):
    endo_db = tmp_path / "endocrine.db"
    coupl_db = tmp_path / "couplage.db"
    motiv_db = tmp_path / "motivation.db"
    for nom in ("nokido_agent.app.forge_endocrine", "forge_endocrine"):
        if nom in sys.modules:
            monkeypatch.setattr(sys.modules[nom], "DB", endo_db, raising=False)
    for nom in ("nokido_agent.app.forge_signal_coupling", "forge_signal_coupling"):
        if nom in sys.modules:
            monkeypatch.setattr(sys.modules[nom], "DB", coupl_db, raising=False)
    for nom in ("nokido_agent.app.forge_motivation", "forge_motivation"):
        if nom in sys.modules:
            monkeypatch.setattr(sys.modules[nom], "DEFAULT_DB", motiv_db, raising=False)
    monkeypatch.setattr(EN, "DB", endo_db)
    monkeypatch.setattr(SC, "DB", coupl_db)
    monkeypatch.setattr(M, "DEFAULT_DB", motiv_db)
    return endo_db


def _perimer(db: Path, hormone: str) -> None:
    c = sqlite3.connect(db)
    try:
        c.execute("UPDATE endocrine_signals SET released_at='2000-01-01 00:00:00' WHERE hormone=?", (hormone,))
        c.commit()
    finally:
        c.close()


def test_registre_declare_consommateur_distinct_et_concorde():
    spec = SC.SIGNAUX["reward_salience"]
    assert "app/forge_motivation.py" in spec["consumers"]
    assert "app/forge_motivation.py" != "app/forge_amygdala.py"
    src = (ROOT / "app" / "forge_motivation.py").read_text(encoding="utf-8")
    assert "reward_salience" in src
    assert "observe_signal" in src
    assert "transduce_signal" in src


def test_chaine_reelle_emission_lecture_decision_effet_et_couplage(bus):
    verdict = A.AmygdalaVerdict(valence=0.8, salience=0.85, tag="reward", priority=3)
    hormone = A.publish(verdict)
    assert hormone == "reward_salience"

    # time_s=1.0, n_steps=3 -> elegance == 1.0, donc baseline sans modulation = DOPAMINE_LEVEL_BASE (0.5).
    res = M.reward("strat_reward", time_s=1.0, n_steps=3, success=True, target="nr")
    assert res["ok"] is True
    assert res["reward_salience_decision"] == "amplifier_renforcement"
    assert M.DOPAMINE_LEVEL_BASE < res["dopamine_base"] <= M.DOPAMINE_LEVEL_MAX
    assert M.DOPAMINE_LEVEL_BASE < res["dopamine_level"] <= M.DOPAMINE_LEVEL_MAX
    assert EN.read("DOPAMINE_SUCCESS") == pytest.approx(res["dopamine_level"], abs=0.02)

    ems = SC.emetteurs("reward_salience")
    lecs = SC.lectures("reward_salience")
    trans = SC.transductions("reward_salience")
    assert any(e["emetteur"] == "forge_endocrine.release" for e in ems)
    assert any(l["consommateur"] == "forge_motivation.reward" for l in lecs)
    assert any(t["consommateur"] == "forge_motivation.reward" for t in trans)

    etat = {d["signal"]: d for d in SC.couplage()}["reward_salience"]
    assert etat["verdict"] == "COUPLE"
    assert etat["transduction"] == "TRANSDUIT"


def test_sans_emission_ou_expiree_parametre_inchange_et_aucune_transduction(bus):
    res_absent = M.reward("strat_absent", time_s=1.0, n_steps=3, success=True, target="nr")
    assert res_absent["ok"] is True
    assert res_absent["reward_salience_decision"] == "maintenir_baseline"
    assert res_absent["dopamine_base"] == M.DOPAMINE_LEVEL_BASE
    assert res_absent["dopamine_level"] == pytest.approx(M.DOPAMINE_LEVEL_BASE)
    assert SC.transductions("reward_salience") == []

    EN.release("reward_salience", 0.9, ttl_s=120, source="amygdala")
    _perimer(bus, "reward_salience")
    res_expire = M.reward("strat_expire", time_s=1.0, n_steps=3, success=True, target="nr")
    assert res_expire["reward_salience_decision"] == "maintenir_baseline"
    assert res_expire["dopamine_base"] == M.DOPAMINE_LEVEL_BASE
    assert res_expire["dopamine_level"] == pytest.approx(M.DOPAMINE_LEVEL_BASE)
    assert SC.transductions("reward_salience") == []


def test_valeur_hors_bornes_est_ecretee(bus, monkeypatch):
    EN.release("reward_salience", 4.5, ttl_s=120, source="amygdala")
    res_haut = M.reward("strat_haut", time_s=1.0, n_steps=3, success=True, target="nr")
    plafond = min(M.DOPAMINE_LEVEL_MAX, M.DOPAMINE_LEVEL_BASE * (1.0 + M.REWARD_SALIENCE_BOOST_MAX))
    assert res_haut["reward_salience_decision"] == "amplifier_renforcement"
    assert res_haut["dopamine_base"] == pytest.approx(plafond)
    assert res_haut["dopamine_level"] <= M.DOPAMINE_LEVEL_MAX

    monkeypatch.setattr(EN, "read_full", lambda h: SimpleNamespace(level=-0.7, expired=False))
    res_neg = M.reward("strat_neg", time_s=1.0, n_steps=3, success=True, target="nr")
    assert res_neg["reward_salience_decision"] == "maintenir_baseline"
    assert res_neg["dopamine_base"] == M.DOPAMINE_LEVEL_BASE


def test_capteur_couplage_ou_endocrine_en_panne_ne_casse_pas_motivation(bus, monkeypatch):
    A.publish(A.AmygdalaVerdict(valence=0.8, salience=0.8, tag="reward", priority=2))

    def boom_sc(*a, **k):
        raise RuntimeError("capteur en panne")

    monkeypatch.setattr(SC, "observe_signal", boom_sc)
    monkeypatch.setattr(SC, "transduce_signal", boom_sc)
    res_sc = M.reward("strat_panne_sc", time_s=1.0, n_steps=3, success=True, target="nr")
    assert res_sc["ok"] is True
    assert res_sc["dopamine_base"] > M.DOPAMINE_LEVEL_BASE

    def boom_en(*a, **k):
        raise sqlite3.OperationalError("bus illisible")

    monkeypatch.setattr(EN, "read_full", boom_en)
    res_en = M.reward("strat_panne_en", time_s=1.0, n_steps=3, success=True, target="nr")
    assert res_en["ok"] is True
    assert res_en["reward_salience_decision"] == "maintenir_baseline"
    assert res_en["dopamine_base"] == M.DOPAMINE_LEVEL_BASE


def test_allocation_puct_reste_eteinte(bus, monkeypatch):
    monkeypatch.delenv("NOKIDO_PUCT_ALLOCATION", raising=False)
    A.publish(A.AmygdalaVerdict(valence=0.8, salience=0.9, tag="reward", priority=3))
    M.reward("strat_puct", time_s=1.0, n_steps=3, success=True, target="nr")

    from nokido_agent.tools import forge_roadmap_keeper as keeper

    assert keeper._mode_allocation() == "off"
    res = keeper.allouer_lecture(
        {"attributions": [{"cle": "a", "repondeur": "GROQ"}]},
        [{"cle": "a", "etat": "PARTIEL", "priorite": "P1", "reste": "audit docs/a.md"}],
        {},
        {"ram_libre_gb": 8.0, "pression_ram": 0.1, "quotas": {"groq": {"remaining": 10}}},
        creer=lambda *a, **k: (_ for _ in ()).throw(AssertionError("PUCT ne doit pas creer de tache")),
    )
    assert res["mode"] == "off" and res["cree"] == 0
