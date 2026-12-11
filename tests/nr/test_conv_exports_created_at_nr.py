# -*- coding: utf-8 -*-
"""NR — forge_conv_exports.fragments() émet un 3-uplet (source, texte, ts) quand le message est daté.

`_insert_chunks` accepte déjà les 3-uplets et les rattrape dans `created_at` (y compris les
`created_at IS NULL` existants). Aucun test ne touche la vraie base : tout est en mémoire.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import forge_conv_exports as fx  # noqa: E402


def _claude_mixte():
    """Un fil avec deux messages datés et un message sans date."""
    return {
        "uuid": "c000000000000001",
        "name": "fil mixte",
        "chat_messages": [
            {"sender": "human", "created_at": "2026-05-01T10:00:00Z",
             "content": [{"type": "text", "text": "Un premier message porte une date de creation bien reelle."}]},
            {"sender": "assistant", "created_at": "2026-05-01T10:01:30Z",
             "content": [{"type": "text", "text": "La reponse est egalement datée."}]},
            {"sender": "human",
             "content": [{"type": "text", "text": "Ce troisieme message ne comporte aucune date."}]},
        ],
    }


def test_message_date_rend_triplet_ts_non_nul():
    """Chaque message daté produit un 3-uplet dont ts est non nul ; le message sans date reste un 2-uplet."""
    frags = list(fx.fragments("claude", _claude_mixte()))
    frags_dates = [f for f in frags if len(f) == 3]
    sans_date = [f for f in frags if len(f) == 2]
    assert len(frags_dates) == 2, f"Attendu exactement 2 fragments datés (3-uplets), obtenu {len(frags_dates)}"
    for _source, _texte, ts in frags_dates:
        assert ts is not None and ts > 0, f"ts nul ou invalide: {ts!r}"
    assert len(sans_date) == 1, "le message sans date doit rester un 2-uplet (source, texte)"
