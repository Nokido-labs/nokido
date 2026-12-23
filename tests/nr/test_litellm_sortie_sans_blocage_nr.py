"""Non-regression : sortie de l'interpreteur sans blocage dans AsyncHTTPHandler.__del__ (litellm).

Contexte mesure (pre-vol 4) : pytest est reste vivant 33 min apres son bilan,
CPU 0, bloque dans AsyncHTTPHandler.__del__ -> _dispose_wrapped_aiohttp_session
-> un import pendant la finalisation de l'interpreteur (_get_module_lock).
"""
from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.timeout(90)
def test_litellm_async_http_handler_sort_sans_blocage(cache_tiktoken_produit):
    """Un sous-processus qui instancie AsyncHTTPHandler et le cache litellm sort en < 60 s."""
    pytest.importorskip("litellm")
    code = textwrap.dedent(
        """
        import litellm
        from litellm.llms.custom_httpx.http_handler import (
            AsyncHTTPHandler,
            get_async_httpx_client,
        )

        handler = AsyncHTTPHandler(timeout=5.0)
        cached = get_async_httpx_client(llm_provider="openai")
        assert handler is not None and cached is not None
        """
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except subprocess.TimeoutExpired as exc:
        pytest.fail(f"interpreteur fige a la finalisation (litellm): {exc}")
    assert proc.returncode == 0, proc.stderr


@pytest.fixture
def cache_tiktoken_produit(monkeypatch):
    """Meme cache verifie que le produit, herite par les sous-processus.

    22/12 : le paquet litellm (1.100.4, 1.101.3) livre cl100k avec des fins de ligne CRLF ; tiktoken l'efface et le
    retelecharge, donc `import litellm` nu echoue hors ligne dans un env isole neuf (job_d9225fb97793)."""
    monkeypatch.syspath_prepend(str(ROOT))
    from nokido_agent.app import forge_llm_router as lr
    if lr._CACHE_TIKTOKEN is not None:
        monkeypatch.setenv("CUSTOM_TIKTOKEN_CACHE_DIR", str(lr._CACHE_TIKTOKEN))


@pytest.mark.timeout(90)
def test_litellm_sortie_avec_geste_de_fermeture_avant_finalisation(cache_tiktoken_produit):
    """Le geste de fermeture de pytest_sessionfinish vide le cache et neutralise __del__ en < 60 s."""
    pytest.importorskip("litellm")
    code = textwrap.dedent(
        f"""
        import sys
        sys.path.insert(0, {str(ROOT)!r})
        from tests.conftest import pytest_sessionfinish

        # Tant que litellm n'est pas charge, le hook ne doit pas l'importer.
        assert "litellm" not in sys.modules
        pytest_sessionfinish(None, 0)
        assert "litellm" not in sys.modules

        import litellm
        from litellm.llms.custom_httpx.http_handler import (
            AsyncHTTPHandler,
            HTTPHandler,
            _get_httpx_client,
            get_async_httpx_client,
        )

        handler = AsyncHTTPHandler(timeout=5.0)
        sync_handler = HTTPHandler(timeout=5.0)
        cached_async = get_async_httpx_client(llm_provider="openai")
        cached_sync = _get_httpx_client()
        assert len(litellm.in_memory_llm_clients_cache.cache_dict) >= 2

        pytest_sessionfinish(None, 0)

        assert len(litellm.in_memory_llm_clients_cache.cache_dict) == 0
        assert handler._owns_client is False
        assert cached_async._owns_client is False
        """
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except subprocess.TimeoutExpired as exc:
        pytest.fail(f"interpreteur fige a la finalisation (litellm): {exc}")
    assert proc.returncode == 0, proc.stderr
