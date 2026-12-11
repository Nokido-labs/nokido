"""NR -- `ensure searxng restarted` REDEMARRE, il ne se contente pas de constater que ca tourne.

Mesure 2026-11-19 : `nokido_ensure_service service=searxng desired_state=restarted` a rendu `success: True` avec un
resultat de recherche pour toute preuve, alors que `docker ps` montrait le conteneur « Up 34 minutes » : aucun
redemarrage. La branche searxng traitait `restarted` comme `running` (s'assurer qu'il tourne, sonder, repondre succes).
REQUESTED != ACCEPTED != ACHIEVED : un changement de configuration (settings.yml) attendait ce redemarrage.

Le gardien du conteneur porte deja `redemarrer_sans_orphelin` (arret, attente de liberation du port, relance) : la
branche doit l'appeler, et rendre son REFUS tel quel quand il refuse (port tenu par un tiers).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent))

from nokido_agent.tools import forge_ensure_service as E  # noqa: E402
from nokido_agent.tools import forge_searxng_keeper as K  # noqa: E402


def _monter(monkeypatch, retour_restart):
    vus = []
    monkeypatch.setattr(E, "_ensure_docker", lambda *a, **k: True)
    monkeypatch.setattr(K, "_ensure_running", lambda *a, **k: vus.append("ensure"))
    monkeypatch.setattr(K, "redemarrer_sans_orphelin", lambda *a, **k: (vus.append("restart"), retour_restart)[1])
    monkeypatch.setattr(K, "_probe_http", lambda *a, **k: (True, "ok"))
    return vus


def test_restarted_redemarre_reellement(monkeypatch):
    vus = _monter(monkeypatch, {"ok": True})
    r = E.ensure("searxng", "restarted")
    assert "restart" in vus, vus
    assert r["success"] is True and r["desired"] == "restarted"


def test_running_ne_redemarre_pas(monkeypatch):
    vus = _monter(monkeypatch, {"ok": True})
    r = E.ensure("searxng", "running")
    assert vus == ["ensure"]
    assert r["success"] is True


def test_un_refus_de_redemarrage_n_est_pas_un_succes(monkeypatch):
    _monter(monkeypatch, {"ok": False, "refus": "PORT_TENU_PAR_TIERS", "pids": [4242]})
    r = E.ensure("searxng", "restarted")
    assert r["success"] is False
    assert "PORT_TENU_PAR_TIERS" in str(r["detail"])
