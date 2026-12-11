"""NR 04/12 : le repli cloud de `_llm_digest_souverain` (voie LLM de l'organe de veille) n'avait JAMAIS pu emettre.
`redact_text` rend un TUPLE (texte, carte) -- forge_veille_digest le destructure -- et le code testait
`isinstance(prompt_filtre, str)` sur le tuple -> "" a chaque appel (garde sans emetteur). Il visait aussi groq en dur :
le fournisseur vient desormais du relais de forge_veille_digest (rotation sur quota, 13a32c4af)."""
import sys
import types

import pytest

from nokido_agent.app import forge_watch_agent as W


@pytest.fixture
def faux_corps(monkeypatch):
    vu = {}

    def urlopen(*a, **k):  # Ollama local injoignable
        raise OSError("local muet")

    monkeypatch.setattr(W.urllib.request, "urlopen", urlopen)
    rm = types.ModuleType("nokido_agent.app.forge_resource_manager")
    rm.declare_ollama_intent = lambda *a, **k: None
    fw = types.ModuleType("nokido_agent.app.forge_semantic_firewall")
    fw.redact_text = lambda t, session_id=None: ("CAVIARDE:" + t, {})
    proxy = types.ModuleType("nokido_agent.app.forge_agent_proxy")

    async def ask(provider, prompt, **kw):
        vu.update(provider=provider, prompt=prompt, **kw)
        return {"ok": True, "text": "reponse du cloud"}

    proxy.ask = ask
    for nom, mod in (("forge_resource_manager", rm), ("forge_semantic_firewall", fw), ("forge_agent_proxy", proxy)):
        monkeypatch.setitem(sys.modules, "nokido_agent.app." + nom, mod)
        monkeypatch.setattr(sys.modules["nokido_agent.app"], nom, mod, raising=False)
    from nokido_agent.app import forge_veille_digest as D

    monkeypatch.setattr(D, "sante_endpoints", lambda: {})
    monkeypatch.setattr(D, "relayer_fournisseur", lambda *a, **k: ("openrouter_free", "", "READY", []))
    return vu


def test_repli_cloud_emet_le_texte_caviarde(faux_corps):
    assert W._llm_digest_souverain("matiere", use_cloud_fallback=True) == "reponse du cloud"
    assert faux_corps["prompt"].startswith("CAVIARDE:")
    assert faux_corps["provider"] == "openrouter_free"


def test_sans_repli_cloud_rien_ne_part(faux_corps):
    assert W._llm_digest_souverain("matiere", use_cloud_fallback=False) == ""
    assert "prompt" not in faux_corps
