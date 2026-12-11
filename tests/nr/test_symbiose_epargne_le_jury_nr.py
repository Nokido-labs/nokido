# -*- coding: utf-8 -*-
"""NR 05/12 (job_874a84d66ade) : « [symbiose] 3282 -> 593 chars avant envoi vers claude_cli » -- le prompt du JURY
(affirmations + preuves liees + consigne JSON) etait compresse comme un journal massif ; les 6 jures rendaient
« inexploitable » (claude_cli 259 car., cohere 367, mistral 2827, gemini_cli 354, gemini 459, flash_lite 789). Le
prompt reel de prompt_juge part TEL QUEL ; un journal massif reste compresse."""
import asyncio
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_agent_proxy as P  # noqa: E402
from nokido_agent.app import forge_watch_agent as W  # noqa: E402


class _Pont:
    appels = []

    def compress_context(self, texte):
        _Pont.appels.append(len(texte))
        return "COMPRESSED SUMMARY: " + texte[:50]


def _brancher(monkeypatch):
    _Pont.appels = []
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_symbiotic_bridge",
                        types.SimpleNamespace(SymbioticBridge=_Pont))
    monkeypatch.setattr(P, "_SYMBIOSE_SEUIL", 100)


def _prompt_reel(nature):
    affs = [{"n": i, "affirmation": "le module selectionne par tournoi %d candidats" % i, "ids": ["G%d" % i]}
            for i in range(1, 9)]
    preuves = {"G%d" % i: "app/forge_x.py:%d def selection_tournoi(pop, k=%d): ..." % (i * 10, i) for i in range(1, 9)}
    return W.prompt_juge(affs, preuves, nature=nature)


def test_le_prompt_du_jury_part_tel_quel(monkeypatch):
    _brancher(monkeypatch)
    for nature in ("sources", "code", "lacune", "recherche"):
        prompt = _prompt_reel(nature)
        assert len(prompt) > 100
        sortie = asyncio.run(P.Provider._symbiose_pre(types.SimpleNamespace(name="claude_cli"), prompt))
        assert sortie == prompt, nature
    assert _Pont.appels == []


def test_un_journal_massif_reste_compresse(monkeypatch):
    _brancher(monkeypatch)
    journal = "\n".join("2026-12-05 18:00:%02d INFO service ok cycle %d" % (i % 60, i) for i in range(200))
    sortie = asyncio.run(P.Provider._symbiose_pre(types.SimpleNamespace(name="claude_cli"), journal))
    assert sortie.startswith("COMPRESSED") and _Pont.appels
