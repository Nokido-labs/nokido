"""NR -- lance alors que Docker est ETEINT, le gardien de SearXNG s'arrete proprement : pas de boucle de relances.

Mesure 2026-11-19 (logs/supervisor/NokidoSearxng.log, puis `hub whoami`) : toute la nuit, par rafales de trois, « Docker
daemon DOWN (npipe inaccessible). Exit non-zero, supervisor relancera. » ; le superviseur relancait, le gardien ressortait
en erreur, jusqu'a `NokidoSearxng : quarantine, restarts=10`. Docker etait eteint PAR POLITIQUE (a la demande, relache
faute de demandeur) : DISABLED_BY_POLICY n'est pas RESOURCE_UNAVAILABLE, il n'y avait rien a reparer en boucle.

Le 16/11 le meme gardien a appris a s'arreter proprement quand Docker s'endort EN COURS DE ROUTE (pouls dit
« docker_endormi », code 0). Il doit faire de meme AU DEMARRAGE : le reveil appartient a la demande
(`ensure_service searxng`, qui reclame d'abord Docker), pas a une relance aveugle.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent))

from nokido_agent.tools import forge_searxng_keeper as K  # noqa: E402


def test_docker_eteint_au_demarrage_arret_propre(monkeypatch):
    pouls = []
    monkeypatch.setattr(K, "_docker_daemon_up", lambda *a, **k: False)
    monkeypatch.setattr(K, "_heartbeat", lambda etat: pouls.append(etat))
    monkeypatch.setattr(K, "_log", lambda *a, **k: None)
    monkeypatch.setattr(K, "_ensure_running", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ne doit pas etre tente")))
    monkeypatch.setattr(sys, "argv", ["forge_searxng_keeper.py"])
    # 19/11 bis (1db6f20c4) : la sortie volontaire est le code PROTHESE_RETIREE du contrat (69), plus 0. Un 0 faisait
    # compter la sortie en echec rapide par le superviseur (quarantaine). Voir test_searxng_keeper_prothese_retiree_nr.
    assert K.main() == 69
    assert pouls and pouls[-1].get("health") == "stopped" and pouls[-1].get("reason") == "docker_endormi"


def test_docker_eteint_en_mode_recover_reste_dit(monkeypatch):
    """Le mode ponctuel (--recover) garde un code non nul : son appelant veut savoir que rien n'a ete fait."""
    pouls = []
    monkeypatch.setattr(K, "_docker_daemon_up", lambda *a, **k: False)
    monkeypatch.setattr(K, "_heartbeat", lambda etat: pouls.append(etat))
    monkeypatch.setattr(K, "_log", lambda *a, **k: None)
    monkeypatch.setattr(sys, "argv", ["forge_searxng_keeper.py", "--recover"])
    assert K.main() != 0
