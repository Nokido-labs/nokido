"""NR -- les sous-processus de la CI (shards de la suite pure compris) bornent OpenMP a 1 thread.

Repro CI 13/12 (job_fc32200be006) : blocs 6 et 14 en SHARD_OOM_CAP_EXCEEDED (plafond 2 662 Mo), MemoryError dans
testmon. Mesure job_938c3a6337a3 : `import faiss` = 2 424 Mo par defaut (OpenMP reserve pour 16 threads), 18 Mo
avec OMP_NUM_THREADS=1, index compris ; le bloc 14 demarrait a 2 597 Mo des son 1er test (job_51240163dfb4).
`_run` est le point de passage unique des gates : la borne s'y pose une fois.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import ci_local  # noqa: E402


def test_openmp_est_borne_a_un_thread_par_defaut():
    e = ci_local._env_natif_borne({"PATH": "x"})
    assert e["OMP_NUM_THREADS"] == "1"
    assert e["PATH"] == "x"


def test_une_valeur_posee_reste_prioritaire():
    assert ci_local._env_natif_borne({"OMP_NUM_THREADS": "4"})["OMP_NUM_THREADS"] == "4"
    # une valeur vide n'est pas une valeur : elle laisserait OpenMP prendre tous les coeurs
    assert ci_local._env_natif_borne({"OMP_NUM_THREADS": " "})["OMP_NUM_THREADS"] == "1"


def _omp_vu_par_le_sous_processus(monkeypatch, tmp_path, capsys, env):
    """Lance un VRAI sous-processus par `_run` et rend l'OMP_NUM_THREADS qu'il a recu (comportement, pas source)."""
    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)
    monkeypatch.delenv("LAFORGE_JOB_ID", raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))  # pas d'ecriture dans les artefacts
    monkeypatch.setattr(ci_local, "_demande", lambda _n: True)
    monkeypatch.setattr(ci_local, "signaler_progression", lambda *a, **k: None)
    monkeypatch.setattr(ci_local, "_CHRONO", [])
    etat = dict(ci_local._run.__dict__)
    try:
        cmd = [sys.executable, "-c", "import os; print('OMP=' + os.environ.get('OMP_NUM_THREADS', '<absent>'))"]
        _nom, ok = ci_local._run("omp-borne", cmd, blocking=True, env=env, cwd=str(tmp_path))
    finally:
        ci_local._run.__dict__.clear()
        ci_local._run.__dict__.update(etat)
    assert ok
    lignes = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("OMP=")]
    assert len(lignes) == 1, lignes
    return lignes[0][len("OMP="):]


def test_run_borne_openmp_du_sous_processus(monkeypatch, tmp_path, capsys):
    # l'helper RETIRE OMP_NUM_THREADS de l'env du test (la CI le pose elle-meme a 1 : CI 948cf68cd rouge sur une
    # assertion d'absence prise AVANT le retrait) ; le sous-processus doit donc le recevoir de `_run` seul.
    assert _omp_vu_par_le_sous_processus(monkeypatch, tmp_path, capsys, None) == "1"
    assert "OMP_NUM_THREADS" not in os.environ   # le retrait a bien eu lieu : le "1" vient de la borne


def test_run_laisse_le_dernier_mot_a_l_env_de_l_appelant(monkeypatch, tmp_path, capsys):
    # la borne passe AVANT `env` : un appelant qui pose sa valeur la garde
    assert _omp_vu_par_le_sous_processus(monkeypatch, tmp_path, capsys, {"OMP_NUM_THREADS": "3"}) == "3"
