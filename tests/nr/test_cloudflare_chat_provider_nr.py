# -*- coding: utf-8 -*-
"""NR : fournisseur de chat gratuit Cloudflare Workers AI dans le routeur et le census.

Livrable AGY 166013249 (consigne cloudflare_chat_routeur_20261202.md@5c7c94d53d6f), REJETE par le merge gate : il
deplacait le @property d'``is_configured`` sur ``resolved_base_url`` -- tous les slots devenaient « configures » (une
methode liee est vraie) et chaque appel du routeur levait TypeError. Reporte et corrige le 02/12 ; ce test garde
desormais le contrat (``is_configured`` PROPRIETE, ``resolved_base_url`` METHODE).

Verifie sans appel reseau (faux transport) :
1. Declaration tier ``free`` + quota journalier dans ``forge_provider_specs``.
2. Declaration dans ``forge_llm_router.PROVIDERS`` avec les memes secrets que ``forge_embed_router``.
3. Construction dynamique de l'URL avec ``CLOUDFLARE_ACCOUNT_ID``.
4. Alias ``routeur_seul`` dans ``forge_provider_alias``.
5. Presence dans ``forge_free_tier_census.SURFACES`` et classement d'un 429 en quota.
"""
from __future__ import annotations

import io
import sys
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def test_cloudflare_workers_ai_spec_tier_free():
    import forge_provider_specs as specs

    spec = specs.get_spec("cloudflare_workers_ai")
    assert spec, "cloudflare_workers_ai absent de PROVIDER_SPECS"
    assert spec["tier"] == "free"
    assert specs.is_free("cloudflare_workers_ai") is True
    assert spec.get("daily_calls", 0) > 0


def test_contrat_is_configured_propriete_resolved_base_url_methode():
    import forge_llm_router as router

    assert isinstance(router.ProviderSlot.__dict__["is_configured"], property)
    assert callable(router.ProviderSlot.__dict__["resolved_base_url"])
    assert not isinstance(router.ProviderSlot.__dict__["resolved_base_url"], property)


def test_cloudflare_workers_ai_router_secrets_et_url(monkeypatch):
    import forge_llm_router as router

    assert "cloudflare_workers_ai" in router.PROVIDERS
    cfg = router.PROVIDERS["cloudflare_workers_ai"]
    assert cfg["env_key"] == "CLOUDFLARE_AI_API_KEY"
    assert cfg["account_env_key"] == "CLOUDFLARE_ACCOUNT_ID"
    assert cfg.get("openai_compat") is True
    assert cfg.get("routeur_seul") is True

    slot = router.ProviderSlot("cloudflare_workers_ai", cfg)

    # Sans compte -> non configure, et aucune URL (jamais un {account_id} litteral envoye)
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.setattr("nokido_agent.app.forge_secrets.get_secret", lambda k: "", raising=False)
    assert slot.is_configured is False
    assert slot.resolved_base_url() is None

    # Avec le compte -> URL construite
    monkeypatch.setattr("nokido_agent.app.forge_secrets.get_secret",
                        lambda k: {"CLOUDFLARE_ACCOUNT_ID": "acc-test-1234"}.get(k, ""), raising=False)
    assert slot.resolved_base_url() == "https://api.cloudflare.com/client/v4/accounts/acc-test-1234/ai/v1"


def test_cloudflare_workers_ai_alias_routeur_seul():
    import forge_provider_alias as alias

    assert "cloudflare_workers_ai" in alias.ALIAS
    assert alias.ALIAS["cloudflare_workers_ai"] is None


def test_cloudflare_workers_ai_census_surface_et_429_quota(monkeypatch):
    import forge_free_tier_census as census

    noms = {etiquette: (env_key, base) for etiquette, env_key, base in census.SURFACES}
    assert "cloudflare_workers_ai" in noms
    env_key, base = noms["cloudflare_workers_ai"]
    assert env_key == "CLOUDFLARE_AI_API_KEY"
    assert "{account_id}" in base

    # Le coffre REEL porte un CLOUDFLARE_ACCOUNT_ID (embed router) : le neutraliser, sinon il prime sur l'env du test
    monkeypatch.setattr("nokido_agent.app.forge_secrets.get_secret", lambda k: "", raising=False)
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acc-census-99")
    assert census._resoudre_base_surface(base) == "https://api.cloudflare.com/client/v4/accounts/acc-census-99/ai/v1"

    def faux_completer(base_url, cle, modele, outils=False, max_tokens=8):
        raise urllib.error.HTTPError(url=f"{base_url}/chat/completions", code=429, msg="Too Many Requests",
                                     hdrs={"Retry-After": "3600"}, fp=io.BytesIO(b'{"error":"quota exceeded"}'))

    monkeypatch.setattr(census, "_completer", faux_completer)
    monkeypatch.setattr(census, "consigner_quota_epuise", lambda *a, **kw: None)
    res = census.sonder("https://api.cloudflare.com/client/v4/accounts/acc-census-99/ai/v1", "tok-test-factice",
                        "@cf/meta/llama-3.3-70b-instruct", fournisseur="cloudflare_workers_ai")
    assert res["joignable"] is False
    assert res["etat"] == "QUOTA_EPUISE"
    assert census.classe_preuve(False, res["motif"]) in ("DEBIT", "QUOTA")
