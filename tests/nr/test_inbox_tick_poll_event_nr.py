# -*- coding: utf-8 -*-
"""NR 16/11 -- Code Mode : le hook UserPromptSubmit n'injecte RIEN sur une sortie de code (source=poll_event).

Doc code.claude.com/docs/en/code-mode.md (« Code output withheld by a hook ») : quand le code de Claude tourne en
fond, les hooks UserPromptSubmit tournent aussi sur chaque sortie de code, avec `source: "poll_event"`.
claude_inbox_tick y aurait reinjecte sense, memoire, tray, langue a CHAQUE sortie -- l'inverse de l'economie visee.
Un vrai prompt (source absente ou autre) garde tout son contexte.
"""
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import claude_inbox_tick as t  # noqa: E402


def _lancer(monkeypatch, capsys, evt):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(evt)))
    monkeypatch.setattr(t, "_sense", lambda: "TEMOIN_SENSE")
    monkeypatch.setattr(t, "_sans_repetition", lambda s, _sid: s)
    for nom in ("_alerte_maj_cli", "_alerte_taille_contexte"):
        monkeypatch.setattr(t, nom, lambda *a, **k: None)
    monkeypatch.setattr(t, "_db", lambda: (_ for _ in ()).throw(RuntimeError("hors test")))
    monkeypatch.setattr(t, "_postal", lambda: [])
    try:
        t.main()
    except SystemExit:
        pass
    return capsys.readouterr().out


def test_sortie_de_code_rien_injecte(monkeypatch, capsys):
    assert "TEMOIN_SENSE" not in _lancer(monkeypatch, capsys, {"source": "poll_event", "prompt": "sortie du code"})


def test_vrai_prompt_garde_son_contexte(monkeypatch, capsys):
    assert "TEMOIN_SENSE" in _lancer(monkeypatch, capsys, {"prompt": "fais X", "session_id": "s1"})
