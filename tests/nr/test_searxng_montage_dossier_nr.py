"""NR 2026-12-03 : searxng-laforge monte le DOSSIER de configuration, jamais le fichier settings.yml seul.

Constat (memoire gotcha_docker_vmm_crash_searxng_bind_fichier_2026-12-03) : sous Docker VMM, le backend meurt
moins d'une seconde apres le demarrage de searxng-laforge, 3 fois sur 3, juste apres
`sailor_fs_cache_enable ... failed to create directory ... settings.yml (os error 183)`. Le keeper Docker
detecte la boucle et suspend toute relance (monitor_only). Remede retenu par l'owner : monter le dossier.

Ces tests verrouillent : (1) un run frais monte le dossier sur /etc/searxng ; (2) un conteneur ARRETE qui
porte encore l'ancien montage de fichier est recree (rm -f + run), jamais relance tel quel ; (3) un conteneur
arrete deja monte sur le dossier est simplement relance (start, pas de run). Tout est simule : aucun Docker reel.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_searxng_keeper as k  # type: ignore[import-not-found]  # noqa: E402


class _Proc:
    def __init__(self, rc=0, out="", err=""):
        self.returncode = rc
        self.stdout = out
        self.stderr = err


@pytest.fixture
def dossier(monkeypatch, tmp_path):
    monkeypatch.setattr(k, "SETTINGS_DIR", tmp_path / "searxng")
    monkeypatch.setattr(k, "SETTINGS_FILE", tmp_path / "searxng" / "settings.yml")
    monkeypatch.setattr(k, "_log", lambda *a, **kw: None)
    return tmp_path / "searxng"


def _docker(monkeypatch, appels, etat, montages):
    def faux(*args, capture=True, timeout=15):
        appels.append(args)
        if args[0] == "inspect":
            if etat == "absent":
                return _Proc(rc=1)
            if any("Mounts" in str(a) for a in args):
                return _Proc(out=montages)
            return _Proc(out=etat)
        return _Proc()

    monkeypatch.setattr(k, "_docker", faux)


def _run(appels):
    return next((a for a in appels if a[0] == "run"), None)


def test_run_frais_monte_le_dossier_pas_le_fichier(monkeypatch, dossier):
    appels = []
    _docker(monkeypatch, appels, "absent", "")
    k._ensure_running()
    run = _run(appels)
    assert run is not None
    cibles = [str(x) for x in run]
    assert any(c.endswith(":/etc/searxng") for c in cibles), cibles
    assert not any(c.endswith(":/etc/searxng/settings.yml") for c in cibles), cibles
    assert (dossier / "settings.yml").exists()  # le fichier existe toujours, DANS le dossier monte


def test_conteneur_arrete_avec_ancien_montage_fichier_est_recree(monkeypatch, dossier):
    appels = []
    _docker(monkeypatch, appels, "exited", "/etc/searxng /etc/searxng/settings.yml /var/cache/searxng ")
    k._ensure_running()
    assert ("rm", "-f", k.CONTAINER) in appels
    assert all(a[0] != "start" for a in appels)
    run = _run(appels)
    assert run is not None and any(str(x).endswith(":/etc/searxng") for x in run)


def test_conteneur_arrete_deja_sur_dossier_est_relance(monkeypatch, dossier):
    appels = []
    _docker(monkeypatch, appels, "exited", "/etc/searxng ")
    k._ensure_running()
    assert any(a[0] == "start" for a in appels)
    assert _run(appels) is None
    assert all(a[0] != "rm" for a in appels)
