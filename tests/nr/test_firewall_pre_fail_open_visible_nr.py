"""NR 16/12 (revue B90-1 d012eb75a) : un envoi cloud SANS garde pre_flight ne passe plus en silence.

`_firewall_pre` est fail-open : si le firewall leve (ou est absent), le message part tel quel au cloud ;
jusqu'ici la trace n'etait qu'en DEBUG (invisible). Etape « mesurer » avant d'armer le fail-closed
(doctrine owner 15/12 : jamais en mode degrade de securite) : chaque passage en clair est un WARNING
etiquete FIREWALL_FAIL_OPEN, comptable dans les journaux.
"""
from __future__ import annotations

import logging
import types

from nokido_agent.app import forge_agent_proxy as ap
from nokido_agent.app import forge_semantic_firewall as sf


# B90-1 arme (16/12) : mesure job_2f5643d4b70c = 0 FIREWALL_FAIL_OPEN dans hub.log* (14/12 19 h 43 -> 16/12 22 h) ;
# le garde qui plante REFUSE desormais l'envoi cloud (fail-closed), trace FIREWALL_FAIL_CLOSED.
def test_exception_du_firewall_refuse_l_envoi_cloud(monkeypatch, caplog):
    def _casse():
        raise RuntimeError("firewall en panne")

    monkeypatch.setattr(sf, "get_firewall", _casse)
    monkeypatch.setenv("FORGE_AGENTPROXY_FIREWALL", "1")
    prov = types.SimpleNamespace(name="faux_cloud", cost_tier=1)
    with caplog.at_level(logging.WARNING):
        bloque, msg, fw_map = ap._firewall_pre(prov, "bonjour", "")
    assert bloque and "FIREWALL" in bloque and "faux_cloud" in bloque
    assert fw_map is None
    assert any("FIREWALL_FAIL_CLOSED" in r.getMessage() and r.levelno >= logging.WARNING
               for r in caplog.records)


def test_import_impossible_du_firewall_refuse_aussi(monkeypatch):
    import builtins

    vrai_import = builtins.__import__

    def _import(nom, *a, **k):
        if nom.endswith("forge_semantic_firewall"):
            raise ImportError("module absent")
        return vrai_import(nom, *a, **k)

    monkeypatch.setattr(builtins, "__import__", _import)
    monkeypatch.setenv("FORGE_AGENTPROXY_FIREWALL", "1")
    prov = types.SimpleNamespace(name="faux_cloud", cost_tier=1)
    bloque, _, _ = ap._firewall_pre(prov, "bonjour", "")
    assert bloque and "FIREWALL" in bloque


def test_fournisseur_local_jamais_bloque_par_la_panne(monkeypatch):
    def _casse():
        raise RuntimeError("firewall en panne")

    monkeypatch.setattr(sf, "get_firewall", _casse)
    prov = types.SimpleNamespace(name="local", cost_tier=0)
    bloque, msg, _ = ap._firewall_pre(prov, "bonjour", "")
    assert bloque is None and msg == "bonjour"


def test_firewall_sain_ne_crie_pas(monkeypatch, caplog):
    ok = types.SimpleNamespace(ok=True, injection=False, dlp_triggered=False, safe_task=None)
    monkeypatch.setattr(sf, "get_firewall",
                        lambda: types.SimpleNamespace(pre_flight=lambda *a, **k: ok))
    prov = types.SimpleNamespace(name="faux_cloud", cost_tier=1)
    with caplog.at_level(logging.WARNING):
        ap._firewall_pre(prov, "bonjour", "")
    assert not any("FIREWALL_FAIL_OPEN" in r.getMessage() for r in caplog.records)
