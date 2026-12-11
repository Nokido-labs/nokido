"""NR 23/11 (owner : « des ring illisible s'affichent dans postal ») — /api/agents sert le ring du REGISTRE.

Chemin reel : la route `agents()` de wired_routes, avec un registre factice (pas le vrai fichier).
Connu -> sa valeur (nom ou alias) ; inconnu -> ILLISIBLE ; topic non-agent (M2M/REASONING/POSTAL) -> « — ».
Le JS de postal.html (de/a/sujet, ring_registre) se prouve par capture de la page, pas ici."""
from __future__ import annotations

import asyncio
import json

from nokido_agent.app import forge_network_logger as fnl
from nokido_agent.app.web_hub import wired_routes


def _registre(tmp_path, monkeypatch):
    f = tmp_path / "agent_identities.json"
    f.write_text(json.dumps({"agents": {
        "ANTIGRAVITY": {"ring": 1, "aliases": ["agy"]},
        "OAUTH_NKC_MAMMOUTH_HEADLESS_1": {"ring": 1},
        "COPILOT": {"ring": 3},
    }}), encoding="utf-8")
    monkeypatch.setattr(fnl, "_REGISTRE_IDENTITES", f)
    fnl._RINGS.clear()


def test_ring_agent_connu_inconnu_topic(tmp_path, monkeypatch):
    _registre(tmp_path, monkeypatch)
    assert fnl.ring_agent("antigravity") == "1"
    assert fnl.ring_agent("AGY") == "1"
    assert fnl.ring_agent("oauth_nkc_mammouth_headless_1") == "1"
    assert fnl.ring_agent("INCONNU_X") == "ILLISIBLE"
    for topic in ("M2M", "REASONING", "POSTAL", "m2m"):
        assert fnl.ring_agent(topic) == "—"


def test_route_api_agents_sert_ring_registre(tmp_path, monkeypatch):
    _registre(tmp_path, monkeypatch)

    async def _faux_call(tool, arguments=None, timeout=120.0):
        return {"result": {"content": [{"type": "text", "text": json.dumps({"providers": []})}]}}

    monkeypatch.setattr(wired_routes, "_call", _faux_call)
    monkeypatch.setattr(wired_routes, "_content", lambda r: {"providers": []})
    rep = asyncio.run(wired_routes.agents())
    d = json.loads(rep.body)
    rr = d["ring_registre"]
    assert rr["ANTIGRAVITY"] == "1" and rr["AGY"] == "1" and rr["COPILOT"] == "3"
    assert "INCONNU_X" not in rr
    assert d["non_agents"] == ["M2M", "POSTAL", "REASONING"]
