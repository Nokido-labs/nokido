"""Tests NR — Lot 2b : garde de solde Mammouth dans forge_agent_proxy et forge_task_executor."""

from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_agent_proxy as fap  # noqa: E402
import forge_free_tier_census as fc  # noqa: E402
import forge_task_executor as fte  # noqa: E402


@pytest.fixture(autouse=True)
def _bloquer_reseau(monkeypatch):
    def _interdit(*args, **kwargs):
        raise AssertionError("Appel reseau interdit dans les NR")

    monkeypatch.setattr("urllib.request.urlopen", _interdit)


def _installer_faux_openai(monkeypatch, create_fn):
    class _FakeCompletions:
        def __init__(self):
            self.with_raw_response = SimpleNamespace(create=create_fn)

    class _FakeAsyncOpenAI:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=_FakeCompletions())

    fake_mod = types.ModuleType("openai")
    fake_mod.AsyncOpenAI = _FakeAsyncOpenAI
    monkeypatch.setitem(sys.modules, "openai", fake_mod)


def test_proxy_releve_depense_depuis_en_tetes(monkeypatch, tmp_path):
    etat_path = tmp_path / "etat.json"
    monkeypatch.setattr(fc, "MAMMOUTH_ETAT_DEPENSE", etat_path)
    monkeypatch.setattr(fc, "lire_catalogue_mammouth_cache", lambda: {"models": []})
    monkeypatch.setattr(fc, "verifier_appel_mammouth", lambda *a, **kw: (True, "ok", 0.0))
    monkeypatch.setattr(fap, "_load_api_key", lambda env: "sk-test-dummy")

    async def _fake_create(**kwargs):
        msg = SimpleNamespace(content="pong", reasoning_content=None)
        parsed = SimpleNamespace(choices=[SimpleNamespace(message=msg)])
        return SimpleNamespace(
            headers={"X-LiteLLM-Key-Spend": "1.2e-05"},
            parse=lambda: parsed,
        )

    _installer_faux_openai(monkeypatch, _fake_create)
    prov = fap.Mammouth()
    res = asyncio.run(prov.ask("ping", [], "", 64, 5.0))
    assert res == "pong"
    etat = fc.lire_etat_depense(chemin=etat_path)
    assert etat["depense_usd"] == pytest.approx(1.2e-05)


@pytest.mark.parametrize(
    ("status_code", "body", "attend_quarantaine"),
    [
        (402, "Payment Required", True),
        (403, "Budget exceeded for key", True),
        (403, "Model not allowed for this tier", False),
    ],
)
def test_proxy_refus_http_quarantaine_selective(monkeypatch, tmp_path, status_code, body, attend_quarantaine):
    etat_path = tmp_path / "etat.json"
    monkeypatch.setattr(fc, "MAMMOUTH_ETAT_DEPENSE", etat_path)
    monkeypatch.setattr(fc, "lire_catalogue_mammouth_cache", lambda: {"models": []})
    monkeypatch.setattr(fc, "verifier_appel_mammouth", lambda *a, **kw: (True, "ok", 0.0))
    monkeypatch.setattr(fap, "_load_api_key", lambda env: "sk-test-dummy")

    class _FakeHTTPError(RuntimeError):
        def __init__(self, code, text):
            super().__init__(text)
            self.status_code = code
            self.response = SimpleNamespace(
                status_code=code,
                text=text,
                headers={"x-litellm-key-spend": "0.5"},
            )

    async def _fake_create(**kwargs):
        raise _FakeHTTPError(status_code, body)

    _installer_faux_openai(monkeypatch, _fake_create)
    prov = fap.Mammouth()
    with pytest.raises(_FakeHTTPError):
        asyncio.run(prov.ask("ping", [], "", 64, 5.0))

    etat = fc.lire_etat_depense(chemin=etat_path)
    assert etat["depense_usd"] == pytest.approx(0.5)
    active, _ = fc.quarantaine_active(etat)
    assert active is attend_quarantaine


def test_proxy_reverifie_quarantaine_si_a_reverifier(monkeypatch, tmp_path):
    etat_path = tmp_path / "etat.json"
    monkeypatch.setattr(fc, "MAMMOUTH_ETAT_DEPENSE", etat_path)
    monkeypatch.setattr(fc, "lire_catalogue_mammouth_cache", lambda: {"models": []})
    monkeypatch.setattr(fc, "verifier_appel_mammouth", lambda *a, **kw: (True, "ok", 0.0))
    monkeypatch.setattr(fap, "_load_api_key", lambda env: "sk-test-dummy")
    # Quarantaine ancienne (> 24h) -> quarantaine_active retourne (False, "A_REVERIFIER")
    fc.mettre_en_quarantaine("Budget exceeded", chemin=etat_path, maintenant=1.0)

    appels_reverify = []
    monkeypatch.setattr(fc, "reverifier_quarantaine", lambda *a, **kw: appels_reverify.append(1) or "LEVEE")

    async def _fake_create(**kwargs):
        msg = SimpleNamespace(content="ok", reasoning_content=None)
        parsed = SimpleNamespace(choices=[SimpleNamespace(message=msg)])
        return SimpleNamespace(headers={}, parse=lambda: parsed)

    _installer_faux_openai(monkeypatch, _fake_create)
    prov = fap.Mammouth()
    asyncio.run(prov.ask("ping", [], "", 64, 5.0))
    assert len(appels_reverify) == 1


def test_executor_main_lit_depense_au_demarrage_si_absente(monkeypatch, tmp_path):
    etat_path = tmp_path / "etat.json"
    monkeypatch.setattr(fc, "MAMMOUTH_ETAT_DEPENSE", etat_path)
    monkeypatch.setattr(fte, "rafraichir_registre_models_dev_si_perime", lambda: "ok")
    monkeypatch.setattr(fte, "run_loop", lambda **kw: None)

    lectures = []
    monkeypatch.setattr(fc, "lire_depense_serveur_mammouth", lambda *a, **kw: lectures.append(1) or 0.0)

    # 1. MAMMOUTH_HEADLESS sans etat -> lecture serveur appelee 1 fois
    monkeypatch.setattr(sys, "argv", ["forge_task_executor.py", "--agent", "MAMMOUTH_HEADLESS", "--once"])
    fte.main()
    assert len(lectures) == 1

    # 2. MAMMOUTH_HEADLESS avec etat -> aucune lecture
    fc.relever_depense_mammouth({"x-litellm-key-spend": "0.1"}, chemin=etat_path)
    fte.main()
    assert len(lectures) == 1

    # 3. Autre agent sans etat -> aucune lecture
    etat_path.unlink()
    monkeypatch.setattr(sys, "argv", ["forge_task_executor.py", "--agent", "GEMINI", "--once"])
    fte.main()
    assert len(lectures) == 1


@pytest.mark.parametrize(
    ("couple", "attend_lecture"),
    [
        ("groq/llama-3.3-70b", False),
        ("mammouth/gpt-4o-mini", True),
    ],
)
def test_delegate_to_mammouth_lit_depense_seulement_si_couple_mammouth(monkeypatch, tmp_path, couple, attend_lecture):
    etat_path = tmp_path / "etat.json"
    monkeypatch.setattr(fc, "MAMMOUTH_ETAT_DEPENSE", etat_path)

    lectures = []
    monkeypatch.setattr(fc, "lire_depense_serveur_mammouth", lambda *a, **kw: lectures.append(1) or 0.0)
    monkeypatch.setattr(fte, "_workdir_opencode", lambda inst: tmp_path)
    monkeypatch.setattr(fte, "_avec_carte_attention", lambda s: s)
    monkeypatch.setattr(fte, "_resoudre_pointeurs_consigne", lambda s: s)
    monkeypatch.setattr(fte, "_extract_message", lambda s: s)
    monkeypatch.setattr(fte, "precharger_corps_consigne", lambda s, **kw: s)
    monkeypatch.setattr(fte, "servir_documents_cites", lambda s, **kw: (s, []))
    monkeypatch.setattr(fte, "choisir_couple_mammouth", lambda t, d: (couple, "ok"))
    monkeypatch.setattr(fte, "_etat_git", lambda wt: "abc")
    monkeypatch.setattr(fte, "_sales_avant_de", lambda wt: set())
    monkeypatch.setattr(fte, "_conseil_plan", lambda *a, **kw: "")
    monkeypatch.setattr(fte, "_commande_mammouth", lambda: ["echo"])
    monkeypatch.setattr(fte, "_env_mammouth", lambda c: {})
    monkeypatch.setattr(fte, "_choisir_modele", lambda c, s: (None, ""))
    monkeypatch.setattr(fte, "_prompt_opencode_veille", lambda *a, **kw: {"text": "done"})
    monkeypatch.setattr(fte, "_doit_relancer", lambda d: False)
    monkeypatch.setattr(fte, "_preserver_livraison", lambda *a, **kw: "")
    monkeypatch.setattr(fte, "_juger_livraison", lambda *a, **kw: (True, "ok", "OK_DONE"))
    monkeypatch.setattr(fte, "_aucun_effet", lambda *a, **kw: False)
    monkeypatch.setattr(fte, "_finaliser_effet", lambda tid, ok, eff: ok)
    monkeypatch.setattr(fte, "_consigner_verdict_auto", lambda *a, **kw: None)
    monkeypatch.setattr(fte, "enregistrer_succes_executeur", lambda *a, **kw: None)
    monkeypatch.setattr(fte, "_motif_reaffectation_apres", lambda *a, **kw: None)
    monkeypatch.setattr(fte, "_clore_delegation", lambda *a, **kw: None)

    class _FakeACP:
        def __init__(self, **kwargs):
            self.silence_max = 60
            self.derniere_session = None

        def start(self):
            pass

        def initialize(self):
            pass

        def session_new(self):
            return "sid-1"

        def close(self):
            pass

    monkeypatch.setattr(fte, "ACPClient", _FakeACP)

    task = {"id": "t-1", "description": "test"}
    fte._delegate_to_mammouth(task, "tok-dummy")
    assert (len(lectures) == 1) is attend_lecture
