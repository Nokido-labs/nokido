"""NR -- un arriere d'embeddings SEUL n'alerte jamais l'owner : c'est la digestion, le corps la traite.

17/11, alerte owner #718 (high, tray) : `[ANTI-EMBOLIE] EMBOLIE -- embolies=['embed_backlog']`, levee par
l'ingestion de la doc OpenAI pendant que l'embedder :8099 est arrete PAR CHOIX (vectorisation en attente d'une
decision owner). Owner : « a quoi bon l'afficher vu que c'est a Nokido de le traiter ». Une alerte sans decision
possible est un defaut du corps (owner 7/11). Et le cortisol freinerait les spawns -- donc la digestion meme.
Meme patron que l'embolie d'ABSENCE : signal a la coagulation, ni alerte owner ni cortisol. Un blocage REEL
(event_loop...) reste escalade, seul ou mele. Chemin reel : `_alert` du pouls, registre et endocrine factices.
"""
from __future__ import annotations

import pytest

import forge_organ_pulse as op


@pytest.fixture
def appels(tmp_path, monkeypatch):
    import nokido_agent.app.forge_critical_events as ce
    import nokido_agent.app.forge_endocrine as en

    vus = {"owner": [], "persist": [], "cortisol": []}
    monkeypatch.setattr(op, "PULSE_LOG", tmp_path / "pulse.jsonl")
    monkeypatch.setattr(op, "ESCALADE_ETAT", tmp_path / "escalade.json")   # jamais l'etat reel du pouls
    monkeypatch.setattr(ce, "alerter_owner", lambda *a, **k: vus["owner"].append(a) or "nouvelle")
    monkeypatch.setattr(ce, "persist", lambda *a, **k: vus["persist"].append(a))
    monkeypatch.setattr(en, "release", lambda *a, **k: vus["cortisol"].append(a))
    return vus


def _pouls(*embolies):
    return {"verdict": op.EMBOLIE, "embolies": list(embolies), "warns": ["ram"], "points": {}}


def test_arriere_d_embeddings_seul_va_a_la_coagulation_pas_a_l_owner(appels):
    op._alert(_pouls("embed_backlog"))
    assert appels["owner"] == []
    assert appels["cortisol"] == []
    assert len(appels["persist"]) == 1


# 19/11 (alerte owner #798, « ENCORE une alerte anti embolie ! ») : un blocage que le corps SOIGNE (event_loop, ram...)
# est d'abord traite (cortisol) ; l'owner n'est alerte que s'il persiste au pouls suivant. Un blocage que le corps ne
# soigne pas (disque...) reste escalade aussitot. NR dedie : test_organ_pulse_escalade_apres_traitement_nr.
def test_un_blocage_reel_que_le_corps_ne_soigne_pas_reste_escalade(appels):
    op._alert(_pouls("disk"))
    assert len(appels["owner"]) == 1
    assert len(appels["cortisol"]) == 1


def test_un_blocage_traitable_est_soigne_puis_escalade_s_il_persiste(appels):
    op._alert(_pouls("event_loop"))
    assert appels["owner"] == [] and len(appels["cortisol"]) == 1
    op._alert(_pouls("event_loop"))
    assert len(appels["owner"]) == 1


def test_arriere_mele_a_un_blocage_reel_reste_escalade(appels):
    op._alert(_pouls("embed_backlog", "disk"))
    assert len(appels["owner"]) == 1
