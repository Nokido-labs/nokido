# -*- coding: utf-8 -*-
"""NR -- les ecrivains M2M (agent_notify, forge_m2m_bridge) estampillent la phase cardiaque."""
import importlib.util
import json
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from nokido_agent.app import forge_cardiac_node as CN  # noqa: E402
from nokido_agent.app import forge_db_path as DP  # noqa: E402


def _init_m2m_db(path: Path) -> None:
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE agent_messages ("
        "id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, "
        "correlation_id TEXT, method TEXT, payload TEXT, status TEXT, created_at TEXT)"
    )
    con.commit()
    con.close()


def test_agent_notify_estampille_phase(monkeypatch, tmp_path):
    monkeypatch.setattr(CN, "lire", lambda max_age_s=None: {"tick": 401, "ts": time.time() - 3.0, "periode_s": 30.0})
    base = tmp_path / "m2m_notify.db"
    _init_m2m_db(base)
    monkeypatch.setattr(DP, "m2m_path", lambda: str(base))

    class _FakeSM:
        def add_notification(self, *a, **kw):
            pass

    from nokido_agent.app import forge_state_manager as SM
    monkeypatch.setattr(SM, "get_state_manager", lambda: _FakeSM())

    spec = importlib.util.spec_from_file_location("agent_notify_nr", ROOT / "tools" / "agent_notify.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    mod.send("agt_claude", {"type": "msg", "text": "ping"}, from_agent="agt_gemini")
    con = sqlite3.connect(base)
    charge = json.loads(con.execute("SELECT payload FROM agent_messages").fetchone()[0])
    con.close()
    assert charge["tick_coeur"] == 401 and "phase_coeur" in charge


def test_agent_notify_coeur_illisible_sans_tick(monkeypatch, tmp_path):
    monkeypatch.setattr(CN, "lire", lambda max_age_s=None: None)
    base = tmp_path / "m2m_notify_none.db"
    _init_m2m_db(base)
    monkeypatch.setattr(DP, "m2m_path", lambda: str(base))

    class _FakeSM:
        def add_notification(self, *a, **kw):
            pass

    from nokido_agent.app import forge_state_manager as SM
    monkeypatch.setattr(SM, "get_state_manager", lambda: _FakeSM())

    spec = importlib.util.spec_from_file_location("agent_notify_nr_none", ROOT / "tools" / "agent_notify.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    mod.send("agt_claude", {"type": "msg", "text": "ping"}, from_agent="agt_gemini")
    con = sqlite3.connect(base)
    charge = json.loads(con.execute("SELECT payload FROM agent_messages").fetchone()[0])
    con.close()
    assert "tick_coeur" not in charge


def test_forge_m2m_bridge_estampille_phase(monkeypatch, tmp_path):
    monkeypatch.setattr(CN, "lire", lambda max_age_s=None: {"tick": 402, "ts": time.time() - 3.0, "periode_s": 30.0})
    base = tmp_path / "m2m_bridge.db"
    _init_m2m_db(base)

    spec = importlib.util.spec_from_file_location("forge_m2m_bridge_nr", ROOT / "tools" / "forge_m2m_bridge.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    monkeypatch.setattr(mod, "chemin_du_bus", lambda: base)
    monkeypatch.setattr(mod, "agents_autorises", lambda: {"CLAUDE"})
    monkeypatch.setattr(mod, "_sujet", lambda charge: "PAIR_TEST")
    monkeypatch.setattr(mod, "_debit_ok", lambda sujet: True)
    monkeypatch.setattr(mod.PROTOCOLE, "validate", lambda m, p: {"code": "M2M_OK"})

    ok, res = mod._op_notifier({"destinataire": "CLAUDE", "message": {"intent": "COLLAB_PING"}}, {})
    assert ok is True, res
    con = sqlite3.connect(base)
    charge = json.loads(con.execute("SELECT payload FROM agent_messages").fetchone()[0])
    con.close()
    assert charge["tick_coeur"] == 402 and "phase_coeur" in charge


def test_forge_m2m_bridge_coeur_illisible_sans_tick(monkeypatch, tmp_path):
    monkeypatch.setattr(CN, "lire", lambda max_age_s=None: None)
    base = tmp_path / "m2m_bridge_none.db"
    _init_m2m_db(base)

    spec = importlib.util.spec_from_file_location("forge_m2m_bridge_nr_none", ROOT / "tools" / "forge_m2m_bridge.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    monkeypatch.setattr(mod, "chemin_du_bus", lambda: base)
    monkeypatch.setattr(mod, "agents_autorises", lambda: {"CLAUDE"})
    monkeypatch.setattr(mod, "_sujet", lambda charge: "PAIR_TEST")
    monkeypatch.setattr(mod, "_debit_ok", lambda sujet: True)
    monkeypatch.setattr(mod.PROTOCOLE, "validate", lambda m, p: {"code": "M2M_OK"})

    ok, res = mod._op_notifier({"destinataire": "CLAUDE", "message": {"intent": "COLLAB_PING"}}, {})
    assert ok is True, res
    con = sqlite3.connect(base)
    charge = json.loads(con.execute("SELECT payload FROM agent_messages").fetchone()[0])
    con.close()
    assert "tick_coeur" not in charge
