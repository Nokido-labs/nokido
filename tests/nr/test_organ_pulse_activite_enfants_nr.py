"""NR 29/11 (owner : « encore une alerte sur organes qui se soigne mal ») : l'activité d'un organe compte sa DESCENDANCE.

Mesure logs/organ_pulse.log 2026-11-29T22:55:55Z : EMBOLIE `NokidoTaskExecutorClaudeOAuth(travail 49min, cpu +0.02s,
io +3640 o sur 604s)` alors qu'il portait la tâche LAT-A déléguée : le travail tourne dans les ENFANTS (exécuteur réel
sous forge_logboot, CLI délégué), le pid du registre n'est que l'enveloppe qui attend. Contrat : CPU et E/S sommés sur
le pid ET ses enfants ; un enfant actif rend l'organe actif ; un enfant illisible en E/S ne fabrique jamais une inertie
(None, pas False) ; sans enfant, comportement inchangé.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_R = Path(__file__).resolve().parents[2]
for _p in (str(_R / "tools"), str(_R)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import forge_organ_pulse as P  # noqa: E402

psutil = pytest.importorskip("psutil")


class _Proc:
    def __init__(self, cpu, io, enfants=(), io_refus=False):
        self.cpu, self.io, self.enfants, self.io_refus = cpu, io, list(enfants), io_refus

    def oneshot(self):
        class _C:
            def __enter__(s):
                return s

            def __exit__(s, *a):
                return False
        return _C()

    def cpu_times(self):
        return SimpleNamespace(user=self.cpu, system=0.0)

    def io_counters(self):
        if self.io_refus:
            raise psutil.AccessDenied(1)
        return SimpleNamespace(read_bytes=self.io, write_bytes=0)

    def children(self, recursive=False):
        return self.enfants


def _deux_mesures(monkeypatch, avant, apres, nom):
    seq = iter([avant, apres])
    monkeypatch.setattr(psutil, "Process", lambda pid: next(seq))
    P._ACTIVITE_PREC.pop(nom, None)
    P._activite(nom, 1234)
    return P._activite(nom, 1234)


def test_enfant_actif_rend_l_organe_actif(monkeypatch):
    avant = _Proc(1.0, 100, [_Proc(10.0, 1000)])
    apres = _Proc(1.0, 100, [_Proc(25.0, 900000)])      # l'enveloppe dort, l'enfant travaille
    actif, det = _deux_mesures(monkeypatch, avant, apres, "nr_enfant_actif")
    assert actif is True, det


def test_enfant_illisible_en_es_ne_fabrique_pas_d_inertie(monkeypatch):
    avant = _Proc(1.0, 100, [_Proc(10.0, 0, io_refus=True)])
    apres = _Proc(1.0, 100, [_Proc(10.0, 0, io_refus=True)])
    actif, det = _deux_mesures(monkeypatch, avant, apres, "nr_enfant_illisible")
    assert actif is None, det


def test_sans_enfant_inerte_reste_inerte(monkeypatch):
    actif, det = _deux_mesures(monkeypatch, _Proc(1.0, 100), _Proc(1.0, 100), "nr_sans_enfant")
    assert actif is False, det
