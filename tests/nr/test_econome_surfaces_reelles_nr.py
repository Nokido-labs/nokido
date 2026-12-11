"""NR 26/11 LOT 2 : la pression econome couvre les surfaces reelles ; AGY sans mesure n'est pas echappatoire."""
import importlib
import sys
import types


def _e():
    return importlib.import_module("forge_econome")


def test_surfaces_reelles_declarees():
    e = _e()
    for n in ("AGY", "CLAUDE_HEADLESS", "CLAUDE_HEADLESS_OAUTH", "CODEX", "OPENCODE_GLM", "MAMMOUTH_HEADLESS"):
        assert n in e.SURFACES_REELLES


def test_agy_epuise_cree_pression(monkeypatch):
    e = _e()
    faux = types.ModuleType("forge_provider_quota")
    faux.should_skip = lambda p: False
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_provider_quota", faux)
    monkeypatch.setattr(e, "etat_agy", lambda: "EPUISE")
    p, ill = e._quota_pressure()
    assert p is not None and p > 0
    assert ill >= len(e.SURFACES_REELLES) - 1


def test_agy_sans_mesure_inconnu(monkeypatch):
    e = _e()
    fq = types.ModuleType("forge_quota_tracker")
    fq._fetch_agy_models_quota = lambda: {"m": {"status": "inconnu"}}
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_quota_tracker", fq)
    assert e.etat_agy() == "INCONNU"


def test_routeur_ne_renvoie_plus_vers_agy_sans_mesure():
    src = open(importlib.import_module("forge_llm_router").__file__, encoding="utf-8").read()
    assert '"docker_local", "gemini_cli")]' not in src
    assert "etat_agy" in src
