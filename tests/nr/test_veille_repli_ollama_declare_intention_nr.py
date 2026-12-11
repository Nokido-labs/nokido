"""NR 26/11 (owner « à la demande et à l'intention ») : le repli Ollama de la veille DÉCLARE son intention.

Mesure : forge_watch_agent._llm_local appelait :11434 en direct, sans declare_ollama_intent. Serveur Ollama arrêté
(rechargeable à la demande, chantier C) = repli mort en silence (log debug), et le gardien (forge_llama_keeper, lecteur
de llama.wanted) ne voyait aucune demande. Désormais l'intention précède l'appel : le corps relève le serveur.
"""
import importlib
import urllib.error
import urllib.request


def test_repli_ollama_declare_son_intention_avant_l_appel(monkeypatch):
    wa = importlib.import_module("forge_watch_agent")
    rm = importlib.import_module("nokido_agent.app.forge_resource_manager")
    sec = importlib.import_module("nokido_agent.app.forge_secrets")
    monkeypatch.delenv("LAFORGE_USE_FRUGAL", raising=False)
    monkeypatch.setattr(sec, "get_secret", lambda k: "")  # aucun fournisseur cloud : on tombe sur le repli local
    ordre = []
    monkeypatch.setattr(rm, "declare_ollama_intent",
                        lambda model, caller_id, reason, **kw: ordre.append(("intention", model, caller_id)) or {})

    def urlopen(req, timeout=None):
        ordre.append(("appel", getattr(req, "full_url", str(req))))
        raise urllib.error.URLError("connexion refusee")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert wa._llm_local("mots-cles pour X", timeout=1) == "ERR:no_llm"
    assert ordre and ordre[0][0] == "intention" and ordre[0][2] == "WATCH_AGENT"
    assert any(o[0] == "appel" and "11434" in o[1] for o in ordre[1:])
