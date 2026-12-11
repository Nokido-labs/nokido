# -*- coding: utf-8 -*-
"""NR -- tout pouls d'organe porte le battement du COEUR, lu en direct (interoception), jamais invente.

Owner 18/11 : « dans un corps un battement de coeur n'est jamais aussi lent », « synchro entre LLM », « ne reinvente pas
la roue si la physiologie a deja ces mecanismes ». Physiologie : le pouls de chaque organe EST l'onde du coeur, et le
cerveau lit la phase cardiaque EN DIRECT par les afferences interoceptives (pas dans un historique). Inventaire
job_12f604429482 : 73 pouls, 10 seulement portaient `tick_coeur` (Cadence) ; les executeurs de modeles n'en portaient
aucun. Point unique : forge_heartbeat.beat_daemon. Exigences : coeur frais -> tick_coeur + phase_coeur ajoutes ; coeur
muet ou illisible -> RIEN d'ajoute (UNKNOWN != NO, aucun tick fabrique) ; une Cadence qui porte deja son tick_coeur
garde le sien ; le coeur ne se lit pas lui-meme.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from nokido_agent.app import forge_cardiac_node as CN  # noqa: E402
from nokido_agent.app import forge_heartbeat as HB  # noqa: E402


def _pouls(tmp_path, nom):
    return json.loads((tmp_path / "sandbox" / ("%s.heartbeat" % nom)).read_text(encoding="utf-8"))


def test_phase_courante_lit_le_coeur_en_direct(monkeypatch):
    monkeypatch.setattr(CN, "lire", lambda max_age_s=None: {"tick": 212, "ts": time.time() - 15.0, "periode_s": 30.0})
    p = CN.phase_courante()
    assert p["tick_coeur"] == 212 and 0.45 <= p["phase_coeur"] <= 0.55


def test_coeur_muet_rien_n_est_invente(monkeypatch):
    monkeypatch.setattr(CN, "lire", lambda max_age_s=None: None)
    assert CN.phase_courante() == {}


def test_tout_pouls_porte_le_coeur(monkeypatch, tmp_path):
    monkeypatch.setattr(HB, "_ROOT", tmp_path)
    monkeypatch.setattr(CN, "lire", lambda max_age_s=None: {"tick": 7, "ts": time.time(), "periode_s": 30.0})
    assert HB.beat_daemon("task_executor_essai", note="x") is True
    d = _pouls(tmp_path, "task_executor_essai")
    assert d["tick_coeur"] == 7 and "phase_coeur" in d and d["note"] == "x"


def test_coeur_illisible_pouls_ecrit_sans_tick(monkeypatch, tmp_path):
    monkeypatch.setattr(HB, "_ROOT", tmp_path)

    def illisible(max_age_s=None):
        raise OSError("coeur illisible")
    monkeypatch.setattr(CN, "lire", illisible)
    assert HB.beat_daemon("organe_essai") is True
    assert "tick_coeur" not in _pouls(tmp_path, "organe_essai")


def test_cadence_et_coeur_gardent_leur_propre_valeur(monkeypatch, tmp_path):
    monkeypatch.setattr(HB, "_ROOT", tmp_path)
    monkeypatch.setattr(CN, "lire", lambda max_age_s=None: {"tick": 99, "ts": time.time(), "periode_s": 30.0})
    HB.beat_daemon("hebbian_essai", tick_coeur=42)
    assert _pouls(tmp_path, "hebbian_essai")["tick_coeur"] == 42
    HB.beat_daemon("cardiac_node", tick=5)
    assert "tick_coeur" not in _pouls(tmp_path, "cardiac_node")
