"""NR 07/12 (owner « 3e famille en repli ») : depuis 15:30 plus aucune veille promue -- le jure 2 (famille Gemini) en
panne (AGY : authentification refusee ; API Gemini 503) ne rendait que le secours lexical -> JURY_INCOMPLET sur chaque
affirmation. Repli du jure 2 : nvidia_nim (Nemotron-3.5-Super-120B, NVIDIA, gratuit 40 RPM ; mesure hub
th_1796658209_e8d6 : JSON exploitable, mais VIDE a 200 jetons -> modele qui raisonne). gpt-oss-120b:free retire
d'OpenRouter (404, th_1796658196_0e40). Familles des deux jures DISJOINTES."""
from nokido_agent.app import forge_watch_agent as W

_FAMILLE = {"claude_cli": "anthropic", "cohere": "cohere", "mistral_free": "mistral", "gemini_cli": "google",
            "gemini": "google", "gemini_flash_lite": "google", "nvidia_nim": "nvidia"}


def test_jure2_se_replie_sur_une_troisieme_famille():
    j1, j2 = W._JURY_GRANDS
    assert j2[-1] == "nvidia_nim", j2
    assert not {_FAMILLE[f] for f in j1} & {_FAMILLE[f] for f in j2}, "familles des jures non disjointes"


def test_marge_de_jetons_du_modele_qui_raisonne(monkeypatch):
    vus = []

    async def faux_ask(f, prompt, **k):
        vus.append((f, k.get("max_tokens")))
        return {"text": '[{"verdict": "SUPPORTED"}]', "modele_servi": "x"}

    from nokido_agent.app import forge_agent_proxy, forge_semantic_firewall
    monkeypatch.setattr(forge_agent_proxy, "ask", faux_ask)
    monkeypatch.setattr(forge_semantic_firewall, "redact_text", lambda t, **k: t)
    monkeypatch.setattr(W, "_palier_jure", lambda f, t: (None, None))
    assert W._llm_grand_modele("p", fournisseurs=["nvidia_nim"], num_predict=600)
    assert vus == [("nvidia_nim", 2000)], vus
