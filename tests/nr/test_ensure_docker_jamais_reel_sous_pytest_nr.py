"""NR 29/11 (décision owner « correctif à la source ») : sous pytest, `_ensure_docker` ne lance JAMAIS le vrai réveil.

Payé le 29/11 21:16 : un NR voisin de la veille (lot job_e2313fb8501c) a atteint
`tools/forge_ensure_service.py::_ensure_docker`, qui lance en SOUS-PROCESSUS `forge_docker_agent.py --ensure-daemon`
(sandbox/lifecycle_actions.jsonl : compte LaForgeSbxOffline, pose ANONYME 20:16:41Z) : le sous-processus échappe à la
redirection des drapeaux du conftest, pose le VRAI sandbox/docker.wanted, et le keeper relance Docker Desktop après
l'arrêt owner (« pourquoi docker est encore allumé s'il ne travaille pas ? »). Contrat : sous pytest, avec le
`subprocess.run` RÉEL, refus dit et aucun lancement ; échappatoire explicite NOKIDO_TEST_REVEIL_REEL=1 ; un test qui
remplace subprocess.run garde la logique entière. Le test intercepte Popen : même rouge, il ne lance rien de réel.
"""
import subprocess
import sys
from pathlib import Path

import pytest

_R = Path(__file__).resolve().parents[2]
for _p in (str(_R / "tools"), str(_R / "app"), str(_R)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import forge_ensure_service as ES  # noqa: E402


@pytest.fixture
def espion(monkeypatch):
    lances = []

    class _Popen:
        def __init__(self, args, *a, **k):
            lances.append(args)
            raise RuntimeError("lancement intercepte par le NR")

    monkeypatch.setattr(subprocess, "Popen", _Popen)
    return lances


def test_sous_pytest_aucun_vrai_reveil(espion, monkeypatch, capsys):
    monkeypatch.delenv("NOKIDO_TEST_REVEIL_REEL", raising=False)
    assert ES._ensure_docker(timeout_s=1) is False
    assert espion == []
    assert "REFUS" in capsys.readouterr().out


def test_echappatoire_explicite_lance(espion, monkeypatch):
    monkeypatch.setenv("NOKIDO_TEST_REVEIL_REEL", "1")
    with pytest.raises(RuntimeError):
        ES._ensure_docker(timeout_s=1)
    assert espion and "--ensure-daemon" in espion[0]


def test_run_remplace_par_le_test_garde_la_logique(monkeypatch):
    vus = []
    monkeypatch.delenv("NOKIDO_TEST_REVEIL_REEL", raising=False)
    monkeypatch.setattr(subprocess, "run", lambda args, *a, **k: vus.append(args))
    from nokido_agent.tools import forge_searxng_keeper as K   # le module que _ensure_docker importe
    monkeypatch.setattr(K, "_docker_daemon_up", lambda: True)
    assert ES._ensure_docker(timeout_s=1) is True
    assert vus and "--ensure-daemon" in vus[0]
