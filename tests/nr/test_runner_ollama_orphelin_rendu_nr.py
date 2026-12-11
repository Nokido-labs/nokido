# -*- coding: utf-8 -*-
"""NR C4 (rapport docs/rapports/regulabilite_surface_20261115.md, section 4) : le runner Ollama ORPHELIN est rendu.

Dette runner_ollama_fuite_angle_mort_triple_2026-07-26 : Ollama sort un modele de sa comptabilite (/api/ps vide)
sans tuer le runner qui porte la RAM (5,59 Go mesures le 26/07). Aucun des trois regulateurs ne le voyait :
2a ne decharge que ce que l'API liste, 2b-bis voit le runner mais le rattache a un service essential, Hamilton ne
lisait que le pid du registre. Desormais `_evincer_ollama_lru`, apres dechargement par l'API, signale et TERMINE
un runner enfant (filiation `_is_descendant`, profondeur 3) de `ollama serve` qui tient plus de `min_ram_gb`
alors que l'API, LUE, ne liste plus aucun modele. `serve` n'est JAMAIS termine.

Processus SIMULES : liste, filiation (psutil.Process doublure) et terminaison remplaces ; aucun vrai kill.
  1. API vide + runner de 5 Go -> action `ollama_runner_orphelin` journalisee (_audit_lifecycle), runner termine,
     serve intact ;
  2. API listant un modele -> rien (ni scan d'orphelin, ni kill) ;
  3. API ILLISIBLE (hub Ollama muet) -> rien : le vide n'est pas prouve ;
  4. runner sous min_ram_gb -> rien ; runner tout juste ne (chargement en cours) -> rien ;
  5. un process ollama qui ne descend PAS de serve -> jamais touche.
"""
import importlib.util
import sys
from pathlib import Path

import psutil
import pytest

ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.timeout(60)

SERVE, RUNNER, ETRANGER = 100, 200, 300
PPID = {SERVE: 1, RUNNER: SERVE, ETRANGER: 1}


def _rm():
    nom = "forge_resource_manager_nr_runner_orphelin"
    if nom in sys.modules:
        return sys.modules[nom]
    sys.path[:0] = [str(ROOT.parent), str(ROOT), str(ROOT / "app")]
    spec = importlib.util.spec_from_file_location(nom, ROOT / "app" / "forge_resource_manager.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[nom] = m
    spec.loader.exec_module(m)
    return m


class _P:
    def __init__(self, pid):
        if int(pid) not in PPID:
            raise psutil.NoSuchProcess(int(pid))
        self.pid = int(pid)

    def ppid(self):
        return PPID[self.pid]


def _corps(monkeypatch, m, api, runner_mb=5 * 1024.0, runner_age_s=600.0, libre=2.0):
    journal, termines, scans = [], [], []
    monkeypatch.setattr(psutil, "Process", _P)
    monkeypatch.setattr(m, "_http_get_json", lambda url, timeout=3.0: api)
    monkeypatch.setattr(m, "ollama_unload", lambda nom: True)
    monkeypatch.setattr(m, "_free_now", lambda: libre)
    monkeypatch.setattr(m, "_audit_lifecycle", lambda action, domain, reason="", **kw:
                        journal.append({"action": action, "domain": domain, "reason": reason, **kw}))

    def _procs():
        scans.append(1)
        return [
            {"pid": SERVE, "nom": "ollama.exe", "cmdline": "ollama.exe serve", "rss_mb": 80.0, "age_s": 9999.0},
            {"pid": RUNNER, "nom": "ollama.exe", "cmdline": "ollama.exe runner --model x --port 5555",
             "rss_mb": runner_mb, "age_s": runner_age_s},
            {"pid": ETRANGER, "nom": "ollama.exe", "cmdline": "ollama.exe runner --port 6666",
             "rss_mb": 6000.0, "age_s": 9999.0},
        ]
    monkeypatch.setattr(m, "_ollama_processus", _procs)
    monkeypatch.setattr(m, "_terminer_pid", lambda pid: termines.append(pid) or True)
    m._OLLAMA_EVINCES.clear()
    return journal, termines, scans


def test_api_vide_runner_5go_termine_serve_intact(monkeypatch):
    m = _rm()
    journal, termines, _ = _corps(monkeypatch, m, api={"models": []})
    actions = m._evincer_ollama_lru(needed=4.0, horloge=lambda: 1000.0, refresh=lambda: None)
    assert termines == [RUNNER]                       # l'enfant, jamais serve, jamais l'etranger
    assert SERVE not in termines and ETRANGER not in termines
    assert any(a.startswith("ollama_runner_orphelin:") and str(RUNNER) in a for a in actions)
    trace = [j for j in journal if j["action"] == "ollama_runner_orphelin"]
    assert len(trace) == 1 and trace[0]["pid"] == RUNNER and trace[0]["serve_pid"] == SERVE
    assert trace[0]["rss_gb"] >= 4.9


def test_api_listant_un_modele_rien(monkeypatch):
    m = _rm()
    api = {"models": [{"name": "laforge-qwen:latest", "size": 1 << 30, "expires_at": "x"}]}
    journal, termines, scans = _corps(monkeypatch, m, api=api)
    actions = m._evincer_ollama_lru(needed=4.0, horloge=lambda: 1000.0, refresh=lambda: None)
    assert termines == [] and scans == []
    assert not any(a.startswith("ollama_runner_orphelin") for a in actions)
    assert not any(j["action"] == "ollama_runner_orphelin" for j in journal)


def test_api_illisible_rien(monkeypatch):
    m = _rm()
    journal, termines, scans = _corps(monkeypatch, m, api=None)
    m._evincer_ollama_lru(needed=4.0, horloge=lambda: 1000.0, refresh=lambda: None)
    assert termines == [] and scans == []


def test_runner_sous_le_seuil_rien(monkeypatch):
    m = _rm()
    _, termines, _ = _corps(monkeypatch, m, api={"models": []}, runner_mb=300.0)
    m._evincer_ollama_lru(needed=4.0, horloge=lambda: 1000.0, refresh=lambda: None)
    assert termines == []


def test_runner_tout_juste_ne_rien(monkeypatch):
    m = _rm()
    _, termines, _ = _corps(monkeypatch, m, api={"models": []}, runner_age_s=5.0)
    actions = m._evincer_ollama_lru(needed=4.0, horloge=lambda: 1000.0, refresh=lambda: None)
    assert termines == []
    assert not any(a.startswith("ollama_runner_orphelin:") and "EPARGNE" not in a for a in actions)
    assert any("EPARGNE" in a for a in actions)   # epargne, mais DIT
