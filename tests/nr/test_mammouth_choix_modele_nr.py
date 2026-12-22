"""NR : choix du modele Mammouth a l'appel sous garde de cout (aucun appel HTTP reel)."""
from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_agent_proxy as proxy
import forge_free_tier_census as census


# Timeout 180 s (CI b466f5329 du 20/12) : 19 s mesures, au-dela de 30 s sous charge un depassement tue le bloc entier.
pytestmark = pytest.mark.timeout(180)


@pytest.fixture(autouse=True)
def _depense_serveur_neutre(monkeypatch):
    """Hermetisme (20/12) : la garde lisait la depense serveur VIVANTE (2,56 $ >= seuil 1,80 $) et refusait avant le
    choix du modele, objet de ces tests. La garde de depense a son propre NR (test_mammouth_catalogue_et_cout_nr)."""
    monkeypatch.setattr(census, "lire_etat_depense", lambda *a, **kw: {})


def _faux_catalogue():
    return {
        "horodatage": "2026-11-20T18:00:00+00:00",
        "modeles": {
            "gpt-4o-mini": {
                "fournisseur": "openai",
                "prix_entree_usd_mtok": 0.15,
                "prix_sortie_usd_mtok": 0.60,
                "contexte": 128000,
            },
            "claude-3-5-sonnet": {
                "fournisseur": "anthropic",
                "prix_entree_usd_mtok": 3.0,
                "prix_sortie_usd_mtok": 15.0,
                "contexte": 200000,
            },
        },
    }


def _installer_faux_openai(monkeypatch, captures):
    class _FakeCompletions:
        async def create(self, **kwargs):
            captures.append(kwargs)
            msg = types.SimpleNamespace(content="reponse simulee")
            choice = types.SimpleNamespace(message=msg)
            parsed = types.SimpleNamespace(choices=[choice], model=kwargs.get("model"))
            return types.SimpleNamespace(headers={}, parse=lambda: parsed)

        def __init__(self):
            self.with_raw_response = types.SimpleNamespace(create=self.create)

    class _FakeClient:
        def __init__(self, **kwargs):
            self.chat = types.SimpleNamespace(completions=_FakeCompletions())

    fake_mod = types.SimpleNamespace(AsyncOpenAI=_FakeClient)
    monkeypatch.setitem(sys.modules, "openai", fake_mod)


def test_mammouth_modele_demande_transmis_et_garde_appelee(monkeypatch):
    captures = []
    _installer_faux_openai(monkeypatch, captures)
    monkeypatch.setattr(census, "lire_catalogue_mammouth_cache", lambda *a, **kw: _faux_catalogue())

    appels_garde = []
    orig_verif = census.verifier_appel_mammouth

    def _spy_verif(modele, nb, max_tokens, cat, *a, **kw):
        appels_garde.append(modele)
        return orig_verif(modele, nb, max_tokens, cat, *a, **kw)

    monkeypatch.setattr(census, "verifier_appel_mammouth", _spy_verif)

    prov = proxy.get_provider("mammouth")
    monkeypatch.setattr(prov, "is_available", lambda: True)
    monkeypatch.setenv("MAMMOUTH_API_TOKEN", "fake-token")

    res = asyncio.run(proxy.ask("mammouth", "bonjour", model="gpt-4o-mini", rag_context=False))
    assert res["ok"] is True
    assert res["model"] == "gpt-4o-mini"
    assert appels_garde == ["gpt-4o-mini"]
    assert captures[0]["model"] == "gpt-4o-mini"


def test_mammouth_modele_hors_catalogue_refuse(monkeypatch):
    captures = []
    _installer_faux_openai(monkeypatch, captures)
    monkeypatch.setattr(census, "lire_catalogue_mammouth_cache", lambda *a, **kw: _faux_catalogue())

    prov = proxy.get_provider("mammouth")
    monkeypatch.setattr(prov, "is_available", lambda: True)
    monkeypatch.setenv("MAMMOUTH_API_TOKEN", "fake-token")

    res = asyncio.run(proxy.ask("mammouth", "bonjour", model="modele-inconnu-xyz", rag_context=False))
    assert res["ok"] is False
    assert "absent du catalogue" in res["error"]
    assert captures == []


def test_mammouth_sans_modele_utilise_defaut(monkeypatch):
    captures = []
    _installer_faux_openai(monkeypatch, captures)
    monkeypatch.setattr(census, "lire_catalogue_mammouth_cache", lambda *a, **kw: _faux_catalogue())

    prov = proxy.get_provider("mammouth")
    monkeypatch.setattr(prov, "is_available", lambda: True)
    monkeypatch.setenv("MAMMOUTH_API_TOKEN", "fake-token")

    res = asyncio.run(proxy.ask("mammouth", "bonjour", rag_context=False))
    assert res["ok"] is True
    assert res["model"] == "mammouth-recommended"
    assert captures[0]["model"] == "mammouth-recommended"


def test_display_name_nomme_le_modele_reellement_servi(monkeypatch):
    """Mesure 20/11 : model gpt-4.1-mini servi mais display_name « mammouth-recommended » (mensonge)."""
    captures = []
    _installer_faux_openai(monkeypatch, captures)
    monkeypatch.setattr(census, "lire_catalogue_mammouth_cache", lambda *a, **kw: _faux_catalogue())
    prov = proxy.get_provider("mammouth")
    monkeypatch.setattr(prov, "is_available", lambda: True)
    monkeypatch.setenv("MAMMOUTH_API_TOKEN", "fake-token")

    res = asyncio.run(proxy.ask("mammouth", "bonjour", model="gpt-4o-mini", rag_context=False))
    assert res["model"] == "gpt-4o-mini"
    assert "gpt-4o-mini" in res["display_name"]
    assert "mammouth-recommended" not in res["display_name"]
    # l'instance partagee n'est pas alteree
    assert "mammouth-recommended" in proxy.get_provider("mammouth").display_name


def test_list_providers_expose_modeles_mammouth(monkeypatch):
    monkeypatch.setattr(census, "lire_catalogue_mammouth_cache", lambda *a, **kw: _faux_catalogue())
    provs = proxy.list_providers()
    mam = next(p for p in provs if p["name"] == "mammouth")
    assert "models" in mam
    noms = {m["name"]: m for m in mam["models"]}
    assert "gpt-4o-mini" in noms
    assert noms["gpt-4o-mini"]["max_context"] == 128000
    assert noms["gpt-4o-mini"]["input_cost_per_token"] == pytest.approx(0.15 / 1_000_000)
