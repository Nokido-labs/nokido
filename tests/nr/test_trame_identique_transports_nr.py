"""NR BUS-T02/T05 : meme trame, octet pour octet, sur STDIO et HTTP.

Livraison AGY (4db54d439), reprise : la trame vit dans le module du bus (forge_critical_events), la canonisation
reste celle du registre (meme empreinte que l'enveloppe M2M).
"""
import io
import json

try:
    from app import forge_critical_events as bus
    from app import forge_mcp_registry as reg
except ImportError:  # pragma: no cover
    from nokido_agent.app import forge_critical_events as bus
    from nokido_agent.app import forge_mcp_registry as reg

EVT = {"v": 1, "seq": 7, "event_id": "evt-0007", "kind": "PROPOSAL",
       "producer": "agt_test", "ts": "2026-12-16T21:00:00Z",
       "payload": {"z": 1, "a": [3, 2, 1], "é": "ü"}}


def _stdio(evt):
    buf = io.BytesIO()
    bus.adaptateur_stdio(evt, buf)
    return buf.getvalue()


def _http(evt):
    morceaux = []
    bus.adaptateur_http(evt, morceaux.append)
    return b"".join(morceaux)


def test_octets_identiques_stdio_http():
    a, b = _stdio(EVT), _http(EVT)
    assert a == b == bus.trame_ndjson(EVT)
    assert a.endswith(b"\n") and a.count(b"\n") == 1
    assert a == reg.canonique_rfc8785(EVT) + b"\n"
    d = json.loads(a)
    assert d["seq"] == 7 and d["event_id"] == "evt-0007"


def test_negatif_adaptateur_qui_reserialise_est_detecte():
    def http_mauvais(evt):
        return (json.dumps(evt) + "\n").encode()  # reserialise : espaces, ordre

    assert http_mauvais(EVT) != _stdio(EVT)


def test_trame_absente_du_registre():
    # La trame appartient au bus : le registre (fichier critique) n'en porte pas de seconde copie.
    assert not hasattr(reg, "trame_ndjson")
