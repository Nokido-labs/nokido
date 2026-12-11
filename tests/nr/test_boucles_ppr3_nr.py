# -*- coding: utf-8 -*-
"""NR -- boucles 3, 4, 5 du PPR fermees (owner 20/11) : CORTISOL_FRUSTRATION, NORADRENALINE_PRESSION_RAM, INSULIN/TSH.

Doctrine : l'hormone module la SENSIBILITE d'un recepteur, jamais un ordre ; declare != prouve ; hormone expiree ou
illisible -> RIEN n'est module (UNKNOWN n'est pas CALME). Chemin reel : emission -> bus -> lecteur -> valeur modulee.
"""
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))
from nokido_agent.app import forge_endocrine as EN  # noqa: E402
from nokido_agent.app import forge_orchestration_gate as OG  # noqa: E402
from nokido_agent.app import forge_rag_warmup as RW  # noqa: E402
from nokido_agent.app import forge_signal_coupling as SC  # noqa: E402
from nokido_agent.tools import forge_task_executor as TE  # noqa: E402

CORTISOL, NORAD = "CORTISOL_FRUSTRATION", "NORADRENALINE_PRESSION_RAM"
INSULIN, TSH = "INSULIN_VECTORIZATION", "TSH_VECTORIZATION"


@pytest.fixture()
def bus(tmp_path, monkeypatch):
    monkeypatch.setattr(EN, "DB", tmp_path / "endocrine.db")
    monkeypatch.setattr(SC, "DB", tmp_path / "couplage.db")
    return tmp_path / "endocrine.db"


def _perimer(db, hormone):
    c = sqlite3.connect(db)
    c.execute("UPDATE endocrine_signals SET released_at='2000-01-01 00:00:00' WHERE hormone=?", (hormone,))
    c.commit()
    c.close()


def _illisible(monkeypatch):
    def boom(*a, **k):
        raise sqlite3.OperationalError("base illisible")
    monkeypatch.setattr(EN, "read_full", boom)
    monkeypatch.setattr(EN, "read", boom)


def _verdict(nom):
    return {d["signal"]: d for d in SC.couplage()}[nom]


# ── registre : declare == lecteurs reels, plus ni orphelin ni divergent ───────────────────────────────────────────
@pytest.mark.parametrize("nom", [CORTISOL, NORAD, INSULIN, TSH])
def test_registre_et_couplage_alignes_sur_des_lecteurs_reels(nom):
    declares = set(EN.receptors(nom))
    assert declares, nom
    assert declares == set(SC.SIGNAUX[nom]["consumers"]), "RECEPTORS et SIGNAUX divergent"
    for chemin in declares:  # un lecteur declare doit reellement nommer l'hormone
        assert nom in (ROOT / chemin).read_text(encoding="utf-8", errors="replace"), (nom, chemin)
    assert nom not in {o["hormone"] for o in EN.orphans()}


def test_cortisol_n_a_pas_de_lecteur_emetteur_non_justifie():
    # forge_organ_pulse EMET CORTISOL_FRUSTRATION : boucle autocrine non bornee -> pas declare recepteur.
    assert "tools/forge_organ_pulse.py" not in SC.SIGNAUX[CORTISOL]["consumers"]
    assert "tools/forge_organ_pulse.py" not in EN.receptors(CORTISOL)


# ── boucle 3 : CORTISOL_FRUSTRATION -> seuil de reaffectation vers un AUTRE executant ─────────────────────────────
def _scenario_gate(monkeypatch):
    from nokido_agent.app import forge_active_inference as AI
    priors = {("local", "llm:technical"): {"n": 10, "p_success": 0.5},
              ("deport", "llm:technical"): {"n": 10, "p_success": 0.58},
              ("cloud", "llm:technical"): {"n": 10, "p_success": 0.1}}
    monkeypatch.setattr(AI, "get_prior", lambda lane, tgt: priors.get((lane, tgt), {"n": 0}))
    d = OG.Decision(OG.Lane.LOCAL.value, "call_cascade:force_local", "r", complexity="technical")
    return OG.learn_adjust(d, OG.Action(kind="llm", ring=3))


def test_cortisol_emis_est_lu_et_releve_la_sensibilite_a_la_reaffectation(bus, monkeypatch):
    assert _scenario_gate(monkeypatch).lane == "local"  # sans cortisol : la voie courante est gardee
    EN.release(CORTISOL, 0.9, ttl_s=3600, source="nr")
    assert _scenario_gate(monkeypatch).lane == "deport"  # effet observe : un AUTRE executant est recrute


def test_cortisol_ne_force_aucun_ordre_et_reste_borne(bus, monkeypatch):
    EN.release(CORTISOL, 1.0, ttl_s=3600, source="nr")
    from nokido_agent.app import forge_active_inference as AI
    monkeypatch.setattr(AI, "get_prior", lambda lane, tgt: {"n": 10, "p_success": 0.9})  # voie courante saine
    d = OG.Decision("local", "call_cascade:force_local", "r", complexity="technical")
    assert OG.learn_adjust(d, OG.Action(kind="llm", ring=3)).lane == "local"  # pas de reessai ni de switch impose


def test_cortisol_expire_ou_illisible_ne_module_rien(bus, monkeypatch):
    EN.release(CORTISOL, 0.9, ttl_s=3600, source="nr")
    _perimer(bus, CORTISOL)
    assert _scenario_gate(monkeypatch).lane == "local"
    EN.release(CORTISOL, 0.9, ttl_s=3600, source="nr")
    _illisible(monkeypatch)
    assert _scenario_gate(monkeypatch).lane == "local"


def test_cortisol_couplage_ni_orphelin_ni_decoy(bus, monkeypatch):
    SC.emit_signal(CORTISOL, emitter="nr")
    EN.release(CORTISOL, 0.9, ttl_s=3600, source="nr")
    _scenario_gate(monkeypatch)
    v = _verdict(CORTISOL)
    assert v["verdict"] == "COUPLE" and v["transduction"] == "TRANSDUIT"


# ── boucle 4 : NORADRENALINE_PRESSION_RAM -> taille du lot admis par l'executeur ──────────────────────────────────
def test_noradrenaline_emise_est_lue_et_reduit_le_lot_sans_jamais_le_vider(bus):
    base = TE._taille_lot_sous_pression()
    assert base == TE.BATCH_SIZE
    EN.release(NORAD, 0.5, ttl_s=600, source="nr")
    moyen = TE._taille_lot_sous_pression()
    EN.release(NORAD, 1.0, ttl_s=600, source="nr")
    fort = TE._taille_lot_sous_pression()
    assert fort <= moyen < base
    assert fort >= 1  # sensibilite bornee : ne refuse rien, ne tue rien


def test_noradrenaline_expiree_ou_illisible_ne_module_rien(bus, monkeypatch):
    EN.release(NORAD, 1.0, ttl_s=600, source="nr")
    _perimer(bus, NORAD)
    assert TE._taille_lot_sous_pression() == TE.BATCH_SIZE
    EN.release(NORAD, 1.0, ttl_s=600, source="nr")
    _illisible(monkeypatch)
    assert TE._taille_lot_sous_pression() == TE.BATCH_SIZE


def test_noradrenaline_couplage_ni_orphelin_ni_decoy(bus):
    SC.emit_signal(NORAD, emitter="nr")
    EN.release(NORAD, 1.0, ttl_s=600, source="nr")
    TE._taille_lot_sous_pression()
    v = _verdict(NORAD)
    assert v["verdict"] == "COUPLE" and v["transduction"] == "TRANSDUIT"


# ── boucle 5 : INSULIN / TSH -> taille de lot du rag_warmup ───────────────────────────────────────────────────────
def test_insulin_freine_et_tsh_accelere_le_lot(bus):
    assert RW.batch_module(256) == 256
    EN.release(TSH, 0.9, ttl_s=3600, source="nr")
    assert RW.batch_module(256) > 256
    EN.release(INSULIN, 0.9, ttl_s=1800, source="nr")
    assert RW.batch_module(256) < 256  # le frein l'emporte, borne par un plancher
    assert RW.batch_module(256) >= 16


def test_insulin_tsh_expires_ou_illisibles_ne_modulent_rien(bus, monkeypatch):
    EN.release(TSH, 0.9, ttl_s=3600, source="nr")
    EN.release(INSULIN, 0.9, ttl_s=1800, source="nr")
    _perimer(bus, TSH)
    _perimer(bus, INSULIN)
    assert RW.batch_module(256) == 256
    EN.release(INSULIN, 0.9, ttl_s=1800, source="nr")
    _illisible(monkeypatch)
    assert RW.batch_module(256) == 256


@pytest.mark.parametrize("nom,niveau", [(INSULIN, 0.9), (TSH, 0.9)])
def test_insulin_tsh_couplage_ni_orphelin_ni_decoy(bus, nom, niveau):
    SC.emit_signal(nom, emitter="nr")
    EN.release(nom, niveau, ttl_s=1800, source="nr")
    RW.batch_module(256)
    v = _verdict(nom)
    assert v["verdict"] == "COUPLE" and v["transduction"] == "TRANSDUIT"
