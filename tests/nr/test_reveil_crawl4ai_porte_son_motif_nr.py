"""NR 27/11 : le reveil Docker demande par crawl4ai porte son demandeur.

Owner : « quand je le quitte tu le rallumes ». demander_crawl4ai(lancer=True) appelait
ensure_daemon() sans motif : l'audit inscrivait ANONYME et le reclamant restait illisible.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

import forge_docker_agent as fda  # noqa: E402


def test_reveil_crawl4ai_porte_son_motif(monkeypatch, tmp_path):
    vus = []
    monkeypatch.setattr(fda, "CRAWL4AI_FLAG", tmp_path / "crawl4ai.wanted")
    monkeypatch.setattr(fda, "ensure_daemon", lambda motif="": vus.append(motif) or {"ok": True})

    fda.demander_crawl4ai(par="forge_crawl_tool.crawl", lancer=True)

    assert vus, "lancer=True doit reclamer le demon"
    assert "crawl4ai" in vus[0] and "forge_crawl_tool.crawl" in vus[0], vus[0]


def test_bail_d_usage_trace_son_demandeur(monkeypatch, tmp_path):
    import forge_docker_audit as fa
    vus = []
    monkeypatch.setattr(fda, "WANT_FLAG", tmp_path / "docker.wanted")
    monkeypatch.setattr(fda, "daemon_up", lambda: True)
    monkeypatch.setattr(fa, "record", lambda action, reason="", **kw: vus.append((action, reason)))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_docker_audit", fa)

    assert fda.declarer_usage("sonde_temoin") is True

    assert ("docker_wanted_bail", "usage:sonde_temoin") in vus, vus


def test_bail_seul_ne_reclame_pas_le_demon(monkeypatch, tmp_path):
    vus = []
    monkeypatch.setattr(fda, "CRAWL4AI_FLAG", tmp_path / "crawl4ai.wanted")
    monkeypatch.setattr(fda, "ensure_daemon", lambda motif="": vus.append(motif) or {"ok": True})

    fda.demander_crawl4ai(par="x", lancer=False)

    assert vus == []
