"""NR 09/12 -- requete PDH PARTAGEE appelee depuis plusieurs fils sans verrou. Mesure : `Windows fatal exception:
access violation` dans le fil [otel-surfaces] (forge_otel_export._collecter_surfaces -> echantillon -> capteur PDH)
pendant que d'autres fils echantillonnaient (job_6b09c91fdd72) : worker xdist mort, suite figee ; le meme fil tourne
dans le hub. Tout appel natif PDH (collecte, lecture d'un compteur, d'un tableau) se fait sous _PDH_VERROU.
Faux PDH : aucun appel natif reel."""
from __future__ import annotations

import importlib
import types

import pytest

VC = importlib.import_module("nokido_agent.app.forge_vitals_channels")


def _faux_pdh(vus: list):
    def note(nom, rc=0):
        def f(*_a, **_k):
            vus.append((nom, VC._PDH_VERROU._is_owned()))
            return rc
        return f
    return types.SimpleNamespace(
        PdhCollectQueryData=note("collect"),
        PdhGetFormattedCounterValue=note("valeur"),
        PdhGetFormattedCounterArrayW=note("tableau", rc=0x800007D2),
    )


@pytest.fixture
def pdh_faux(monkeypatch):
    vus: list = []
    etat = dict(VC._PDH)
    etat.update(pdh=_faux_pdh(vus), query=1, panne="", amorce=True, collect_ts=0.0, compteurs={"k": 5})
    monkeypatch.setattr(VC, "_PDH", etat)
    return vus


def test_la_collecte_se_fait_sous_verrou(pdh_faux):
    VC._pdh_collecter()
    assert pdh_faux and all(tenu for _, tenu in pdh_faux), pdh_faux


def test_la_lecture_d_un_tableau_se_fait_sous_verrou(pdh_faux):
    VC._pdh_tableau("k")
    assert pdh_faux and all(tenu for _, tenu in pdh_faux), pdh_faux


def test_le_verrou_est_reentrant():
    with VC._PDH_VERROU:
        with VC._PDH_VERROU:
            assert VC._PDH_VERROU._is_owned()
