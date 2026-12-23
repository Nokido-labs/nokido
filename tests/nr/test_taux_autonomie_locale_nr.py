"""NR — Instrument taux_autonomie_locale (P2_taux_autonomie_locale_instrument_20261021).

Contrat :
- Mesure la part des appels LLM servis en LOCAL vs CLOUD depuis le journal persiste
  (`sandbox/token_usage.db`, table `token_events`, ecrite par `forge_llm_router._emettre_effort`).
- Un slot cloud gratuit (`cost_tier == 0`, ex. `gemini_gemma`, `openrouter_free`,
  `ollama_cloud_ultra`) est classe CLOUD, jamais LOCAL.
- Une entree dont le slot (ou l'horodatage sous fenetre) est inconnu ou illisible
  va dans `illisible`, jamais dans `local` ni `cloud`.
- Si `local + cloud == 0` (total classe nul), `taux_local` vaut `None`, jamais 0.
- Le point d'entree CLI `--fenetre-h` lit uniquement le journal de routage en lecture seule
  et refuse tout acces a `embeddings.db`.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_taux_autonomie_locale as M  # noqa: E402


def test_repartition_local_cloud_et_taux():
    ref = datetime(2026, 12, 16, 12, 0, 0)
    ts_ok = (ref - timedelta(minutes=5)).isoformat()
    entrees = [
        {"slot": "llamacpp_local", "ts": ts_ok},
        {"slot": "ollama_local", "ts": ts_ok},
        {"slot": "lmstudio_native", "ts": ts_ok},
        {"slot": "docker_local", "ts": ts_ok},
        {"slot": "gemini_flash", "ts": ts_ok},
        {"slot": "groq_fast", "ts": ts_ok},
        {"slot": "mistral_small", "ts": ts_ok},
    ]
    res = M.taux_autonomie_locale(entrees, fenetre_s=3600, maintenant=ref)
    assert res == {
        "local": 4,
        "cloud": 3,
        "illisible": 0,
        "total": 7,
        "taux_local": round(4 / 7, 4),
    }


def test_cloud_gratuit_cost_tier_zero_jamais_compte_local():
    ref = datetime(2026, 12, 16, 12, 0, 0)
    ts_ok = (ref - timedelta(minutes=1)).isoformat()
    slots_cloud_gratuits = [
        "gemini_gemma",
        "openrouter_free",
        "nvidia_nemotron_super",
        "ollama_cloud_ultra",
        "ollama_cloud_gptoss",
        "cloudflare_workers_ai",
    ]
    entrees = [{"slot": s, "ts": ts_ok} for s in slots_cloud_gratuits]
    res = M.taux_autonomie_locale(entrees, fenetre_s=3600, maintenant=ref)
    assert res["local"] == 0
    assert res["cloud"] == 6
    assert res["illisible"] == 0
    assert res["total"] == 6
    assert res["taux_local"] == 0.0


def test_slot_inconnu_ou_illisible_jamais_local_ni_cloud():
    entrees = [
        {"slot": "ollama_local"},
        {"slot": "groq_fast"},
        {"slot": "slot_fantome"},
        {"slot": ""},
        {"slot": None},
        {"slot": "UNKNOWN"},
        {"slot": "router"},
        {},
        "ligne_cassee",
    ]
    res = M.taux_autonomie_locale(entrees, fenetre_s=None)
    assert res["local"] == 1
    assert res["cloud"] == 1
    assert res["illisible"] == 7
    assert res["total"] == 9
    assert res["taux_local"] == 0.5


def test_total_classe_nul_rend_none_jamais_zero():
    vide = M.taux_autonomie_locale([], fenetre_s=3600)
    assert vide == {
        "local": 0,
        "cloud": 0,
        "illisible": 0,
        "total": 0,
        "taux_local": None,
    }
    assert vide["taux_local"] is None

    que_illisible = M.taux_autonomie_locale(
        [{"slot": "inconnu_1"}, {"slot": None}],
        fenetre_s=None,
    )
    assert que_illisible["local"] == 0
    assert que_illisible["cloud"] == 0
    assert que_illisible["illisible"] == 2
    assert que_illisible["total"] == 2
    assert que_illisible["taux_local"] is None

    cent_pct_cloud = M.taux_autonomie_locale(
        [{"slot": "gemini_flash"}, {"slot": "mistral_small"}],
        fenetre_s=None,
    )
    assert cent_pct_cloud["local"] == 0
    assert cent_pct_cloud["cloud"] == 2
    assert cent_pct_cloud["taux_local"] == 0.0


def test_filtrage_fenetre_temporelle():
    ref = datetime(2026, 12, 16, 12, 0, 0)
    entrees = [
        {"slot": "llamacpp_local", "ts": (ref - timedelta(minutes=10)).isoformat()},
        {"slot": "groq_fast", "ts": (ref - timedelta(minutes=5)).timestamp()},
        {"slot": "ollama_local", "ts": (ref - timedelta(hours=3)).isoformat()},
        {"slot": "ollama_local", "ts": (ref + timedelta(minutes=5)).isoformat()},
        {"slot": "ollama_local"},
        {"slot": "groq_fast", "ts": "pas-une-date"},
    ]
    res = M.taux_autonomie_locale(entrees, fenetre_s=3600, maintenant=ref)
    assert res["local"] == 1
    assert res["cloud"] == 1
    assert res["illisible"] == 2
    assert res["total"] == 4
    assert res["taux_local"] == 0.5


def test_accepte_champ_provider_comme_slot():
    ref = datetime(2026, 12, 16, 12, 0, 0)
    ts_ok = (ref - timedelta(minutes=2)).isoformat()
    entrees = [
        {"provider": "llamacpp_local", "ts": ts_ok},
        {"provider": "mistral_small", "ts": ts_ok},
    ]
    res = M.taux_autonomie_locale(entrees, fenetre_s=3600, maintenant=ref)
    assert res["local"] == 1
    assert res["cloud"] == 1
    assert res["taux_local"] == 0.5


def test_cli_fenetre_h_lecture_seule_sur_journal_sqlite(tmp_path, capsys):
    db = tmp_path / "token_usage.db"
    now = datetime.now()
    with sqlite3.connect(str(db)) as conn:
        conn.execute(
            """
            CREATE TABLE token_events (
                ts         TEXT NOT NULL,
                provider   TEXT NOT NULL,
                session_id TEXT NOT NULL DEFAULT 'default',
                input_tok  INTEGER NOT NULL DEFAULT 0,
                output_tok INTEGER NOT NULL DEFAULT 0,
                cost       REAL NOT NULL DEFAULT 0.0
            )
            """
        )
        rows = [
            ((now - timedelta(minutes=15)).isoformat(), "llamacpp_local", "llm_router", 10, 5, 0.0),
            ((now - timedelta(minutes=30)).isoformat(), "ollama_local", "llm_router", 20, 10, 0.0),
            ((now - timedelta(minutes=45)).isoformat(), "groq_fast", "llm_router", 15, 5, 0.0),
            ((now - timedelta(minutes=50)).isoformat(), "slot_inconnu", "llm_router", 5, 5, 0.0),
            ((now - timedelta(hours=10)).isoformat(), "lmstudio_native", "llm_router", 10, 5, 0.0),
        ]
        conn.executemany(
            "INSERT INTO token_events(ts, provider, session_id, input_tok, output_tok, cost) VALUES(?,?,?,?,?,?)",
            rows,
        )
        conn.commit()

    rc = M.main(["--fenetre-h", "2", "--db", str(db)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["etat"] == "OK"
    assert out["local"] == 2
    assert out["cloud"] == 1
    assert out["illisible"] == 1
    assert out["total"] == 4
    assert out["taux_local"] == round(2 / 3, 4)


def test_cli_base_absente_rend_illisible_et_taux_none(tmp_path, capsys):
    absente = tmp_path / "absente.db"
    rc = M.main(["--fenetre-h", "24", "--db", str(absente)])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["etat"] == "ILLISIBLE"
    assert out["taux_local"] is None
    assert not absente.exists()


def test_refus_acces_embeddings_db(tmp_path):
    with pytest.raises(ValueError):
        M.lire_journal_routage(tmp_path / "embeddings.db")
