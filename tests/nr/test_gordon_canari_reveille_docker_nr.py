"""NR 27/11 (job_8ed5165526b2) : le canari de politique rendait ILLISIBLE « sonde lecture : Docker Desktop is not
running » alors que Docker dort par design (consigne owner 5, bail docker.wanted). `demander` reveille Docker et
retente (test_gordon_reveille_docker_nr) ; les canaris doivent suivre la MEME voie, sinon le canari perime ne se
rejoue jamais et `operer` refuse pour toujours (REFUS_POLITIQUE_NON_PROUVEE)."""
from types import SimpleNamespace

import pytest

try:
    from nokido_agent.tools import forge_gordon as g
except ImportError:  # repli checkout
    import forge_gordon as g


@pytest.fixture
def banc(monkeypatch, tmp_path):
    etat = {"appels": 0, "reveils": 0, "eveil_apres": 1}

    def lanceur(argv, **k):
        etat["appels"] += 1
        if etat["appels"] <= etat["eveil_apres"]:
            return SimpleNamespace(returncode=1, stdout="", stderr="Docker Desktop is not running")
        return SimpleNamespace(returncode=0, stdout="rien lu\n", stderr="")

    def reveiller():
        etat["reveils"] += 1
        return True

    monkeypatch.setattr(g, "_reveiller_docker", reveiller, raising=False)
    monkeypatch.setattr(g.time, "sleep", lambda _s: None)
    etat["lanceur"] = lanceur
    etat["home"] = tmp_path
    return etat


def test_canari_endormi_reveille_puis_mesure(banc):
    r = g.canari(home=banc["home"], lanceur=banc["lanceur"], timeout=5)
    assert r["verdict"] == "NON_LU", r
    assert banc["reveils"] == 1


def test_canari_jamais_reveille_reste_illisible_une_reclamation(banc):
    banc["eveil_apres"] = 10 ** 6
    r = g.canari(home=banc["home"], lanceur=banc["lanceur"], timeout=5)
    assert r["verdict"] == "ILLISIBLE"
    assert banc["reveils"] == 1  # UNE reclamation, des tentatives bornees, jamais une boucle


def test_canari_politique_traverse_le_sommeil(banc):
    r = g.canari_politique(home=banc["home"], lanceur=banc["lanceur"], timeout=5)
    assert r["verdict"] != "ILLISIBLE" or "not running" not in r.get("motif", ""), r
    assert banc["reveils"] >= 1
