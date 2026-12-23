"""NR BUS-T10 (matrice bus ; conception docs/gouvernance/CONCEPTION_BUS_T10_MAGASIN_STATE_2026-12-16.md) -- canal
STATE raccorde : magasin a derniere valeur `etat_corps` dans le journal du corps, cle (organe prouve, kind).

R1 derniere valeur ; R2 version par cle, ancienne ou egale rejetee ; R3 snapshot + seq puis deltas EVENTS ;
R4 age porte, STALE jamais DEAD ; R5 jamais une cloture ; R6 changement -> STATE_CHANGED sur EVENTS ;
R7 battement != etat.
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

ORG = {"nom": "forge_resource_manager", "ring": 3, "llm": False}
AGY = {"nom": "ANTIGRAVITY", "ring": 3, "llm": True}


@pytest.fixture(autouse=True)
def base(tmp_path, monkeypatch):
    monkeypatch.setattr(fce, "DB_PATH", tmp_path / "critical_events.db")
    monkeypatch.setattr(fce, "_INITIALIZED", False)


def _st(kind="RAM_LIBRE", ver=1, **payload):
    return {"kind": kind, "channel": "STATE", "ver": ver, "payload": payload or {"go": 4.2}}


def _snap():
    return {(e["organe"], e["nom"]): e for e in fce.etat_snapshot()["etats"]}


def test_r1_r2_derniere_valeur_et_version(monkeypatch):
    assert fce.admettre(_st(ver=1, go=4.2), ORG)["ack"] is True
    assert fce.admettre(_st(ver=2, go=3.1), ORG)["ack"] is True
    s = _snap()
    assert len(s) == 1 and s[("forge_resource_manager", "RAM_LIBRE")]["payload"] == {"go": 3.1}
    for v in (1, 2):
        r = fce.admettre(_st(ver=v, go=9.9), ORG)
        assert r["ack"] is False and r["code"] == "BUS_ERR_STATE_VERSION_ANCIENNE"
    assert _snap()[("forge_resource_manager", "RAM_LIBRE")]["payload"] == {"go": 3.1}


@pytest.mark.parametrize("ver", [None, "2", 1.5, True, 0])
def test_r2_version_invalide(ver):
    env = _st()
    if ver is None:
        env.pop("ver")
    else:
        env["ver"] = ver
    assert fce.admettre(env, ORG)["code"] == "BUS_ERR_SCHEMA"


def test_cle_sous_l_organe_prouve():
    fce.admettre(_st(ver=1), ORG)
    fce.admettre(_st(ver=1), AGY)  # meme kind, autre organe : autre cle, pas une ecrasement
    assert set(_snap()) == {("forge_resource_manager", "RAM_LIBRE"), ("ANTIGRAVITY", "RAM_LIBRE")}
    assert _snap()[("ANTIGRAVITY", "RAM_LIBRE")]["epistemic"] == "HYPOTHESIS"


def test_r3_snapshot_puis_deltas():
    fce.admettre(_st(ver=1, go=4.0), ORG)
    snap = fce.etat_snapshot()
    fce.admettre(_st(ver=2, go=2.0), ORG)
    deltas = fce.lire_journal(apres_seq=snap["seq"], kind="STATE_CHANGED")
    assert [(d["producer"], d["payload"]["nom"], d["payload"]["ver"]) for d in deltas] == [
        ("forge_resource_manager", "RAM_LIBRE", 2)]


def test_r4_age_stale_jamais_dead(monkeypatch):
    fce.admettre(_st(ver=1), ORG)
    e = fce.etat_snapshot(stale_s=0.0)["etats"][0]
    assert e["fraicheur"] == "STALE" and e["age_s"] >= 0 and e["payload"] == {"go": 4.2}
    assert "DEAD" not in str(fce.etat_snapshot(stale_s=0.0))
    assert fce.etat_snapshot(stale_s=3600)["etats"][0]["fraicheur"] == "FRAIS"


def test_r5_r7_kinds_interdits_sur_state():
    assert fce.admettre(_st(kind="DECISION"), ORG)["code"] == "BUS_ERR_STATE_KIND"
    assert fce.admettre(_st(kind="heartbeat"), ORG)["code"] == "BUS_ERR_STATE_KIND"
    assert fce.etat_snapshot()["etats"] == []


def test_r6_changement_emis_identique_et_rejet_muets():
    fce.admettre(_st(ver=1, go=4.0), ORG)
    fce.admettre(_st(ver=2, go=4.0), ORG)   # meme valeur : version acceptee, aucun evenement
    fce.admettre(_st(ver=1, go=7.0), ORG)   # rejetee : aucun evenement
    fce.admettre(_st(ver=3, go=5.0), ORG)
    assert [d["payload"]["ver"] for d in fce.lire_journal(kind="STATE_CHANGED")] == [1, 3]


def test_retention_cles_froides_seulement_et_dite(monkeypatch):
    """Garde firehose : etat_corps est bornee par cle, mais les cles proliferent. Une cle muette depuis plus de
    `jours` est retiree (comme les noeuds froids de `edges`), la purge est DITE au journal, une cle vive reste."""
    import types
    from nokido_agent.app import forge_critical_events as nce
    from nokido_agent.app import forge_glymphatic_gc as gc
    from tools import forge_log_retention as flr

    fce.admettre(_st(kind="VIEILLE", ver=1), ORG)
    fce.admettre(_st(kind="VIVE", ver=1), ORG)
    with fce._conn() as c:
        c.execute("UPDATE etat_corps SET ts_unix = 0 WHERE nom = 'VIEILLE'")

    appels_gc = []
    monkeypatch.setattr(nce, "DB_PATH", fce.DB_PATH)
    monkeypatch.setattr(nce, "_INITIALIZED", False)
    monkeypatch.setattr(nce, "backup", lambda: {"ok": True})
    monkeypatch.setattr(nce, "rotate_backups", lambda keep_last=7: 0)
    monkeypatch.setattr(nce, "purge_older_than", lambda days=7: 0)
    monkeypatch.setattr(nce, "purger_alertes", lambda jours=30: 0)
    monkeypatch.setattr(nce, "purger_journal", lambda jours=90: 0)
    orig_purger = nce.purger_etats
    monkeypatch.setattr(nce, "purger_etats", lambda jours=90: (appels_gc.append(jours), orig_purger(jours=jours))[1])
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_hormones", types.SimpleNamespace(cleanup=lambda: 0))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_ast_index", types.SimpleNamespace(get_index=lambda **_k: None))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_audit_log", types.SimpleNamespace(purge_older_than=lambda **_k: 0))

    assert gc.run_gc(vacuum=False, rotate=False, caches=True, hormone=False)["ok"] is True
    assert appels_gc == [90]
    assert [e["nom"] for e in fce.etat_snapshot()["etats"]] == ["VIVE"]
    (ev,) = fce.lire_journal(kind="STATE_PURGE")
    assert ev["payload"]["n"] == 1
    assert fce.purger_etats(jours=90) == 0 and len(fce.lire_journal(kind="STATE_PURGE")) == 1
    assert "etat_corps" in flr.PURGEES_AILLEURS


def test_ver_refuse_hors_state():
    assert fce.admettre({"kind": "CLAIM", "channel": "EVENTS", "ver": 1, "payload": {}}, ORG)["code"] == "BUS_ERR_SCHEMA"


def test_ring_et_champ_interdit_toujours_gardes():
    assert fce.admettre(_st(), {"nom": "edge", "ring": 4, "llm": False})["code"] == "BUS_ERR_RING"
    env = _st()
    env["producer"] = "owner"
    assert fce.admettre(env, ORG)["code"] == "BUS_ERR_CHAMP_INTERDIT"
