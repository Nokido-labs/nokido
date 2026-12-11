"""NR -- ADVISOR conseil avant fini (succes et echec), journalisation et verdict."""
from __future__ import annotations

import json
import pytest
import sys
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as T

OK_TXT = '{"intent":"OK_DONE","pointer_ref":"commit:abc1234","commit_message":"feat: x"}'

class MockClient:
    prompts: list = []

    def __init__(self, cmd=None, cwd=None, agent=None, env=None):
        pass

    def start(self): pass
    def initialize(self): pass
    def session_new(self): return "sid"
    def set_model(self, sid, m): pass
    def close(self): pass

    def prompt(self, sid, text, timeout=None):
        MockClient.prompts.append(text)
        return {"text": OK_TXT}


def test_conseil_a_revoir_succes_et_echec(monkeypatch):
    monkeypatch.setenv("LAFORGE_CONSEIL_REVUE_SUCCES", "1")
    # (a) _conseil_a_revoir(True, "livre", "") is True -- RED par assertion sur symbole EXISTANT
    assert T._conseil_a_revoir(True, "livre", "") is True
    # Test option interrupteur desactive
    monkeypatch.setenv("LAFORGE_CONSEIL_REVUE_SUCCES", "0")
    assert T._conseil_a_revoir(True, "livre", "") is False


def test_verdict_conseil():
    # (b) _verdict_conseil : OK / A_CORRIGER / ILLISIBLE
    assert T._verdict_conseil("VERDICT: OK\nTout est bon.") == "OK"
    assert T._verdict_conseil("VERDICT:   OK  \n") == "OK"
    assert T._verdict_conseil("VERDICT: A_CORRIGER\nIl manque un fichier.") == "A_CORRIGER"
    assert T._verdict_conseil("VERDICT: a_corriger\n") == "A_CORRIGER"
    assert T._verdict_conseil("VERDICT: ok") == "OK"
    assert T._verdict_conseil("Autre chose sans verdict") == "ILLISIBLE"
    assert T._verdict_conseil("") == "ILLISIBLE"


def test_journaliser_conseil_redirige(tmp_path, monkeypatch):
    # (c) _appeler_conseiller monkeypatche, journal redirige vers tmp_path -> JSONL
    j_file = tmp_path / "conseils.jsonl"
    monkeypatch.setattr(T, "_JOURNAL_CONSEILS", j_file)
    conseil = {"task_id": "task_123", "voie": "opencode"}
    r = {"avis": "VERDICT: OK\nRien a signaler.", "fournisseur": "ollama", "escalade": ["step1"], "erreur": None}
    T._journaliser_conseil(conseil, "revue", r)
    assert j_file.exists()
    lignes = [json.loads(line) for line in j_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lignes) == 1
    entree = lignes[0]
    assert entree["task_id"] == "task_123"
    assert entree["voie"] == "opencode"
    assert entree["etape"] == "revue"
    assert entree["fournisseur"] == "ollama"
    assert entree["verdict"] == "OK"
    assert entree["avis"] == "VERDICT: OK\nRien a signaler."


def test_succes_avec_verdict_illisible_ou_ok_pas_de_relance(tmp_path, monkeypatch):
    # (d) succes + ILLISIBLE -> pas de relance, ok BD inchange
    wt = tmp_path / "wt"
    wt.mkdir()
    subprocess.run(["git", "init", "-q", str(wt)], check=True)
    MockClient.prompts = []
    monkeypatch.setattr(T, "ACPClient", MockClient)
    monkeypatch.setenv("LAFORGE_OPENCODE_GPTOSS_WORKDIR", str(wt))
    monkeypatch.setenv("LAFORGE_CONSEILLER", "1")
    monkeypatch.setenv("LAFORGE_CONSEIL_REVUE_SUCCES", "1")
    monkeypatch.setattr(T, "_jeton_opencode_instance", lambda i: "tok")
    monkeypatch.setattr(T, "_committer_pour_agent", lambda *a, **k: "")
    clos = {}
    monkeypatch.setattr(T, "_clore_delegation", lambda tid, tok, ok, d, intent=None, workdir=None, *, verdict=None: clos.update(ok=ok, d=d))
    efs = {}
    monkeypatch.setattr(T, "_finaliser_effet", lambda tid, ok, effet: efs.update(effet=effet) or ok)
    appels = []
    monkeypatch.setattr(T, "_CONSEIL_COMPTEUR", {})

    # Mock conseiller rendant un avis sans 'VERDICT: ...'
    monkeypatch.setattr(T, "_appeler_conseiller", lambda t, e, c: appels.append(e) or
                        {"avis": "Avis informatif sans verdict formalise", "fournisseur": "ollama", "escalade": []})
    it = iter([(True, "commits produits : 1", "OK_DONE")])
    monkeypatch.setattr(T, "_juger_livraison", lambda ok, d, wt, avant, autorises=None, desc=None, **_k: next(it))

    task = {"id": "t_succes", "agent": "OPENCODE_GPTOSS", "description": "Tache reussie"}
    T._delegate_to_opencode(dict(task), "tk")

    # plan appele au debut, revue appelee a la fin
    assert appels == ["plan", "revue"]
    # Pas de relance, donc un seul prompt envoye
    assert len(MockClient.prompts) == 1
    # Le succes est conserve
    assert clos["ok"] is True
    assert "conseil final: ILLISIBLE" in efs["effet"]
