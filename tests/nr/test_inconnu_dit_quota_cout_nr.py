"""NR : l'inconnu ne fabrique ni disponibilite ni cout nul."""
import sqlite3

from nokido_agent.app import forge_provider_quota as q


def test_provider_inconnu_etat_inconnu():
    assert q.quota_status("zz_inexistant_zz")["etat"] == "INCONNU"
    assert q.etat_quota("zz_inexistant_zz") == "INCONNU"


def test_quota_epuise_etat(monkeypatch):
    monkeypatch.setattr(q, "quota_status", lambda p: {"ok": False, "pct_max": 1.2, "etat": "EPUISE"})
    assert q.etat_quota("x") == "EPUISE"


def test_cout_inconnu_par_executant(tmp_path, monkeypatch):
    from nokido_agent.app import forge_token_monitor as m
    db = tmp_path / "t.db"
    c = sqlite3.connect(str(db))
    c.execute("create table token_usage(provider,model,prompt_tokens,completion_tokens,total_tokens,cost_usd,latency_ms,ts,session_id)")
    c.execute("insert into token_usage values('AGY','m',1,1,2,NULL,5,datetime('now'),'s')")
    c.commit()
    c.close()
    monkeypatch.setattr(m, "DB", db)
    r = m.daily_report()
    assert r["cout_inconnu_par_executant"] == {"AGY": 1}
    assert r["breakdown"][0]["cost_usd"] is None
