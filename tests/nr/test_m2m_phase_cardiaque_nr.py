# -*- coding: utf-8 -*-
"""NR -- un message M2M porte la PHASE CARDIAQUE de son emission, lue en direct (interoception), jamais inventee.

Owner 18/11 (« synchro entre LLM », « ne reinvente pas la roue ») : timecode_inject et sceller_message ne sont appeles
par personne ; ~20 ecrivains d'agent_messages, aucun point commun. Le cerveau lit la phase cardiaque EN DIRECT : a
l'emission, l'ecrivain estampille tick_coeur + phase_coeur (forge_cardiac_node.phase_courante). Exigences : coeur
frais -> champs ajoutes ; coeur illisible -> rien (UNKNOWN != NO) ; un champ deja present n'est pas ecrase ; le depot
d'un pair (forge_pair_mcp.deposer) porte la phase.
"""
import importlib.util
import json
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from nokido_agent.app import forge_cardiac_node as CN  # noqa: E402
from nokido_agent.app import forge_m2m_protocol as MP  # noqa: E402


def test_estampille_la_phase_lue_en_direct(monkeypatch):
    monkeypatch.setattr(CN, "lire", lambda max_age_s=None: {"tick": 300, "ts": time.time() - 3.0, "periode_s": 30.0})
    c = MP.estampiller_phase({"intent": "COLLAB_PING"})
    assert c["tick_coeur"] == 300 and 0.05 <= c["phase_coeur"] <= 0.15 and c["intent"] == "COLLAB_PING"


def test_coeur_illisible_rien_n_est_ajoute(monkeypatch):
    monkeypatch.setattr(CN, "lire", lambda max_age_s=None: None)
    assert MP.estampiller_phase({"intent": "COLLAB_PING"}) == {"intent": "COLLAB_PING"}


def test_un_champ_present_n_est_pas_ecrase(monkeypatch):
    monkeypatch.setattr(CN, "lire", lambda max_age_s=None: {"tick": 300, "ts": time.time(), "periode_s": 30.0})
    assert MP.estampiller_phase({"tick_coeur": 12})["tick_coeur"] == 12


def test_le_depot_d_un_pair_porte_la_phase(monkeypatch, tmp_path):
    monkeypatch.setattr(CN, "lire", lambda max_age_s=None: {"tick": 301, "ts": time.time(), "periode_s": 30.0})
    spec = importlib.util.spec_from_file_location("forge_pair_mcp_nr_phase", ROOT / "tools" / "forge_pair_mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    base = tmp_path / "m2m.db"
    con = sqlite3.connect(base)
    con.execute("CREATE TABLE agent_messages (id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, "
                "correlation_id TEXT, method TEXT, payload TEXT, status TEXT, created_at TEXT)")
    con.commit()
    con.close()
    monkeypatch.setattr(m, "chemin_m2m", lambda: str(base))
    monkeypatch.setattr(m, "_client_valide", lambda c: True)
    r = m.deposer_message("pair-test", "COLLAB_PING", "bonjour", "CLAUDE")
    assert r.get("ok") is True, r
    con = sqlite3.connect(base)
    charge = json.loads(con.execute("SELECT payload FROM agent_messages").fetchone()[0])
    con.close()
    assert charge["tick_coeur"] == 301 and "phase_coeur" in charge
