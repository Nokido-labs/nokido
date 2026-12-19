"""NR ecart ZMQ 6 : enveloppe v1 (schema, trace_id, ts), HWM/MAXMSGSIZE, fil msgpack, jamais pickle ; sans socket reel.

Base AGY 8181b7d25 ; corrige : le fil RESTE msgpack (l'ecouteur le decode ainsi ; msgpack ne serialise que des donnees),
et un payload ne peut pas usurper `schema`.
"""
from __future__ import annotations

import sys
import types

import msgpack
import pytest

from nokido_agent.app import forge_nudge_embed


class _FakeSocket:
    def __init__(self):
        self.sockopts: dict[int, int] = {}
        self.envois: list[tuple[bytes, int]] = []
        self.closed = False

    def setsockopt(self, opt, val):
        self.sockopts[opt] = val

    def connect(self, addr):
        assert addr.startswith("tcp://127.0.0.1:"), addr

    def send(self, data, flags=0):
        assert isinstance(data, (bytes, bytearray)), "le fil doit etre des octets msgpack"
        self.envois.append((bytes(data), flags))

    def send_json(self, *_a, **_k):
        raise AssertionError("send_json : l'ecouteur attend du msgpack")

    def send_pyobj(self, *_a, **_k):
        raise AssertionError("send_pyobj (pickle) interdit")

    def close(self):
        self.closed = True


def _faux_zmq(monkeypatch):
    sock = _FakeSocket()
    fake = types.SimpleNamespace(PUSH=1, LINGER=17, SNDHWM=23, RCVHWM=24, MAXMSGSIZE=22, NOBLOCK=1,
                                 Context=types.SimpleNamespace(instance=lambda: types.SimpleNamespace(
                                     socket=lambda _t: sock)))
    monkeypatch.setitem(sys.modules, "zmq", fake)
    monkeypatch.setattr(forge_nudge_embed, "_ecouteur_present", lambda _port: True)
    return sock, fake


def _message(sock):
    assert len(sock.envois) == 1
    data, flags = sock.envois[0]
    return msgpack.unpackb(data, raw=False), flags


def test_enveloppe_v1_sur_fil_msgpack_et_bornes(monkeypatch):
    sock, fake = _faux_zmq(monkeypatch)
    assert forge_nudge_embed.nudge_embed(n=2, port=5559, source="nr")["delivre"] is True
    assert sock.sockopts.get(fake.MAXMSGSIZE, 0) > 0
    assert sock.sockopts.get(fake.SNDHWM, 0) > 0
    msg, flags = _message(sock)
    assert flags == fake.NOBLOCK
    assert msg["schema"] == "nokido.zmq.v1"
    assert isinstance(msg["trace_id"], str) and len(msg["trace_id"]) == 32
    assert isinstance(msg["ts"], (int, float))
    assert (msg["cmd"], msg["n"]) == ("nudge", 2)
    assert sock.closed is True


def test_payload_conserve_son_trace_id_mais_ne_peut_pas_usurper_le_schema(monkeypatch):
    sock, _ = _faux_zmq(monkeypatch)
    forge_nudge_embed.nudge_embed(n=1, port=5559, source="nr",
                                  payload={"cmd": "embed", "trace_id": "trace-123", "schema": "faux.v9"})
    msg, _ = _message(sock)
    assert msg["trace_id"] == "trace-123"
    assert msg["schema"] == "nokido.zmq.v1"
    assert msg["cmd"] == "embed"


@pytest.mark.parametrize("absent", ["msgpack", "zmq"])
def test_lib_absente_ne_leve_pas(monkeypatch, absent):
    _faux_zmq(monkeypatch)
    monkeypatch.setitem(sys.modules, absent, None)
    assert forge_nudge_embed.nudge_embed(n=1, port=5559, source="nr")["delivre"] is False
