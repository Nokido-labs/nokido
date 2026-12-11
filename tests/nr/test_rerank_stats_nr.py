"""NR rerank_stats : compteurs de demande du reranker servi (RAGEngine._rerank, sans instancier RAGEngine)."""
import sys
import types
import urllib.request

import pytest

from app.forge_rag_engine import RAGEngine


@pytest.fixture(autouse=True)
def _isole(monkeypatch):
    def boom(*a, **k):
        raise OSError("down")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    monkeypatch.delenv("COHERE_API_KEY", raising=False)
    mod = types.ModuleType("nokido_agent.app.forge_embed_router")
    mod.declare_wanted = lambda *a, **k: False
    sec = types.ModuleType("nokido_agent.app.forge_secrets")
    sec.get_secret = lambda *_: None
    for name in ("nokido_agent", "nokido_agent.app"):
        if name not in sys.modules:
            monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_embed_router", mod)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_secrets", sec)
    RAGEngine.rerank_stats_reset()


def test_repli_lexical_compte():
    docs = [{"content": "chat noir", "score": 0.1}, {"content": "chien", "score": 0.2}]
    RAGEngine._rerank("chat noir", docs, top_n=1)
    RAGEngine._rerank("chien", [dict(d) for d in docs], top_n=1)
    s = RAGEngine.rerank_stats()
    assert s["calls_total"] == 2
    assert s["backend_counts"]["lexical"] == 2
    assert s["backend_last"] == "lexical"
    assert s["latency_ms_total"] >= 0.0
