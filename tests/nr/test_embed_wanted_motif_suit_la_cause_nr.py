"""NR 02/12 : `embed.wanted` posé par un client qui TRAVAILLE ne doit pas dire « :8099 injoignable ».

Mesure : la soif et le banc de pertinence journalisaient « :8099 injoignable » alors que :8099/health rendait 200
(job_0b9ccfbb6c73) -- `_tenir_intention_8099` (succès) réutilisait le motif de l'échec.
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RACINE.parent), str(RACINE)]
from nokido_agent.app import forge_embed_router as er  # noqa: E402


def _capturer(monkeypatch):
    vus = []
    monkeypatch.setattr(er, "_campagne_cloud_bat", lambda: False)
    monkeypatch.setattr(er, "declare_wanted", lambda nom, cd, motif: vus.append((nom, motif)) or True)
    return vus


def test_tenue_sur_succes_ne_dit_pas_injoignable(monkeypatch):
    vus = _capturer(monkeypatch)
    er._tenir_intention_8099()
    assert vus and vus[-1][0] == "embed.wanted"
    assert "injoignable" not in vus[-1][1] and "au travail" in vus[-1][1]


def test_echec_dit_toujours_injoignable(monkeypatch):
    vus = _capturer(monkeypatch)
    er.declare_embed_wanted()
    assert "injoignable" in vus[-1][1]
