# -*- coding: utf-8 -*-
"""NR -- 9/11 : `forge_merge_gate reconcilier --commit <sha>` ne prenait que les fichiers du DERNIER commit. Or
l'executeur livre en DEUX commits (RED : le test ; puis le code) : le NR de la livraison e8b4a8ef6 (mint sans
empreinte) etait « manquant » et l'integration a du se faire a la main. Le plan couvre toute la livraison
(alpha...sha), toujours filtree par les fichiers NOMMES."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_merge_gate as G  # noqa: E402


def _g(d, *a):
    return subprocess.run(["git", "-c", "safe.directory=*", "-C", str(d), *a], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=True).stdout.strip()


def test_le_test_du_commit_red_fait_partie_du_plan(tmp_path):
    d = tmp_path / "depot"
    d.mkdir()
    _g(d, "init", "-q", "-b", "alpha")
    _g(d, "config", "user.email", "nr@local")
    _g(d, "config", "user.name", "nr")
    (d / "a.py").write_text("X = 1\n", encoding="utf-8")
    _g(d, "add", "a.py")
    _g(d, "commit", "-q", "-m", "base")
    _g(d, "checkout", "-q", "-b", "tache/x")
    (d / "tests").mkdir()
    (d / "tests" / "t_nr.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    _g(d, "add", "tests/t_nr.py")
    _g(d, "commit", "-q", "-m", "test(X): RED")
    (d / "a.py").write_text("X = 2\n", encoding="utf-8")
    _g(d, "commit", "-q", "-am", "fix(X): code")
    sha = _g(d, "rev-parse", "HEAD")
    _g(d, "checkout", "-q", "alpha")
    r = G.reconcilier(sha, ["tests/t_nr.py", "a.py"], apply=False, root=d)
    assert sorted(r["plan"]["a_integrer"]) == ["a.py", "tests/t_nr.py"], r
    assert not r["plan"]["manquants"], r


def _depot_perime(tmp_path, livre):
    """alpha avance (L3 = 30) apres le depart de la livraison, qui ecrit `livre` dans a.py."""
    d = tmp_path / "depot"
    d.mkdir()
    _g(d, "init", "-q", "-b", "alpha")
    _g(d, "config", "user.email", "nr@local")
    _g(d, "config", "user.name", "nr")
    (d / "a.py").write_text("L1 = 1\nL2 = 2\nL3 = 3\n", encoding="utf-8")
    _g(d, "add", "a.py")
    _g(d, "commit", "-q", "-m", "base")
    _g(d, "checkout", "-q", "-b", "tache/x")
    (d / "a.py").write_text(livre, encoding="utf-8")
    _g(d, "commit", "-q", "-am", "fix(X): livraison")
    sha = _g(d, "rev-parse", "HEAD")
    _g(d, "checkout", "-q", "alpha")
    (d / "a.py").write_text("L1 = 1\nL2 = 2\nL3 = 30\n", encoding="utf-8")
    _g(d, "commit", "-q", "-am", "alpha avance : L3")
    return d, sha


def test_une_livraison_sur_base_perimee_n_ecrase_jamais_alpha(tmp_path):
    """9/11 : l'extraction etait par FICHIER ENTIER ; une livraison partie d'un alpha plus ancien effacait les commits
    faits depuis dans ce fichier (cas reel : livraison AGY 236c816c3). 05/12 : depuis 7ec88f238 (02/12, fusion 3 voies
    merge-tree), sans conflit la livraison est FUSIONNEE : les deux changements restent, rien n'est ecrase."""
    d, sha = _depot_perime(tmp_path, "L1 = 10\nL2 = 2\nL3 = 3\n")
    r = G.reconcilier(sha, ["a.py"], apply=True, root=d, tests=[])
    texte = (d / "a.py").read_text(encoding="utf-8")
    assert "L3 = 30" in texte and "L1 = 10" in texte, (r, texte)
    assert r["applique"] is True and r.get("fusion_3_voies"), r


def test_une_livraison_en_conflit_n_ecrase_jamais_alpha(tmp_path):
    """Livraison et alpha changent la MEME ligne : refus, alpha intact (le contrat du 9/11, sous la fusion 3 voies)."""
    d, sha = _depot_perime(tmp_path, "L1 = 1\nL2 = 2\nL3 = 99\n")
    avant = _g(d, "rev-parse", "HEAD")
    r = G.reconcilier(sha, ["a.py"], apply=True, root=d, tests=[])
    assert r["applique"] is False, r
    assert "L3 = 30" in (d / "a.py").read_text(encoding="utf-8") and _g(d, "rev-parse", "HEAD") == avant, r


def test_une_livraison_fille_d_un_lot_deja_integre_passe(tmp_path):
    """23/11 : le lot E (ca63f1f86) part du lot B (bac2a9afc) ; B est entre dans alpha par un AUTRE sha (076b65dc6,
    extraction par fichier). merge-base(alpha, E) remonte avant B : le fichier « avance dans alpha » etait refuse alors
    que la version d'alpha figure TELLE QUELLE dans l'historique de la livraison -- rien a ecraser, faux ABANDON."""
    d = tmp_path / "depot"
    d.mkdir()
    _g(d, "init", "-q", "-b", "alpha")
    _g(d, "config", "user.email", "nr@local")
    _g(d, "config", "user.name", "nr")
    (d / "a.py").write_text("L1 = 1\nL2 = 2\nL3 = 3\n", encoding="utf-8")
    _g(d, "add", "a.py")
    _g(d, "commit", "-q", "-m", "base")
    _g(d, "checkout", "-q", "-b", "tache/b")
    (d / "a.py").write_text("L1 = 1\nL2 = 2\nL3 = 30\n", encoding="utf-8")
    _g(d, "commit", "-q", "-am", "lot B : L3")
    _g(d, "checkout", "-q", "-b", "tache/e")
    (d / "a.py").write_text("L1 = 10\nL2 = 2\nL3 = 30\n", encoding="utf-8")
    _g(d, "commit", "-q", "-am", "lot E : L1")
    sha = _g(d, "rev-parse", "HEAD")
    _g(d, "checkout", "-q", "alpha")
    (d / "a.py").write_text("L1 = 1\nL2 = 2\nL3 = 30\n", encoding="utf-8")
    _g(d, "commit", "-q", "-am", "integre lot B (autre sha)")
    r = G.reconcilier(sha, ["a.py"], apply=True, root=d, tests=[])
    assert "3 voies" not in r.get("decision", ""), r
    texte = (d / "a.py").read_text(encoding="utf-8")
    assert "L1 = 10" in texte and "L3 = 30" in texte, (r, texte)
