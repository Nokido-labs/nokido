# -*- coding: utf-8 -*-
"""NR 27/11 (SG3) -- coupure AGY `print timeout after ...` : reprise bornee `--conversation <id>`,
jamais FAILED silencieux quand un conversation_id est note ; FAILED motive sans id ou apres
epuisement de la borne ; `--print-timeout` borne > 0 selon le palier (source unique).
"""
from __future__ import annotations

import contextlib
import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "tools"), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as te  # noqa: E402

pytestmark = pytest.mark.timeout(60)


def _preparer_delegate(monkeypatch, tmp_path, reponses):
    """Isole `_delegate_to_agy` sans base, sans reseau, sans verrou reel."""
    agy_bin = tmp_path / "agy.exe"
    agy_bin.write_text("x", encoding="utf-8")
    wt = tmp_path / "wt"
    wt.mkdir()

    for var in ("LAFORGE_AGY_PRINT_TIMEOUT_S", "LAFORGE_AGY_PERMISSIONS",
                "LAFORGE_AGY_MODEL", "LAFORGE_AGY_EFFORT"):
        monkeypatch.delenv(var, raising=False)

    monkeypatch.setattr(te, "_bin_agy", lambda: str(agy_bin))
    monkeypatch.setattr(te, "_workdir_agy", lambda: str(wt))
    monkeypatch.setattr(te, "_env_agy", lambda: {"GEMINI_CLI_HOME": str(tmp_path / "prof")})
    monkeypatch.setattr(te, "_conv_reprise_path", lambda t: tmp_path / f"agy_conv_{t}.txt")

    monkeypatch.setattr(te, "_preparer_consigne_executant", lambda d: (d, None))
    monkeypatch.setattr(te, "precharger_corps_consigne", lambda d, **kw: d)
    monkeypatch.setattr(te, "servir_documents_cites", lambda d, **kw: (d, {}))
    monkeypatch.setattr(te, "_consigner_manifeste_contexte", lambda *a, **kw: None)
    monkeypatch.setattr(te, "_contexte_prive_refuse_avant_lancement", lambda *a, **kw: False)
    monkeypatch.setattr(te, "_chemins_hors_bac", lambda *a, **kw: [])

    monkeypatch.setattr(te, "_etat_git", lambda wd: ("a" * 40, 0))
    monkeypatch.setattr(te, "_chemins_status", lambda wd: frozenset())
    monkeypatch.setattr(te, "_rapatrier_ecrits_hors_tache", lambda *a, **kw: [])
    monkeypatch.setattr(
        te, "_modele_agy",
        lambda desc="", **kw: "gemini-4-hydrogen-high" if "taille: L" in desc else "gemini-4-hydrogen-low",
    )
    monkeypatch.setattr(te, "_conserver_sortie_agy", lambda tid, r: "")
    monkeypatch.setattr(te, "_battement_delegation", lambda *a, **kw: contextlib.nullcontext())
    monkeypatch.setattr(te, "_acquerir_verrou_workdir_agy", lambda *a, **kw: ("tok_wd", ""))

    faux_lm = types.SimpleNamespace(liberer=lambda tok: None)
    try:
        from nokido_agent.app import forge_lock_manager as _flm
        monkeypatch.setattr(_flm, "get_lock_manager", lambda: faux_lm)
    except ImportError:
        pass
    try:
        from nokido_agent.app import forge_tool_scope as _fts
        monkeypatch.setattr(_fts, "set_scope_groupe", lambda *a, **kw: {"intent_code": "edition_code", "n_tools": 5})
    except ImportError:
        pass

    appels = []
    file_reponses = list(reponses)

    def _faux_run(cmd, **kwargs):
        if len(appels) >= 10:
            raise AssertionError("Boucle infinie de reprises AGY detectee (>= 10 appels)")
        appels.append({"cmd": list(cmd), "timeout": kwargs.get("timeout")})
        rep = file_reponses.pop(0) if len(file_reponses) > 1 else file_reponses[0]
        if isinstance(rep, dict):
            stdout = json.dumps(rep)
            rc, stderr = (0 if rep.get("status") == "SUCCESS" else 1), ""
        else:
            rc, stdout, stderr = rep
        return subprocess.CompletedProcess(cmd, rc, stdout=stdout, stderr=stderr)

    monkeypatch.setattr(subprocess, "run", _faux_run)
    # 15/12 statebus : le chemin par defaut lit agy en stream-json (_executer_agy_flux, Popen) ; le faux agy y est
    # branche pour que ce NR couvre le chemin REEL et non l'ancien `--output-format json`.
    monkeypatch.setattr(te, "_executer_agy_flux",
                        lambda cmd, timeout_s, env, cwd, task_id, modele: _faux_run(cmd, timeout=timeout_s, env=env,
                                                                                   cwd=cwd))

    monkeypatch.setattr(te, "_committer_pour_agent", lambda *a, **kw: "commit executeur de 1 fichier")
    monkeypatch.setattr(te, "_preserver_livraison", lambda *a, **kw: None)
    monkeypatch.setattr(
        te, "_juger_livraison",
        lambda ok, detail, workdir, avant, **kw: (
            ok,
            "[effet observe] commits produits : 1" if ok else "[effet observe] commits produits : 0",
            None,
        ),
    )
    monkeypatch.setattr(te, "_conseil_actif", lambda: False)
    monkeypatch.setattr(te, "_conseil_plan", lambda *a, **kw: "")
    monkeypatch.setattr(te, "_conseil_trace", lambda effet, c: effet)
    monkeypatch.setattr(te, "_conseil_compter", lambda *a, **kw: None)
    monkeypatch.setattr(te, "_finaliser_effet", lambda tid, ok, effet: ok)
    monkeypatch.setattr(te, "_noter_succes_agy", lambda m: None)

    reaffectations = []
    clos = []
    monkeypatch.setattr(te, "_reaffecter", lambda t, motif, **kw: reaffectations.append((t, motif)) or False)
    monkeypatch.setattr(
        te, "_clore_delegation",
        lambda tid, tok, ok, detail, intent=None, workdir=None, *, verdict=None: clos.append(
            {"task_id": tid, "ok": ok, "detail": detail, "intent": intent, "verdict": verdict}
        ),
    )
    return appels, clos, reaffectations


def test_print_timeout_avec_conversation_id_declenche_une_reprise_pas_failed(monkeypatch, tmp_path):
    appels, clos, _ = _preparer_delegate(
        monkeypatch, tmp_path,
        [
            {
                "status": "ERROR",
                "conversation_id": "conv_3670d859",
                "error": "print timeout after 24m30s with the turn still in progress; the response is partial",
            },
            {
                "status": "SUCCESS",
                "conversation_id": "conv_3670d859",
                "response": 'Fait. {"intent":"OK_DONE","pointer_ref":"tools/x.py"}',
            },
        ],
    )
    te._delegate_to_agy({"id": "job_3670d859", "description": "taille: L\ncorrige x"}, "tok")
    assert len(appels) == 2
    assert "--new-project" in appels[0]["cmd"] and "--conversation" not in appels[0]["cmd"]
    idx_conv = appels[1]["cmd"].index("--conversation")
    assert appels[1]["cmd"][idx_conv + 1] == "conv_3670d859"
    assert "--new-project" not in appels[1]["cmd"]
    assert len(clos) == 1 and clos[0]["ok"] is True
    assert te.args_session_agy("job_3670d859") == ["--new-project"]


def test_print_timeout_sans_conversation_id_failed_motive_sans_reprise(monkeypatch, tmp_path):
    appels, clos, reaffectations = _preparer_delegate(
        monkeypatch, tmp_path,
        [{"status": "ERROR", "error": "print timeout after 24m30s with the turn still in progress"}],
    )
    te._delegate_to_agy({"id": "job_sans_cid", "description": "taille: M\ncorrige y"}, "tok")
    assert len(appels) == 1
    assert len(clos) == 1 and clos[0]["ok"] is False
    assert "REPRISE_PRINT_TIMEOUT_IMPOSSIBLE" in clos[0]["detail"]
    assert "conversation_id" in clos[0]["detail"]
    assert reaffectations == []


def test_print_timeout_borne_de_reprises_respectee_et_dite(monkeypatch, tmp_path):
    monkeypatch.setattr(te, "AGY_MAX_REPRISES_PRINT_TIMEOUT", 1)
    appels, clos, reaffectations = _preparer_delegate(
        monkeypatch, tmp_path,
        [{"status": "ERROR", "conversation_id": "conv_boucle", "error": "print timeout after 24m30s"}],
    )
    te._delegate_to_agy({"id": "job_borne", "description": "taille: L\ncorrige z"}, "tok")
    assert len(appels) == 2
    idx_conv = appels[1]["cmd"].index("--conversation")
    assert appels[1]["cmd"][idx_conv + 1] == "conv_boucle"
    assert len(clos) == 1 and clos[0]["ok"] is False
    assert "REPRISE_PRINT_TIMEOUT_EPUISEE" in clos[0]["detail"]
    assert "1/1" in clos[0]["detail"]
    assert te.args_session_agy("job_borne") == ["--new-project"]
    assert reaffectations == []


def test_print_timeout_finished_reason_declenche_aussi_reprise(monkeypatch, tmp_path):
    appels, clos, _ = _preparer_delegate(
        monkeypatch, tmp_path,
        [
            {"status": "SUCCESS", "response": "", "finished_reason": "print_timeout", "conversation_id": "conv_fr_1"},
            {"status": "SUCCESS", "response": "termine"},
        ],
    )
    te._delegate_to_agy({"id": "job_fr", "description": "taille: M\ncorrige w"}, "tok")
    assert len(appels) == 2
    idx_conv = appels[1]["cmd"].index("--conversation")
    assert appels[1]["cmd"][idx_conv + 1] == "conv_fr_1"
    assert len(clos) == 1 and clos[0]["ok"] is True


def test_print_timeout_selon_palier_source_unique(monkeypatch):
    monkeypatch.delenv("LAFORGE_AGY_PRINT_TIMEOUT_S", raising=False)
    assert set(te.AGY_PRINT_TIMEOUT_PAR_TAILLE) >= {"S", "M", "L"}
    assert all(v > 0 for v in te.AGY_PRINT_TIMEOUT_PAR_TAILLE.values())
    s_val = te.print_timeout_agy_s("taille: S\npetit")
    m_val = te.print_timeout_agy_s("taille: M\nmoyen")
    l_val = te.print_timeout_agy_s("taille: L\ngros")
    assert s_val < m_val < l_val
    assert l_val > 1470
    assert te.print_timeout_agy_s("sans taille") == m_val
    monkeypatch.setenv("LAFORGE_AGY_PRINT_TIMEOUT_S", "900")
    assert te.print_timeout_agy_s("taille: L\ngros") == 900


def test_commande_delegate_to_agy_porte_print_timeout_du_palier_et_timeout_subprocess_coherent(monkeypatch, tmp_path):
    appels, clos, _ = _preparer_delegate(
        monkeypatch, tmp_path,
        [
            {"status": "SUCCESS", "response": "ok S"},
            {"status": "SUCCESS", "response": "ok L"},
        ],
    )
    te._delegate_to_agy({"id": "job_s", "description": "taille: S\npetit"}, "tok")
    te._delegate_to_agy({"id": "job_l", "description": "taille: L\ngros"}, "tok")
    assert len(appels) == 2
    assert len(clos) == 2 and all(c["ok"] is True for c in clos)

    cmd_s, cmd_l = appels[0]["cmd"], appels[1]["cmd"]
    pt_s = cmd_s[cmd_s.index("--print-timeout") + 1]
    pt_l = cmd_l[cmd_l.index("--print-timeout") + 1]
    assert pt_s == f"{te.print_timeout_agy_s('taille: S')}s" == "600s"
    assert pt_l == f"{te.print_timeout_agy_s('taille: L')}s" == "2700s"
    assert pt_s != "0s" and pt_l != "0s"
    assert appels[1]["timeout"] > te.print_timeout_agy_s("taille: L")

    src = (RACINE / "tools" / "forge_task_executor.py").read_text(encoding="utf-8")
    corps = src.split("def _delegate_to_agy", 1)[1].split("\ndef ", 1)[0]
    # 28/11 : le palier tient compte du niveau du modele lance (NR test_agy_print_timeout_effort_modele_nr).
    assert "print_timeout_agy_s(desc, modele=_mod)" in corps
    assert "_agy_permission_args(print_timeout_s=" in corps
