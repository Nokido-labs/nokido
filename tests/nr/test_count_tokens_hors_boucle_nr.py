"""NR : _borner_contexte (et _count_mistral) ne s'execute pas sur le thread de l'event loop."""
from __future__ import annotations

import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from nokido_agent.app import forge_agent_proxy as proxy


def test_count_tokens_hors_boucle_nr():
    async def _run():
        loop_thread = threading.current_thread()
        borner_threads = []
        orig_borner = proxy._borner_contexte

        def _spy_borner(*args, **kwargs):
            borner_threads.append(threading.current_thread())
            return orig_borner(*args, **kwargs)

        fake_provider = SimpleNamespace(
            name="mistral",
            display_name="MistralFake",
            model="mistral-large-latest",
            is_available=lambda: True,
            ask_tracked=AsyncMock(return_value="ok"),
        )
        with (
            patch.object(proxy, "_borner_contexte", side_effect=_spy_borner),
            patch.object(proxy, "get_provider", return_value=fake_provider, create=True),
        ):
            await proxy.ask(
                provider_name="mistral",
                message="bonjour",
                raw=True,
                rag_context=False,
            )
        assert borner_threads, "_borner_contexte n'a pas ete appele"
        assert all(t is not loop_thread for t in borner_threads)

    asyncio.run(_run())
