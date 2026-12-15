"""NR -- le gate ui-acceptance de ci_local a une limite de temps et tue son arbre de processus."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools"), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ci_local  # noqa: E402


def test_timeout_ui_gate_defaut_et_surcharge():
    assert ci_local._timeout_ui_gate_s({}) == 900.0
    assert ci_local._timeout_ui_gate_s({"NOKIDO_UI_GATE_TIMEOUT_S": "2"}) == 2.0
    assert ci_local._timeout_ui_gate_s({"NOKIDO_UI_GATE_TIMEOUT_S": "invalide"}) == 900.0
    assert ci_local._timeout_ui_gate_s({"NOKIDO_UI_GATE_TIMEOUT_S": "-5"}) == 900.0


def test_timeout_ui_gate_illisible_est_dit(capsys):
    """15/12 : une valeur illisible n'est plus avalee en silence (garde recidive, chemin d'erreur muet)."""
    assert ci_local._timeout_ui_gate_s({"NOKIDO_UI_GATE_TIMEOUT_S": "invalide"}) == 900.0
    assert "illisible" in capsys.readouterr().err
    assert ci_local._timeout_ui_gate_s({"NOKIDO_UI_GATE_TIMEOUT_S": "2"}) == 2.0
    assert capsys.readouterr().err == ""


def test_gate_ui_timeout_tue_arbre_et_classe_troisieme_etat(monkeypatch, capsys):
    # Cas reel : le navigateur Playwright est un PETIT-ENFANT du gate. L'enfant factice
    # lance donc lui-meme un petit-enfant qui dort, puis dort a son tour.
    import time

    import psutil

    appels_kill = []
    arbre = []  # (pid, create_time) des descendants au moment du kill
    orig_tuer = ci_local._tuer_arbre_processus

    def _espion_tuer(proc_ou_pid):
        appels_kill.append(proc_ou_pid)
        pid = getattr(proc_ou_pid, "pid", proc_ou_pid)
        try:
            for d in psutil.Process(int(pid)).children(recursive=True):
                arbre.append((d.pid, d.create_time()))
        except psutil.Error:
            pass
        orig_tuer(proc_ou_pid)

    monkeypatch.setattr(ci_local, "_tuer_arbre_processus", _espion_tuer)

    code_enfant = (
        "import subprocess, sys, time; "
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
        "time.sleep(60)"
    )
    cmd = [sys.executable, "-c", code_enfant]
    # Environnement COMPLET : un env reduit a une variable casse le demarrage de Python sous Windows.
    env = dict(os.environ, NOKIDO_UI_GATE_TIMEOUT_S="2")
    rc = ci_local._executer_gate_ui(cmd, ROOT, env)

    sortie = capsys.readouterr().out
    assert rc == 2
    assert "[ui] TIMEOUT après 2 s — arbre terminé" in sortie
    assert len(appels_kill) == 1
    assert arbre, "le petit-enfant n'a pas ete vu : le test ne couvrirait pas le cas Playwright"

    # L'enfant direct : son objet Popen dit s'il est termine (pas de pid reutilise possible).
    proc = appels_kill[0]
    assert proc.poll() is not None, "l'enfant direct survit au timeout"

    # Les descendants : is_running() compare create_time, donc un pid reutilise ne compte pas.
    limite = time.monotonic() + 5
    vivants = arbre
    while time.monotonic() < limite:
        vivants = []
        for pid, ct in arbre:
            try:
                p = psutil.Process(pid)
                if p.create_time() == ct and p.is_running() and p.status() != psutil.STATUS_ZOMBIE:
                    vivants.append(pid)
            except psutil.NoSuchProcess:
                pass
        if not vivants:
            break
        time.sleep(0.2)
    assert not vivants, "descendants encore vivants apres le timeout : %s" % vivants


def test_gate_ui_commande_rapide_rend_zero_inchange(capsys):
    cmd = [sys.executable, "-c", "import sys; sys.exit(0)"]
    env = dict(os.environ, NOKIDO_UI_GATE_TIMEOUT_S="2")
    rc = ci_local._executer_gate_ui(cmd, ROOT, env)

    sortie = capsys.readouterr().out
    assert rc == 0
    assert "TIMEOUT" not in sortie
