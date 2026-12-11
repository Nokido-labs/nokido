"""NR : le bilan lit les compteurs du module DEJA CHARGE dans le processus, jamais une copie neuve a zero.

Revue du 22/11 (livraison b67c0a1fd) : `_npu_counters` importait `app.forge_intent_risk`, `app.services.intent_router`
et `app.forge_rag_engine`, alors que le hub charge ces modules sous d'autres noms (`nokido_agent.app.*`, nom nu).
Python cree alors une SECONDE copie, compteurs a zero : le bilan aurait affiche « 0 appel » quelle que soit la
demande reelle (UNKNOWN lu comme NO), et `get_intent_router()` aurait instancie un second routeur.
Contrat : lire via sys.modules, quel que soit le nom ; module non charge -> ILLISIBLE avec motif, jamais 0.
"""
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_health as fh  # noqa: E402

_SUFFIXES = ("forge_intent_risk", "intent_router", "forge_rag_engine")


def _vider(monkeypatch):
    for nom in list(sys.modules):
        if nom.rsplit(".", 1)[-1] in _SUFFIXES:
            monkeypatch.delitem(sys.modules, nom, raising=False)


def test_lit_le_module_charge_sous_un_autre_nom(monkeypatch):
    _vider(monkeypatch)
    risk = types.ModuleType("nokido_agent.app.forge_intent_risk")
    risk.stats = lambda: {"calls_total": 7}
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_intent_risk", risk)

    ir = types.ModuleType("nokido_agent.app.services.intent_router")
    ir._router = types.SimpleNamespace(stats=lambda: {"embed": {"calls_total": 3}})
    monkeypatch.setitem(sys.modules, "nokido_agent.app.services.intent_router", ir)

    rag = types.ModuleType("forge_rag_engine")
    rag.RAGEngine = type("RAGEngine", (), {"rerank_stats": staticmethod(lambda: {"calls_total": 5})})
    monkeypatch.setitem(sys.modules, "forge_rag_engine", rag)

    c = fh._npu_counters()
    assert c["risk"]["calls_total"] == 7
    assert c["embed"]["calls_total"] == 3
    assert c["rag"]["calls_total"] == 5


def test_module_non_charge_illisible_jamais_zero(monkeypatch):
    _vider(monkeypatch)
    c = fh._npu_counters()
    for bloc in ("risk", "embed", "rag"):
        assert "ILLISIBLE" in c[bloc], (bloc, c[bloc])
        assert "calls_total" not in c[bloc]
    # et la lecture n'a rien importe : aucune copie neuve creee
    assert not [n for n in sys.modules if n.rsplit(".", 1)[-1] in _SUFFIXES]


def test_routeur_non_instancie_illisible(monkeypatch):
    _vider(monkeypatch)
    ir = types.ModuleType("intent_router")
    ir._router = None
    monkeypatch.setitem(sys.modules, "intent_router", ir)
    assert "ILLISIBLE" in fh._npu_counters()["embed"]
