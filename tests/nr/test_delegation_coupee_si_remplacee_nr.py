"""NR 16/12 : une tache REMPLACEE (superseded) en cours de delegation coupe sa session au lieu de tourner a vide.
Mesure : OPENCODE_GLM a travaille 8 min (code perime) sur job_26809287, remplacee a 19:53 et deja livree par AGY
(7e407e27e) ; seul un restart owner l'a arretee. Le rendu tardif etait deja ignore (_ignorer_si_remplacee) : il
manquait la coupure en vol.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as te


class _Proc:
    def __init__(self, pid):
        self.pid = pid
        self.tue = False

    def kill(self):
        self.tue = True


def test_remplacee_coupe_tous_les_enfants(monkeypatch):
    monkeypatch.setattr(te, "_remplacante_de", lambda tid: "job_remplacante")
    enfants = [_Proc(1), _Proc(2)]
    assert te._couper_si_remplacee("job_x", enfants=enfants) == 2
    assert all(p.tue for p in enfants)


def test_non_remplacee_ne_coupe_rien(monkeypatch):
    monkeypatch.setattr(te, "_remplacante_de", lambda tid: None)
    enfants = [_Proc(1)]
    assert te._couper_si_remplacee("job_x", enfants=enfants) == 0
    assert not enfants[0].tue


def test_statut_illisible_ne_coupe_jamais(monkeypatch):
    """UNKNOWN n'est pas NO, et pas OUI non plus : base illisible = on ne tue pas."""
    def _boum(tid):
        raise OSError("base verrouillee")

    monkeypatch.setattr(te, "_remplacante_de", _boum)
    enfants = [_Proc(1)]
    assert te._couper_si_remplacee("job_x", enfants=enfants) == 0
    assert not enfants[0].tue


def test_veille_de_delegation_appelle_la_coupure(monkeypatch, tmp_path):
    import threading

    monkeypatch.setattr(te, "_PALIER_TOUTES_S", 0.01)
    monkeypatch.setattr(te, "_PROGRES_TOUTES_S", 0.01)
    monkeypatch.setattr(te, "_hb_file", lambda _a: tmp_path / "hb.json")
    monkeypatch.setattr(te, "touch_progress", lambda *_a, **_kw: None)
    monkeypatch.setattr(te, "_ecrire_pouls", lambda *_a, **_kw: True)
    monkeypatch.setattr(te, "_mon_service_superviseur", lambda: None)
    monkeypatch.setattr(te, "_palier_pression", lambda: "NORMAL")
    monkeypatch.setattr(te, "_geste_delegation", lambda *_a: "RIEN")

    appele = threading.Event()
    vus = []

    def _spy_couper(tid):
        vus.append(tid)
        appele.set()
        return 1

    monkeypatch.setattr(te, "_couper_si_remplacee", _spy_couper)
    with te._battement_delegation("AGY", "job_coupe_test"):
        assert appele.wait(timeout=2.0), "_battement_delegation n'a pas appele _couper_si_remplacee"
    assert vus == ["job_coupe_test"]
