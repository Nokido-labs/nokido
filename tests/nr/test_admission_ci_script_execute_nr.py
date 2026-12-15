"""NR 13/12 (owner « trouve qui a lance la CI pid 21660 ») : `ci_en_cours` cherchait `ci_local.py` en sous-chaine de
toute ligne de commande. agy.exe (pid 21660, lance par l'executeur AGY), dont la consigne citait tools/ci_local.py,
bloquait tous les jobs de test comme « CI en cours ». Seul un interpreteur Python qui EXECUTE le script compte."""
import pytest

from app import forge_lane_admission as A

psutil = pytest.importorskip("psutil")


class _P:
    def __init__(self, pid, name, cmdline):
        self.info = {"pid": pid, "name": name, "cmdline": cmdline}
        self.pid = pid

    def parents(self):
        return []


def _poste(monkeypatch, procs):
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: iter(procs))
    monkeypatch.setattr(psutil, "Process", lambda pid=None: _P(0, "moi", []))
    monkeypatch.setattr(A, "_filiation_ci", lambda p: "")


def test_mention_dans_une_consigne_n_est_pas_une_ci(monkeypatch):
    _poste(monkeypatch, [_P(21660, "agy.exe", ["agy.exe", "--sandbox", "-p", "corrige tools/ci_local.py::_nb_shards"]),
                         _P(5, "notepad.exe", ["notepad.exe", "C:/x/forge_ci_reference.py"])])
    assert A.ci_en_cours() is None


def test_python_qui_execute_ci_local_est_une_ci(monkeypatch):
    _poste(monkeypatch, [_P(42, "python.exe", ["C:/py/python.exe", "C:\\Nokido\\tools\\ci_local.py", "--complete"])])
    assert A.ci_en_cours() == "pid 42 ci_local.py"


def test_python_qui_execute_la_ci_de_reference_est_une_ci(monkeypatch):
    _poste(monkeypatch, [_P(7, "python.exe", ["python.exe", "\"tools/forge_ci_reference.py\"", "--sha", "abc"])])
    assert A.ci_en_cours() == "pid 7 forge_ci_reference.py"
