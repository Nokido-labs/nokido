# -*- coding: utf-8 -*-
"""NR (14/12) -- l'observateur de jobs livre chaque ligne A L'INSTANT, meme lu par un tube.

Constat : CI 948cf68cd, Monitor arme sur `forge_job_watch_cli.py --job ... --battement 300` -> 2 x 30 min SANS un
evenement alors que le job progressait, puis tout livre d'un bloc a la fin du job. Cause : stdout tamponne par blocs
quand il est un tube ; `surveiller` ecrit par `print` nu ; le Monitor tue l'observateur a son echeance, tampon perdu.

Contrat, par le chemin reel (le script lance comme le Monitor le lance, stdout = tube) : la premiere ligne de
battement est lisible PENDANT que l'observateur vit encore.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "forge_job_watch_cli.py"


def test_le_battement_arrive_par_le_tube_avant_la_fin_de_l_observateur():
    env = {k: v for k, v in os.environ.items() if k != "PYTHONUNBUFFERED"}
    p = subprocess.Popen([sys.executable, str(SCRIPT), "--job", "job_nr_ligne_a_ligne_inexistant",
                          "--battement", "1", "--intervalle", "1", "--max-s", "25"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
    lue = []
    t = threading.Thread(target=lambda: lue.append(p.stdout.readline()), daemon=True)
    t.start()
    try:
        t.join(timeout=15)
        vivant = p.poll() is None
        assert lue and lue[0].strip(), "aucune ligne en 15 s : sortie tamponnee, perdue si le Monitor coupe"
        assert vivant, "la ligne n'est arrivee qu'a la fin du processus : tampon par blocs"
        assert b"job_nr_ligne_a_ligne_inexistant" in lue[0]
    finally:
        p.kill()
        p.wait(timeout=10)
