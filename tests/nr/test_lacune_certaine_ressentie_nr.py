# -*- coding: utf-8 -*-
"""NR -- toute lacune CERTAINE ouverte est RESSENTIE (CORTISOL_EPISTEMIC), quel que soit l'instrument qui l'a mesuree.

18/11 (B1c, owner) : capteur de couplage = 10 emissions de CORTISOL_EPISTEMIC, la derniere il y a 48,7 j ; registre
des lacunes = 20 lacunes `gap_certain` ouvertes depuis le 1/10 par physiologie_fts, banc_amelioration, nr, z3_superopt,
banc_takehome -- toutes par ouvrir_lacune en DIRECT, aucune par coverage_dense -> feel_gap, seul chemin qui emettait.
Le corps ouvrait des lacunes sans les ressentir. Exigences : ouvrir_lacune(gap_certain) neuve emet le ressenti ;
une lacune deja active, un refus, ou `rang_intention` n'emettent pas ; ressentir=False (appelant qui a deja ressenti)
n'emet pas une seconde fois ; les trois hormones emises sans declaration sont desormais declarees.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from nokido_agent.app import forge_endocrine as EN  # noqa: E402
from nokido_agent.app import forge_epistemic_veille as EV  # noqa: E402

COV = {"ok": True, "gap": True, "verdict": "gap", "instrument": "banc_amelioration:essai", "score": 0.1}


@pytest.fixture()
def registre(monkeypatch):
    d, emis = {}, []
    monkeypatch.setattr(EV, "lire_lacunes", lambda: d)
    monkeypatch.setattr(EV, "_ecrire_lacunes", lambda nouveau: d.update(nouveau))
    monkeypatch.setattr(EV, "_ressentir_lacune", lambda domaine, cov: emis.append((domaine, cov.get("instrument"))))
    return d, emis


def test_une_lacune_certaine_neuve_est_ressentie(registre):
    _d, emis = registre
    r = EV.ouvrir_lacune("question mesuree par un banc", COV)
    assert r["ok"] is True and emis == [("question mesuree par un banc", "banc_amelioration:essai")]


def test_deja_active_refus_ou_rang_intention_ne_ressentent_pas(registre):
    _d, emis = registre
    EV.ouvrir_lacune("q1", COV)
    EV.ouvrir_lacune("q1", COV)                                   # deja active
    EV.ouvrir_lacune("q2", {**COV, "gap": False})                 # couvert : refus
    EV.ouvrir_lacune("q3", {**COV, "gap": None}, motif="rang_intention")
    assert len(emis) == 1


def test_ressentir_false_n_emet_pas_deux_fois(registre):
    _d, emis = registre
    EV.ouvrir_lacune("q4", COV, ressentir=False)
    assert emis == []


def test_un_test_n_ecrit_jamais_les_evenements_critiques_vivants():
    """18/11 : 10 knowledge_gap de tests ecrits dans sandbox/critical_events.db -> le harnais isole l'organe."""
    from nokido_agent.app import forge_critical_events as CE
    assert Path(CE.DB_PATH).resolve() != (ROOT / "sandbox" / "critical_events.db").resolve()


def test_les_emises_sans_declaration_sont_declarees():
    for h in ("CORTISOL_EPISTEMIC", "adrenaline", "melatonin"):
        assert h in EN.DEFAULT_HALF_LIVES and h in EN.RECEPTORS
        assert EN.receptors(h) or h in EN.NO_RECEPTOR_REASON
    assert "app/forge_cardiac_node.py" in EN.receptors("adrenaline")
