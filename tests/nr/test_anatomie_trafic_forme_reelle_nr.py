"""23/11 revue Claude de la livraison AGY job_988cd7a5 (/anatomy, trafic reel par organe) : le NR livre fabriquait des
evenements reseau a `ts` NUMERIQUE. Le flux reel du hub (net_history) rend `ts` en ISO (« 2026-11-23T13:26:02 ») et
UN appel MCP = un evenement IN + un OUT. Avec la forme reelle : `now - ts` levait TypeError (page en panne) et chaque
appel comptait deux fois. Contrat : forme reelle acceptee, un appel = +1."""
# pylint: disable=wrong-import-position,import-error
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_anatomy_state as A  # noqa: E402


def test_appel_reel_iso_in_out_compte_une_fois(monkeypatch):
    import nokido_agent.app.forge_audit_log as AL
    import nokido_agent.app.forge_network_logger as NL
    iso = time.strftime("%Y-%m-%dT%H:%M:%S")
    monkeypatch.setattr(AL, "query_recent", lambda limit=800: [])
    monkeypatch.setattr(NL, "net_history", lambda limit=800: [
        {"ts": iso, "tool": "rag", "direction": "IN", "agent": "OAUTH_x"},
        {"ts": iso, "tool": "rag", "direction": "OUT", "agent": "OAUTH_x"},
    ])
    compte = A._trafic_par_organe(300, {"rag_cortex": {}})
    assert compte.get("rag_cortex") == 1, compte
