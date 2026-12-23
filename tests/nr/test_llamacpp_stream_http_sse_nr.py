from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import forge_llamacpp as llama


class _SSEHandler(BaseHTTPRequestHandler):
    mode = "positive"
    body = None
    last_chunk_time = None

    def log_message(self, _format, *args):
        return

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        type(self).body = json.loads(self.rfile.read(length).decode("utf-8"))

        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return

        if type(self).mode == "negative_http":
            self.send_response(500)
            self.end_headers()
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

        chunks = [
            {"choices": [{"delta": {"content": "Bonjour"}, "finish_reason": None}]},
            {"choices": [{"delta": {"content": " monde"}, "finish_reason": None}]},
            {"choices": [{"delta": {"content": ""}, "finish_reason": "stop"}]},
        ]

        for index, chunk in enumerate(chunks):
            if type(self).mode == "negative_cut" and index == 2:
                self.connection.shutdown(1)
                self.connection.close()
                return
            self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode("utf-8"))
            self.wfile.flush()
            type(self).last_chunk_time = time.monotonic()
            time.sleep(0.01)

        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()

    def do_GET(self):
        if self.path == "/health":
            self.send_response(200)
            self.end_headers()
            return
        self.send_error(404)


@pytest.fixture
def sse_server(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _SSEHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("LLAMACPP_URL", f"http://127.0.0.1:{server.server_port}")
    _SSEHandler.mode = "positive"
    _SSEHandler.body = None
    _SSEHandler.last_chunk_time = None
    yield server
    server.shutdown()
    thread.join(timeout=2)
    server.server_close()


def _prepare_llama(monkeypatch):
    monkeypatch.setattr(llama, "get_llm", lambda force_reload=False: None)


def test_stream_positive_receives_first_before_last_and_forwards_stop(
    sse_server, monkeypatch
):
    _prepare_llama(monkeypatch)
    tokens = []
    done = []
    first_token_time = []

    def on_token(token):
        if not first_token_time:
            first_token_time.append(time.monotonic())
        tokens.append(token)

    async def run():
        text = await llama.llamacpp_stream(
            [{"role": "user", "content": "bonjour"}],
            on_token=on_token,
            on_done=lambda: done.append(True),
            stop=["FIN"],
        )
        return text

    import asyncio

    text = asyncio.run(run())

    assert text == "Bonjour monde"
    assert "".join(tokens) == text
    assert len(done) == 1
    assert _SSEHandler.body["stop"] == ["FIN"]
    assert _SSEHandler.body["stream"] is True
    assert first_token_time[0] < _SSEHandler.last_chunk_time


@pytest.mark.parametrize("mode", ["negative_cut", "negative_http"])
def test_stream_failure_never_reports_done(sse_server, monkeypatch, mode):
    _prepare_llama(monkeypatch)
    _SSEHandler.mode = mode
    tokens = []
    done = []

    import asyncio

    with pytest.raises(RuntimeError, match="SSE|HTTP|stream"):
        asyncio.run(
            llama.llamacpp_stream(
                [{"role": "user", "content": "bonjour"}],
                on_token=tokens.append,
                on_done=lambda: done.append(True),
                stop=["FIN"],
            )
        )

    assert done == []
