"""NR 16/11 : forge_rescue._docker_state doit lire le démon de Docker Desktop (CLI docker, npipe),
jamais `wsl -d Debian docker ps`.

Payé le 16/11 : sous Docker VMM, `wsl -d Debian docker ps` interroge le dockerd PROPRE à Debian
(un autre démon, :2375) et RÉVEILLE la distribution WSL que la régulation venait d'arrêter.
Le diagnostic de secours affichait donc les conteneurs d'un démon qui n'est pas celui de Nokido.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_rescue  # noqa: E402


class _Rendu:
    def __init__(self, stdout="", returncode=0, stderr=""):
        self.stdout = stdout
        self.returncode = returncode
        self.stderr = stderr


def test_docker_state_ne_passe_pas_par_wsl(monkeypatch):
    appels = []

    def faux_run(argv, *a, **k):
        appels.append(list(argv))
        return _Rendu(stdout="searxng\tsearxng/searxng\t8888\tUp 2 minutes")

    monkeypatch.setattr(subprocess, "run", faux_run)
    out = forge_rescue._docker_state()

    assert appels, "aucune commande lancée"
    argv = appels[0]
    assert "wsl" not in [Path(x).stem.lower() for x in argv], f"passe par WSL : {argv}"
    assert Path(argv[0]).stem.lower() == "docker", f"pas le CLI docker : {argv}"
    assert "searxng" in out


def test_docker_state_moteur_arrete_dit_arrete(monkeypatch):
    """Docker est DYNAMIQUE (consigne owner) : moteur éteint = état normal, dit tel quel, pas une erreur muette."""

    def faux_run(argv, *a, **k):
        return _Rendu(stdout="", returncode=1,
                      stderr="error during connect: open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.")

    monkeypatch.setattr(subprocess, "run", faux_run)
    out = forge_rescue._docker_state()
    assert "arr" in out.lower(), out
