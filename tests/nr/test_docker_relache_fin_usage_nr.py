# -*- coding: utf-8 -*-
"""NR : relache systematique de Docker en fin d'usage (sortie normale, exception, pid mort, pid illisible)."""
from __future__ import annotations

from types import SimpleNamespace
import pytest

from nokido_agent.app import forge_docker_supervisor as sup
from nokido_agent.tools import forge_docker_keeper as keeper


def _fake_keeper(calls: list):
    return SimpleNamespace(
        claim_docker=lambda owner: calls.append(("claim", owner)),
        release_claim=lambda owner: calls.append(("release", owner)),
    )


def test_docker_reclame_relache_sortie_normale(monkeypatch):
    calls: list = []
    monkeypatch.setattr(sup, "_sous_test_sans_keeper_simule", lambda: False)
    monkeypatch.setattr(sup, "_keeper", lambda: _fake_keeper(calls))

    with sup.docker_reclame("test_owner"):
        assert calls == [("claim", "test_owner")]

    assert calls == [("claim", "test_owner"), ("release", "test_owner")]


def test_docker_reclame_relache_sur_exception(monkeypatch):
    calls: list = []
    monkeypatch.setattr(sup, "_sous_test_sans_keeper_simule", lambda: False)
    monkeypatch.setattr(sup, "_keeper", lambda: _fake_keeper(calls))

    with pytest.raises(RuntimeError, match="boom"):
        with sup.docker_reclame("test_owner"):
            raise RuntimeError("boom")

    assert calls == [("claim", "test_owner"), ("release", "test_owner")]


def test_retient_docker_pid_mort_non_retenu(monkeypatch):
    monkeypatch.setattr(keeper, "_pid_vivant", lambda pid: False)
    assert keeper._retient_docker({"chains_active": 1, "chains_docker": 1, "pid": 999999}) is False


def test_retient_docker_pid_illisible_retenu(monkeypatch):
    monkeypatch.setattr(keeper, "_pid_vivant", lambda pid: None)
    assert keeper._retient_docker({"chains_active": 0, "chains_docker": 0, "pid": "illisible"}) is True
