"""NR 16/11 : Gordon conseiller REVEILLE Docker a la demande au lieu de rendre DOCKER_ENDORMI.

Mesure 16/11 (job_c1a87f1b7920, choix owner « mesurer d'abord » les images durcies) : Docker s'etait relache apres
usage (consigne owner n°5, voulu) et Gordon a rendu `DOCKER_ENDORMI` en 0,1 s, remede manuel. Meme defaut que
l'ingesteur llms.txt corrige le meme soir (c4d735ab7). Contrat : endormi -> UNE reclamation, nouvelles tentatives
bornees ; jamais venu -> DOCKER_ENDORMI dit. La reclamation n'est PAS retiree explicitement : sandbox/docker.wanted
est PARTAGE (release_daemon le supprime pour tout le monde) -> elle expire par son TTL (900 s, consigne n°5).
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_gordon as g  # noqa: E402

pytestmark = pytest.mark.timeout(60)


class _PareFeu:
    def pre_flight(self, q, provider=None):
        return SimpleNamespace(ok=True, safe_task=q, reason="")


@pytest.fixture
def banc(monkeypatch, tmp_path):
    etat = {"appels": 0, "reveils": 0, "relaches": 0, "eveil_apres": 2}

    def lanceur(argv, **k):
        etat["appels"] += 1
        if etat["appels"] <= etat["eveil_apres"]:
            return SimpleNamespace(returncode=1, stdout="", stderr="Docker Desktop is not running")
        return SimpleNamespace(returncode=0, stdout="Reponse utile de Gordon.\n", stderr="")

    def reveiller():
        etat["reveils"] += 1
        return True

    monkeypatch.setattr(g, "_reveiller_docker", reveiller, raising=False)
    monkeypatch.setattr(g.time, "sleep", lambda _s: None)
    monkeypatch.setattr(g, "preuve_lecture_coupee", lambda home: (True, ""))
    # 04/12 : le banc dependait du COMPTE qui le lance -- sous LaForgeSbxOffline (run_job hors ligne) `_hors_ligne()`
    # est vrai et le module rend, a bon droit, MAUVAISE_FORME (27/11). Le chemin du sommeil se teste compte FIXE ;
    # le hors-ligne a son propre test ci-dessous.
    monkeypatch.setattr(g, "_hors_ligne", lambda: False)
    etat["lanceur"] = lanceur
    etat["home"] = tmp_path
    return etat


def test_endormi_puis_reveille_repond(banc):
    r = g.demander("Question Docker publique", home=banc["home"], firewall=_PareFeu(), lanceur=banc["lanceur"],
                   sujets={"mots": []})
    assert r["verdict"] != "DOCKER_ENDORMI", r
    assert "Reponse utile" in (r.get("reponse") or "")
    assert banc["reveils"] == 1


def test_hors_ligne_dit_mauvaise_forme_pas_endormi(banc, monkeypatch):
    banc["eveil_apres"] = 10 ** 6
    monkeypatch.setattr(g, "_hors_ligne", lambda: True)
    r = g.demander("Question Docker publique", home=banc["home"], firewall=_PareFeu(), lanceur=banc["lanceur"],
                   sujets={"mots": []})
    assert r["verdict"] == "MAUVAISE_FORME", r


def test_jamais_venu_dit_endormi_une_seule_reclamation(banc):
    banc["eveil_apres"] = 10 ** 6
    r = g.demander("Question Docker publique", home=banc["home"], firewall=_PareFeu(), lanceur=banc["lanceur"],
                   sujets={"mots": []})
    assert r["verdict"] == "DOCKER_ENDORMI"
    assert banc["reveils"] == 1
    assert "reclam" in (r.get("motif") or "").lower()
