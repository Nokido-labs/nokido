"""23/11 owner : « tu devrais capter seul les reboot, encore une derive capacitive ». Le veilleur
`forge_job_watch_cli --hub-restart` a declare deux fois « HUB RELANCE pid=2708 (journal des ordres : atteint) » alors
que l'ordre COURANT n'etait pas encore execute : il acceptait l'`atteint` de l'ordre PRECEDENT, encore dans sa fenetre.
Contrat : seul l'`atteint` de l'ordre de redemarrage le plus recemment DEPOSE prouve une relance."""
# pylint: disable=wrong-import-position,import-error
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_job_watch_cli as W  # noqa: E402


def _journal(tmp_path, monkeypatch, evenements):
    f = tmp_path / "ordres.jsonl"
    f.write_text("\n".join(json.dumps(e) for e in evenements) + "\n", encoding="utf-8")
    monkeypatch.setattr(W, "JOURNAL_ORDRES", f)


def _ev(oid, ev, ts, pid=None, boot=None):
    e = {"id": oid, "action": "restart-hub", "evenement": ev, "ts": ts}
    if ev == "atteint":
        e["preuve"] = {"pid": pid, "boot_hub_ts": boot}
    return e


def test_atteint_de_l_ordre_precedent_ne_prouve_pas_la_relance(tmp_path, monkeypatch):
    _journal(tmp_path, monkeypatch, [_ev("A", "depose", 100), _ev("A", "atteint", 120, 2708, 119),
                                     _ev("B", "depose", 200)])
    assert W._boot_atteint_journal(0, 300) is None


def test_atteint_de_l_ordre_courant_prouve_la_relance(tmp_path, monkeypatch):
    _journal(tmp_path, monkeypatch, [_ev("A", "depose", 100), _ev("A", "atteint", 120, 2708, 119),
                                     _ev("B", "depose", 200), _ev("B", "atteint", 215, 23680, 212)])
    assert W._boot_atteint_journal(0, 300) == (23680, 212.0)
