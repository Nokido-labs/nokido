# -*- coding: utf-8 -*-
"""NR gain n°6 : un cout en jetons INCONNU (usage absent/illisible) n'alimente
ni cache ni quota comme une mesure. Aucun appel fournisseur reel, base temporaire."""
import sqlite3
import types

import pytest

from nokido_agent.app import forge_agent_proxy as proxy
from nokido_agent.app import forge_provider_quota as quota
from nokido_agent.app import forge_token_monitor as tm


@pytest.fixture()
def base(tmp_path, monkeypatch):
    db = tmp_path / "tu.db"
    monkeypatch.setattr(tm, "DB", db)
    monkeypatch.setattr(quota, "DB", db)
    return db


def _prov():
    return types.SimpleNamespace(name="fournisseur_test", model="m-test")


def _lignes(db):
    c = sqlite3.connect(str(db))
    try:
        return c.execute(
            "SELECT prompt_tokens, completion_tokens, measurement_kind, "
            "cache_read_tokens, cache_write_tokens FROM token_usage"
        ).fetchall()
    finally:
        c.close()


@pytest.mark.parametrize("usage", [
    None,
    {},
    {"prompt": None, "completion": 5, "cache_read": 9, "cache_write": 9},  # illisible
])
def test_usage_absent_ou_illisible_pas_de_cache(base, usage):
    proxy._record_provider_call(_prov(), "bonjour", "salut", "", 1.0, usage=usage)
    (_p, _c, kind, cr, cw), = _lignes(base)
    assert kind == "ESTIMATED"
    assert cr is None and cw is None


def test_quota_separe_estime_et_mesure(base):
    proxy._record_provider_call(_prov(), "bonjour", "salut", "", 1.0, usage=None)
    proxy._record_provider_call(
        _prov(), "x", "y", "", 1.0,
        usage={"prompt": 100, "completion": 50, "cache_read": 7},
    )
    u = quota.usage_this_month("fournisseur_test")
    assert u["tokens_measured"] == 150            # seul l'usage rendu par l'API
    assert u["tokens_estimated"] > 0              # l'estimation est comptee a part
    assert u["tokens_measured"] + u["tokens_estimated"] == u["tokens_total"]


def test_usage_present_comportement_inchange(base):
    proxy._record_provider_call(
        _prov(), "x", "y", "", 1.0,
        usage={"prompt": 100, "completion": 50, "cache_read": 7, "cache_write": 3},
    )
    (p, c, kind, cr, cw), = _lignes(base)
    assert (p, c, kind, cr, cw) == (100, 50, "REPORTED", 7, 3)
    u = quota.usage_this_month("fournisseur_test")
    assert u["tokens_total"] == 150 and u["tokens_measured"] == 150
    assert u["tokens_estimated"] == 0
