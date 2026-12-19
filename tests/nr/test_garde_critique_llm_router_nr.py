# -*- coding: utf-8 -*-
"""NR B90-1 lot 2, commit 0 : la garde anti-Goodhart vit aussi dans forge_llm_router (avant toute migration d'appelant).

Choix owner 15/12 « garde d'abord, puis lot 2 ». Source unique du set-point : tools/forge_route_solver
(CRITICAL_TASKS, critical_capable_providers) ; forge_llm_router.garde_tache_critique l'APPLIQUE, ne le recopie pas.
Contrat (identique a forge_task_router.select_provider L259-268) : tache non critique -> None (routage normal) ;
critique -> 1er provider de l'allowlist DISPONIBLE, sinon « claude » (terminal critical-capable). Difference voulue :
une exception n'est plus un debug muet, elle est journalisee en WARNING.
"""
import logging

from nokido_agent.app import forge_llm_router as lr
from nokido_agent.tools import forge_route_solver as rs


def test_tache_non_critique_rend_none():
    assert lr.garde_tache_critique("chat", {"groq", "gemini"}) is None


def test_tache_critique_prend_le_premier_capable_disponible(monkeypatch):
    monkeypatch.delenv("LAFORGE_CRITICAL_CAPABLE_PROVIDERS", raising=False)
    for t in rs.CRITICAL_TASKS:
        assert lr.garde_tache_critique(t, {"groq", "gemini", "claude"}) == "gemini"


def test_critique_jamais_retrogradee_vers_un_non_capable(monkeypatch):
    monkeypatch.delenv("LAFORGE_CRITICAL_CAPABLE_PROVIDERS", raising=False)
    assert lr.garde_tache_critique("security_audit", {"groq", "ollama"}) == "claude"


def test_allowlist_surchargee_par_env(monkeypatch):
    monkeypatch.setenv("LAFORGE_CRITICAL_CAPABLE_PROVIDERS", "claude,gemini")
    assert lr.garde_tache_critique("architecture", {"gemini", "claude"}) == "claude"


def test_casse_ignoree(monkeypatch):
    monkeypatch.delenv("LAFORGE_CRITICAL_CAPABLE_PROVIDERS", raising=False)
    assert lr.garde_tache_critique("SECURITY_AUDIT", {"gemini"}) == "gemini"


def test_exception_journalisee_en_warning(monkeypatch, caplog):
    def _boum():
        raise RuntimeError("solveur casse")

    monkeypatch.setattr(rs, "critical_capable_providers", _boum)
    with caplog.at_level(logging.WARNING):
        r = lr.garde_tache_critique("critical_code", {"gemini"})
    assert r == "claude", "critique + garde en panne : terminal critical-capable, jamais le routage normal"
    assert any("garde anti-Goodhart" in m.getMessage() for m in caplog.records)
