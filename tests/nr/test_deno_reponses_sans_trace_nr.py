# -*- coding: utf-8 -*-
"""NR cliquet : aucune reponse HTTP de proxy_deno ne renvoie le message d'une exception.

CodeQL js/stack-trace-exposure (public, 19/12) : proxy_deno/main.ts (x9), web_hub/main.ts (x5), hub_mcp/main.ts
renvoyaient String(err) / err.message a l'appelant. Le detail reste au journal serveur, relie par un identifiant.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MOTIF = re.compile(r"(error|erreur|message|detail)\s*:\s*(String\(\s*(err|e|error|ex)\s*\)|(err|e|error|ex)\??\.message)")


def _fautes(texte: str) -> list[int]:
    lignes = texte.splitlines()
    out = []
    for i, l in enumerate(lignes):
        if MOTIF.search(l) and re.search(r"Response|jsonResp|json\(", " ".join(lignes[max(0, i - 2):i + 1])):
            out.append(i + 1)
    return out


def test_detecteur():
    assert _fautes('return new Response(JSON.stringify({ ok: false, error: String(err) }));')
    assert _fautes('return jsonResp({ error: String(e) }, 500);')
    assert not _fautes('console.error(`x ${err instanceof Error ? err.message : String(err)}`);')


def test_aucune_reponse_deno_ne_porte_le_message_d_exception():
    fautes = []
    for p in (ROOT / "proxy_deno").rglob("*.ts"):
        if "node_modules" in p.parts:
            continue
        fautes += ["%s:%d" % (p.relative_to(ROOT).as_posix(), n)
                   for n in _fautes(p.read_text(encoding="utf-8", errors="replace"))]
    assert fautes == [], fautes


def test_jsonresp_assainit_les_5xx():
    src = (ROOT / "proxy_deno" / "web_hub" / "main.ts").read_text(encoding="utf-8")
    corps = src[src.index("function jsonResp"):src.index("function jsonResp") + 600]
    assert "status >= 500" in corps and "trace" in corps
