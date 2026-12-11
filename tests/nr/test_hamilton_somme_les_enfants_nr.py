# -*- coding: utf-8 -*-
"""NR C5 (rapport docs/rapports/regulabilite_surface_20261115.md, section 4) : Hamilton COMPTE LES ENFANTS.

`plan_hamilton` lisait la memoire privee du SEUL pid du registre : le CLI node d'un executeur (~1,4 Go) ou le
runner d'Ollama restaient hors du plan et hors de l'ordre de delestage. `_memoire_privee_mb` somme desormais la
memoire privee des descendants, profondeur 3 (la meme borne que `_is_descendant` aux etapes 2b-bis).

Contrats (processus SIMULES, psutil.Process remplace par une doublure ; aucun vrai processus lu) :
  1. parent 100 Mo + enfant 1,4 Go -> ~1 500 Mo ;
  2. un arriere-arriere-petit-enfant (profondeur 4) n'est PAS compte ;
  3. enfant illisible -> la somme est une borne basse et le DIT (`enfants_illisibles`), jamais un 0 invente
     compte comme complet ; le plan Hamilton porte `rss_incomplet` ;
  4. parent illisible -> None (inchange).
"""
import sys
from pathlib import Path

import psutil
import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_resource_manager as rm  # noqa: E402
from nokido_agent.app import forge_service_capabilities as caps  # noqa: E402

pytestmark = pytest.mark.timeout(60)

MO = 2 ** 20


class _Mi:
    def __init__(self, octets):
        self.private = octets
        self.rss = octets


def _doublure(table):
    """table = {pid: {"ppid": int, "mo": float, "illisible": bool}}"""

    class _P:
        def __init__(self, pid):
            if int(pid) not in table:
                raise psutil.NoSuchProcess(int(pid))
            self.pid = int(pid)

        def memory_info(self):
            e = table[self.pid]
            if e.get("illisible"):
                raise psutil.AccessDenied(self.pid)
            return _Mi(int(e["mo"] * MO))

        def ppid(self):
            return table[self.pid]["ppid"]

        def children(self, recursive=False):
            assert not recursive, "la profondeur doit etre bornee explicitement"
            return [_P(p) for p, e in table.items() if e["ppid"] == self.pid]

    return _P


def test_parent_plus_enfant_somme(monkeypatch):
    monkeypatch.setattr(psutil, "Process", _doublure({
        10: {"ppid": 1, "mo": 100.0},
        11: {"ppid": 10, "mo": 1400.0},
    }))
    v = rm._memoire_privee_mb(10)
    assert v is not None and abs(float(v) - 1500.0) < 1.0
    assert not getattr(v, "enfants_illisibles", None)


def test_profondeur_bornee_a_trois(monkeypatch):
    monkeypatch.setattr(psutil, "Process", _doublure({
        10: {"ppid": 1, "mo": 100.0},
        11: {"ppid": 10, "mo": 10.0},
        12: {"ppid": 11, "mo": 10.0},
        13: {"ppid": 12, "mo": 10.0},
        14: {"ppid": 13, "mo": 5000.0},   # profondeur 4 : hors borne
    }))
    assert abs(float(rm._memoire_privee_mb(10)) - 130.0) < 1.0


def test_enfant_illisible_dit_jamais_zero_invente(monkeypatch):
    monkeypatch.setattr(psutil, "Process", _doublure({
        10: {"ppid": 1, "mo": 100.0},
        11: {"ppid": 10, "mo": 1400.0, "illisible": True},
    }))
    v = rm._memoire_privee_mb(10)
    assert abs(float(v) - 100.0) < 1.0               # borne basse : le parent seul
    assert list(getattr(v, "enfants_illisibles", [])) == [11]   # ...et elle le DIT


def test_parent_illisible_none(monkeypatch):
    monkeypatch.setattr(psutil, "Process", _doublure({10: {"ppid": 1, "mo": 1.0, "illisible": True}}))
    assert rm._memoire_privee_mb(10) is None


def test_plan_hamilton_porte_la_somme_et_l_incompletude(monkeypatch):
    monkeypatch.setattr(psutil, "Process", _doublure({
        10: {"ppid": 1, "mo": 100.0},
        11: {"ppid": 10, "mo": 1400.0},
        20: {"ppid": 1, "mo": 200.0},
        21: {"ppid": 20, "mo": 900.0, "illisible": True},
    }))
    monkeypatch.setattr(rm, "_services_du_toml", lambda: {
        "Fond": {"essential": False, "wave": 5, "heartbeat_tier": "slow"},
        "Autre": {"essential": False, "wave": 5, "heartbeat_tier": "slow"}})
    monkeypatch.setattr(rm, "_registre_corps", lambda: {"Fond": 10, "Autre": 20})
    monkeypatch.setattr(caps, "is_critical", lambda nom: False)
    p = rm.plan_hamilton(attrib={"verdict": "SOI"})
    par_nom = {d["service"]: d for d in p["delester"]}
    assert abs(par_nom["Fond"]["rss_mb"] - 1500.0) < 1.0
    assert "rss_incomplet" not in par_nom["Fond"]
    assert abs(par_nom["Autre"]["rss_mb"] - 200.0) < 1.0
    assert "21" in par_nom["Autre"]["rss_incomplet"]
    assert [d["service"] for d in p["delester"]] == ["Fond", "Autre"]  # le plus gros (enfants compris) en tete
