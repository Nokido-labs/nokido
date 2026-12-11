"""NR 23/11 (owner) : « qu'une fois cette limite atteinte ce soit automatique sans que j'aie a taper continue, et sur
toutes les surfaces ». Le hook Stop relance l'agent qui s'arrete sur un refus BUDGET_VOLUME non consigne ; il se tait
une fois la consignation faite, et ne relance jamais deux fois de suite (stop_hook_active)."""
import io
import json
import sys
from pathlib import Path

OUTILS = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(OUTILS))

import hook_stop_attente_passive as S  # noqa: E402

MEMOIRE = "C:/Users/x/.claude/projects/p/memory/fiche.md"


def _transcription(tmp_path, consigne):
    entrees = [
        {"type": "user", "message": {"content": "audite les interfaces"}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "r", "name": "Grep", "input": {}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "r", "is_error": True,
                                                  "content": "PreToolUse:Grep hook error: BUDGET_VOLUME: 60000"}]}},
    ]
    if consigne:
        entrees += [
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "m", "name": "Edit", "input": {"file_path": MEMOIRE}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "m", "content": "ok"}]}},
        ]
    entrees.append({"type": "assistant", "message": {"content": [{"type": "text", "text": "Etat consigne."}]}})
    f = tmp_path / "t.jsonl"
    f.write_text("".join(json.dumps(e) + "\n" for e in entrees), encoding="utf-8")
    return f


def test_refus_non_consigne_relance(tmp_path):
    raison = S.relance_budget(_transcription(tmp_path, consigne=False), deja_relance=False)
    assert raison and "BUDGET_VOLUME" in raison and "CONTINUE" in raison


def test_refus_consigne_ne_relance_pas(tmp_path):
    assert S.relance_budget(_transcription(tmp_path, consigne=True), deja_relance=False) is None


def test_jamais_deux_relances_de_suite(tmp_path):
    assert S.relance_budget(_transcription(tmp_path, consigne=False), deja_relance=True) is None


def test_point_d_entree_bloque_l_arret(tmp_path, capsys, monkeypatch):
    t = _transcription(tmp_path, consigne=False)
    monkeypatch.setattr(S, "decider", lambda texte, deja: None)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"transcript_path": str(t), "session_id": "s"})))
    assert S.main() == 0
    sortie = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert sortie["decision"] == "block" and "BUDGET_VOLUME" in sortie["reason"]
