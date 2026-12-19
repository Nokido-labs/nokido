"""B90-1 lot 2 P0 : la garde anti-Goodhart dans LLMRouter.call_cascade.

Mesure 16/12 (job_c4b0c36e14b0) : aucun use_case de USE_CASE_CHAINS n'est critique, la config des slots n'a pas de
champ famille et aucun slot claude n'existe dans ce routeur. Un router_call(use_case="security_audit") retombait sur une
chaine NON qualifiee. Slots qualifies : gemini_pro, gemini_flash (gemini_gemma = Gemma, pas Gemini ; flash_lite exclu
par prudence). Aucun qualifie -> refus dit, jamais un repli non qualifie."""
from nokido_agent.app import forge_llm_router as lr


def test_use_case_critique_ne_garde_que_les_slots_qualifies():
    chain = ["groq_llama", "gemini_gemma", "gemini_flash", "ollama_local", "gemini_pro", "gemini_flash_lite"]
    assert lr._chaine_critique("security_audit", chain) == ["gemini_flash", "gemini_pro"]
    assert lr._chaine_critique("CRITICAL_CODE", chain) == ["gemini_flash", "gemini_pro"]


def test_use_case_ordinaire_inchange():
    chain = ["groq_llama", "gemini_flash"]
    assert lr._chaine_critique("code", chain) == chain


def test_allowlist_illisible_ferme(monkeypatch):
    import nokido_agent.tools.forge_route_solver as rs
    monkeypatch.setattr(rs, "CRITICAL_TASKS", None)  # illisible -> on ne sait pas : on ferme
    assert lr._chaine_critique("code", ["groq_llama", "gemini_pro"]) == ["gemini_pro"]


def test_aucun_slot_qualifie_refus_dit_par_le_vrai_call_cascade(monkeypatch):
    r = lr.LLMRouter.__new__(lr.LLMRouter)
    r._slots = {}
    monkeypatch.setattr(lr, "chaine_active", lambda uc: ["groq_llama", "ollama_local"])
    res = r.call_cascade("audite", use_case="critical_code")
    assert res.get("ok") is False and "critique" in str(res.get("error")), res
    assert not res.get("attempts"), res
