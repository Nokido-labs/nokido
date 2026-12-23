# -*- coding: utf-8 -*-
"""NR cartographie ZMQ P1 (db20b6736), ecarts 1 et 3.

Ecart 1 : app/brain_worker.py ouvre :5557 (REP) et :5558 (PUB) SANS authentification ni autorisation, avec des commandes
ssh_run (sudo), surgery_sync, shutdown. Ecart 3 : quatre lanceurs (forge_runtime._launch_sidecar, forge_services_launcher,
spawn_brain_worker_npu, _internal/_launch_brain) relancent brain_worker.py sans lire services.toml.
Le garde vit donc dans l'organe : BrainService.start refuse de demarrer quand NokidoBrainWorker est `disabled` ou que la
politique est illisible, AVANT tout chargement et tout bind. Pas d'echappatoire par variable d'environnement : reactiver =
editer services.toml (geste owner).
"""
from pathlib import Path

import pytest

from nokido_agent.app import brain_worker
from nokido_agent.app import forge_startup

VRAI_TOML = Path(brain_worker.__file__).resolve().parents[1] / "proxy_deno" / "core" / "services.toml"


def _toml(tmp_path: Path, corps: str) -> Path:
    p = tmp_path / "services.toml"
    p.write_text(corps, encoding="utf-8")
    return p


def test_politique_desactive_refuse(tmp_path):
    p = _toml(tmp_path, '[[service]]\nname = "NokidoBrainWorker"\ndisabled = true\n')
    ok, motif = brain_worker._politique_demarrage(p)
    assert ok is False and "disabled" in motif


def test_politique_actif_autorise(tmp_path):
    p = _toml(tmp_path, '[[service]]\nname = "NokidoBrainWorker"\n')
    assert brain_worker._politique_demarrage(p)[0] is True


def test_politique_illisible_ou_absente_refuse(tmp_path):
    assert brain_worker._politique_demarrage(tmp_path / "absent.toml")[0] is False
    assert brain_worker._politique_demarrage(_toml(tmp_path, "[[service]\n"))[0] is False
    assert brain_worker._politique_demarrage(_toml(tmp_path, '[[service]]\nname = "Autre"\n'))[0] is False


def test_meme_verdict_que_forge_startup_sur_le_vrai_toml():
    assert brain_worker._politique_demarrage(VRAI_TOML)[0] == forge_startup._brain_worker_autorise(VRAI_TOML)[0]


def test_start_refuse_avant_tout_chargement_et_bind(tmp_path, monkeypatch):
    p = _toml(tmp_path, '[[service]]\nname = "NokidoBrainWorker"\ndisabled = true\n')
    monkeypatch.setattr(brain_worker, "SERVICES_TOML", p)
    svc = brain_worker.BrainService.__new__(brain_worker.BrainService)
    charge = []

    class _Espion:
        def load(self):
            charge.append("load")

    svc._emb = _Espion()
    svc._gen = _Espion()
    svc._load_generator = True
    svc._port = 5557
    with pytest.raises(SystemExit):
        svc.start()
    assert charge == [], "aucun modele charge, aucun socket ouvert quand la politique refuse"


def test_aucune_echappatoire_par_environnement(tmp_path, monkeypatch):
    import os

    p = _toml(tmp_path, '[[service]]\nname = "NokidoBrainWorker"\ndisabled = true\n')
    for var in ("NOKIDO_BRAIN_WORKER_FORCE", "LAFORGE_BRAIN_WORKER_ENABLE", "BRAIN_WORKER_ALLOW", "BRAIN_WORKER_ENABLED"):
        monkeypatch.setenv(var, "1")
    monkeypatch.setattr(brain_worker, "SERVICES_TOML", p)

    class _EnvInterdit:
        def __getitem__(self, _k):
            raise AssertionError("_politique_demarrage ne doit pas lire os.environ")

        def get(self, _k, _d=None):
            raise AssertionError("_politique_demarrage ne doit pas lire os.environ")

        def __contains__(self, _k):
            raise AssertionError("_politique_demarrage ne doit pas lire os.environ")

    with monkeypatch.context() as mp:
        mp.setattr(os, "environ", _EnvInterdit())
        mp.setattr(os, "getenv", lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("getenv interdit")))
        ok, motif = brain_worker._politique_demarrage(p)
    assert ok is False and "disabled" in motif

    svc = brain_worker.BrainService.__new__(brain_worker.BrainService)
    svc._port = 5557
    with pytest.raises(SystemExit):
        svc.start()
