"""NR 03/12 (choix owner « Ajouter n8n a la liste ») : le conteneur n8n existant (image n8nio/n8n -- Docker Hub
depuis le 21/12, docker.n8n.io avant : Dependabot n'y authentifiait pas, private_source_authentication_failure --
volume n8n_data, port 5678 local) se pilote par le broker -- start/stop/restart pour le test reel de Nod fork --
au lieu d'etre PARQUE comme conteneur hors Nokido. Seul le CYCLE DE VIE est ouvert : un `run` d'image n8n reste
retenu, et les autres conteneurs etrangers restent parques.
"""
from __future__ import annotations

from nokido_agent.app import forge_docker_agent as da


def test_cycle_de_vie_n8n_admis():
    for verbe in ("start", "stop", "restart"):
        decision, motif = da.decide([verbe, "n8n"])
        assert decision == "ALLOW", (verbe, motif)


def test_conteneurs_nod_et_sandbox_n8n_admis():
    """04/12 (choix owner « déclare ces conteneurs comme siens ») : pile Nod self-host (projet compose nod-<id>) et
    sandbox n8n pilotables par le broker -- cycle de vie seulement, ex. delester la RAM sans geste owner."""
    for nom in ("nod-80f481cfe20492f1-server-1", "nod-workspace-nod-80f481cfe20492f1",
                "nod-browser-nod-80f481cfe20492f1", "n8n-sandbox-sandbox-runner-1-1"):
        for verbe in ("start", "stop"):
            decision, motif = da.decide([verbe, nom])
            assert decision == "ALLOW", (verbe, nom, motif)
    assert da.decide(["stop", "node-exporter"])[0] == "PARK"   # « nod- » exige le tiret : pas un prefixe large


def test_conteneur_etranger_reste_parque():
    assert da.decide(["start", "inconnu"])[0] == "PARK"


def test_run_d_image_n8n_reste_retenu():
    """Quel que soit le registre : Docker Hub (21/12) comme l'ancien docker.n8n.io."""
    for image in ("n8nio/n8n:3.4.3", "docker.n8n.io/n8nio/n8n"):
        assert da.decide(["run", "-d", image])[0] != "ALLOW", image
