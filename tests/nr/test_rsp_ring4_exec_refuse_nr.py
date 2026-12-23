"""NR IDN-RSP-001 : un outil d'execution appele au ring 4 est REFUSE par la decision unique `forge_videur.authorize`.

Mesure 17/12 (job_f8a006f99419) : ring requis run=3, run_job/execute/oracle_python_repl=2 -- le refus du ring 4 est
porte par le controle d'acces (table de capacite reelle, non simulee ici), pas par le bloc `[RSP][observe]`.
Sur 8 jours d'audit (job_cb7c0551e159) : 1 seul appel d'execution au ring 4 (OPENCODE).
Le trou residuel du ring 3 (autorise par l'authz, non conforme RSP) est hors de cette exigence.
"""
# pylint: disable=redefined-outer-name,protected-access,unused-argument
# (fixture pytest injectee par nom ; le cliquet lit la table de capacite privee ; le faux resolve_identity garde la signature)
from __future__ import annotations

import importlib

import pytest

EXEC = ("run", "run_job", "execute", "oracle_python_repl")


@pytest.fixture()
def videur():
    """Module videur reel (table de capacite non simulee)."""
    return importlib.import_module("nokido_agent.app.forge_videur")


def _identite(ring):
    """Fabrique un resolve_identity qui rend toujours `ring`."""
    def _resoudre(agent, token="", local=True, agent_tokens=None, hub_token=""):  # noqa: ARG001
        """Identite figee au ring voulu, meme signature que forge_videur.resolve_identity."""
        return {"agent": agent, "ring": ring}
    return _resoudre


@pytest.mark.parametrize("outil", EXEC)
def test_ring4_outil_execution_refuse(videur, monkeypatch, outil):
    """Ring 4 + outil d'execution : refus par la decision unique."""
    monkeypatch.setattr(videur, "resolve_identity", _identite(4))
    d = videur.authorize("AGENT_RING4", tool=outil)
    assert d["allow"] is False, d
    assert d["needed_ring"] < 4


@pytest.mark.parametrize("outil", EXEC)
def test_ring1_outil_execution_passe(videur, monkeypatch, outil):
    """Temoin : le ring 1 garde l'acces aux outils d'execution."""
    monkeypatch.setattr(videur, "resolve_identity", _identite(1))
    assert videur.authorize("AGENT_RING1", tool=outil)["allow"] is True


def test_cliquet_ring_requis_des_outils_execution(videur):
    """Remonter le ring requis d'un outil d'execution a 4 rouvrirait l'execution au ring 4 : interdit."""
    for outil in EXEC:
        assert videur._tool_needed_ring(outil) <= 3, outil
