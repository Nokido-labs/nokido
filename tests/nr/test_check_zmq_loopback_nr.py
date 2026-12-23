"""Tests NR : garde loopback dans ServiceRegistry._check_zmq."""

import asyncio
import json
import sys
from types import SimpleNamespace

from app.forge_services import Protocol, ServiceEndpoint, ServiceRegistry, ServiceStatus, ServiceType


def _make_endpoint(host: str, port: object = 5557) -> ServiceEndpoint:
    return ServiceEndpoint(
        name="test-zmq",
        type=ServiceType.SIDECAR,
        protocol=Protocol.ZMQ,
        host=host,
        port=port,  # type: ignore[arg-type]
    )


def _install_fake_zmq(monkeypatch, calls: list[str], reply: bytes = b'{"data": "pong"}') -> None:
    class FakeSocket:
        def setsockopt(self, _opt, _val) -> None:
            pass

        def connect(self, addr: str) -> None:
            calls.append(addr)

        def send(self, _data: bytes) -> None:
            pass

        def recv(self) -> bytes:
            return reply

        def close(self) -> None:
            pass

    class FakeContext:
        def socket(self, _sock_type) -> FakeSocket:
            return FakeSocket()

        def term(self) -> None:
            pass

    fake_zmq = SimpleNamespace(
        REQ=1,
        RCVTIMEO=2,
        LINGER=3,
        Context=FakeContext,
    )
    monkeypatch.setitem(sys.modules, "zmq", fake_zmq)


def test_check_zmq_accepts_loopback_hosts(monkeypatch) -> None:
    calls: list[str] = []
    _install_fake_zmq(monkeypatch, calls, reply=json.dumps({"data": "pong"}).encode())
    reg = ServiceRegistry.__new__(ServiceRegistry)

    for host in ("127.0.0.1", "localhost", "::1", "  LOCALHOST  "):
        status = asyncio.run(reg._check_zmq(_make_endpoint(host, 5557)))
        assert status == ServiceStatus.HEALTHY

    assert calls == [
        "tcp://127.0.0.1:5557",
        "tcp://localhost:5557",
        "tcp://::1:5557",
        "tcp://  LOCALHOST  :5557",
    ]


def test_check_zmq_refuses_non_loopback_and_invalid_ports(monkeypatch) -> None:
    calls: list[str] = []
    _install_fake_zmq(monkeypatch, calls)
    reg = ServiceRegistry.__new__(ServiceRegistry)

    bad_cases = [
        ("localhost", 5557),
        ("0.0.0.0", 5557),
        ("*", 5557),
        ("127.0.0.1.evil.com", 5557),
        ("127.0.0.1", 70000),
        ("127.0.0.1", 0),
        ("localhost", -1),
        ("localhost", "5557"),
        ("localhost", True),
    ]

    for host, port in bad_cases:
        status = asyncio.run(reg._check_zmq(_make_endpoint(host, port)))
        assert status == ServiceStatus.REFUSE_NON_LOOPBACK
        assert status.value == "refuse_non_loopback"

    assert calls == []
