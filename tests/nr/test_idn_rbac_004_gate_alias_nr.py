# -*- coding: utf-8 -*-
"""NR IDN-RBAC-004 (matrice identite) : le gate du hub juge APRES resolution d'alias et par forge_mcp_rbac.

Choix owner 15/12 (IDN-RBAC-006 « geler l'effectif actuel ») : en observation le verdict reste l'ANCIEN (aucun acces
ouvert, aucun refus nouveau) et l'ecart est journalise dans les deux sens ; arme (NOKIDO_IDN_RBAC_004_ARME), le gate
exige l'ancien ET forge_mcp_rbac. Registre et RBAC simules : le test ne depend ni de la base ni des tables vivantes.
Premiere version AGY (58e2e01fa) : rejetee, elle OUVRAIT l'acces quand forge_mcp_rbac acceptait et l'ancien refusait.
"""
from __future__ import annotations

import asyncio
import logging

import pytest

from nokido_agent.app import forge_hub_gate
from nokido_agent.app import forge_mcp_rbac
from nokido_agent.app import forge_mcp_registry

LOGGER = "nokido_agent.app.forge_hub_gate"


class _FauxRegistre:
    def __init__(self, requis: int):
        self.requis = requis
        self.vus: list[str] = []

    def _get_ring_needed(self, name, args):
        self.vus.append(name)
        return self.requis


def _simuler(monkeypatch, *, ancien_requis: int, nouveau_ok: bool):
    reg = _FauxRegistre(ancien_requis)
    juges: list[str] = []
    monkeypatch.setattr(forge_mcp_registry, "get_registry", lambda: reg)

    def _check(tool, agent, ring):
        juges.append(tool)
        return (nouveau_ok, "rbac simule")

    monkeypatch.setattr(forge_mcp_rbac, "check_tool_capability", _check)
    return reg, juges


def _gate(name, ring):
    return asyncio.run(forge_hub_gate._check_ring(name, {}, "AGY", ring, ""))


def test_alias_resolu_avant_jugement_rbac(monkeypatch):
    monkeypatch.delenv("NOKIDO_IDN_RBAC_004_ARME", raising=False)
    _reg, juges = _simuler(monkeypatch, ancien_requis=4, nouveau_ok=True)
    _gate("forge.run.run", 4)
    assert juges == [forge_mcp_registry.resolve_tool_name("forge.run.run")]
    assert juges[0] != "forge.run.run"


def test_observation_nouveau_refuse_ancien_passe_reste_passant_et_journalise(monkeypatch, caplog):
    monkeypatch.delenv("NOKIDO_IDN_RBAC_004_ARME", raising=False)
    _simuler(monkeypatch, ancien_requis=4, nouveau_ok=False)
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        ok, _ = _gate("forge.run.run", 4)
    assert ok is True
    assert any("[IDN-RBAC-004 observation] aurait refuse" in r.getMessage() for r in caplog.records)


def test_observation_nouveau_accepte_ancien_refuse_reste_refuse(monkeypatch, caplog):
    """Le trou de la premiere version : jamais d'ouverture d'acces en observation."""
    monkeypatch.delenv("NOKIDO_IDN_RBAC_004_ARME", raising=False)
    _simuler(monkeypatch, ancien_requis=3, nouveau_ok=True)
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        ok, _ = _gate("read", 4)
    assert ok is False
    assert any("[IDN-RBAC-004 observation] aurait ouvert" in r.getMessage() for r in caplog.records)


def test_observation_accord_aucun_journal(monkeypatch, caplog):
    monkeypatch.delenv("NOKIDO_IDN_RBAC_004_ARME", raising=False)
    _simuler(monkeypatch, ancien_requis=4, nouveau_ok=True)
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        ok, _ = _gate("read", 2)
    assert ok is True
    assert not [r for r in caplog.records if "IDN-RBAC-004" in r.getMessage()]


@pytest.mark.parametrize("ancien_requis,nouveau_ok,attendu", [
    (4, False, False),  # forge_mcp_rbac refuse : refus
    (3, True, False),   # l'ancien refuse : refus (jamais d'ouverture, meme arme)
    (4, True, True),    # les deux acceptent
    (3, False, False),
])
def test_arme_exige_ancien_et_rbac(monkeypatch, ancien_requis, nouveau_ok, attendu):
    monkeypatch.setenv("NOKIDO_IDN_RBAC_004_ARME", "1")
    _simuler(monkeypatch, ancien_requis=ancien_requis, nouveau_ok=nouveau_ok)
    ok, _ = _gate("forge.run.run", 4)
    assert ok is attendu


def test_arme_jamais_plus_permissif_que_forge_mcp_rbac_reel(monkeypatch):
    """Sans simulation : arme, un acces accorde par le gate l'est aussi par forge_mcp_rbac (source unique)."""
    monkeypatch.setenv("NOKIDO_IDN_RBAC_004_ARME", "1")
    for nom, ring in (("read", 4), ("forge.code.read", 4), ("run", 4), ("forge.run.run", 4), ("run", 1)):
        ok, _ = _gate(nom, ring)
        if ok:
            rbac_ok, _ = forge_mcp_rbac.check_tool_capability(forge_mcp_registry.resolve_tool_name(nom), "AGY", ring)
            assert rbac_ok, f"gate plus permissif que forge_mcp_rbac pour {nom} ring {ring}"
