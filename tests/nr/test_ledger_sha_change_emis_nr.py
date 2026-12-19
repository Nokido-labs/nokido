"""NR E-005 requalifie (matrice bus, 16/12) -- le ledger reste un ETAT (UPSERT par URI), mais un CHANGEMENT de sha
d'une URI est EMIS au journal du corps (`LEDGER_SHA_CHANGED`, ancien et nouveau sha). Premiere indexation et
reindexation a contenu identique : aucun evenement (pas de fait nouveau).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_context_ledger as fcl  # noqa: E402
import forge_critical_events as fce  # noqa: E402


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(fce, "DB_PATH", tmp_path / "critical_events.db")
    monkeypatch.setattr(fce, "_INITIALIZED", False)
    (tmp_path / "sandbox").mkdir()
    led = fcl.ContextLedger(db_path=tmp_path / "sandbox" / "context_ledger.db", racine=tmp_path,
                            racines_autorisees=[tmp_path])
    f = tmp_path / "docs" / "note.md"
    f.parent.mkdir()
    return led, f


def _evts():
    return fce.lire_journal(kind="LEDGER_SHA_CHANGED")


def test_changement_de_contenu_emet_un_evenement(env):
    led, f = env
    f.write_text("version 1", encoding="utf-8")
    r1 = led.indexer(f.as_posix(), essence="v1")
    f.write_text("version 2", encoding="utf-8")
    r2 = led.indexer(f.as_posix(), essence="v2")
    assert r1["sha256"] != r2["sha256"]
    (ev,) = _evts()
    assert ev["producer"] == "forge_context_ledger"
    assert ev["target_id"] == r2["uri"]
    assert ev["payload"]["avant"] == r1["sha256"] and ev["payload"]["apres"] == r2["sha256"]


def test_premiere_indexation_et_contenu_identique_n_emettent_rien(env):
    led, f = env
    f.write_text("stable", encoding="utf-8")
    led.indexer(f.as_posix(), essence="a")
    led.indexer(f.as_posix(), essence="b")  # essence change, contenu non : pas un changement de sha
    assert _evts() == []
