"""NR DLG-020..023 (17/12) : l'identite porte la provenance. CLAUDE_HEADLESS (nu) = alias herite de CLAUDE_HEADLESS_API.
Point d'entree reel : handle_task_assign ; bases factices."""
from __future__ import annotations

import json
import sqlite3

from tests.nr import test_couture_essai_rsi_dispatcher_nr as C
from app import forge_mcp_registry as R


def _reg(tmp_path, monkeypatch):
    return C._reg(tmp_path, monkeypatch, lambda d, a: (None, None, "essai non applicable"))


def test_assign_alias_resolu_vers_api_et_nom_demande_garde(tmp_path, monkeypatch):
    reg, db, _ = _reg(tmp_path, monkeypatch)
    r = C._assign(reg, {"agent": "CLAUDE_HEADLESS", "task": "x"})
    assert r["ok"] and r["agent"] == "CLAUDE_HEADLESS_API"
    row = sqlite3.connect(str(db)).execute("SELECT agent FROM tasks WHERE id=?", (r["task_id"],)).fetchone()
    assert row == ("CLAUDE_HEADLESS_API",)
    jr = (reg.root / "sandbox" / R.JOURNAL_TACHES)
    ev = [json.loads(l) for l in jr.read_text(encoding="utf-8").splitlines() if l.strip()]
    a = [e for e in ev if e.get("type") == "assign"][-1]
    assert a["agent"] == "CLAUDE_HEADLESS_API" and a["agent_assigne"] == "CLAUDE_HEADLESS_API"
    assert a["nom_demande"] == "CLAUDE_HEADLESS"


def test_oauth_reste_oauth(tmp_path, monkeypatch):
    reg, db, _ = _reg(tmp_path, monkeypatch)
    r = C._assign(reg, {"agent": "CLAUDE_HEADLESS_OAUTH", "task": "x"})
    assert r["agent"] == "CLAUDE_HEADLESS_OAUTH"


def test_pause_api_sans_effet_sur_oauth_et_inversement(monkeypatch):
    from tools import forge_task_executor as E
    t = E.time.time()
    monkeypatch.setattr(E, "_SURFACES_INDISPONIBLES", {"CLAUDE_HEADLESS_API": (t, "pause api", t + 600)})
    monkeypatch.setattr(E, "_registre_indispo_lisible", lambda: {"CLAUDE_HEADLESS_API": {}})
    monkeypatch.setattr(E, "_lire_indispo", lambda: {})
    assert E.surface_est_indisponible("CLAUDE_HEADLESS_API")
    assert E.surface_est_indisponible("CLAUDE_HEADLESS")  # alias -> canonique
    assert not E.surface_est_indisponible("CLAUDE_HEADLESS_OAUTH")
    monkeypatch.setattr(E, "_SURFACES_INDISPONIBLES", {"CLAUDE_HEADLESS_OAUTH": (t, "pause oauth", t + 600)})
    monkeypatch.setattr(E, "_registre_indispo_lisible", lambda: {"CLAUDE_HEADLESS_OAUTH": {}})
    assert E.surface_est_indisponible("CLAUDE_HEADLESS_OAUTH")
    assert not E.surface_est_indisponible("CLAUDE_HEADLESS_API")
    assert not E.surface_est_indisponible("CLAUDE_HEADLESS")


def test_historique_lu_sous_le_canonique():
    from app.forge_agent_proxy import canonique_agent, agents_equivalents
    assert canonique_agent("claude_headless") == "CLAUDE_HEADLESS_API"
    assert canonique_agent("CLAUDE_HEADLESS_OAUTH") == "CLAUDE_HEADLESS_OAUTH"
    assert set(agents_equivalents("CLAUDE_HEADLESS_API")) == {"CLAUDE_HEADLESS_API", "CLAUDE_HEADLESS"}
    assert agents_equivalents("CLAUDE_HEADLESS_OAUTH") == ["CLAUDE_HEADLESS_OAUTH"]


def test_coupe_circuit_historique_vu_sous_le_canonique(monkeypatch):
    """17/12 (revue) : coupe-circuit range sous CLAUDE_HEADLESS (nom de l'executeur) ; previol sous CLAUDE_HEADLESS_API.
    Sans relai, l'executeur en repos serait lu SAIN. OAUTH jamais touche ; pas de boucle d'alias."""
    from tools import forge_task_executor as E
    monkeypatch.setattr(E, "statut_coupe_circuit", lambda n, maintenant=None: ("OPEN", "repos test") if n == "CLAUDE_HEADLESS" else ("CLOSED", None))
    monkeypatch.setattr(E, "_lire_coupe_circuit", lambda: {})
    assert E.executeur_en_repos("CLAUDE_HEADLESS_API") == "repos test"
    assert E.executeur_en_repos("CLAUDE_HEADLESS") == "repos test"
    assert E.executeur_en_repos("CLAUDE_HEADLESS_OAUTH") is None


def test_executeur_reclame_tache_stockee_canonique_dlg024(tmp_path):
    """DLG-024 : tache stockee CLAUDE_HEADLESS_API (ou historique CLAUDE_HEADLESS) reclamee par l'executeur CLAUDE_HEADLESS ;
    jamais celle d'OAUTH."""
    from tools import forge_task_executor as E
    conn = sqlite3.connect(str(tmp_path / "t.db"))
    conn.execute("CREATE TABLE tasks (id TEXT, description TEXT, agent TEXT, job_id TEXT, status TEXT, created_at TEXT, lease_until TEXT)")
    for i, ag in enumerate(("CLAUDE_HEADLESS_API", "CLAUDE_HEADLESS", "CLAUDE_HEADLESS_OAUTH")):
        conn.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,NULL)", (f"t{i}", "d", ag, None, "pending", f"2026-12-1{i}"))
    conn.commit()
    lignes = E._fetch_batch_brut(conn, "CLAUDE_HEADLESS")
    assert {r[0] for r in lignes} == {"t0", "t1"}
    assert {r[2] for r in lignes} == {"CLAUDE_HEADLESS"}
    assert {r[0] for r in E._fetch_batch_brut(conn, "CLAUDE_HEADLESS_OAUTH")} == {"t2"}
