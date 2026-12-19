"""NR lot L4 : BUS-E01 (producer = noeud, jeton), BUS-E02 (cloture edge refusee), BUS-E04 (budget). Sans reseau ni base."""
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app import forge_critical_events as fce  # noqa: E402

JETON = "jeton-edge-1"
REG = {"edge1": {"sha256": hashlib.sha256(JETON.encode()).hexdigest(), "ring": 3}}


def _capture(monkeypatch):
    vus = []

    def faux(env, ident):
        vus.append((env, ident))
        return {"ack": True, "seq": 1}
    monkeypatch.setattr(fce, "admettre", faux)
    return vus


def test_e01_producer_est_le_noeud(monkeypatch):
    vus = _capture(monkeypatch)
    ev = {"kind": "METRIC", "channel": "EVENTS", "payload": {"a": 1}, "producer": "usurpe"}
    ev.pop("producer")
    r = fce.admettre_edge(fce.trame_ndjson(ev), JETON, REG)
    assert r == {"ack": True, "seq": 1}
    assert vus[0][1] == {"nom": "edge1", "ring": 3, "llm": False}


def test_e01_jeton_invalide_refuse(monkeypatch):
    vus = _capture(monkeypatch)
    r = fce.admettre_edge(fce.trame_ndjson({"kind": "METRIC"}), "mauvais", REG)
    assert r["ack"] is False and r["code"] == "BUS_ERR_IDENTITE" and not vus
    assert fce.admettre_edge(b"{}", None, REG)["code"] == "BUS_ERR_IDENTITE"


def test_e01_trame_illisible_refusee(monkeypatch):
    _capture(monkeypatch)
    assert fce.admettre_edge(b"pas du json", JETON, REG)["code"] == "BUS_ERR_SCHEMA"


def test_e02_cloture_edge_refusee(monkeypatch):
    vus = _capture(monkeypatch)
    ev = {"kind": "TACHE_TRANSITION", "channel": "EVENTS", "payload": {"etat": "done"}}
    r = fce.admettre_edge(fce.trame_ndjson(ev), JETON, REG)
    assert r["ack"] is False and r["code"] == "BUS_ERR_CLOTURE_EDGE" and not vus


def test_e02_kind_non_hachable_ne_leve_jamais(monkeypatch):
    # Relecture Claude : `kind in frozenset` levait TypeError sur une liste ; le contrat dit « ne leve jamais ».
    # Vrai `admettre` (pas de capture) : le refus vient de son schema, sans exception.
    ev = {"kind": ["TACHE_TRANSITION"], "channel": "EVENTS", "payload": {}}
    r = fce.admettre_edge(fce.trame_ndjson(ev), JETON, REG)
    assert r["ack"] is False and r["code"] == "BUS_ERR_SCHEMA"


def test_e02_non_cloture_passe(monkeypatch):
    vus = _capture(monkeypatch)
    ev = {"kind": "CLAIM", "channel": "EVENTS", "payload": {}}
    assert fce.admettre_edge(fce.trame_ndjson(ev), JETON, REG)["ack"] is True and vus


def test_e04_budget_positif_negatif():
    ok = {"rss_octets": 100, "disque_octets": 100, "modele_lourd": False}
    assert fce.budget_edge(ok) == {"ok": True, "depassements": []}
    assert not fce.budget_edge(dict(ok, rss_octets=10 ** 12))["ok"]
    assert not fce.budget_edge(dict(ok, modele_lourd=True))["ok"]
    assert not fce.budget_edge({})["ok"]
