"""23/11 owner : « pourquoi graphiquement on ne voit toujours rien sur /forge/network ? ». Mesure (job_1c4f14b851b9) :
la page ne traite que `{"type":"event","event":{...}}` (onmessage), or le flux SSE envoyait l'evenement NU -> tout
ignore en silence ; et l'historique servait `NetworkChannel.HTTP_DIRECT` / `Direction.IN` (repr d'enum) alors que la
page teste `direction==='IN'`. Contrat : valeurs nues dans l'evenement, enveloppe typee sur le fil SSE."""
# pylint: disable=wrong-import-position,import-error
import json
import queue
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_network_logger as N  # noqa: E402


def _abonne():
    q = queue.Queue(maxsize=10)
    with N._SSE_LOCK:
        N._SSE_CLIENTS.append(q)
    return q


def _retire(q):
    with N._SSE_LOCK:
        if q in N._SSE_CLIENTS:
            N._SSE_CLIENTS.remove(q)


def test_evenement_porte_les_valeurs_nues(monkeypatch):
    monkeypatch.setattr(N, "_get_audit", lambda: None)
    ev = N.net_log(N.NetworkChannel.HTTP_DIRECT, N.Direction.IN, tool="nr_flux", agent="NR", ring=1)
    assert ev["channel"] == "HTTP_DIRECT", ev["channel"]
    assert ev["direction"] == "IN", ev["direction"]


def test_fil_sse_enveloppe_l_evenement_nu():
    q = _abonne()
    try:
        N._broadcast({"ts": "t", "channel": "HTTP_DIRECT", "direction": "IN", "tool": "x"})
        d = json.loads(q.get(timeout=2)[len("data: "):].strip())
    finally:
        _retire(q)
    assert d.get("type") == "event", d
    assert d["event"]["direction"] == "IN", d


def test_fil_sse_garde_un_message_deja_type():
    q = _abonne()
    try:
        N._broadcast({"type": "mood", "e": 1})
        d = json.loads(q.get(timeout=2)[len("data: "):].strip())
    finally:
        _retire(q)
    assert d == {"type": "mood", "e": 1}, d
