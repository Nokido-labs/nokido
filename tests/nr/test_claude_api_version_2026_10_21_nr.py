"""NR -- l'appel Claude brut de evolutionary_engine est sur l'API 2026-10-21 (decision owner 2026-12-08).

Sur `anthropic-version: 2026-10-21`, une requete Messages qui porte `temperature`, `top_p` ou `top_k` rend un
400 sur tous les modeles. `MultiLLMBridge._call_claude` envoyait la temperature adaptative (0.1-0.6) : ce NR
verifie le CONTENU de la requete qui part (en-tete de version + corps), pas seulement qu'elle part.
Guide : https://platform.claude.com/docs/en/api/migration-2026-10-21
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


class _FausseReponse:
    def __init__(self, corps: dict) -> None:
        self._corps = json.dumps(corps).encode()

    def __enter__(self) -> "_FausseReponse":
        return self

    def __exit__(self, *exc) -> None:
        return None

    def read(self) -> bytes:
        return self._corps


def test_call_claude_envoie_2026_10_21_sans_echantillonnage(monkeypatch) -> None:
    import urllib.request

    import nokido_agent.app.forge_secrets as secrets
    from evolutionary_engine import MultiLLMBridge

    monkeypatch.setattr(secrets, "get_secret", lambda nom, *a, **k: "sk-ant-factice" if nom == "ANTHROPIC_API_KEY" else None)
    envoyees: list = []

    def fake_urlopen(req, timeout=None):
        envoyees.append(req)
        return _FausseReponse({"stop_reason": "end_turn", "content": [{"type": "text", "text": "ok"}]})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    rendu = MultiLLMBridge._call_claude("prompt", 0.2, False, "")

    assert rendu == "ok"
    assert len(envoyees) == 1
    req = envoyees[0]
    assert req.full_url == "https://api.anthropic.com/v1/messages"
    assert req.get_header("Anthropic-version") == "2026-10-21"
    corps = json.loads(req.data)
    assert not {"temperature", "top_p", "top_k"} & corps.keys(), corps.keys()
    assert corps["max_tokens"] == 4096 and corps["messages"][0]["role"] == "user"
