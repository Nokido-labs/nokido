"""NR 27/11 (audit ChatGPT verifie, job_6215f35c1649 + mesure job_bafbe2342b0d) : get_tier() rendait 'free' pour
TOUT nom absent de PROVIDER_SPECS -- 38 noms reels sur 76 (codex_cli, copilot_cli, together_ai...) passaient pour
gratuits. Un nom inconnu est 'unknown' et is_free le refuse ; les noms hors specs sont classes par table explicite."""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE, RACINE / "app"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import forge_provider_specs as ps  # noqa: E402


def test_nom_inconnu_est_unknown_et_pas_gratuit():
    assert ps.get_tier("provider_inexistant_xyz") == "unknown"
    assert ps.is_free("provider_inexistant_xyz") is False


def test_abonnements_ne_sont_pas_gratuits():
    for n in ("codex_cli", "copilot_cli", "gemini_pro", "mammouth"):
        assert ps.get_tier(n) == "subscription_quota", n
        assert ps.is_free(n) is False, n


def test_payants_ne_sont_pas_gratuits():
    for n in ("together_ai", "grok", "ollama_cloud_gptoss", "ollama_cloud_ultra"):
        assert ps.get_tier(n) == "paid_api", n
        assert ps.is_free(n) is False, n


def test_locaux_et_free_tiers_restent_gratuits():
    for n in ("ollama", "lmstudio", "llamacpp", "docker_local", "router_local"):
        assert ps.get_tier(n) == "local", n
        assert ps.is_free(n) is True, n
    for n in ("openrouter_free", "mistral_free", "zai_glm_flash", "pollinations"):
        assert ps.get_tier(n) == "free", n
        assert ps.is_free(n) is True, n


def test_slot_resolu_par_prefixe_vers_spec_connue():
    assert ps.get_tier("groq_fast") == ps.get_tier("groq")


def test_joignabilite_illisible_ne_rend_pas_la_liste_declaree(monkeypatch):
    import types
    import forge_capability_registry as cr
    monkeypatch.setattr(cr, "providers_for", lambda uc, free_only=False: ["groq", "cerebras"])
    casse = types.ModuleType("nokido_agent.app.forge_llm_router")

    class _Routeur:
        def __init__(self):
            raise RuntimeError("introspection illisible")

    casse.LLMRouter = _Routeur
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_llm_router", casse)
    assert cr.reachable_providers_for("code") == []


def test_specs_connues_inchangees():
    for n, spec in ps.PROVIDER_SPECS.items():
        if "tier" in spec:
            assert ps.get_tier(n) == spec["tier"], n
