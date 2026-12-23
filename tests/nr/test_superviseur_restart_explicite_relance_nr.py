"""NR 30/11 — un POST /supervisor/restart RELANCE toujours le service (jamais « skipping start » sur le sortant).

Mesure (logs/supervisor/laforge-master.log) : 07:47:28.196 « NokidoPairMCP: exited code=1 (restart #0) », puis
07:47:28.231 « port :8793 already open — skipping start » : startService, appele 35 ms apres le SIGTERM, voyait le port
encore tenu par le processus sortant ; restartCount valait 0, le detenteur etait ADOPTE, le service repute running sans
processus, et le pont des pairs est reste ferme jusqu'a un sleep + wake manuel.

Contrat verifie dans le source (le superviseur est en TypeScript, hors de portee d'un test unitaire Python) :
la route restart pose `state.relanceExplicite = true` AVANT `startService(state)` ; startService consomme ce marqueur
(remis a false) et l'ajoute a la condition qui traite le detenteur du port comme STALE.
"""
import re
from pathlib import Path

SRC = (Path(__file__).resolve().parents[2] / "proxy_deno" / "core" / "supervisor.ts").read_text(encoding="utf-8")


def test_le_champ_d_etat_existe():
    assert re.search(r"relanceExplicite\?\s*:\s*boolean", SRC)


def test_la_route_restart_pose_le_marqueur_avant_startService():
    i = SRC.index('if (action === "restart") {')
    bloc = SRC[i:SRC.index('return jsonResp({ ok: true, action: "restart"', i)]
    assert "state.relanceExplicite = true;" in bloc
    # startService porte desormais l'origine de l'ordre (`await startService(state, "POST /supervisor/restart", ...)`).
    assert bloc.index("state.relanceExplicite = true;") < bloc.index("await startService(state")


def test_startService_consomme_le_marqueur_dans_la_condition_stale():
    assert "const relanceExplicite = state.relanceExplicite === true;" in SRC
    assert "state.relanceExplicite = false;" in SRC
    assert re.search(r"if \(holder && \(mort \|\| state\.restartCount > 0 \|\| relanceExplicite\)\)", SRC)
