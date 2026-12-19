from __future__ import annotations

import logging
import os
import time
from pathlib import Path

from app.forge_sandbox_exec import chemin_tmp_sandbox, dossier_travail_execution
from tools.forge_release_chaine import purger_dossiers_release

ROOT = Path(__file__).resolve().parent.parent


def test_dossier_travail_execution_honore_laforge_sandbox_tmp(monkeypatch, tmp_path):
    monkeypatch.setenv("LAFORGE_SANDBOX_TMP", str(tmp_path))
    assert chemin_tmp_sandbox() == str(tmp_path)
    d = dossier_travail_execution("lot2")
    assert d.exists()
    assert d.is_dir()
    assert d.parent == tmp_path
    assert d.name.startswith("lot2_")


def test_purge_observation_par_defaut_ne_supprime_rien(monkeypatch, tmp_path, caplog):
    monkeypatch.delenv("LAFORGE_RELEASE_PURGE", raising=False)
    dossiers = []
    for i in range(4):
        d = tmp_path / f"rel_{i}"
        d.mkdir()
        os.utime(d, (time.time() + i, time.time() + i))
        dossiers.append(d)

    with caplog.at_level(logging.INFO):
        supprimes = purger_dossiers_release(tmp_path, "rel_", succes=True, garder=2)

    assert supprimes == []
    assert all(d.exists() for d in dossiers)
    assert "serait supprime" in caplog.text


def test_purge_echec_ne_supprime_rien(monkeypatch, tmp_path):
    monkeypatch.setenv("LAFORGE_RELEASE_PURGE", "actif")
    dossiers = []
    for i in range(4):
        d = tmp_path / f"rel_{i}"
        d.mkdir()
        os.utime(d, (time.time() + i, time.time() + i))
        dossiers.append(d)

    supprimes = purger_dossiers_release(tmp_path, "rel_", succes=False, garder=2)

    assert supprimes == []
    assert all(d.exists() for d in dossiers)


def test_purge_actif_succes_garde_deux_plus_recents(monkeypatch, tmp_path):
    monkeypatch.setenv("LAFORGE_RELEASE_PURGE", "actif")
    base_t = time.time() - 100
    dossiers = []
    for i in range(4):
        d = tmp_path / f"rel_{i}"
        d.mkdir()
        os.utime(d, (base_t + i * 10, base_t + i * 10))
        dossiers.append(d)

    supprimes = purger_dossiers_release(tmp_path, "rel_", succes=True, garder=2)

    assert len(supprimes) == 2
    assert not dossiers[0].exists()
    assert not dossiers[1].exists()
    assert dossiers[2].exists()
    assert dossiers[3].exists()


def test_aucun_tmp_sandbox_root_ni_workdir_dans_tools_ou_app():
    assert not (ROOT / "tools" / "workdir.py").exists()
    for dossier in (ROOT / "tools", ROOT / "app"):
        for py in dossier.rglob("*.py"):
            contenu = py.read_text(encoding="utf-8", errors="replace")
            assert "TMP_SANDBOX_ROOT" not in contenu, f"TMP_SANDBOX_ROOT trouve dans {py}"
