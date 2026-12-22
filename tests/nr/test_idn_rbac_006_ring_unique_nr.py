# -*- coding: utf-8 -*-
"""NR IDN-RBAC-006 (matrice identite), choix owner 15/12 « geler l'effectif actuel » puis « derogation, observation d'abord ».

Valeur unique par outil = la plus restrictive appliquee aujourd'hui : min(forge_mcp_rbac._TOOL_REQUIRED_RING,
registre._get_ring_needed). Elle est ecrite dans forge_mcp_rbac (_RING_GELE_IDN_RBAC_006). En observation le verdict de
check_tool_capability est INCHANGE et chaque refus que la valeur gelee aurait produit est journalise ; arme
(NOKIDO_IDN_RBAC_006_ARME), le ring requis devient min(actuel, gele). Mesure avant ecriture : 96/96 outils egaux entre la
table d'AGY (f2f175d6b) et le code vivant, job_a139132e14f3.
"""
import logging

import pytest

from nokido_agent.app import forge_mcp_rbac as rbac

LOGGER = "nokido_agent.app.forge_mcp_rbac"


def _un_outil_plus_restrictif():
    for outil, gele in rbac._RING_GELE_IDN_RBAC_006.items():
        if gele < rbac._TOOL_REQUIRED_RING[outil]:
            return outil, gele, rbac._TOOL_REQUIRED_RING[outil]
    pytest.skip("aucun outil ou le gel est plus restrictif que forge_mcp_rbac")


def test_gele_couvre_tout_rbac_et_n_ouvre_jamais():
    assert set(rbac._RING_GELE_IDN_RBAC_006) == set(rbac._TOOL_REQUIRED_RING)
    for outil, gele in rbac._RING_GELE_IDN_RBAC_006.items():
        assert gele <= rbac._TOOL_REQUIRED_RING[outil], f"{outil} : le gel ouvrirait l'acces"


def test_gele_egal_a_l_effectif_vivant():
    from nokido_agent.app.forge_mcp_registry import get_registry

    reg = get_registry()
    # Le vivant se lit dans la base du registre (forge_tools.min_ring). Illisible depuis ce compte (bac de la CI, CI
    # 681179b23 du 20/12) -> `_get_ring_needed` rend son REPLI code en dur : comparer le gel a ce repli fabriquait
    # 18 « derives ». Valeur vivante INCONNUE != derive : on s'abstient, et on le dit.
    import sqlite3
    try:
        from nokido_agent.app.forge_db_path import authority_path, authority_switch_actif
        _src = authority_path() if authority_switch_actif() else str(reg.db_path)
        with sqlite3.connect("file:%s?mode=ro" % _src, uri=True, timeout=3) as _c:
            _c.execute("SELECT min_ring, is_active FROM forge_tools LIMIT 1").fetchone()
    except Exception as exc:  # noqa: BLE001 - toute illisibilite = vivant inconnu
        pytest.skip("bareme du registre illisible depuis ce compte (%s) : valeur vivante INCONNUE" % type(exc).__name__)
    ecarts = {o: (g, min(rbac._TOOL_REQUIRED_RING[o], int(reg._get_ring_needed(o, {}))))
              for o, g in rbac._RING_GELE_IDN_RBAC_006.items()
              if g != min(rbac._TOOL_REQUIRED_RING[o], int(reg._get_ring_needed(o, {})))}
    assert not ecarts, f"la valeur gelee a derive du vivant : {ecarts}"


def test_observation_verdict_inchange_et_journal(monkeypatch, caplog):
    monkeypatch.delenv("NOKIDO_IDN_RBAC_006_ARME", raising=False)
    outil, gele, actuel = _un_outil_plus_restrictif()
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        ok, _ = rbac.check_tool_capability(outil, "NR", actuel)
    assert ok is True
    assert any("[IDN-RBAC-006 observation] aurait refuse" in r.getMessage() for r in caplog.records)


def test_arme_applique_le_plus_restrictif(monkeypatch):
    monkeypatch.setenv("NOKIDO_IDN_RBAC_006_ARME", "1")
    outil, gele, actuel = _un_outil_plus_restrictif()
    assert rbac.check_tool_capability(outil, "NR", actuel)[0] is False
    assert rbac.check_tool_capability(outil, "NR", gele)[0] is True


def test_arme_n_ouvre_rien(monkeypatch):
    monkeypatch.setenv("NOKIDO_IDN_RBAC_006_ARME", "1")
    for outil, actuel in rbac._TOOL_REQUIRED_RING.items():
        assert rbac.check_tool_capability(outil, "NR", actuel + 1)[0] is False or not rbac._ENFORCE


def test_outil_absent_reste_refuse(monkeypatch):
    monkeypatch.setenv("NOKIDO_IDN_RBAC_006_ARME", "1")
    assert rbac.check_tool_capability("outil_absent_idn_rbac_006", "NR", 0)[0] is False
