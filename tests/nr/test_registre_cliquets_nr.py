"""NR -- registre des cliquets (EXG-23, SPEC CI rev5 §5.1.1) : `tests/nr/cliquets_prioritaires.json` liste les nodeids
EXACTS que l'etage 0 joue. Un test ajoute dans un fichier-cliquet sans etre inscrit, un test inscrit qui a disparu, un
doublon : rouge. Sans ce NR, le registre serait « une liste ecrite mais non consommee » -- la menace que nomme EXG-23.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRE = ROOT / "tests" / "nr" / "cliquets_prioritaires.json"


import pytest  # noqa: E402

# Lent par nature : depasser les 30 s de la CI tue le bloc entier (22/12, job_565e3d862ae7).
pytestmark = pytest.mark.timeout(120)


def _registre() -> dict:
    return json.loads(REGISTRE.read_text(encoding="utf-8"))


def test_le_registre_est_lisible_sans_doublon_et_ses_fichiers_existent():
    r = _registre()
    assert r["nodeids"] and len(r["nodeids"]) == len(set(r["nodeids"]))
    for f in r["fichiers"]:
        assert (ROOT / f).is_file(), f
    assert {n.split("::", 1)[0] for n in r["nodeids"]} == set(r["fichiers"]), \
        "chaque fichier-cliquet a au moins un nodeid inscrit, et aucun nodeid hors des fichiers declares"


def test_prevu_egale_collecte():
    """Un test ajoute ou retire dans un fichier-cliquet doit passer par le registre (anti-oubli)."""
    r = _registre()
    # `-o addopts=` : les addopts du projet ajoutent deja `-q` ; `-q -q` rend « fichier: N », pas les nodeids
    # (collecte vide rc=0, mesure job_a5ada68ed15c).
    sortie = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-o", "addopts=",
                             "-p", "no:cacheprovider",
                             *r["fichiers"]], cwd=ROOT, capture_output=True, text=True, errors="replace",
                            env=dict(os.environ, PYTHONNOUSERSITE="1"), timeout=240)
    collectes = {l.strip().replace("\\", "/") for l in sortie.stdout.splitlines() if "::" in l}
    assert collectes, "collecte vide ou illisible (rc=%s) : %s" % (sortie.returncode, sortie.stdout[-400:])
    inscrits = set(r["nodeids"])
    assert not (collectes - inscrits), "cliquet(s) NON inscrit(s) : %s" % sorted(collectes - inscrits)[:10]
    assert not (inscrits - collectes), "nodeid(s) inscrit(s) mais absents : %s" % sorted(inscrits - collectes)[:10]
