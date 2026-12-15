"""NR 07/12 (owner « agy n'a plus de quota sur un peu plus de 5 jours ! agy = gemini ») : le disjoncteur n'excluait
gemini_cli (AGY) que 6 h (_EPUISES_TTL_S) -> un appel perdu (60 s, « authentication failed ») toutes les 6 h pendant
des jours. Exclusion DATEE connue de l'owner : jamais appele avant la date, revient SEUL apres."""
from datetime import date

from nokido_agent.app import forge_watch_agent as W


def _brancher(monkeypatch, vus):
    async def faux_ask(f, prompt, **k):
        vus.append(f)
        return {"text": "[]", "modele_servi": f}

    from nokido_agent.app import forge_agent_proxy, forge_semantic_firewall
    monkeypatch.setattr(forge_agent_proxy, "ask", faux_ask)
    monkeypatch.setattr(forge_semantic_firewall, "redact_text", lambda t, **k: t)
    monkeypatch.setattr(W, "_palier_jure", lambda f, t: (None, None))


def test_agy_exclu_jusqu_a_la_date(monkeypatch):
    vus = []
    _brancher(monkeypatch, vus)
    monkeypatch.setattr(W, "_aujourd_hui", lambda: date(2026, 12, 8))
    meta = {}
    W._llm_grand_modele("p", fournisseurs=["gemini_cli", "nvidia_nim"], meta=meta)
    assert vus == ["nvidia_nim"], vus
    assert any("gemini_cli:exclu_jusqu_au" in e for e in meta["essais"]), meta["essais"]


def test_agy_revient_apres_la_date(monkeypatch):
    vus = []
    _brancher(monkeypatch, vus)
    monkeypatch.setattr(W, "_aujourd_hui", lambda: date(2026, 12, 14))
    W._llm_grand_modele("p", fournisseurs=["gemini_cli", "nvidia_nim"])
    assert vus == ["gemini_cli"], vus


def test_exclusion_declaree():
    assert W._EXCLUSIONS_DATEES.get("gemini_cli") == "2026-12-12"  # quota AGY rendu 13/12


def test_api_gemini_exclue_aussi():
    """Owner 07/12 (choix « Exclure aussi l'API ») : agy = gemini -> les fournisseurs API de la famille aussi."""
    for f in ("gemini", "gemini_flash_lite"):
        assert W._EXCLUSIONS_DATEES.get(f) == "2026-12-13", f


def test_agy_leve_le_13_12_api_gemini_encore_exclue(monkeypatch):
    # owner 13/12 : AGY (OAuth) a de nouveau du quota ; l'API Gemini reste exclue ce jour-la
    monkeypatch.setattr(W, "_aujourd_hui", lambda: date(2026, 12, 13))
    assert W._exclu_jusqu_au("gemini_cli") is None
    assert W._exclu_jusqu_au("gemini") == "2026-12-13"
