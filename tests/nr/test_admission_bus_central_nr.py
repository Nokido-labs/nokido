"""NR BUS-C01 (matrice bus §8quater ; conception docs/gouvernance/CONCEPTION_BUS_C01_ADMISSION_2026-12-16.md) --
admission UNIQUE d'un evenement de surface au journal du corps (racine dorsale).

`producer` = identite PROUVEE fournie par le transport (jamais un champ du message) ; champs reserves refuses ;
`epistemic` fixe par l'admission (HYPOTHESIS pour une surface LLM) ; bloquante d'emblee, jamais d'ACK sans `seq`.
Canaux sans support reel aujourd'hui (STATE, CONTROL, TELEMETRY) : refus DIT, jamais un faux ACK.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_critical_events as fce  # noqa: E402

AGY = {"nom": "ANTIGRAVITY", "ring": 2, "llm": True}
HUB = {"nom": "hub", "ring": 0, "llm": False}


@pytest.fixture(autouse=True)
def base(tmp_path, monkeypatch):
    monkeypatch.setattr(fce, "DB_PATH", tmp_path / "critical_events.db")
    monkeypatch.setattr(fce, "_INITIALIZED", False)


def _env(**k):
    e = {"kind": "CLAIM", "channel": "EVENTS", "payload": {"texte": "x"}}
    e.update(k)
    return e


def test_p1_p2_surface_identifiee_ack_seq_croissant_producer_prouve():
    a = fce.admettre(_env(), AGY)
    b = fce.admettre(_env(kind="NEED_GROUND"), AGY)
    assert a["ack"] is True and b["ack"] is True and b["seq"] > a["seq"] > 0
    (ev,) = fce.lire_journal(apres_seq=a["seq"] - 1, limit=1)
    assert ev["producer"] == "ANTIGRAVITY" and ev["epistemic"] == "HYPOTHESIS"


def test_surface_non_llm_observation():
    r = fce.admettre(_env(kind="GROUND_RESULT"), HUB)
    (ev,) = fce.lire_journal(apres_seq=r["seq"] - 1, limit=1)
    assert ev["epistemic"] == "OBSERVATION"


@pytest.mark.parametrize("champ", ["producer", "seq", "event_id", "ts", "epistemic", "source", "source_seq"])
def test_n1_n7_champ_reserve_refuse_rien_en_base(champ):
    r = fce.admettre(_env(**{champ: "owner"}), AGY)
    assert r == {"ack": False, "code": "BUS_ERR_CHAMP_INTERDIT", "motif": champ}
    assert fce.lire_journal() == []


@pytest.mark.parametrize("ident", [None, {}, {"nom": ""}, {"nom": "X"}, {"nom": "X", "ring": "2"}])
def test_n2_identite_non_prouvee(ident):
    assert fce.admettre(_env(), ident)["code"] == "BUS_ERR_IDENTITE"


def test_n4_kind_fiable_en_telemetry_refuse_avant_tout():
    assert fce.admettre(_env(channel="TELEMETRY", kind="GROUND_RESULT"), AGY)["code"] == "BUS_ERR_KIND_FIABLE_TELEMETRY"


@pytest.mark.parametrize("canal", ["CONTROL", "TELEMETRY"])  # STATE raccorde (BUS-T10, test_magasin_state_nr)
def test_canaux_sans_support_refus_dit(canal):
    r = fce.admettre(_env(channel=canal, kind="CHARGE_CPU"), HUB)
    assert r["ack"] is False and r["code"] == "BUS_ERR_CANAL_NON_RACCORDE"


@pytest.mark.parametrize("env,code", [
    ({"channel": "EVENTS", "payload": {}}, "BUS_ERR_SCHEMA"),               # kind absent
    (_env(kind=""), "BUS_ERR_SCHEMA"),
    (_env(payload="texte"), "BUS_ERR_SCHEMA"),                              # payload non objet
    (_env(inconnu=1), "BUS_ERR_SCHEMA"),                                     # champ inconnu
    (_env(channel="RADIO"), "BUS_ERR_CANAL"),
    ("pas une enveloppe", "BUS_ERR_SCHEMA"),
])
def test_n5_schema_et_canal(env, code):
    assert fce.admettre(env, AGY)["code"] == code


def test_n3_ring_insuffisant():
    faible = {"nom": "edge", "ring": 9, "llm": False}
    assert fce.admettre(_env(), faible)["code"] == "BUS_ERR_RING"


def test_n6_ecriture_perdue_jamais_ack(monkeypatch):
    monkeypatch.setattr(fce, "journaliser", lambda *a, **k: 0)
    assert fce.admettre(_env(), AGY) == {"ack": False, "code": "BUS_ERR_JOURNAL", "motif": "ecriture du journal perdue"}


def test_depuis_hub_identite_du_dispatch_et_relecture_par_seq():
    import json
    a = json.loads(fce.admettre_depuis_hub({"action": "publish", "channel": "EVENTS", "kind": "CLAIM"}, "OPENCODE_GLM", 3))
    b = json.loads(fce.admettre_depuis_hub({"action": "publish", "channel": "EVENTS", "kind": "NEED_GROUND",
                                            "payload": {"q": 1}}, "OPENCODE_GLM", 3))
    assert a["ack"] and b["seq"] > a["seq"]
    h = json.loads(fce.historique_depuis_hub({"channel": "EVENTS", "apres_seq": a["seq"]}))
    assert [(e["kind"], e["producer"], e["epistemic"]) for e in h["evenements"]] == [
        ("NEED_GROUND", "OPENCODE_GLM", "HYPOTHESIS")]
    assert json.loads(fce.admettre_depuis_hub({"channel": "EVENTS", "kind": "CLAIM"}, "X", None))["code"] == \
        "BUS_ERR_IDENTITE"
    assert json.loads(fce.admettre_depuis_hub({"channel": "EVENTS", "kind": "CLAIM"}, "X", True))["code"] == \
        "BUS_ERR_IDENTITE"
    assert json.loads(fce.historique_depuis_hub({"channel": "CONTROL"}))["etat"] == "NON_RACCORDE"
    assert json.loads(fce.historique_depuis_hub({"channel": "STATE"}))["canal"] == "STATE"  # snapshot (BUS-T10)
    assert json.loads(fce.historique_depuis_hub({"channel": "EVENTS", "apres_seq": "x"}))["etat"] == "ILLISIBLE"


def test_bus_c04_le_bus_ne_decide_jamais(monkeypatch):
    """BUS-C04 : admettre CONDUIT, il ne decide rien -- ni incident, ni amygdale, ni tache, ni ordre : une seule
    ecriture, la ligne du journal. Ce qu'un evenement doit declencher appartient a ses recepteurs."""
    appels = []
    monkeypatch.setattr(fce, "persist", lambda *a, **k: appels.append("persist") or 0)
    monkeypatch.setattr(fce, "_voie_haute_amygdale", lambda *a, **k: appels.append("amygdale"), raising=False)
    r = fce.admettre(_env(kind="DECISION", payload={"ordre": "restart"}), AGY)
    assert r["ack"] is True and appels == []
    with fce._conn() as c:
        assert c.execute("SELECT COUNT(*) FROM forge_critical_events").fetchone()[0] == 0
    assert [e["kind"] for e in fce.lire_journal()] == ["DECISION"]


def test_n8_bloquante_quel_que_soit_le_mode_m2m(monkeypatch):
    monkeypatch.setenv("LAFORGE_M2M_MODE", "warn")
    assert fce.admettre(_env(producer="x"), AGY)["ack"] is False
