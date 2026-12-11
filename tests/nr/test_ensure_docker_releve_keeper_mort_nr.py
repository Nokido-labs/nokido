"""NR 26/11 : la demande Docker releve son seul consommateur.

Keeper mort 23 h (battement fige, pid absent) : ensure_docker posait docker.wanted que personne
ne lisait, ensure docker expirait et les veilles restaient gelees sur :8080.
"""
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for p in (str(RACINE), str(RACINE / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_docker_keeper as k  # noqa: E402


def _monter(monkeypatch, tmp_path, ts=None):
    hb = tmp_path / "sandbox" / "docker_keeper.heartbeat"
    hb.parent.mkdir(parents=True, exist_ok=True)
    if ts is not None:
        hb.write_text(json.dumps({"ts": ts, "service": "NokidoDockerKeeper"}), encoding="utf-8")
    monkeypatch.setattr(k, "ROOT", tmp_path)
    monkeypatch.setattr(k, "HEARTBEAT_PATH", hb)
    monkeypatch.setattr(k, "_audit", lambda *a, **kw: None)
    appels = []
    return appels, (lambda: appels.append(1))


def test_battement_frais_ne_releve_rien(monkeypatch, tmp_path):
    appels, lancer = _monter(monkeypatch, tmp_path, ts=1000.0)
    assert k.relever_keeper_si_mort(now=1030.0, _lancer=lancer) == "vivant"
    assert appels == []


def test_battement_perime_releve_une_fois(monkeypatch, tmp_path):
    appels, lancer = _monter(monkeypatch, tmp_path, ts=1000.0)
    assert k.relever_keeper_si_mort(now=1000.0 + 80_000, _lancer=lancer) == "releve"
    assert appels == [1]
    # second appelant dans la fenetre : pas de rafale
    assert k.relever_keeper_si_mort(now=1000.0 + 80_030, _lancer=lancer) == "anti_rafale"
    assert appels == [1]
    # fenetre passee, toujours mort : on releve a nouveau
    assert k.relever_keeper_si_mort(now=1000.0 + 80_200, _lancer=lancer) == "releve"
    assert appels == [1, 1]


def test_battement_illisible_n_est_pas_vivant(monkeypatch, tmp_path):
    appels, lancer = _monter(monkeypatch, tmp_path, ts=None)  # fichier absent
    assert k.age_battement_keeper(now=5.0) is None
    assert k.relever_keeper_si_mort(now=5.0, _lancer=lancer) == "releve"
    assert appels == [1]


def test_ensure_docker_appelle_le_releve(monkeypatch, tmp_path):
    appels, lancer = _monter(monkeypatch, tmp_path, ts=0.0)
    monkeypatch.setattr(k, "WANT_FLAG", tmp_path / "sandbox" / "docker.wanted")
    monkeypatch.setattr(k, "_lancer_ensure_keeper", lancer)
    k.ensure_docker(anonyme=False)
    assert (tmp_path / "sandbox" / "docker.wanted").exists()
    assert appels == [1]
