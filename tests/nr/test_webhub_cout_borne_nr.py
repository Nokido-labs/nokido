# NR -- cout borne du web hub (2026-11).
# Preuves : (a) _rag_db_stats ne touche pas sqlite3 ; (b) cache 3s sur status ;
# (c) expiration du cache relance une sonde.
import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import app.web_hub.wired_routes as wr  # noqa: E402
import app.web_hub.app as appmod  # noqa: E402


def test_rag_db_stats_no_sqlite(monkeypatch):
    import sqlite3

    def boom(*a, **k):
        raise RuntimeError("sqlite3.connect interdit en ligne")

    monkeypatch.setattr(sqlite3, "connect", boom)
    if hasattr(wr, "sqlite3"):
        monkeypatch.setattr(wr.sqlite3, "connect", boom, raising=False)

    res = wr._rag_db_stats()
    assert isinstance(res, dict)
    for k in ("total", "no_embedding", "tiktoken_ok", "domains", "motif"):
        assert k in res, f"cle manquante: {k}"
    assert res["total"] is None
    assert res["no_embedding"] is None
    assert res["domains"] == []
    assert res["motif"] == "non mesure en ligne (balayage interdit)"


def test_status_cache_borne(monkeypatch):
    calls = {"n": 0}

    class FakeResp:
        status_code = 200

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return None

        async def get(self, url, *a, **k):
            calls["n"] += 1
            return FakeResp()

    monkeypatch.setattr(appmod.httpx, "AsyncClient", FakeClient)

    # Reset cache module-level.
    appmod._STATUS_CACHE["mono"] = None
    appmod._STATUS_CACHE["wall"] = None
    appmod._STATUS_CACHE["value"] = None

    t = {"v": 1000.0}

    def _mono():
        return t["v"]

    def _wall():
        return t["v"]

    monkeypatch.setattr(appmod.time, "monotonic", _mono)
    monkeypatch.setattr(appmod.time, "time", _wall)

    r1 = asyncio.run(appmod.status())
    after_first = calls["n"]
    r2 = asyncio.run(appmod.status())
    after_second = calls["n"]

    assert isinstance(r1, dict) and isinstance(r2, dict)
    assert after_second == after_first, "deux appels rapproches ne doivent sonder qu'une fois"
    assert r1 == r2, "meme forme de reponse"

    # Expiration de l'horloge substituee -> nouvelle sonde.
    t["v"] += 10.0
    before_third = calls["n"]
    r3 = asyncio.run(appmod.status())
    after_third = calls["n"]
    assert after_third > before_third, "apres expiration, une nouvelle sonde doit partir"
    assert isinstance(r3, dict)