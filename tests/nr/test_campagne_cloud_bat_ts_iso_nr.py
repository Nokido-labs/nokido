"""NR (19/11) : un battement de campagne horodate en ISO ne tue plus le reveil de l'embedder :8099.

Mesure : logs/supervisor/NokidoDeportEmbed.log, chaque vague horaire depuis le 17/11 -- « reveil (embed.wanted) a leve
ValueError: could not convert string to float: '2026-11-17T10:22:59' ». _campagne_cloud_bat faisait float(ts) HORS de
son try sur sandbox/modal_campagne.heartbeat (ts ISO ecrit par la campagne en mode drain local) : :8099 ne se
rallumait plus jamais, 705 502 chunks restaient sans vecteur.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_embed_router as er  # noqa: E402


def _poser(tmp_path, monkeypatch, ts):
    sb = tmp_path / "sandbox"
    sb.mkdir()
    (sb / "modal_campagne.heartbeat").write_text(json.dumps({"ts": ts}), encoding="utf-8")
    faux = tmp_path / "app" / "forge_embed_router.py"
    faux.parent.mkdir()
    monkeypatch.setattr(er, "__file__", str(faux))


def test_ts_iso_perime_ne_leve_pas_et_ne_bloque_pas(tmp_path, monkeypatch):
    _poser(tmp_path, monkeypatch, "2026-11-17T10:22:59")
    assert er._campagne_cloud_bat() is False


def test_ts_iso_frais_couvre_encore(tmp_path, monkeypatch):
    _poser(tmp_path, monkeypatch, datetime.now().isoformat(timespec="seconds"))
    assert er._campagne_cloud_bat() is True


def test_ts_epoch_inchange(tmp_path, monkeypatch):
    _poser(tmp_path, monkeypatch, time.time())
    assert er._campagne_cloud_bat() is True


def test_ts_illisible_ne_bloque_pas(tmp_path, monkeypatch):
    _poser(tmp_path, monkeypatch, "pas une date")
    assert er._campagne_cloud_bat() is False
