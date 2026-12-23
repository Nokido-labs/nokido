"""NR owner 19/12 (enquete contexte, option 2) : deux hooks se taisent quand ils n'ont RIEN a dire, sans rien perdre.

Mesure de reference (session f60c7013) : forge_tool_gate emettait ~308 fois `{"hookSpecificOutput":
{"hookEventName": "PreToolUse"}}` vide, forge_dialogue_score_session 115 fois « 0 nouveaux echanges ». Exigences :
  - gate, decision native sans information : AUCUNE sortie ;
  - gate, deny / fail-closed / entree illisible : JSON et refus inchanges ; conseil utile : toujours injecte ;
    observation transitoire toujours appelee ;
  - score non vide : message conserve ; score vide : message supprime ;
  - exception du scoreur : ILLISIBLE (dit + watermark), jamais confondue avec un score vide, watermark non avance.
"""
import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_dialogue_score_session as D  # noqa: E402
import forge_tool_gate as G  # noqa: E402


def _gate(monkeypatch, capsys, decision, cli="claude", stdin=None):
    vus = []
    monkeypatch.setattr(G, "decide", lambda *a, **k: decision)
    monkeypatch.setattr(G, "_observer_transient", lambda data: vus.append(data))
    monkeypatch.setattr(G, "_rappel_filtre", lambda texte, sid: texte)
    entree = stdin if stdin is not None else json.dumps({"cli": cli, "tool_name": "Read", "tool_input": {}})
    monkeypatch.setattr(sys, "stdin", io.StringIO(entree))
    assert G.main() == 0
    return capsys.readouterr().out.strip(), vus


def test_gate_natif_sans_information_ne_sort_rien(monkeypatch, capsys):
    out, vus = _gate(monkeypatch, capsys, {"action": "native"})
    assert out == ""
    assert len(vus) == 1  # l'observation tourne toujours


def test_gate_deny_inchange(monkeypatch, capsys):
    out, _ = _gate(monkeypatch, capsys, {"action": "block", "reason": "boucle"})
    hso = json.loads(out)["hookSpecificOutput"]
    assert hso["permissionDecision"] == "deny" and hso["permissionDecisionReason"] == "boucle"


def test_gate_conseil_toujours_injecte(monkeypatch, capsys):
    out, _ = _gate(monkeypatch, capsys, {"action": "deport", "target": "hub:read", "reason": "gros fichier"})
    assert "DÉPORT conseillé" in json.loads(out)["hookSpecificOutput"]["additionalContext"]


def test_gate_entree_illisible_reste_un_refus(monkeypatch, capsys):
    out, _ = _gate(monkeypatch, capsys, {"action": "native"}, stdin="pas du json")
    assert out, "une entree illisible doit toujours sortir une decision"
    assert json.loads(out)["hookSpecificOutput"].get("permissionDecision") in ("deny", None)
    assert out == json.dumps(G._emit_claude(G._decision_sur_panne("", "entree illisible: JSONDecodeError")),
                             ensure_ascii=False)


def test_gate_voie_gemini_inchangee(monkeypatch, capsys):
    d = {"action": "native", "target": None, "reason": "ok"}
    out, _ = _gate(monkeypatch, capsys, d, cli="gemini")
    assert out == json.dumps(G._emit_gemini(d), ensure_ascii=False)


_TOURS = [("user", "a"), ("assistant", "b"), ("user", "c")]


def test_score_vide_se_tait(capsys):
    wm = {}
    D._score_source(lambda *a, **k: [], Path("s.jsonl"), _TOURS, wm, "claude")
    assert capsys.readouterr().out == ""
    assert wm["claude:s"] == 3  # le watermark avance quand meme


def test_score_non_vide_parle(capsys):
    D._score_source(lambda *a, **k: [1, 2], Path("s.jsonl"), _TOURS, {}, "claude")
    assert "2 nouveaux" in capsys.readouterr().out


def test_exception_du_scoreur_est_illisible_jamais_vide(capsys):
    def boum(*a, **k):
        raise RuntimeError("panne")
    wm = {"claude:s": 1}
    D._score_source(boum, Path("s.jsonl"), _TOURS, wm, "claude")
    sortie = capsys.readouterr()
    assert "ILLISIBLE" in sortie.out and "RuntimeError" in sortie.out
    assert "nouveaux" not in sortie.out
    assert wm["claude:s"] == 1, "le watermark n'avance pas sur un scoreur en panne"
    assert "RuntimeError" in wm["_scoreur_illisible"]["motif"]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
