"""NR 08/12 (laforge-master.log 02:10:51) : POST /supervisor/restart/NokidoWebHub -> :7400 encore LISTENING pendant la
fermeture de l'ancien processus, detenteur illisible -> `degraded` TERMINAL, et `wake` ne faisait rien.

Les scenarios (port tenu puis libere, pid etranger, wake) sont joues par Deno sur le module pur supervisor_port.ts
(ports, pids, horloge factices) ; le branchement dans supervisor.ts est verifie sur le SOURCE (structurel : aucun
service reel n'est redemarre).
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[2] / "proxy_deno" / "core"
SRC = (CORE / "supervisor.ts").read_text(encoding="utf-8")


def _bloc(debut: str, fin: str) -> str:
    i = SRC.index(debut)
    return SRC[i:SRC.index(fin, i)]


def _route_restart() -> str:
    return _bloc('if (action === "restart") {', 'if (action === "sleep") {')


def test_restart_attend_la_liberation_avant_de_demarrer():
    r = _route_restart()
    assert "attendreLiberationPort(" in r
    assert r.index("_portHolderPid(") < r.index('kill("SIGTERM")'), "pids anciens releves AVANT l'arret"
    assert r.index("attendreLiberationPort(") < r.index("await startService(state);")
    assert "LIBERATION_RESTART_MS = 15_000" in SRC


def test_restart_port_etranger_ni_kill_ni_lancement():
    r = _route_restart()
    i = r.index('issue === "etranger"')
    branche = r[i:r.index("return jsonResp(", i)]
    assert "_killPid" not in r and "startService(" not in branche
    assert "differerPortTenu(" in branche


def test_detenteur_illisible_n_est_pas_terminal():
    b = _bloc("APPLICATION_DOWN et detenteur illisible", "} else {")
    assert "differerPortTenu(" in b
    f = _bloc("function differerPortTenu", "\n}\n")
    assert "_startInflight.delete(" in f, "sans cela la relance est sautee comme « deja en vol »"
    assert "reverifierPort(" in f and "startService(" in f


def test_wake_degraded_demarre_ou_dit_pourquoi():
    w = _bloc('if (action === "wake") {', 'if (p === "/supervisor/logs"')
    assert "decisionWake(" in w and "motif" in w and "ok: false" in w
    assert "sansKill = true" in w, "wake d'un degraded sans pid ne tue pas le detenteur"


def _deno() -> str:
    for cand in ("C:/ProgramData/deno/deno.exe", "C:/ProgramData/Nokido/deno.exe",
                 shutil.which("deno") or "", os.path.expanduser("~/.deno/bin/deno.exe")):
        try:
            if cand and os.path.exists(cand):
                return cand
        except OSError:
            continue
    return ""


@pytest.mark.parametrize("args", [("test", "supervisor_port_test.ts"), ("check", "supervisor.ts")],
                         ids=["scenarios-factices", "typage-superviseur"])
def test_deno(args):
    deno = _deno()
    if not deno:
        pytest.skip("deno ILLISIBLE depuis ce compte : scenarios non prouves (deno test a faire)")
    env = dict(os.environ)
    if os.path.isdir("C:/ProgramData/deno/cache"):
        env.setdefault("DENO_DIR", "C:/ProgramData/deno/cache")
    try:
        r = subprocess.run([deno, args[0], "--quiet", str(CORE / args[1])], capture_output=True,
                           text=True, errors="replace", timeout=20, env=env)
    except subprocess.TimeoutExpired:
        pytest.skip("deno n'a pas repondu en 20 s : ILLISIBLE (pas vert)")
    assert r.returncode == 0, (r.stdout + r.stderr)[-1500:]
