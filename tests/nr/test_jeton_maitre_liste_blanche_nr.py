# -*- coding: utf-8 -*-
"""NR liste blanche du jeton maitre (reapplique a14e252e5, version minimale).

Le videur actuel garde l'agent annonce pour le jeton maitre (jamais OWNER force).
On ajoute seulement : nom presente hors liste -> journalise (observation) ou
refuse (enforce, fail-closed). Liste illisible -> vide. Aucune valeur de jeton en journal.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "app") not in sys.path:
    sys.path.insert(0, str(ROOT / "app"))

import forge_videur as v  # noqa: E402

JETON = "maitre-factice-xyz-987654"


@pytest.fixture(autouse=True)
def _bac(monkeypatch, tmp_path):
    monkeypatch.setenv("NOKIDO_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("LAFORGE_DATA_DIR", raising=False)
    monkeypatch.delenv("LAFORGE_MASTER_LISTE_BLANCHE", raising=False)
    return tmp_path


def _liste(monkeypatch, tmp_path, contenu="whitelist:\n  - LAUNCHER\n"):
    p = tmp_path / "wl.yml"
    p.write_text(contenu, encoding="utf-8")
    monkeypatch.setattr(v, "_MASTER_ALLOWLIST_PATH", p, raising=False)
    cache = getattr(v, "_MASTER_ALLOWLIST_CACHE", None)
    if cache is not None:
        cache["mtime"] = -1.0


def _events(tmp):
    p = tmp / "sandbox" / "logs" / "auth_events.jsonl"
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def _res(nom):
    return v.resolve_identity(nom, JETON, True, {}, JETON, principal_agent_hdr=nom)


def test_dans_la_liste_accepte(monkeypatch, tmp_path):
    _liste(monkeypatch, tmp_path)
    monkeypatch.setenv("LAFORGE_MASTER_LISTE_BLANCHE", "enforce")
    r = _res("LAUNCHER")
    assert r["via"] == "master_token"
    assert r["agent"] == "LAUNCHER"
    assert r["master_allowlist"] == "ok"
    ev = _events(tmp_path)
    assert ev[-1]["master_allowlist"] == "ok"
    assert JETON not in json.dumps(ev)


def test_hors_liste_observation_accepte_et_journalise(monkeypatch, tmp_path):
    _liste(monkeypatch, tmp_path)
    r = _res("HACKER")
    assert r["via"] == "master_token"
    assert r["master_allowlist"] == "hors_liste"
    assert r["master_allowlist_mode"] == "observation"
    ev = _events(tmp_path)
    assert ev[-1]["master_allowlist"] == "hors_liste"
    assert JETON not in json.dumps(ev)


def test_hors_liste_enforce_refuse(monkeypatch, tmp_path):
    _liste(monkeypatch, tmp_path)
    monkeypatch.setenv("LAFORGE_MASTER_LISTE_BLANCHE", "enforce")
    r = _res("HACKER")
    assert r["via"] == "master_token_refuse"
    assert r["agent"] == "UNKNOWN"
    assert r["ring"] == v._UNTRUSTED_RING
    assert r["sujet_prouve"] is False
    ev = _events(tmp_path)
    assert ev[-1]["decision"] == "refuse"
    assert JETON not in json.dumps(ev)


def test_liste_illisible_enforce_refuse(monkeypatch, tmp_path):
    _liste(monkeypatch, tmp_path, "whitelist: [oups\n  :::")
    monkeypatch.setenv("LAFORGE_MASTER_LISTE_BLANCHE", "enforce")
    assert _res("LAUNCHER")["via"] == "master_token_refuse"


def test_sans_jeton_maitre_inchange(monkeypatch, tmp_path):
    _liste(monkeypatch, tmp_path)
    monkeypatch.setenv("LAFORGE_MASTER_LISTE_BLANCHE", "enforce")
    r = v.resolve_identity("HACKER", "autre", True, {}, JETON)
    assert r["via"] != "master_token_refuse"
    assert "master_allowlist" not in r
