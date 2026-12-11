"""NR R0-a -- l'integration consigne la decision de l'integrateur (Q du PUCT).

Mesure 20/11 : le registre sandbox/motivation_resultats.jsonl ne recevait que des echecs automatiques ; aucune
reussite n'etait consignee car `tools/forge_merge_gate.py` n'appelait pas `forge_motivation`. Contrat :
  * livraison integree (commit present sur alpha) -> UNE ligne source=integrateur, verdict=INTEGREE, job_id, sha ;
  * livraison refusee (tests rouges apres integration) -> UNE ligne REJETEE ;
  * integration illisible (UNKNOWN) -> RIEN d'ecrit ; dry-run (intention) -> RIEN d'ecrit.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _module():
    spec = importlib.util.spec_from_file_location("forge_merge_gate_decision_nr", ROOT / "tools" / "forge_merge_gate.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    sys.path.insert(0, str(ROOT))
    spec.loader.exec_module(m)
    return m


def _g(repo, *args):
    r = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, (args, r.stdout, r.stderr)
    return r.stdout.strip()


def _depot(tmp_path, test_contenu):
    repo = tmp_path / "depot"
    repo.mkdir()
    _g(repo, "init", "-q", "-b", "alpha")
    _g(repo, "config", "user.email", "t@t")
    _g(repo, "config", "user.name", "t")
    _g(repo, "config", "commit.gpgsign", "false")
    (repo / "base.txt").write_text("base\n", encoding="utf-8")
    _g(repo, "add", "base.txt")
    _g(repo, "commit", "-q", "-m", "base")
    _g(repo, "checkout", "-q", "-b", "tache/x")
    (repo / "test_livre_nr.py").write_text(test_contenu, encoding="utf-8")
    _g(repo, "add", "test_livre_nr.py")
    _g(repo, "commit", "-q", "-m", "livraison")
    sha = _g(repo, "rev-parse", "HEAD")
    _g(repo, "checkout", "-q", "alpha")
    return repo, sha


def _lignes(chemin):
    if not chemin.exists():
        return []
    return [json.loads(l) for l in chemin.read_text(encoding="utf-8").splitlines() if l.strip()]


def _env(monkeypatch, tmp_path):
    reg = tmp_path / "resultats.jsonl"
    monkeypatch.setenv("NOKIDO_MOTIVATION_RESULTATS", str(reg))
    monkeypatch.setenv("NOKIDO_MOTIVATION_SANS_CORPS", "1")
    return reg


def test_une_integration_reussie_consigne_INTEGREE(monkeypatch, tmp_path):
    reg = _env(monkeypatch, tmp_path)
    repo, sha = _depot(tmp_path, "def test_ok():\n    assert True\n")
    m = _module()
    r = m.reconcilier(sha, ["test_livre_nr.py"], apply=True, agent="AGENT_X", sujet="s", root=repo,
                      allow_critical=True, job_id="job_synth_1")
    assert r["decision"] == "INTEGRE", r
    lignes = _lignes(reg)
    assert len(lignes) == 1, lignes
    assert lignes[0]["source"] == "integrateur" and lignes[0]["verdict"] == "INTEGREE"
    assert lignes[0]["job_id"] == "job_synth_1" and lignes[0]["sha"] == sha


def test_une_livraison_refusee_consigne_REJETEE(monkeypatch, tmp_path):
    reg = _env(monkeypatch, tmp_path)
    repo, sha = _depot(tmp_path, "def test_ko():\n    assert False\n")
    m = _module()
    r = m.reconcilier(sha, ["test_livre_nr.py"], apply=True, agent="AGENT_X", sujet="s", root=repo,
                      allow_critical=True, job_id="job_synth_2", tests=["test_livre_nr.py"])
    assert str(r["decision"]).startswith("REJET"), r
    lignes = _lignes(reg)
    assert len(lignes) == 1, lignes
    assert lignes[0]["verdict"] == "REJETEE" and lignes[0]["source"] == "integrateur"


def test_une_integration_illisible_n_ecrit_rien(monkeypatch, tmp_path):
    reg = _env(monkeypatch, tmp_path)
    repo, _ = _depot(tmp_path, "def test_ok():\n    assert True\n")
    m = _module()
    r = m.reconcilier("0" * 40, ["test_livre_nr.py"], apply=True, agent="AGENT_X", root=repo,
                      allow_critical=True, job_id="job_synth_3")
    assert str(r["decision"]).startswith("ABANDON"), r
    assert _lignes(reg) == []


def test_un_dry_run_n_ecrit_rien(monkeypatch, tmp_path):
    reg = _env(monkeypatch, tmp_path)
    repo, sha = _depot(tmp_path, "def test_ok():\n    assert True\n")
    m = _module()
    r = m.reconcilier(sha, ["test_livre_nr.py"], apply=False, agent="AGENT_X", root=repo, job_id="job_synth_4")
    assert r["applique"] is False
    assert _lignes(reg) == []
