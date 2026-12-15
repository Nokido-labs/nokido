"""NR 2026-11-15 -- chaque lancement d'un CLI par le harness laisse une trace de son mode d'authentification.

Mesure (job_a9e9c80b247e) : pour la tache CLAUDE_HEADLESS job_0eaac5aa, ni la sortie JSON de `claude -p`
(pas d'apiKeySource en --output-format json) ni le journal de l'executeur ne disaient si l'enfant avait recu
ANTHROPIC_API_KEY ou tournait sur l'abonnement (profil CLAUDE_CONFIG_DIR). Owner : « le hub devrait pouvoir te
repondre ». Contrat : une ligne JSON par lancement dans le journal d'authentification -- agent, mode
(`cle_api` | `abonnement` | `inconnu`), NOMS des variables d'authentification presentes, profil -- JAMAIS une valeur.
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Chaines adjacentes : meme valeur a l'execution, aucun motif de cle en clair pour les scanners de secrets
# (rapport codeclanker 13/12). NR : tests/nr/test_leurres_sans_motif_de_secret_nr.py.
VALEUR = "sk-" "ant-ne-doit-jamais-apparaitre-0123456789"


@pytest.fixture
def h(monkeypatch, tmp_path):
    mod = importlib.import_module("forge_cli_harness")
    monkeypatch.setattr(mod, "CliHarness", lambda cmd, **kw: kw)
    monkeypatch.setattr(mod, "agent_bin", lambda agent: "claude")
    journal = tmp_path / "harness_auth.jsonl"
    monkeypatch.setattr(mod, "_JOURNAL_AUTH", journal)
    cfg = tmp_path / "claude_headless.json"
    monkeypatch.setattr(mod, "_CONFIG_CLAUDE_HEADLESS", cfg)
    return mod, journal, cfg


def _lignes(journal):
    return [json.loads(l) for l in journal.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_abonnement_trace_sans_valeur(h, monkeypatch, tmp_path):
    mod, journal, cfg = h
    cfg.write_text(json.dumps({"api_claude_interdite": False, "forcer_connexion_max": True, "profil_connexion_max": str(tmp_path / "claude_exec")}),
                   encoding="utf-8")
    monkeypatch.setattr(mod, "_agent_env", lambda agent: {"ANTHROPIC_API_KEY": VALEUR})
    mod.harness_for("claude_api", args=["-p", "x"])
    (e,) = _lignes(journal)
    assert e["agent"] == "claude_api" and e["mode"] == "abonnement", e
    assert e["profil"] == str(tmp_path / "claude_exec"), e
    assert "ANTHROPIC_API_KEY" not in e["variables_auth"], e
    assert VALEUR not in journal.read_text(encoding="utf-8")


def test_cle_api_tracee_par_son_nom_seul(h, monkeypatch):
    mod, journal, cfg = h
    cfg.write_text(json.dumps({"api_claude_interdite": False, "forcer_connexion_max": False}), encoding="utf-8")
    monkeypatch.setattr(mod, "_agent_env", lambda agent: {"ANTHROPIC_API_KEY": VALEUR})
    mod.harness_for("claude_api", args=["-p", "x"])
    (e,) = _lignes(journal)
    assert e["mode"] == "cle_api" and "ANTHROPIC_API_KEY" in e["variables_auth"], e
    assert VALEUR not in journal.read_text(encoding="utf-8")


def test_journal_inscriptible_ou_pas_le_lancement_part(h, monkeypatch, tmp_path):
    mod, journal, cfg = h
    monkeypatch.setattr(mod, "_JOURNAL_AUTH", tmp_path / "absent" / "x" / "\0invalide")
    monkeypatch.setattr(mod, "_agent_env", lambda agent: {"MISTRAL_API_KEY": VALEUR})
    assert mod.harness_for("vibe", args=["x"]) is not None
