"""NR repro CI 13/12 (job_fc32200be006, bloc 16 ; mesure job_6c58dbbee0bb) : sous le plafond memoire d'un shard
(Job Object), `lake build` lancait 5 `lean.exe` d'~445 Mo en parallele (pic 2,3 Go mesure job_766a77c548f2) ; le
mappage d'un `.olean` echouait -> « failed to read file ...Loop.olean », verdict REFUSE sur une preuve juste. Sous
1 500 Mo : REFUSE sans borne, PROUVE avec LEAN_NUM_THREADS=1. Le parallelisme de Lean est donc borne par defaut,
une valeur posee par l'appelant restant prioritaire."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _flv():
    sys.path.insert(0, str(RACINE / "tools"))
    spec = importlib.util.spec_from_file_location("flv_borne", RACINE / "tools" / "forge_lean_verify.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_lake_est_lance_avec_un_parallelisme_lean_borne(tmp_path, monkeypatch):
    flv = _flv()
    projet = tmp_path / "formel"
    projet.mkdir()
    (projet / "A.lean").write_text("theorem t : True := trivial\n", encoding="utf-8")
    vus = {}

    def faux_run(cmd, **kw):
        vus["env"] = kw.get("env")
        return subprocess.CompletedProcess(cmd, 1, "", "error: arret volontaire du NR")

    monkeypatch.delenv("LEAN_NUM_THREADS", raising=False)
    monkeypatch.delenv("LAFORGE_LEAN_THREADS", raising=False)
    monkeypatch.setattr(flv.subprocess, "run", faux_run)
    flv.verifier(projet, lake="lake")
    assert vus["env"] is not None and vus["env"].get("LEAN_NUM_THREADS") == "1", vus


def test_une_valeur_posee_par_l_appelant_reste_prioritaire(monkeypatch):
    flv = _flv()
    monkeypatch.delenv("LAFORGE_LEAN_THREADS", raising=False)
    assert flv._env_borne({"LEAN_NUM_THREADS": "4", "X": "y"})["LEAN_NUM_THREADS"] == "4"
    monkeypatch.setenv("LAFORGE_LEAN_THREADS", "2")
    assert flv._env_borne({"X": "y"})["LEAN_NUM_THREADS"] == "2"


def test_l_environnement_de_la_chaine_nokido_est_conserve(monkeypatch):
    flv = _flv()
    monkeypatch.delenv("LEAN_NUM_THREADS", raising=False)
    monkeypatch.delenv("LAFORGE_LEAN_THREADS", raising=False)
    env = flv._env_borne({"ELAN_HOME": "C:/x/runtime/elan", "PATH": "p"})
    assert env["ELAN_HOME"] == "C:/x/runtime/elan" and env["PATH"] == "p" and env["LEAN_NUM_THREADS"] == "1"
