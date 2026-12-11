"""NR couture FAIL-OPEN de l'essai RSI dans handle_task_assign (decision owner 02/12).

Par le VRAI point d'entree du dispatcher : une tache neuve passe par le tirage pre-enregistre ; tirage -> agent et id
de la tache sont ceux du journal, et la reponse le dit ; refus du protocole ou panne du module -> routage nominal ;
task_id impose, `hors_essai` ou intent hors tache -> le tirage n'est meme pas consulte."""
from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
import types
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.forge_mcp_registry import ToolRegistry  # noqa: E402

SCHEMA = ("CREATE TABLE tasks (id TEXT PRIMARY KEY, description TEXT, agent TEXT, status TEXT DEFAULT 'pending', "
          "result TEXT, created_at TEXT, updated_at TEXT, job_id TEXT, from_agent TEXT, from_ring INTEGER)")


def _reg(tmp_path, monkeypatch, tirer):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(str(db))
    c.execute(SCHEMA)
    c.commit()
    c.close()
    m2m = tmp_path / "m2m.db"

    def _open_m2m():
        k = sqlite3.connect(str(m2m))
        k.execute("CREATE TABLE IF NOT EXISTS agent_messages (id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, "
                  "correlation_id TEXT, method TEXT, payload TEXT, status TEXT, created_at TEXT)")
        return k

    from nokido_agent.app import forge_db_path as DBPath
    from nokido_agent.app import forge_jobid as J
    from nokido_agent.app import forge_message_frame as MF
    monkeypatch.setattr(DBPath, "open_m2m", _open_m2m)
    monkeypatch.setattr(MF.INBOX, "push", lambda frame: None)
    monkeypatch.setattr(J, "persist_job", lambda ctx: None)
    appels = []

    def _espion(desc, args, *a, **k):
        appels.append(desc)
        return tirer(desc, args)

    for nom in ("nokido_agent.tools.forge_rsi_adaptateur_routage", "tools.forge_rsi_adaptateur_routage",
                "forge_rsi_adaptateur_routage"):
        mod = sys.modules.get(nom)
        if mod is None:
            try:
                mod = __import__(nom, fromlist=["x"])
            except ImportError:
                continue
        monkeypatch.setattr(mod, "tirer_affectation_prospective", _espion)
    reg = types.SimpleNamespace(root=tmp_path, _task_db=lambda: sqlite3.connect(str(db)),
                                _avertissement_agent=lambda ag: None, _ring_delegant=lambda r: max(0, min(4, int(r))),
                                _reveiller_executeur_de=lambda ag: None)
    return reg, db, appels


def _assign(reg, args):
    return json.loads(asyncio.run(ToolRegistry.handle_task_assign(reg, args, "CLAUDE", 1)))


def _tire(desc, args):
    return "OPENCODE_GLM", {"essai": "rsi_test", "task_id": "essai_0123456789abcdef", "rang_essai": 2,
                            "prob": 0.5}, None


def test_tirage_remplace_agent_et_id(tmp_path, monkeypatch):
    reg, db, appels = _reg(tmp_path, monkeypatch, _tire)
    r = _assign(reg, {"agent": "CODEX", "task": "consigne moderee"})
    assert r["ok"] and r["agent"] == "OPENCODE_GLM" and r["task_id"] == "essai_0123456789abcdef"
    assert r["essai_rsi"]["agent_demande"] == "CODEX" and r["essai_rsi"]["rang"] == 2
    row = sqlite3.connect(str(db)).execute("SELECT agent FROM tasks WHERE id=?", (r["task_id"],)).fetchone()
    assert row == ("OPENCODE_GLM",)
    assert appels == ["consigne moderee"]


def test_refus_du_protocole_routage_nominal(tmp_path, monkeypatch):
    reg, db, appels = _reg(tmp_path, monkeypatch, lambda d, a: (None, None, "tache hors essai"))
    r = _assign(reg, {"agent": "CODEX", "task": "grosse tache"})
    assert r["ok"] and r["agent"] == "CODEX" and "essai_rsi" not in r and len(appels) == 1


def test_refus_du_protocole_est_dit_dans_la_reponse(tmp_path, monkeypatch):
    """02/12 ~19 h : la tache Kaggle est sortie de l'essai sans motif visible ; le refus doit etre TRACABLE."""
    reg, db, appels = _reg(tmp_path, monkeypatch, lambda d, a: (None, None, "classe legere != moderee"))
    r = _assign(reg, {"agent": "CODEX", "task": "grosse tache"})
    assert r["ok"] and r["agent"] == "CODEX" and r["essai_rsi_refus"] == "classe legere != moderee"


def test_panne_du_module_fail_open(tmp_path, monkeypatch):
    def _boum(d, a):
        raise RuntimeError("module RSI casse")
    reg, db, appels = _reg(tmp_path, monkeypatch, _boum)
    r = _assign(reg, {"agent": "CODEX", "task": "consigne moderee"})
    assert r["ok"] and r["agent"] == "CODEX" and "essai_rsi" not in r


def test_task_id_impose_hors_essai_et_intent_non_consultes(tmp_path, monkeypatch):
    reg, db, appels = _reg(tmp_path, monkeypatch, _tire)
    assert _assign(reg, {"agent": "CODEX", "task": "x", "task_id": "t_impose"})["agent"] == "CODEX"
    assert _assign(reg, {"agent": "CODEX", "task": "x", "hors_essai": True})["agent"] == "CODEX"
    assert _assign(reg, {"agent": "ANTIGRAVITY", "task": "x", "intent": "debat"})["agent"] == "ANTIGRAVITY"
    assert appels == []
