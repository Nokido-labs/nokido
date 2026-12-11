"""NR 2026-11-14 : un thread laisse vivant par un module de tests est NOMME, avec sa pile.

Mesure (pre-vol job_78ff0afe59db, famille B corrigee 1ab1e7fa6) : 5 ms apres la lecture du test,
`forge_jwt_router` a lu HUB_JWT_SECRET depuis un thread d'un test anterieur, dans le meme processus
pytest ; le pytest du pre-vol est aussi reste bloque ~25 min apres son bilan (thread non daemon
probable, pile non capturee). Le garde (choix owner 14/11, logique de pytest-threadleak
reimplementee) journalise, par module, les threads nes et encore vivants a son teardown. NON
bloquant le temps de mesurer son bruit.
"""
from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
# Mode d'import `importlib` : tests/nr n'est pas dans sys.path a la collecte.
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import _garde_threads as G  # noqa: E402


def test_un_thread_ne_apres_l_instantane_est_nomme_avec_sa_pile():
    avant = G.instantane()
    stop = threading.Event()
    t = threading.Thread(target=stop.wait, name="fuyant-de-test", daemon=False)
    t.start()
    try:
        vus = G.fuyants(avant)
        assert [f["nom"] for f in vus] == ["fuyant-de-test"]
        f = vus[0]
        assert f["daemon"] is False
        assert f["cible"].endswith("wait"), f["cible"]
        assert f["pile"] and all(":" in ligne for ligne in f["pile"]), f["pile"]
    finally:
        stop.set()
        t.join(5)


def test_le_minuteur_pytest_timeout_n_est_pas_un_fuyant():
    avant = G.instantane()
    stop = threading.Event()
    t = threading.Thread(target=stop.wait, name="pytest_timeout tests/nr/x.py::test_y", daemon=True)
    t.start()
    try:
        assert G.fuyants(avant) == []
    finally:
        stop.set()
        t.join(5)


def test_un_thread_present_avant_n_est_pas_un_fuyant():
    stop = threading.Event()
    t = threading.Thread(target=stop.wait, name="deja-la", daemon=True)
    t.start()
    try:
        avant = G.instantane()
        assert G.fuyants(avant) == []
    finally:
        stop.set()
        t.join(5)


def test_le_journal_ecrit_une_ligne_et_reste_muet_sur_chemin_impossible(tmp_path):
    chemin = tmp_path / "threads.jsonl"
    G.journaliser("tests/nr/test_x_nr.py", [{"nom": "t", "daemon": True, "cible": "f", "pile": ["a.py:1"]}], chemin)
    ligne = json.loads(chemin.read_text(encoding="utf-8").splitlines()[-1])
    assert ligne["module"] == "tests/nr/test_x_nr.py" and ligne["fuyants"][0]["nom"] == "t"
    # Un garde NON bloquant ne leve jamais : dossier parent qui est un fichier.
    G.journaliser("m", [{"nom": "t"}], chemin / "impossible.jsonl")


def test_le_conftest_arme_le_garde_par_module():
    src = (RACINE / "tests" / "nr" / "conftest.py").read_text(encoding="utf-8")
    i = src.index("def _threads_fuyants_par_module(")
    assert '@pytest.fixture(scope="module", autouse=True)' in src[max(0, i - 80):i]
    corps = src[i:i + 1200]
    assert "instantane()" in corps and "yield" in corps and "journaliser(" in corps
