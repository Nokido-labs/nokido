# -*- coding: utf-8 -*-
"""NR 18/11 (contradiction ChatGPT ring 2, verifiee dans le code) : l'habituation de la voie haute etait AVEUGLE.

Mesure : cle = `kind` seul (gravite ignoree), facteur 0.5**n sur une fenetre GLISSANTE de 600 s ou chaque exposition
compte -- un incident qui se repete plus vite que la fenetre restait a x0.25 sous le plancher 0.6 : plus JAMAIS publie
tant qu'il durait (fausse accalmie, constitution du 05/09). Physiologie : la nociception ne s'habitue pas, elle
SENSIBILISE ; l'habituation ne vaut que pour un stimulus SANS consequence.
Exigences : (1) un evenement du meme genre encore NON TRAITE (processed_at NULL) -> aucune habituation ; (2) la
gravite fait partie de la cle ; (3) une gravite critique n'est jamais habituee ; (4) base illisible -> aucune
habituation (le doute ne range jamais du cote calme).
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from nokido_agent.app import forge_amygdala as AM  # noqa: E402
from nokido_agent.app import forge_critical_events as CE  # noqa: E402


def _capture(monkeypatch):
    vu = []
    monkeypatch.setattr(AM, "appraise_and_publish",
                        lambda event, context="", floor=0.4, source="amygdala", habituation=None,
                        plancher_salience=None: vu.append(habituation) or (None, None))
    return vu


def _traiter(rid):
    with CE._conn() as c:
        c.execute("UPDATE forge_critical_events SET processed_at=? WHERE id=?", (time.time(), rid))


def test_incident_encore_ouvert_n_est_jamais_habitue(monkeypatch):
    vu = _capture(monkeypatch)
    CE.persist("panne_persistante_nr", "high", {"msg": "1"})
    CE.persist("panne_persistante_nr", "high", {"msg": "2"})
    assert vu[-1] is None, vu


def test_repetition_apres_traitement_est_habituee_avec_la_gravite_dans_la_cle(monkeypatch):
    vu = _capture(monkeypatch)
    rid = CE.persist("bruit_traite_nr", "warning", {"msg": "1"})
    _traiter(rid)
    CE.persist("bruit_traite_nr", "warning", {"msg": "2"})
    assert vu[-1] == "bruit_traite_nr|warning", vu


def test_gravite_critique_jamais_habituee(monkeypatch):
    vu = _capture(monkeypatch)
    rid = CE.persist("critique_nr", "critical", {"msg": "1"})
    _traiter(rid)
    CE.persist("critique_nr", "critical", {"msg": "2"})
    assert vu[-1] is None, vu


def test_high_consomme_repete_jamais_habitue(monkeypatch):
    """Decision owner 18/11 (option 1, contradiction ChatGPT) : pas de preuve de resolution, pas d'habituation.
    processed_at = consomme, pas resolu ; 97,6 % des recurrences arrivent apres consommation (rejeu AGY)."""
    vu = _capture(monkeypatch)
    rid = CE.persist("high_consomme_nr", "high", {"msg": "1"})
    _traiter(rid)
    CE.persist("high_consomme_nr", "high", {"msg": "2"})
    assert vu[-1] is None, vu
    assert CE._cle_habituation("high_consomme_nr", "HIGH", 0) is None


def test_base_illisible_aucune_habituation(monkeypatch):
    def panne():
        raise RuntimeError("base illisible")
    monkeypatch.setattr(CE, "_conn", panne)
    assert CE._incident_ouvert("k", 10) is True
