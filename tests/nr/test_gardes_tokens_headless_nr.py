"""NR 09/12 (owner « Jeu minimal + mesure ») : gardes tokens de CLAUDE_HEADLESS, par le CHEMIN REEL (la commande
declaree dans config/claude_headless_settings.json, evenement sur stdin), et comptage des tokens du conseiller."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _c in (ROOT, ROOT / "tools"):
    if str(_c) not in sys.path:
        sys.path.insert(0, str(_c))
import forge_task_executor as TE  # noqa: E402

pytestmark = pytest.mark.timeout(60)
REGLAGES = ROOT / "config" / "claude_headless_settings.json"


def _jouer(outil, entree, transcription=None):
    """Joue les hooks PreToolUse declares dont le matcher couvre `outil`. Rend (refuse, motif)."""
    hooks = json.loads(REGLAGES.read_text(encoding="utf-8")).get("hooks", {}).get("PreToolUse", [])
    ev = json.dumps({"hook_event_name": "PreToolUse", "tool_name": outil, "tool_input": entree,
                     "transcript_path": str(transcription or ""), "session_id": "nr"})
    for bloc in hooks:
        if not re.fullmatch(bloc.get("matcher") or ".*", outil):
            continue
        for h in bloc["hooks"]:
            m = re.fullmatch(r'python "\$CLAUDE_PROJECT_DIR/([^"]+)" (--headless)', h["command"])
            assert m, h["command"]
            r = subprocess.run([sys.executable, str(ROOT / m.group(1)), m.group(2)], input=ev, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=30)
            if r.returncode == 2:
                return True, r.stderr
            assert r.returncode == 0, r.stderr
            if '"deny"' in r.stdout:
                return True, r.stdout
    return False, ""


def _bash(cmd):
    return _jouer("Bash", {"command": cmd})


@pytest.mark.parametrize("cmd", ["git diff A B", "git diff", "git show HEAD", "git status && git diff HEAD~1",
                                 "git diff | head -50"])
def test_diff_show_nus_refuses_avec_la_forme_permise(cmd):
    refuse, motif = _bash(cmd)
    assert refuse and "--stat" in motif


@pytest.mark.parametrize("cmd", ["git diff --stat", "git diff A B -- tools/x.py", "git show HEAD:tools/x.py",
                                 "git show --name-only HEAD", "git status", "git log --oneline -5",
                                 "python -m pytest tests/x.py -q 2>&1 | tail -20", "ls tools | grep hook"])
def test_commandes_bornees_acceptees(cmd):
    assert _bash(cmd) == (False, "")


def test_read_entier_d_un_gros_fichier_refuse_borne_accepte(tmp_path):
    gros, petit = tmp_path / "gros.py", tmp_path / "petit.py"
    gros.write_text("x = 1\n" * 401, encoding="utf-8")
    petit.write_text("x = 1\n" * 400, encoding="utf-8")
    refuse, motif = _jouer("Read", {"file_path": str(gros)})
    assert refuse and "offset" in motif and "limit" in motif
    assert _jouer("Read", {"file_path": str(gros), "offset": 1, "limit": 100}) == (False, "")
    assert _jouer("Read", {"file_path": str(petit)}) == (False, "")


def _transcription(tmp_path, volume):
    lignes = [
        {"type": "user", "message": {"content": "tache"}},
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "t1", "name": "Grep", "input": {}}]}},
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": "a" * volume}]}},
    ]
    p = tmp_path / "t.jsonl"
    p.write_text("\n".join(json.dumps(x) for x in lignes), encoding="utf-8")
    return p


def test_plafond_de_volume_refuse_les_lectures_au_dela(tmp_path):
    p = _transcription(tmp_path, 410_000)
    refuse, motif = _jouer("Grep", {"pattern": "x"}, p)
    assert refuse and "BUDGET_VOLUME" in motif
    assert _jouer("Grep", {"pattern": "x"}, _transcription(tmp_path, 1000)) == (False, "")


@pytest.mark.parametrize("outil,entree", [
    ("Edit", {"file_path": "a.py"}), ("Write", {"file_path": "a.py"}),
    ("mcp__nokido__conseiller", {"question": "q"}), ("mcp__nokido__plan", {}), ("mcp__nokido__orchestrate", {}),
    ("Bash", {"command": "python -m pytest tests/x.py -q"}),
])
def test_ecriture_conseiller_goap_et_tests_jamais_refuses(tmp_path, outil, entree):
    assert _jouer(outil, entree, _transcription(tmp_path, 900_000)) == (False, "")


def test_reglages_ne_refusent_rien_par_permission_et_n_injectent_rien():
    d = json.loads(REGLAGES.read_text(encoding="utf-8"))
    assert not d["permissions"].get("deny")
    assert set(d["hooks"]) == {"PreToolUse"}


def test_tokens_advisor_message_comptes():
    # premier niveau = cumul de session de l'executeur, PLUS grand que la seule iteration `message` rapportee
    usage = {"input_tokens": 900, "output_tokens": 90, "iterations": [
        {"type": "message", "input_tokens": 100, "output_tokens": 10},
        {"type": "advisor_message", "model": "claude-opus-5-5", "input_tokens": 5000, "output_tokens": 700},
    ]}
    sortie = json.dumps({"type": "result", "usage": usage})
    t = TE._tokens_claude(sortie)
    assert (t["input"], t["output"]) == (5900, 790)
    assert t["conseiller"] == {"claude-opus-5-5": {"input": 5000, "output": 700, "cache_read": 0, "cache_creation": 0}}


def test_tokens_sans_iterations_et_illisibles():
    sortie = json.dumps({"type": "result", "usage": {"input_tokens": 3, "output_tokens": 4}})
    assert (TE._tokens_claude(sortie)["input"], TE._tokens_claude(sortie)["output"]) == (3, 4)
    assert TE._tokens_claude("pas du json") is None


def test_conseil_indisponible_dit_pourquoi(monkeypatch):
    monkeypatch.setattr(TE, "_conseil_actif", lambda: True)
    monkeypatch.setattr(TE, "_journaliser_conseil", lambda *a: None)
    monkeypatch.setattr(TE, "_appeler_conseiller", lambda *a: {
        "avis": "", "fournisseur": None, "escalade": [["groq", "RateLimitError: quota"]]})
    conseil = {}
    assert TE._conseil_plan("tache", "claude", conseil) == ""
    note = " ".join(conseil["notes"])
    assert "conseil: indisponible, delegation SANS conseil" in note and "groq: RateLimitError" in note
