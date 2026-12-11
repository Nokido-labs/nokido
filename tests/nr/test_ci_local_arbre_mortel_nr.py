"""NR 08/12 -- l'arbre de ci_local meurt avec lui, et ci_local meurt avec son runner (Job Object + veilleur).

Run 48102930618 : l'annulation GitHub du job ui-acceptance a tue Runner.Worker mais pas ci_local.py (pid 21056) ni
son Playwright (python -> node -> chrome) : 149 min d'orphelin pendant pytest-pur. Ces NR jouent un VRAI arbre de
processus Windows : un « runner » simule (A) lance ci_local arme (B) qui lance un enfant (C) ; tuer A doit emporter
B puis C (veilleur -> os._exit -> fermeture du Job Object).
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
import time
import venv
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ci_local  # noqa: E402

psutil = pytest.importorskip("psutil")
pytestmark = pytest.mark.skipif(os.name != "nt", reason="Job Object : Windows seulement")


def _attendre_mort(pid, delai=25.0):
    fin = time.time() + delai
    while time.time() < fin:
        if not psutil.pid_exists(pid):
            return True
        try:
            if psutil.Process(pid).status() == psutil.STATUS_ZOMBIE:
                return True
        except psutil.NoSuchProcess:
            return True
        time.sleep(0.3)
    return False


def test_desarme_par_interrupteur():
    r = ci_local.armer_arbre_mortel(env={"LAFORGE_CI_JOB_OBJECT": "0"})
    assert r["job"] is False and r["veilleur"] is None and "desarme" in r["motif"]


@pytest.mark.parametrize("sous_venv", [False, True], ids=["interpreteur_courant", "venv_reel"])
def test_runner_tue_emporte_ci_local_et_ses_enfants(tmp_path, sous_venv):
    python = sys.executable
    sites = []
    if sous_venv:
        venv.EnvBuilder(with_pip=False).create(tmp_path / "v")
        python = str(tmp_path / "v" / "Scripts" / "python.exe")
        sites = [str(Path(psutil.__file__).resolve().parents[1])]  # psutil de l'env courant, sans pip
    pidfile = tmp_path / "pids.txt"
    b = tmp_path / "b_ci_local.py"
    b.write_text(textwrap.dedent(f"""
        import subprocess, sys, time
        sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'tools')!r}]
        import ci_local
        r = ci_local.armer_arbre_mortel(env={{}}, noms_runner=("python",))
        c = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
        open({str(pidfile)!r}, "w").write("%d %d %s %s" % (__import__("os").getpid(), c.pid, r["job"], r["veilleur"]))
        time.sleep(600)
    """), encoding="utf-8")
    a = tmp_path / "a_runner.py"
    # Sous un venv, python.exe est un LANCEUR : A et B auraient chacun un parent `python*` de plus, et le premier
    # ancetre de B serait son propre lanceur. On les lance sans lanceur, comme le fait multiprocessing sous
    # Windows (interpreteur de base + __PYVENV_LAUNCHER__) : A = le runner simule, parent DIRECT de B. En
    # production le runner se reconnait a son nom (runner.worker), qu'aucun lanceur ne porte.
    base = sys._base_executable
    a.write_text(textwrap.dedent(f"""
        import os, subprocess, time
        subprocess.Popen([{base!r}, {str(b)!r}], env=dict(os.environ, __PYVENV_LAUNCHER__={python!r}))
        time.sleep(600)
    """), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT), str(ROOT / "tools"), *sites]),
               __PYVENV_LAUNCHER__=python)
    pa = subprocess.Popen([base, str(a)], env=env)
    try:
        fin = time.time() + 60
        while time.time() < fin and not (pidfile.exists() and pidfile.read_text().strip()):
            time.sleep(0.3)
        pid_b, pid_c, arme, veilleur = pidfile.read_text().split()
        assert arme == "True", "Job Object non arme"
        assert veilleur == str(pa.pid), "le veilleur doit viser le runner simule (A)"
        pa.kill()
        assert _attendre_mort(int(pid_b)), "ci_local (B) a survecu a son runner"
        assert _attendre_mort(int(pid_c)), "l'enfant (C) a survecu a ci_local : Job Object inoperant"
    finally:
        for p in psutil.Process().children(recursive=True):
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
