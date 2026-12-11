"""NR 27/11 : un arret de Docker que le keeper n'a pas decide (owner qui quitte) invalide les baux anterieurs.

Owner : « quand je le quitte tu le rallumes ». Bail pose a 14:28:20Z, owner quitte a 14:36:15Z, bail de 475 s
< TTL 900 s -> relance. Seul un bail POSTERIEUR a l'arret doit relancer ; la relache du keeper ne marque rien.
"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_docker_keeper as k  # noqa: E402


def _bac(monkeypatch, tmp_path):
    monkeypatch.setattr(k, "WANT_FLAG", tmp_path / "docker.wanted")
    monkeypatch.setattr(k, "CRAWL4AI_FLAG", tmp_path / "crawl4ai.wanted")
    monkeypatch.setattr(k, "AUTO_LAUNCH", False)
    monkeypatch.setattr(k, "_audit", lambda *a, **kw: None)
    monkeypatch.setattr(k, "_etait_up", False)
    monkeypatch.setattr(k, "_relache_keeper", False)


def _poser(p: Path, age_s: float) -> None:
    p.write_text("x", encoding="utf-8")
    t = time.time() - age_s
    os.utime(p, (t, t))


def test_arret_owner_invalide_le_bail_anterieur(monkeypatch, tmp_path):
    _bac(monkeypatch, tmp_path)
    _poser(k.WANT_FLAG, 475)
    assert k._docker_wanted() is True
    k._etait_up = True                      # le moteur repondait, l'owner le quitte
    k._noter_arret_externe()
    assert k._docker_wanted() is False      # bail anterieur : plus de relance


def test_bail_posterieur_reveille(monkeypatch, tmp_path):
    _bac(monkeypatch, tmp_path)
    k._etait_up = True
    k._noter_arret_externe()
    marque = k._arret_externe_path().stat().st_mtime
    k.WANT_FLAG.write_text("x", encoding="utf-8")
    os.utime(k.WANT_FLAG, (marque + 5, marque + 5))
    assert k._docker_wanted() is True       # demande neuve : le reveil a la demande reste entier


def test_crawl4ai_anterieur_ne_relance_pas(monkeypatch, tmp_path):
    _bac(monkeypatch, tmp_path)
    _poser(k.CRAWL4AI_FLAG, 60)
    k._etait_up = True
    k._noter_arret_externe()
    assert k._docker_wanted() is False


def test_relache_du_keeper_ne_marque_rien(monkeypatch, tmp_path):
    _bac(monkeypatch, tmp_path)
    _poser(k.WANT_FLAG, 30)
    k._etait_up = True
    k._relache_keeper = True
    k._noter_arret_externe()
    assert not k._arret_externe_path().exists()
    assert k._docker_wanted() is True
