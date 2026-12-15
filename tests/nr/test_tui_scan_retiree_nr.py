"""NR — /scan de la TUI n'ouvre plus la page morte :7400/recon (retirée le 2026-09-27).

Constat 12/12 (lot doc) : wiki 09-TUI-Reference signalait `/scan` comme lien mort « à corriger dans
l'adaptateur ». La commande reste au registre pour DIRE qu'elle est retirée (inconnue, elle partirait au chat),
et n'ouvre plus aucun navigateur. Test par comportement : dispatch réel, webbrowser.open doublé.
"""
from __future__ import annotations

import asyncio

from app.tui_adapters import commands_adapter as ca


def _ouvertures(monkeypatch):
    vues: list[str] = []
    monkeypatch.setattr(ca.webbrowser, "open", lambda url, *a, **k: vues.append(url) or True)
    return vues


def test_scan_n_ouvre_aucune_page_et_dit_retiree(monkeypatch):
    vues = _ouvertures(monkeypatch)
    rep = asyncio.run(ca.dispatch("/scan"))
    assert vues == []
    assert rep is not None and "retirée" in rep


def test_audit_ouvre_toujours_son_navigateur(monkeypatch):
    """Négatif du doublage : une commande vivante qui ouvre une page passe bien par webbrowser.open."""
    vues = _ouvertures(monkeypatch)
    asyncio.run(ca.dispatch("/audit"))
    assert vues and vues[0].endswith("/reports")
