"""Test non-regression pour le repli local dans forge_openrouter."""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch
import urllib.request
import urllib.error
import pytest

from app.forge_openrouter import _fallback_to_local


def test_fallback_to_local_docstring_no_4000():
    """(a) La docstring ne cite plus :4000 et cite Ollama :11434."""
    doc = _fallback_to_local.__doc__ or ""
    assert ":4000" not in doc
    assert ":11434" in doc


def test_fallback_to_local_api_tags_only_7b_no_chat_on_32b():
    """(b) /api/tags simule qui ne liste QUE le 7b -> aucun appel /api/chat sur le 32b."""
    calls = []

    def fake_urlopen(req, timeout=180):
        url = req.full_url if hasattr(req, "full_url") else req.get_full_url()
        data = req.data
        calls.append((url, data))

        resp = MagicMock()
        resp.__enter__.return_value = resp
        resp.__exit__.return_value = None

        if "/api/tags" in url:
            # Ne liste QUE le 7b
            tags_payload = {
                "models": [
                    {"name": "qwen2.5-coder:7b-instruct-q4_K_M:latest", "model": "qwen2.5-coder:7b-instruct-q4_K_M"}
                ]
            }
            resp.read.return_value = json.dumps(tags_payload).encode("utf-8")
            return resp
        elif "/api/chat" in url:
            chat_req = json.loads(data.decode("utf-8"))
            model = chat_req.get("model", "")
            if "32b" in model:
                pytest.fail("Un appel /api/chat sur le modèle 32b a été effectué alors qu'il n'est pas présent dans /api/tags !")
            chat_resp = {
                "message": {"content": "ok 7b"}
            }
            resp.read.return_value = json.dumps(chat_resp).encode("utf-8")
            return resp
        raise ValueError(f"Unexpected url {url}")

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        res = _fallback_to_local([{"role": "user", "content": "hi"}], 100)
        assert res == "ok 7b"

    # Vérifie qu'on a bien appelé /api/tags et qu'aucun 32b n'a été appelé
    tags_called = any("/api/tags" in u for u, d in calls)
    assert tags_called, "/api/tags doit être appelé avant /api/chat"
    for u, d in calls:
        if "/api/chat" in u and d:
            chat_req = json.loads(d.decode("utf-8"))
            assert "32b" not in chat_req.get("model", "")


def test_fallback_to_local_order_7b_before_32b():
    """(c) Le 7b est tenté AVANT le 32b."""
    models_attempted = []

    def fake_urlopen(req, timeout=180):
        url = req.full_url if hasattr(req, "full_url") else req.get_full_url()
        data = req.data

        resp = MagicMock()
        resp.__enter__.return_value = resp
        resp.__exit__.return_value = None

        if "/api/tags" in url:
            # Les deux modèles sont présents
            tags_payload = {
                "models": [
                    {"name": "qwen2.5-coder:32b-instruct-q3_K_M"},
                    {"name": "qwen2.5-coder:7b-instruct-q4_K_M"},
                ]
            }
            resp.read.return_value = json.dumps(tags_payload).encode("utf-8")
            return resp
        elif "/api/chat" in url:
            chat_req = json.loads(data.decode("utf-8"))
            model = chat_req.get("model", "")
            models_attempted.append(model)
            # Simule un succès dès le premier
            chat_resp = {
                "message": {"content": f"ok {model}"}
            }
            resp.read.return_value = json.dumps(chat_resp).encode("utf-8")
            return resp
        raise ValueError(f"Unexpected url {url}")

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        res = _fallback_to_local([{"role": "user", "content": "hi"}], 100)
        assert res == "ok qwen2.5-coder:7b-instruct-q4_K_M"

    assert len(models_attempted) == 1
    assert "7b" in models_attempted[0]


def test_fallback_to_local_api_tags_unreadable_returns_err():
    """(d) /api/tags illisible -> echec explicite [ERR:local_*] qui dit ILLISIBLE."""
    def fake_urlopen(req, timeout=180):
        url = req.full_url if hasattr(req, "full_url") else req.get_full_url()
        if "/api/tags" in url:
            raise urllib.error.URLError("Connection refused")
        raise ValueError(f"Unexpected url {url}")

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        res = _fallback_to_local([{"role": "user", "content": "hi"}], 100)
        assert res.startswith("[ERR:local_")
        assert "ILLISIBLE" in res
