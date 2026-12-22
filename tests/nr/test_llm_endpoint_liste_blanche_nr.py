# -*- coding: utf-8 -*-
"""NR : get_llm_endpoint(preferred) ne rend le prefere que si son statut est dans une LISTE BLANCHE.

d44c970c0 (ecart ZMQ 4) ajoute ServiceStatus.REFUSE_NON_LOOPBACK ; l'ancien test `status != UNREACHABLE` (liste noire)
le laissait passer. Constitution : n'est utilisable que ce qui est prouve utilisable.
"""
from types import SimpleNamespace

import pytest

from nokido_agent.app import forge_services as fs


class _Reg:
    def __init__(self, ep):
        self.ep = ep

    def get(self, name):
        return self.ep

    def find_best(self, _type):
        return "REPLI"


@pytest.mark.parametrize("statut,attendu_prefere", [
    (fs.ServiceStatus.HEALTHY, True),
    (fs.ServiceStatus.DEGRADED, True),
    (fs.ServiceStatus.UNKNOWN, True),
    (fs.ServiceStatus.UNREACHABLE, False),
    (fs.ServiceStatus.REFUSE_NON_LOOPBACK, False),
])
def test_prefere_rendu_seulement_si_statut_liste_blanche(monkeypatch, statut, attendu_prefere):
    ep = SimpleNamespace(status=statut)
    monkeypatch.setattr(fs, "get_registry", lambda: _Reg(ep))
    rendu = fs.get_llm_endpoint("x")
    assert (rendu is ep) is attendu_prefere
    if not attendu_prefere:
        assert rendu == "REPLI"


def test_toute_valeur_de_statut_est_classee():
    connus = {"HEALTHY", "DEGRADED", "UNKNOWN", "UNREACHABLE", "REFUSE_NON_LOOPBACK"}
    assert {s.name for s in fs.ServiceStatus} <= connus, "statut neuf : le classer dans la liste blanche ou non"
