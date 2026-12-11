"""NR — jeux d'evaluation de trajectoire d'outils (patron ADK evalset).

Garanties :
  1. chargement d'un `.evalset.json` (requetes, expected_tool_uses ordonnes,
     reponse de reference) ;
  2. comparaison de la trajectoire reelle (outils + arguments cles) ;
  3. score par cas (parfait = 1.0, manquant/mal ordonne < 1.0) ;
  4. 2 jeux exemples sous tests/fixtures/evalset/ charges sans erreur ;
  5. aucun appel reseau ; trajectoire fournie localement.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("app", "tools"):
    _p = str(ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pytest

import forge_replay_bench as frb

FIXTURES = ROOT / "tests" / "fixtures" / "evalset"


def test_fixtures_existent():
    assert (FIXTURES / "evalset_basic_tools.json").exists()
    assert (FIXTURES / "evalset_multi_step.json").exists()


def test_load_evalset_basic():
    es = frb.load_evalset(str(FIXTURES / "evalset_basic_tools.json"))
    assert len(es.cases) == 3
    assert es.eval_set_id == "basic_tools"
    c0 = es.cases[0]
    assert c0.eval_id == "read_readme"
    assert "README" in c0.query
    assert len(c0.expected_tool_uses) == 2


def test_load_evalset_aliases():
    for fn in (frb.read_evalset, frb.parse_evalset, frb.load_eval_set):
        es = fn(str(FIXTURES / "evalset_multi_step.json"))
        assert len(es.cases) == 2


def test_compare_trajectory_parfait():
    actual = [
        {"tool_name": "glob", "args": {"pattern": "**/README.md"}},
        {"tool_name": "read", "args": {"path": "README.md"}},
    ]
    expected = [
        {"tool_name": "glob", "args": {"pattern": "**/README.md"}},
        {"tool_name": "read", "args": {"path": "README.md"}},
    ]
    res = frb.compare_trajectory(actual, expected)
    assert res["score"] == 1.0
    assert res["exact_match"] is True
    assert res["match"] is True
    assert res["tool_names_match"] is True
    assert res["args_match"] is True


def test_compare_trajectory_manquant():
    actual = [{"tool_name": "read", "args": {"path": "README.md"}}]
    expected = [
        {"tool_name": "glob", "args": {"pattern": "**/README.md"}},
        {"tool_name": "read", "args": {"path": "README.md"}},
    ]
    res = frb.compare_trajectory(actual, expected)
    assert res["score"] < 1.0
    assert res["exact_match"] is False
    assert res["total_expected"] == 2
    assert res["total_actual"] == 1


def test_compare_trajectory_mauvais_ordre():
    actual = [
        {"tool_name": "read", "args": {"path": "README.md"}},
        {"tool_name": "glob", "args": {"pattern": "**/README.md"}},
    ]
    expected = [
        {"tool_name": "glob", "args": {"pattern": "**/README.md"}},
        {"tool_name": "read", "args": {"path": "README.md"}},
    ]
    res = frb.compare_trajectory(actual, expected)
    # meme outils mais ordre different -> pas un match exact
    assert res["exact_match"] is False
    assert res["tool_names_match"] is False


def test_compare_trajectory_args_cles():
    # args reels peuvent avoir des cles supplementaires
    actual = [{"tool_name": "glob", "args": {"pattern": "**/README.md", "limit": 10}}]
    expected = [{"tool_name": "glob", "args": {"pattern": "**/README.md"}}]
    res = frb.compare_trajectory(actual, expected)
    assert res["score"] == 1.0
    assert res["args_match"] is True


def test_score_case_parfait():
    case = {
        "eval_id": "c1",
        "query": "q",
        "expected_tool_uses": [
            {"tool_name": "glob", "args": {"pattern": "*.md"}},
        ],
        "reference": "ok",
    }
    actual = [{"tool_name": "glob", "args": {"pattern": "*.md"}}]
    res = frb.score_case(case, actual_tool_uses=actual)
    assert res.score == 1.0
    assert res.passed is True
    assert res.match is True
    assert res.response_match is None or res.response_match is True


def test_score_case_avec_runner():
    case = {
        "eval_id": "c2",
        "query": "q",
        "expected_tool_uses": [
            {"tool_name": "read", "args": {"path": "x.py"}},
        ],
    }

    def runner(q):
        return {"tool_uses": [{"tool_name": "read", "args": {"path": "x.py"}}],
                "response": "done"}

    res = frb.score_case(case, runner=runner)
    assert res.score == 1.0
    assert res.passed is True
    assert res.actual_response == "done"


def test_run_evalset():
    es_path = str(FIXTURES / "evalset_basic_tools.json")
    # Fournir des actuals parfaits pour les 2 premiers cas, rien pour le 3e (aucun outil attendu).
    actuals = {
        "read_readme": [
            {"tool_name": "glob", "args": {"pattern": "**/README.md"}},
            {"tool_name": "read", "args": {"path": "README.md"}},
        ],
        "search_then_read": [
            {"tool_name": "grep", "args": {"pattern": "evalset"}},
            {"tool_name": "read", "args": {"path": "tools/forge_replay_bench.py"}},
        ],
        "no_tools": [],
    }
    results = frb.run_evalset(es_path, actuals=actuals)
    assert len(results) == 3
    assert all(r.score == 1.0 for r in results)
    assert all(r.passed for r in results)


def test_run_evalset_aliases():
    for fn in (frb.evaluate_evalset, frb.run_eval, frb.eval_evalset):
        res = fn(str(FIXTURES / "evalset_multi_step.json"),
                 actuals=[[], []])
        # second case has 1 expected tool, no actual -> score 0
        assert len(res) == 2


def test_summarize_evalset():
    results = frb.run_evalset(str(FIXTURES / "evalset_basic_tools.json"),
                             actuals={"read_readme": [], "search_then_read": [], "no_tools": []})
    summary = frb.summarize_evalset(results)
    assert summary["count"] == 3
    assert "pass_rate" in summary
    assert "avg_score" in summary


def test_evalset_vide_expected():
    # cas sans outils attendus : trajectoire vide = score 1.0
    res = frb.compare_trajectory([], [])
    assert res["score"] == 1.0
    assert res["exact_match"] is True


def test_case_result_dict_access():
    case = {"eval_id": "x", "query": "q", "expected_tool_uses": []}
    r = frb.score_case(case, actual_tool_uses=[])
    d = r.to_dict()
    assert "score" in d
    assert r["score"] == d["score"]
    assert r.get("nope", 42) == 42


def test_load_evalset_inexistant():
    with pytest.raises(frb.ReplayError):
        frb.load_evalset(str(FIXTURES / "does_not_exist.json"))


def test_tooluse_normalisation_noms_alternatifs():
    # tool_name vs name vs tool
    a = frb._normalize_tool_uses([{"name": "foo", "arguments": {"k": 1}}])
    b = frb._normalize_tool_uses([{"tool": "foo", "params": {"k": 1}}])
    assert a[0].name == "foo" and b[0].name == "foo"
    assert a[0].args == {"k": 1} and b[0].args == {"k": 1}
