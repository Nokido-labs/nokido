"""NR — rejeu borne en local (gain n°9).

Garanties :
  1. fournisseur non local (cloud, inconnu, vide, None) -> refus (ReplayError/ValueError) ;
  2. N au-dela de la borne (50) -> refus ;
  3. juge absent -> verdict "UNKNOWN" (jamais un faux zero) ;
  4. un ecart chiffre est rendu sur une entree simulee ;
  5. chemin reel : base SQLite temporaire (shared_prompt_log), sans data= ;
  6. refus de tout chemin embeddings.db / sous %NOKIDO_DATA%\ ;
  7. exception du juge tracee dans error.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("app", "tools"):
    _p = str(ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pytest

import forge_replay_bench as frb  # noqa: E402


def _make_db(tmp_path, rows=None):
    db = tmp_path / "replay_real.db"
    con = sqlite3.connect(str(db))
    con.execute(
        "CREATE TABLE shared_prompt_log ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "session_id TEXT, role TEXT, content TEXT, meta TEXT, "
        "tokens_ref INTEGER, verdict_ref TEXT)"
    )
    rows = rows or []
    for r in rows:
        con.execute(
            "INSERT INTO shared_prompt_log (content, meta, tokens_ref, verdict_ref) "
            "VALUES (?, ?, ?, ?)",
            (r.get("prompt", ""), r.get("meta", "{}"), r.get("tokens", 0), r.get("verdict")),
        )
    con.commit()
    con.close()
    return db


def test_liste_blanche_locaux():
    for p in ("llama.cpp", "llama8099", "lmstudio", "ollama"):
        assert frb.is_local(p) is True
        frb.ensure_local(p)  # ne leve pas
    for p in ("openai", "ollama_cloud", "zai", "opencode", "mammouth", "", None, "inconnu"):
        assert frb.is_local(p) is False
        with pytest.raises(frb.ReplayError):
            frb.ensure_local(p)


def test_fournisseur_cloud_refuse():
    with pytest.raises(frb.ReplayError):
        frb.replay_one({"id": 1, "prompt": "p", "tokens_ref": 5, "verdict_ref": "OK"},
                       "openai", runner=lambda *a, **k: {"output": "x", "tokens": 3})


def test_nom_inconnu_refuse():
    with pytest.raises(frb.ReplayError):
        frb.ensure_local("pas_un_provider")
    with pytest.raises(frb.ReplayError):
        frb.ensure_local(None)
    with pytest.raises(frb.ReplayError):
        frb.ensure_local("")


def test_n_au_dela_borne_refuse():
    with pytest.raises(frb.ReplayError):
        frb.select_entries(limit=51)
    with pytest.raises(frb.ReplayError):
        frb.select_entries(51)
    with pytest.raises(frb.ReplayError):
        frb.replay([], "llama.cpp", N=51)
    with pytest.raises(frb.ReplayError):
        frb.replay([{"id": i, "prompt": "p", "tokens_ref": 1} for i in range(51)],
                   "llama.cpp")


def test_juge_absent_unknown():
    entry = {"id": 42, "prompt": "bonjour", "tokens_ref": 10, "verdict_ref": "OK"}
    res = frb.replay_one(entry, "llama.cpp",
                         runner=lambda *a, **k: {"output": "salut", "tokens": 7})
    assert res.new_verdict == "UNKNOWN"
    assert res.status == "UNKNOWN"
    assert res.verdict_match is None
    assert res.new_verdict != 0


def test_ecart_chiffre_entree_simulee():
    entry = {"id": 7, "prompt": "q", "tokens_ref": 10, "verdict_ref": "OK"}

    def runner(prompt, provider, model=None):
        return {"output": "reponse", "tokens": 14}

    def judge(output, prompt=None):
        return "OK"

    res = frb.replay_one(entry, "llama.cpp", runner=runner, judge=judge)
    assert res.delta_tokens == 4
    assert res.new_tokens == 14
    assert res.original_tokens == 10
    assert res.verdict_match is True
    assert res.status == "OK"


def test_bound_constant():
    assert frb.BOUND == 50
    assert frb.MAX_N == 50
    assert frb.LOCAL_PROVIDERS == {"llama.cpp", "llama8099", "lmstudio", "ollama"}


def test_chemin_reel_base_sqlite(tmp_path):
    db = _make_db(tmp_path, [
        {"prompt": "p1", "tokens": 3, "verdict": "V"},
        {"prompt": "p2", "tokens": 4, "verdict": "V"},
        {"prompt": "p3", "tokens": 5, "verdict": "V"},
    ])
    out = frb.select_entries(limit=2, db_path=str(db))
    assert len(out) == 2
    assert all(isinstance(e, frb.Entry) for e in out)

    res = frb.replay(db_path=str(db), provider="llama.cpp", limit=2,
                     runner=lambda *a, **k: {"output": "x", "tokens": 2},
                     judge=lambda o, p=None: "V")
    assert len(res) == 2
    assert all(r.status == "OK" for r in res)


def test_refus_embeddings_db():
    with pytest.raises(frb.ReplayError):
        frb.select_entries(limit=1, db_path="%NOKIDO_DATA%\embeddings.db")
    with pytest.raises(frb.ReplayError):
        frb.select_entries(limit=1, db_path="C:/tmp/embeddings.db")
    with pytest.raises(frb.ReplayError):
        frb.replay(provider="llama.cpp", db_path="%NOKIDO_DATA%\embeddings.db", limit=1)


def test_db_path_requis():
    with pytest.raises(frb.ReplayError):
        frb.select_entries(limit=1)
    with pytest.raises(frb.ReplayError):
        frb.replay(provider="llama.cpp", limit=1)


def test_exception_juge_tracee():
    entry = {"id": 9, "prompt": "q", "tokens_ref": 5, "verdict_ref": "OK"}

    def judge(output, prompt=None):
        raise RuntimeError("boom")

    res = frb.replay_one(entry, "llama.cpp",
                         runner=lambda *a, **k: {"output": "r", "tokens": 2},
                         judge=judge)
    assert res.status == "UNKNOWN"
    assert res.new_verdict == "UNKNOWN"
    assert "boom" in (res.error or "")


def test_default_runner_pas_bouchon():
    # Sans modele local, le runner reel doit echouer (pas renvoyer vide/0).
    with pytest.raises(Exception):
        frb._default_runner("hello", "llama.cpp")


def test_provider_local_accepte():
    res = frb.replay_one({"id": 1, "prompt": "p", "tokens_ref": 3, "verdict_ref": "V"},
                         "llama.cpp", runner=lambda *a, **k: {"output": "x", "tokens": 3},
                         judge=lambda o, p=None: "V")
    assert res.status == "OK"
