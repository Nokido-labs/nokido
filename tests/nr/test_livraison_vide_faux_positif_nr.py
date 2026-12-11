# -*- coding: utf-8 -*-
"""NR -- faux [LIVRAISON VIDE] : un fichier est livre si son contenu a la tete differe de celui A L'OUVERTURE,
y compris pour les preposes (empreinte git hash-object) et les repertoires non suivis."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as fte  # noqa: E402


def _git(wd, *a):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(wd), *a], check=True,
                   capture_output=True)


def _depot(tmp_path):
    wd = tmp_path / "wt"
    wd.mkdir()
    _git(wd, "init", "-q")
    (wd / "exist.txt").write_text("v1\n")
    (wd / "src").mkdir()
    (wd / "src" / "a.py").write_text("x = 1\n")
    _git(wd, "add", "-A")
    _git(wd, "commit", "-qm", "base")
    return wd


def _commit(wd):
    _git(wd, "add", "-A")
    _git(wd, "commit", "-qm", "agent")


def test_prepose_commite_inchange_est_vide(tmp_path):
    wd = _depot(tmp_path)
    (wd / "sale.txt").write_text("deja la\n")
    avant = fte._etat_git(str(wd))
    _commit(wd)
    assert "LIVRAISON VIDE" in (fte._contenu_livre(str(wd), avant) or "")


def test_seulement_config_agent_est_vide(tmp_path):
    wd = _depot(tmp_path)
    avant = fte._etat_git(str(wd))
    (wd / ".vibe").mkdir()
    (wd / ".vibe" / "c.toml").write_text("a=1\n")
    _commit(wd)
    assert "LIVRAISON VIDE" in (fte._contenu_livre(str(wd), avant) or "")


def test_prepose_modifie_est_livre(tmp_path):
    wd = _depot(tmp_path)
    (wd / "sale.txt").write_text("deja la\n")
    avant = fte._etat_git(str(wd))
    (wd / "sale.txt").write_text("modifie par l'agent\n")
    _commit(wd)
    assert fte._contenu_livre(str(wd), avant) is None


def test_fichier_neuf_dans_repertoire_non_suivi_est_livre(tmp_path):
    wd = _depot(tmp_path)
    avant = fte._etat_git(str(wd))
    avant.preposes = frozenset(set(avant.preposes) | {"docs/ci/"})
    avant.prepose_hashes = {"docs/ci/": ()}
    (wd / "docs" / "ci").mkdir(parents=True)
    (wd / "docs" / "ci" / "neuf.md").write_text("# neuf\n")
    _commit(wd)
    assert fte._contenu_livre(str(wd), avant) is None


def test_fichier_existant_modifie_est_livre(tmp_path):
    wd = _depot(tmp_path)
    avant = fte._etat_git(str(wd))
    (wd / "exist.txt").write_text("v2\n")
    _commit(wd)
    assert fte._contenu_livre(str(wd), avant) is None
