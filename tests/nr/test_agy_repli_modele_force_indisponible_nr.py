"""NR -- modele AGY force (Argon) indisponible -> repli automatique (8/11), sur le modele de LA table depuis le 01/12.

Owner : « le quota Argon est mort pour 162 h, tu te retrancheras automatiquement sur le 3.8 selon l'effort voulu ».
01/12 (agy_job_fa6b5412, printmode.go:311) : « model gemini-3.8-flash-medium is not recognized as a known model » --
la formule gemini-3.8-flash-<niveau> forgeait un id qu'agy ne connait plus. Le repli vient de forge_palier_effort
(S/M gemini-4-hydrogen-low, L gemini-4-hydrogen-high), jamais d'un nom fabrique.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
import forge_task_executor as te  # noqa: E402


def _env(monkeypatch, modele, indispo=None, quota="ok"):
    monkeypatch.setenv("LAFORGE_AGY_MODEL", modele)
    monkeypatch.delenv("LAFORGE_AGY_REPLI_FORCE", raising=False)
    monkeypatch.setattr(te, "surface_est_indisponible", lambda s, *a, **k: indispo if s == modele else None)
    monkeypatch.setattr(te, "_etat_quota_modele_agy", lambda m: quota)
    monkeypatch.setattr(te, "_modele_hors_quota", lambda *a, **k: None)


def test_argon_disponible_reste_argon(monkeypatch):
    _env(monkeypatch, "gemini-4-argon-medium")
    assert te._modele_agy("taille: M") == "gemini-4-argon-medium"


def test_argon_marque_indisponible_replie_au_meme_niveau(monkeypatch):
    _env(monkeypatch, "gemini-4-argon-medium", indispo="quota owner 162 h")
    assert te._modele_agy("taille: M") == "gemini-4-hydrogen-low"


def test_argon_hors_quota_tracker_replie(monkeypatch):
    _env(monkeypatch, "gemini-4-argon-high", quota="quota_reached")
    assert te._modele_agy("taille: L") == "gemini-4-hydrogen-high"


def test_effort_suit_le_meme_niveau(monkeypatch):
    _env(monkeypatch, "gemini-4-argon-low", indispo="x")
    assert te._modele_agy("taille: M") == "gemini-4-hydrogen-low"
    assert te._effort_agy("taille: M") == "low"
    assert te.effort_pour_modele_agy("gemini-4-hydrogen-low", "low") == "low"


def test_repli_jamais_un_id_fabrique(monkeypatch):
    for force in ("gemini-4-argon-low", "gemini-4-argon-medium", "gemini-4-argon-high", "gemini-pro-orchestrator-neon"):
        for taille in ("S", "M", "L"):
            _env(monkeypatch, force, indispo="x")
            assert not str(te._modele_agy("taille: %s" % taille)).startswith("gemini-3.8-flash-medium")
            assert not str(te._modele_agy("taille: %s" % taille)).startswith("gemini-3.8-flash-high")


def test_table_entierement_hors_quota_rend_le_modele_de_la_table(monkeypatch):
    _env(monkeypatch, "gemini-4-argon-medium", indispo="x")
    monkeypatch.setattr(te, "surface_est_indisponible", lambda *a, **k: "tout hors quota")
    assert te._modele_agy("taille: M") == "gemini-4-hydrogen-low"
    assert te._modele_agy("taille: L") == "gemini-4-hydrogen-high"


def test_repli_configurable(monkeypatch):
    _env(monkeypatch, "gemini-4-argon-medium", indispo="x")
    monkeypatch.setenv("LAFORGE_AGY_REPLI_FORCE", "claude-sonnet-5-5-low")
    assert te._modele_agy("taille: M") == "claude-sonnet-5-5-low"
