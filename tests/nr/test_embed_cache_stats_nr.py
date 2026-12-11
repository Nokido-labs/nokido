"""NR embed_cache_stats : compteurs de demande des embeddings de requete (IntentRouter._embed).

Invariant : stats()["embed"]["hit"] + ["miss"] == nombre d'appels a _embed.
"""
import asyncio
import sqlite3
import sys
import types

import pytest

from app.services.intent_router import IntentRouter


class _FakeNpu:
    available = True

    def embed_batch(self, texts):
        return [[0.1, 0.2, 0.3] for _ in texts]


@pytest.fixture
def router(tmp_path, monkeypatch):
    db = tmp_path / "t.db"
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE agent_tasks (id INTEGER, plan TEXT, forge_verdict TEXT, status TEXT,"
        " intent_embedding BLOB, intent_hash TEXT, replay_count INTEGER DEFAULT 0,"
        " title TEXT, description TEXT)"
    )
    conn.commit()
    conn.close()
    mod = types.ModuleType("nokido_agent.app.forge_npu_embedder")
    mod.get_npu_embedder = lambda: _FakeNpu()
    for name in ("nokido_agent", "nokido_agent.app"):
        if name not in sys.modules:
            monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_npu_embedder", mod)
    return IntentRouter(db_path=db)


def test_hit_plus_miss_egale_appels(router):
    async def go():
        for t in ("a", "b", "a", "a", "c"):
            await router._embed(t)

    asyncio.run(go())
    e = router.stats()["embed"]
    assert e["miss"] == 3 and e["hit"] == 2
    assert e["hit"] + e["miss"] == e["calls_total"] == 5


def test_backend_et_latence(router):
    asyncio.run(router._embed("x"))
    e = router.stats()["embed"]
    # « env_npu », jamais « npu » : embedder de l'env NPU != execution prouvee sur le NPU (repli CPU du 21/11).
    assert e["backend_last"] == "env_npu"
    assert e["backend_counts"]["env_npu"] == 1 and "npu" not in e["backend_counts"]
    assert e["latency_ms_total"] >= 0.0
    asyncio.run(router._embed("x"))
    assert router.stats()["embed"]["backend_counts"]["env_npu"] == 1  # hit ne compte pas de backend
