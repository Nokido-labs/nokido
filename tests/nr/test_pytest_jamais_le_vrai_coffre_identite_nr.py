"""NR 08/12 -- COF-1 etendu : le coffre FACTICE de la session pytest couvre aussi les 6 noms reserves EN TRANSITION.

Remede « secrets reserves lisibles par le bac » (owner : mesurer puis fermer + rotation ; go 08/12). Mesure
job_6fe551aaa0e1 : 29 537 lectures d'identite par le bac, en tete forge_auth_tokens et nokido_hub importes par les
tests. COF-1 (conftest `_armer_coffre_factice`, choix owner 30/10) ne simulait que FORGE_TOKEN_* : les 6 noms de
RESERVES_EN_TRANSITION (maitre admin, superviseur, JWT, pont prive, MCP dev) partaient au VRAI coffre machine.
1re tentative (fermeture globale dans get_secret sous pytest) RETIREE : doublon de COF-1, 25 tests du coffre casses
(job_87e43b925ad8). Assertions booleennes : aucune valeur, meme factice, n'est affichee.
"""
from __future__ import annotations

import importlib
import json
import os
from pathlib import Path

FS = importlib.import_module("nokido_agent.app.forge_secrets")
SIX = sorted(FS.RESERVES_EN_TRANSITION) or ["FORGE_MCP_TOKEN", "LAFORGE_ADMIN_TOKEN", "LAFORGE_JWT_SECRET",
                                             "LAFORGE_PRIV_BRIDGE_HMAC", "LAFORGE_SUPERVISOR_TOKEN", "MCP_DEV_SECRET"]


def _factice():
    d = os.environ.get("NOKIDO_COFFRE_TEST_DIR")
    assert d, "aucun coffre de test pose : un pytest lirait le VRAI coffre"
    return json.loads((Path(d) / "coffre_test.json").read_text(encoding="utf-8"))


def test_le_factice_couvre_les_noms_reserves_en_transition():
    data = _factice()
    manquants = [n for n in SIX if n not in data]
    assert not manquants, "noms reserves servis par le VRAI coffre sous pytest : %s" % manquants


def test_get_secret_sert_le_factice_pour_un_nom_reserve():
    data = _factice()
    servis = [n for n in SIX if n in data and FS._coffre_test(n) == data[n]]
    assert servis == [n for n in SIX if n in data] and servis, "le coffre de test ne sert pas les noms reserves"
