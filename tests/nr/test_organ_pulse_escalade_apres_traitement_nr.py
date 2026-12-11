"""NR 19/11 : une embolie que le corps sait traiter n'alerte l'owner que si elle PERSISTE apres le traitement.

Alerte owner #798 (owner : « ENCORE une alerte anti embolie ! tu n'as toujours pas regle ca en interne ») : embolies
event_loop + embed_backlog, au moment ou la machine etait a 97,6 % de CPU (jobs en cours). Le pouls relachait le
cortisol -- le traitement du corps : il freine les spawns -- ET alertait l'owner dans le meme geste, sans lui laisser
aucune decision. Regle (owner 7/11 : « alerte sans decision possible = defaut du corps ») : premiere occurrence =
traitement + signal a la coagulation ; alerte owner seulement si le meme blocage est encore la au pouls suivant,
ou s'il est de ceux que le corps ne peut pas soigner seul (disque, signaux critiques).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import forge_organ_pulse as op  # noqa: E402


def test_premiere_occurrence_traitable_pas_d_escalade():
    escalade, motif = op.doit_escalader(["event_loop", "embed_backlog"], None, 1000.0)
    assert escalade is False
    assert "traitement" in motif


def test_le_meme_blocage_au_pouls_suivant_escalade():
    precedent = {"ts": 1000.0, "reels": ["event_loop"]}
    escalade, motif = op.doit_escalader(["event_loop"], precedent, 1600.0)
    assert escalade is True
    assert "persiste" in motif


def test_un_blocage_ancien_ne_compte_pas_comme_persistance():
    precedent = {"ts": 1000.0, "reels": ["event_loop"]}
    assert op.doit_escalader(["event_loop"], precedent, 1000.0 + 6 * 3600)[0] is False


def test_un_autre_blocage_n_est_pas_une_persistance():
    precedent = {"ts": 1000.0, "reels": ["ram"]}
    assert op.doit_escalader(["event_loop"], precedent, 1600.0)[0] is False


def test_ce_que_le_corps_ne_soigne_pas_escalade_tout_de_suite():
    for signe in sorted(op.SIGNES_IMMEDIATS):
        escalade, motif = op.doit_escalader([signe], None, 1000.0)
        assert escalade is True, signe
        assert signe in motif


def test_le_pouls_n_alerte_l_owner_qu_a_la_persistance(tmp_path, monkeypatch):
    import nokido_agent.app.forge_critical_events as ce
    import nokido_agent.app.forge_endocrine as endo

    alertes, signaux, hormones = [], [], []
    monkeypatch.setattr(ce, "alerter_owner", lambda *a, **k: alertes.append(a) or "emis")
    monkeypatch.setattr(ce, "persist", lambda *a, **k: signaux.append(a) or 1)
    monkeypatch.setattr(endo, "release", lambda *a, **k: hormones.append(a))
    monkeypatch.setattr(op, "PULSE_LOG", tmp_path / "organ_pulse.jsonl")
    monkeypatch.setattr(op, "ESCALADE_ETAT", tmp_path / "organ_pulse_escalade.json")
    pouls = {"verdict": op.EMBOLIE, "embolies": ["event_loop", "embed_backlog"], "warns": [], "points": {}}

    op._alert(pouls)
    assert hormones, "le traitement du corps (cortisol) part des la premiere occurrence"
    assert not alertes, "premiere occurrence : aucune alerte owner"
    assert signaux, "la coagulation recoit le signal"

    op._alert(pouls)
    assert len(alertes) == 1, "le blocage persiste au pouls suivant : l'owner est alerte"
