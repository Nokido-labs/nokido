"""NR 04/12 (incident, enquete choisie par l'owner) : POST /supervisor/restart/NokidoQdrantSidecar -> le superviseur
tue le detenteur de :8098, attend 800 ms, voit le port ENCORE tenu (le process mourant ne l'avait pas lache) et pose
`state.status = "running"` puis `return` : ni respawn, ni nouvel essai, pid null. Le process meurt ensuite ; l'etat
reste « running pid=null » et wake/ensure repondent « already_running ». Consequence payee : dense mort, le hub a bati
la matrice locale (RAM 97 %). Un port encore tenu apres kill est un etat INCONNU : il ne se range pas du cote sain.

Niveau de preuve : test STRUCTUREL (lit le source TS ; pas de harnais Deno executable ici). Le constat d'effet se fera
apres le redemarrage du superviseur (GO owner) : /restart du sidecar -> nouveau pid sur :8098.
"""
from __future__ import annotations

import re
from pathlib import Path

SRC = (Path(__file__).resolve().parents[2] / "proxy_deno" / "core" / "supervisor.ts").read_text(encoding="utf-8")


def _bloc_port_tenu_apres_kill() -> str:
    i = SRC.index("-> kill stale avant respawn")
    j = SRC.index("port libéré -> tombe vers le spawn normal", i)
    return SRC[i:j]


def test_port_encore_tenu_apres_kill_n_est_pas_running():
    bloc = _bloc_port_tenu_apres_kill()
    assert not re.search(r'state\.status\s*=\s*"running"', bloc), bloc


def test_port_encore_tenu_apres_kill_differe_la_relance():
    bloc = _bloc_port_tenu_apres_kill()
    assert "scheduleDefer(state)" in bloc


def test_attente_de_liberation_bornee_et_non_fixe_a_800_ms():
    bloc = _bloc_port_tenu_apres_kill()
    assert "await delay(800);\n      if (await isPortOpen" not in bloc
    assert "LIBERATION_PORT_MS" in SRC
