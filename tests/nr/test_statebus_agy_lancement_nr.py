"""NR -- statebus AGY, branchement sur le lancement (SB-1, SB-3, SB-7 du contrat CONTRAT_STATEBUS_AGY_STREAM_2026-12-15).

Un faux agy (script Python) emet du NDJSON avec une pause : l'executeur doit ecrire les evenements PENDANT la session,
publier l'etat, et rendre aux consommateurs inchanges (lire_sortie_agy, noter_conversation_agy) une enveloppe json
reconstruite depuis l'evenement `result` -- jamais un SUCCESS fabrique.
"""
from __future__ import annotations

import json
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "app"))
import forge_task_executor as fte  # noqa: E402


def _faux_agy(tmp_path, lignes, pause=0.0, fin_pause=0.0):
    s = tmp_path / "faux_agy.py"
    s.write_text(textwrap.dedent("""
        import sys, time
        for i, l in enumerate(%r):
            print(l, flush=True)
            if i == 1:
                time.sleep(%r)
        time.sleep(%r)
    """ % ([json.dumps(x) if not isinstance(x, str) else x for x in lignes], pause, fin_pause)), encoding="utf-8")
    return [sys.executable, str(s)]


OUTIL = {"event": "step_update", "step_update": {"step_type": "tool", "step_index": 1, "state": "ACTIVE",
                                                  "tool_info": {"name": "view_file", "parameters": {}}}}
RESULT = {"event": "result", "result": {"status": "SUCCESS", "response": "Reponse finale", "conversation_id": "c9",
                                        "duration_seconds": 1.5}}


def test_sb1_evenement_ecrit_pendant_la_session_et_enveloppe_reconstruite(tmp_path, monkeypatch):
    monkeypatch.setattr(fte, "ROOT", tmp_path)
    cmd = _faux_agy(tmp_path, [{"event": "init", "conversation_id": "c9"}, OUTIL, RESULT], pause=1.5)
    r = fte._executer_agy_flux(cmd, timeout_s=30, env=None, cwd=str(tmp_path), task_id="t/42", modele="m")
    flux = tmp_path / "sandbox" / "jobs" / "agy_t_42.flux.jsonl"
    evs = [json.loads(x) for x in flux.read_text(encoding="utf-8").splitlines()]
    pas = [e for e in evs if e["type"] == "agy.step"]
    fin = [e for e in evs if e["type"] == "agy.result"]
    assert pas and fin and fin[0]["ts"] - pas[0]["ts"] >= 1.0, "l'etape doit etre ecrite AVANT la fin (SB-1)"
    assert fte.lire_sortie_agy(r.stdout) == (True, "Reponse finale")
    assert json.loads(r.stdout)["conversation_id"] == "c9" and r.returncode == 0


def test_sb3_etat_publie_et_date(tmp_path, monkeypatch):
    monkeypatch.setattr(fte, "ROOT", tmp_path)
    cmd = _faux_agy(tmp_path, [{"event": "init", "conversation_id": "c9"}, OUTIL, RESULT])
    fte._executer_agy_flux(cmd, timeout_s=30, env=None, cwd=str(tmp_path), task_id="t42", modele="m")
    etat = json.loads((tmp_path / "sandbox" / "jobs" / "agy_t42.etat.json").read_text(encoding="utf-8"))
    assert etat["dernier_outil"] == "view_file" and etat["statut"] == "SUCCESS" and etat["modele_demande"] == "m"


def test_sb7_sans_result_jamais_de_succes_fabrique(tmp_path, monkeypatch):
    monkeypatch.setattr(fte, "ROOT", tmp_path)
    cmd = _faux_agy(tmp_path, [{"event": "init"}, OUTIL, {"event": "step_update", "step_update": {
        "step_type": "agent_response", "step_index": 2, "state": "DONE", "text_delta": "a moitie"}}])
    r = fte._executer_agy_flux(cmd, timeout_s=30, env=None, cwd=str(tmp_path), task_id="t43", modele="m")
    ok, detail = fte.lire_sortie_agy(r.stdout)
    assert ok is False and "a moitie" in detail


def test_delai_depasse_leve_timeout_comme_avant(tmp_path, monkeypatch):
    monkeypatch.setattr(fte, "ROOT", tmp_path)
    cmd = _faux_agy(tmp_path, [{"event": "init"}, OUTIL], fin_pause=20)
    t0 = time.time()
    with pytest.raises(subprocess.TimeoutExpired):
        fte._executer_agy_flux(cmd, timeout_s=2, env=None, cwd=str(tmp_path), task_id="t44", modele="m")
    assert time.time() - t0 < 15


def test_interrupteur_lu_a_chaque_appel(monkeypatch):
    monkeypatch.setenv("LAFORGE_AGY_STREAM", "0")
    assert fte._agy_flux_actif() is False
    monkeypatch.setenv("LAFORGE_AGY_STREAM", "1")
    assert fte._agy_flux_actif() is True
    monkeypatch.delenv("LAFORGE_AGY_STREAM")
    assert fte._agy_flux_actif() is True
