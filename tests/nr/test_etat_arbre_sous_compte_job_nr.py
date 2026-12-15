"""NR 13/12 -- `forge_ci_proof.etat_arbre` sous un compte autre que le proprietaire du depot.

Mesure job_4462f9933701 : sous LaForgeSbx*, git refuse le depot (« dubious ownership ») et etat_arbre rend
ILLISIBLE -- la preuve ne sait jamais si l'arbre etait propre. Meme defaut que l'instantane (1ddb1f028) : exception
`safe.directory` limitee a la racine EXACTE (jamais le joker `*`). Faux git : rc 128 sans l'exception exacte.
"""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_ci_proof as P  # noqa: E402


def _faux_git(racine, sortie):
    attendu = "safe.directory=%s" % Path(racine).resolve().as_posix()

    def run(cmd, **kw):
        if attendu not in cmd:
            return SimpleNamespace(returncode=128, stdout="", stderr="fatal: detected dubious ownership")
        return SimpleNamespace(returncode=0, stdout=sortie, stderr="")
    return run


def test_arbre_propre_lu_sous_un_autre_compte(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _faux_git(tmp_path, ""))
    assert P.etat_arbre(tmp_path) == ""


def test_arbre_modifie_lu_sous_un_autre_compte(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _faux_git(tmp_path, " M app/x.py\n"))
    assert P.etat_arbre(tmp_path) == "M app/x.py"


def test_git_en_echec_reste_illisible(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=128, stdout="", stderr="x"))
    assert P.etat_arbre(tmp_path) == "ILLISIBLE"
