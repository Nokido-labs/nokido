"""NR C2 : cooldown par (provider, model), retry par classe d'erreur, repli contexte, soft budget."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "app"))

import forge_llm_budget as fb
import forge_retry_strategies as rs


def _bm(tmp_path, monkeypatch):
    monkeypatch.setattr(fb, "STATE_FILE", tmp_path / "b.json")
    return fb.BudgetManager()


def test_cooldown_du_seul_modele(tmp_path, monkeypatch):
    bm = _bm(tmp_path, monkeypatch)
    bm.cooldown("groq", 60, "429", model="llama-a")
    assert bm.can_call("groq", "llama-a")[0] is False
    assert bm.can_call("groq", "llama-b")[0] is True
    assert bm.can_call("groq")[0] is True


def test_cooldown_provider_entier_inchange(tmp_path, monkeypatch):
    bm = _bm(tmp_path, monkeypatch)
    bm.cooldown("groq", 60, "x")
    assert bm.can_call("groq", "llama-b")[0] is False


def test_circuit_breaker_par_modele():
    rs.CircuitBreaker.reset("p::m1")
    rs.CircuitBreaker.reset("p::m2")
    a = rs.CircuitBreaker("p", fail_threshold=1, model="m1")
    b = rs.CircuitBreaker("p", fail_threshold=1, model="m2")
    a.record_failure()
    assert a.allow() is False
    assert b.allow() is True


def test_politique_retry_par_classe():
    for code in (401, 403, 404):
        assert rs.retry_policy(code, 0).retry is False
    p = rs.retry_policy(429, 0)
    assert p.retry and p.cooldown_model and p.wait > 0
    assert rs.retry_policy(503, 0).retry is True
    assert rs.retry_policy(503, 3, max_attempts=3).retry is False


def test_slot_routeur_429_ecarte_le_seul_modele():
    import time

    import forge_llm_router as router

    assert Path(router.__file__).resolve().parents[1] == Path(__file__).resolve().parents[2]
    slot = router.ProviderSlot("nr_c2", {"models": ["m1", "m2"]})
    slot.record_rate_limit(60.0, "m1")
    assert slot.modele_actif() == "m2"
    assert slot._cooldown <= time.monotonic()  # le fournisseur reste servable
    slot.record_rate_limit(60.0, "m2")
    assert slot._cooldown > time.monotonic()  # plus aucun modele : slot entier


def test_cascade_repli_contexte_et_429(monkeypatch):
    import types

    import forge_llm_router as router

    appels = []

    def completion(**kw):
        appels.append(kw["model"])
        if kw["model"] == "x/petit":
            raise RuntimeError("context_length_exceeded")
        raise RuntimeError("Error code: 429")

    monkeypatch.setitem(sys.modules, "litellm", types.SimpleNamespace(completion=completion))
    monkeypatch.setattr(router.ProviderSlot, "is_available", property(lambda self: True))
    monkeypatch.setattr(router.ProviderSlot, "record_failure", lambda self: None)
    monkeypatch.setattr(router, "repli_oauth", lambda *a, **k: None)
    monkeypatch.setattr(router, "chaine_active", lambda *a, **k: ["petit", "moyen", "grand"])
    r = router.LLMRouter()
    r._slots = {
        n: router.ProviderSlot(n, {"models": [f"x/{n}", f"x/{n}-b"], "context": c})
        for n, c in (("petit", 8000), ("moyen", 8000), ("grand", 32000))
    }
    r.call_cascade("bonjour", use_case="nr_c2")
    assert appels == ["x/petit", "x/grand", "x/moyen"]
    assert r._slots["grand"].modele_actif() == "x/grand-b"


def test_repli_fenetre_contexte():
    w = {"small": 8000, "mid": 32000, "big": 128000}
    assert rs.fallback_larger_context("small", w) == "mid"
    assert rs.fallback_larger_context("big", w) is None


def test_soft_budget_alerte_avant_plafond(tmp_path, monkeypatch):
    bm = _bm(tmp_path, monkeypatch)
    cap = fb.DEFAULT_DAILY_BUDGETS.get("groq", 100_000)
    bm.usage_daily["groq"] = int(cap * 0.85)
    assert bm.soft_budget_alert("groq") is True
    bm.usage_daily["groq"] = 0
    assert bm.soft_budget_alert("groq") is False
