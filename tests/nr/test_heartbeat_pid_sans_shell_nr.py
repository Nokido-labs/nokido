"""NR — audit Copilot 12/12 : `kill_stale_agents` interpolait le `pid` lu dans un pouls d'agent dans une commande
`shell=True` (tasklist puis taskkill). Un pouls forge (« "pid": "1 & cmd" ») executait sa commande sous le compte du
heartbeat. Le pid doit etre un ENTIER, les commandes des LISTES sans shell."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import forge_heartbeat as hb  # noqa: E402


@pytest.fixture
def appels(monkeypatch):
    vus = []

    class _R:
        stdout = '"Code.exe","4242","Console","1","10 Ko"'

    def _run(cmd, **k):
        vus.append(("run", cmd, k.get("shell", False)))
        return _R()

    def _popen(cmd, **k):
        vus.append(("popen", cmd, k.get("shell", False)))

    monkeypatch.setattr(subprocess, "run", _run)
    monkeypatch.setattr(subprocess, "Popen", _popen)
    monkeypatch.setattr(hb, "_ts", lambda: 10_000.0)
    return vus


def _pouls(monkeypatch, pid):
    monkeypatch.setattr(hb, "read_heartbeat", lambda: {"agents": {"CLINE_X": {"pid": pid, "ts": 1.0}}})


def test_pid_hostile_n_atteint_aucune_commande(monkeypatch, appels):
    _pouls(monkeypatch, "1 & calc.exe")
    assert hb.kill_stale_agents(stale_seconds=1) == []
    assert appels == [], "un pid non entier ne doit atteindre aucune commande"


def test_pid_entier_arguments_en_liste_sans_shell(monkeypatch, appels):
    _pouls(monkeypatch, 4242)
    tues = hb.kill_stale_agents(stale_seconds=1)
    assert len(tues) == 1 and "PID=4242" in tues[0]
    assert [a[0] for a in appels] == ["run", "popen"]
    for _, cmd, shell in appels:
        assert isinstance(cmd, list) and shell is False
    assert appels[1][1] == ["taskkill", "/PID", "4242", "/T", "/F"]


def test_pid_systeme_jamais_vise(monkeypatch, appels):
    _pouls(monkeypatch, 4)
    assert hb.kill_stale_agents(stale_seconds=1) == [] and appels == []
