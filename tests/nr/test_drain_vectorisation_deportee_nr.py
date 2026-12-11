# -*- coding: utf-8 -*-
"""NR 06/12 (owner « on fera la vectorisation sur kaggle, allège la charge ») : le keeper relancait le drain local
NokidoEmbedTrigger (GPU Compute 96 %, job_0b805caa9296) des que son battement passait 300 s, quoi qu'ait decide
l'owner. Une decision de vectorisation DEPORTEE (fichier de politique) le tient eteint : DISABLED_BY_POLICY, jamais
une panne ; sans decision, la regle de dette d'avant s'applique."""
import json

from nokido_agent.tools import forge_llama_keeper as K


def _monter(tmp_path, monkeypatch, politique=None):
    appels = []
    monkeypatch.setattr(K, "_dette_embed", lambda: 50_000)
    monkeypatch.setattr(K, "_supervisor_claimed", lambda: {8099})
    monkeypatch.setattr(K, "HB_DRAIN", str(tmp_path / "absent.heartbeat"))
    monkeypatch.setattr(K, "MONITOR_ONLY", False)
    p = tmp_path / "vectorisation_deportee.json"
    if politique is not None:
        p.write_text(json.dumps(politique), encoding="utf-8")
    monkeypatch.setattr(K, "POLITIQUE_VECTORISATION", p, raising=False)
    import nokido_agent.tools.forge_ensure_service as E
    monkeypatch.setattr(E, "ensure", lambda nom, acte: appels.append((nom, acte)) or {"success": True})
    return appels


def test_decision_owner_deportee_tient_le_drain_eteint(tmp_path, monkeypatch):
    appels = _monter(tmp_path, monkeypatch, {"vers": "kaggle", "par": "owner", "ts": "2026-12-06T06:50:00"})
    out = K._drain_on_demand(10.0)
    assert appels == [], appels
    assert any("DISABLED_BY_POLICY" in x for x in out), out


def test_decision_deportee_arrete_un_drain_vivant(tmp_path, monkeypatch):
    # sous decision owner, un drain qui bat encore est ARRETE (sinon la decision ne vaut que pour l'avenir)
    appels = _monter(tmp_path, monkeypatch, {"vers": "kaggle", "par": "owner"})
    hb = tmp_path / "vivant.heartbeat"
    hb.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(K, "HB_DRAIN", str(hb))
    monkeypatch.setattr(K, "_DRAIN_ARRET_TS", 0.0)
    out = K._drain_on_demand(10.0)
    assert appels == [("NokidoEmbedTrigger", "stopped")], appels
    assert any("DISABLED_BY_POLICY" in x for x in out), out


def test_sans_decision_la_dette_rallume_le_drain(tmp_path, monkeypatch):
    appels = _monter(tmp_path, monkeypatch)
    K._drain_on_demand(10.0)
    assert appels == [("NokidoEmbedTrigger", "running")], appels


def test_politique_illisible_dite_et_drain_retenu(tmp_path, monkeypatch):
    # illisible = UNKNOWN : on ne rallume pas un drain que l'owner a peut-etre coupe, et on le DIT
    appels = _monter(tmp_path, monkeypatch)
    K.POLITIQUE_VECTORISATION.write_text("{pas du json", encoding="utf-8")
    out = K._drain_on_demand(10.0)
    assert appels == [] and any("ILLISIBLE" in x for x in out), out
