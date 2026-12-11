# -*- coding: utf-8 -*-
"""NR -- owner 24/11 : « ça serait bien que tu coupes pas docker quand je le lance en dehors de nokido ! ». Le
keeper eteignait un Docker Desktop lance par l'owner (sans conteneur tiers encore actif) comme s'il etait le sien.
Le keeper marque les demarrages qu'IL fait ; sans ce marqueur, le moteur est epargne (nos conteneurs s'arretent
quand meme). La relache dynamique reste entiere pour un Docker lance par Nokido (consigne permanente 5)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    sys.path.insert(0, str(_p))

import forge_docker_keeper as K  # noqa: E402


def _faux_docker(monkeypatch, tmp_path):
    appels = []

    def run(cmd, *a, **k):
        appels.append(list(cmd))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(K.subprocess, "run", run)
    monkeypatch.setattr(K, "WANT_FLAG", tmp_path / "docker.wanted")
    monkeypatch.setattr(K, "_marquer_arret_volontaire", lambda *a, **k: None)
    monkeypatch.setattr(K, "_verifier_arret_moteur", lambda *a, **k: "ok")
    monkeypatch.setattr(K, "verifier_etat_arret", lambda *a, **k: "ok")
    return appels


def test_docker_lance_par_l_owner_n_est_pas_eteint(monkeypatch, tmp_path):
    """Pas de marqueur de lancement keeper -> pas de `docker desktop stop`."""
    appels = _faux_docker(monkeypatch, tmp_path)
    out = K._release_docker()
    assert not any(c[:3] == ["docker", "desktop", "stop"] for c in appels), appels
    assert "hors Nokido" in out["engine"]


def test_docker_lance_par_le_keeper_reste_relachable(monkeypatch, tmp_path):
    """Marqueur pose par le keeper -> le moteur s'eteint, et le marqueur est retire."""
    appels = _faux_docker(monkeypatch, tmp_path)
    K._marquer_lancement_keeper()
    K._release_docker()
    assert any(c[:3] == ["docker", "desktop", "stop"] for c in appels), appels
    assert not K._marqueur_lancement_keeper().exists()
