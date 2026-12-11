"""NR 26/11 : une tache AGY coupee par print_timeout REPREND sa conversation (--conversation <id>) au lieu de
repartir de zero (job_667e60f7) ; un tour abouti efface la memoire."""
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for p in (str(RACINE), str(RACINE / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_task_executor as te  # noqa: E402


def _isoler(monkeypatch, tmp_path):
    monkeypatch.setattr(te, "_conv_reprise_path", lambda t: tmp_path / ("agy_conv_%s.txt" % t))


def test_session_neuve_par_defaut(monkeypatch, tmp_path):
    _isoler(monkeypatch, tmp_path)
    assert te.args_session_agy("job_x") == ["--new-project"]


def test_coupure_memorisee_puis_reprise(monkeypatch, tmp_path):
    _isoler(monkeypatch, tmp_path)
    raw = json.dumps({"status": "ERROR", "conversation_id": "5ba59dee",
                      "error": "print timeout after 24m30s with the turn still in progress; the response is partial"})
    assert te.noter_conversation_agy(raw, "job_x") == "5ba59dee"
    assert te.args_session_agy("job_x") == ["--conversation", "5ba59dee"]
    assert te.args_session_agy("job_autre") == ["--new-project"]  # cloisonne par tache


def test_finished_reason_print_timeout(monkeypatch, tmp_path):
    _isoler(monkeypatch, tmp_path)
    raw = json.dumps({"status": "SUCCESS", "response": "", "finished_reason": "print_timeout", "conversation_id": "c1"})
    assert te.noter_conversation_agy(raw, "job_y") == "c1"


def test_autre_erreur_ne_memorise_rien(monkeypatch, tmp_path):
    _isoler(monkeypatch, tmp_path)
    raw = json.dumps({"status": "ERROR", "conversation_id": "c2", "error": "Individual quota reached"})
    assert te.noter_conversation_agy(raw, "job_z") is None
    assert te.args_session_agy("job_z") == ["--new-project"]


def test_tour_abouti_efface(monkeypatch, tmp_path):
    _isoler(monkeypatch, tmp_path)
    te.noter_conversation_agy(json.dumps({"error": "print timeout", "conversation_id": "c3"}), "job_w")
    te.noter_conversation_agy("{}", "job_w", ok=True)
    assert te.args_session_agy("job_w") == ["--new-project"]
