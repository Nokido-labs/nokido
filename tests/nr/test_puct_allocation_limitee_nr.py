"""NR : allocation limitee du PUCT derriere l'interrupteur NOKIDO_PUCT_ALLOCATION (eteint par defaut).
La creation de tache est une DOUBLURE : aucune ecriture reelle."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "app", _ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_roadmap_keeper as keeper

_SAIN = {"ram_libre_gb": 8.0, "pression_ram": 0.1, "quotas": {"groq": {"remaining": 10}}}


def _lit(cle, reste=None):
    return {"cle": cle, "etat": "PARTIEL", "priorite": "P1", "reste": reste or f"audit lecture de docs/{cle}.md"}


def _ecrit(cle):
    return {"cle": cle, "etat": "PARTIEL", "priorite": "P1", "reste": f"coder le GREEN de {cle} dans app/{cle}.py"}


def _plan(*cles, rep="GROQ"):
    return {"attributions": [{"cle": c, "repondeur": rep} for c in cles]}


class _Creer:
    def __init__(self):
        self.appels = []

    def __call__(self, item, repondeur, **kw):
        self.appels.append((item["cle"], repondeur))
        return {"task_id": "job_fake"}


def _run(monkeypatch, mode, items, plan, en_cours=None, ctx=None):
    if mode is None:
        monkeypatch.delenv("NOKIDO_PUCT_ALLOCATION", raising=False)
    else:
        monkeypatch.setenv("NOKIDO_PUCT_ALLOCATION", mode)
    creer = _Creer()
    res = keeper.allouer_lecture(plan, items, en_cours or {}, dict(_SAIN, **(ctx or {})), creer=creer)
    return res, creer


def test_defaut_off_zero_creation(monkeypatch):
    _, c = _run(monkeypatch, None, [_lit("a")], _plan("a"))
    assert c.appels == []


def test_off_explicite(monkeypatch):
    _, c = _run(monkeypatch, "off", [_lit("a")], _plan("a"))
    assert c.appels == []


@pytest.mark.parametrize("val", ["on", "ecriture", "LECTURE_PLUS", "1", ""])
def test_valeur_inconnue_vaut_off(monkeypatch, val):
    _, c = _run(monkeypatch, val, [_lit("a")], _plan("a"))
    assert c.appels == []


def test_lecture_item_libre_une_creation(monkeypatch):
    res, c = _run(monkeypatch, "lecture", [_lit("a"), _lit("b")], _plan("a", "b"))
    assert c.appels == [("a", "GROQ")]
    assert res["cree"] == 1


def test_interrupteur_lu_a_chaque_appel(monkeypatch):
    _, c1 = _run(monkeypatch, "lecture", [_lit("a")], _plan("a"))
    _, c2 = _run(monkeypatch, "off", [_lit("a")], _plan("a"))
    assert len(c1.appels) == 1 and c2.appels == []


def test_item_deja_en_cours(monkeypatch):
    _, c = _run(monkeypatch, "lecture", [_lit("a")], _plan("a"), en_cours={"a": "GROQ"})
    assert c.appels == []


def test_collision_empreinte(monkeypatch):
    items = [_lit("a", "relire docs/x.md"), _lit("b", "relire docs/x.md")]
    _, c = _run(monkeypatch, "lecture", items, _plan("a"), en_cours={"b": "GROQ"})
    assert c.appels == []


def test_ram_unknown(monkeypatch):
    _, c = _run(monkeypatch, "lecture", [_lit("a")], _plan("a"), ctx={"ram_libre_gb": "UNKNOWN"})
    assert c.appels == []


def test_quotas_unknown(monkeypatch):
    _, c = _run(monkeypatch, "lecture", [_lit("a")], _plan("a"), ctx={"quotas": "UNKNOWN"})
    assert c.appels == []


def test_pression_gene(monkeypatch):
    _, c = _run(monkeypatch, "lecture", [_lit("a")], _plan("a"), ctx={"pression_ram": 0.6})
    assert c.appels == []


def test_item_ecriture_code_refuse_en_lecture(monkeypatch):
    _, c = _run(monkeypatch, "lecture", [_ecrit("a")], _plan("a"))
    assert c.appels == []


def test_saute_l_ecriture_prend_la_lecture(monkeypatch):
    _, c = _run(monkeypatch, "lecture", [_ecrit("a"), _lit("b")], _plan("a", "b"))
    assert c.appels == [("b", "GROQ")]


def test_aucun_item_clos(monkeypatch):
    items = [_lit("a")]
    _run(monkeypatch, "lecture", items, _plan("a"))
    assert items[0]["etat"] == "PARTIEL"


def test_creation_hub_contrat_et_pointeur(monkeypatch):
    vus = {}

    class _Hub:
        def __init__(self, **kw):
            pass

        def tool(self, nom, args):
            vus["nom"], vus["args"] = nom, args
            return '{"task_id": "job_x"}'

    import types
    mod = types.SimpleNamespace(HubClient=_Hub)
    monkeypatch.setitem(sys.modules, "nokido_agent", types.ModuleType("nokido_agent"))
    monkeypatch.setitem(sys.modules, "nokido_agent.app", types.ModuleType("nokido_agent.app"))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_hub_client", mod)
    r = keeper._creer_tache_hub(_lit("a"), "GROQ")
    assert r == {"task_id": "job_x"}
    assert vus["nom"] == "task" and vus["args"]["action"] == "assign"
    assert "bb:a" in vus["args"]["description"]
    assert vus["args"]["contrat"]["type"] in ("fichier", "commit", "tests_verts")
    assert vus["args"]["agent"] == "GROQ"
