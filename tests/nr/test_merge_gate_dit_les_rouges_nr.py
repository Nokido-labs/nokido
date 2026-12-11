from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SORTIE_PYTEST_FACTICE = """\
=================================== FAILURES ===================================
tests/nr/test_exemple.py:12: ValueError: valeur invalide
E   assert 'abc' == 'def'
E   Authorization: Bearer tok_super_secret_123
==================================== ERRORS ====================================
______________________ ERROR at setup of test_beta ______________________
tests/nr/test_exemple.py:18: RuntimeError: setup impossible
=========================== short test summary info ===========================
FAILED tests/nr/test_exemple.py::test_alpha - ValueError: valeur invalide
ERROR tests/nr/test_exemple.py::test_beta - RuntimeError: setup impossible
== 1 failed, 1 error in 0.25s ==
"""


def _mod(monkeypatch):
    spec = importlib.util.spec_from_file_location("forge_merge_gate_nr", ROOT / "tools" / "forge_merge_gate.py")
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "forge_merge_gate_nr", mod)
    spec.loader.exec_module(mod)
    return mod


def test_achever_dit_les_rouges_et_filtre_les_secrets(monkeypatch, tmp_path):
    m = _mod(monkeypatch)
    appels_run = []

    def faux_git(args, cwd=None, env=None):
        if args[:2] == ["diff", "--cached"]:
            return 1, "", ""
        return 0, "", ""

    def faux_run(cmd, **kwargs):
        appels_run.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, stdout=SORTIE_PYTEST_FACTICE, stderr="")

    monkeypatch.setattr(m, "_git", faux_git)
    monkeypatch.setattr(m, "_remettre_alpha", lambda fichiers, root: None)
    monkeypatch.setattr(m, "_consigner_decision", lambda r, verdict, origine, root: None)
    monkeypatch.setattr(m.subprocess, "run", faux_run)

    r = {"applique": False}
    plan = {"a_integrer": ["tools/forge_merge_gate.py"], "hors_consigne": []}
    res = m._achever(r, plan, tmp_path, ["tests/nr/test_exemple.py"], "msg")

    assert res["decision"].startswith("REJET : tests rouges"), res
    assert res["applique"] is False
    assert appels_run and "-rfE" in appels_run[0] and "--tb=line" in appels_run[0]

    texte_rouges = "\n".join(res["rouges"])
    assert "test_alpha" in texte_rouges
    assert "test_beta" in texte_rouges
    assert "ValueError" in texte_rouges
    assert "RuntimeError" in texte_rouges
    assert "'abc' == 'def'" not in texte_rouges
    assert "Bearer" not in texte_rouges
    assert "tok_super_secret_123" not in texte_rouges
    assert res["rouges_ecartees"] == 2


def test_verifier_livraison_dit_les_rouges_et_garde_verdict(monkeypatch, tmp_path):
    m = _mod(monkeypatch)
    commandes_oracle = []

    def faux_git(args, cwd=None, env=None):
        if args[:2] == ["rev-parse", "--verify"]:
            return 0, "abc123def456", ""
        if args[:1] == ["show"]:
            return 0, "print('ok')\n", ""
        if args[:2] == ["diff", "--name-only"]:
            return 0, "tools/forge_merge_gate.py\n", ""
        return 0, "", ""

    def faux_oracle(depot, base_sha, candidat, cmd, **kwargs):
        commandes_oracle.append(cmd)
        return {
            "verdict": "CORRECTNESS_FAIL",
            "rc": 1,
            "pourquoi": "",
            "sortie": SORTIE_PYTEST_FACTICE,
            "erreurs": "",
            "duree_s": 0.25,
        }

    monkeypatch.setattr(m, "_git", faux_git)
    monkeypatch.setattr(m, "pre_revue", lambda *a, **kw: {"refuse": False, "violations": []})
    monkeypatch.setattr(m, "oracle_gele", faux_oracle)

    v = m.verifier_livraison(
        tmp_path,
        "job_x",
        "sha_cand",
        "sha_base",
        ["tools/forge_merge_gate.py"],
        ["tests/nr/test_exemple.py"],
    )

    assert v["verdict"] == "FAIL", v
    assert commandes_oracle and "-rfE" in commandes_oracle[0] and "--tb=line" in commandes_oracle[0]

    texte_rouges = "\n".join(v["rouges"])
    assert "test_alpha" in texte_rouges
    assert "test_beta" in texte_rouges
    assert "ValueError" in texte_rouges
    assert "RuntimeError" in texte_rouges
    assert "'abc' == 'def'" not in texte_rouges
    assert "Bearer" not in texte_rouges
    assert v["rouges_ecartees"] == 2


def test_extraire_rouges_plafond_troncature_et_hygiene(monkeypatch):
    m = _mod(monkeypatch)
    lignes = [f"FAILED tests/t.py::test_{i} - ValueError: " + ("x" * 250) for i in range(25)]
    lignes += [
        "E   assert a != b",
        "E   assert 'x' in ['y']",
        "E   TOKEN=12345",
        "E   client_Secret=abcd",
        "E   api_KEY=xyz",
    ]
    rouges, ecartees = m._extraire_rouges("\n".join(lignes))
    assert len(rouges) == 20
    assert all(len(l) <= 200 for l in rouges)
    assert ecartees == 5
