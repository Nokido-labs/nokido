"""NR 05/12 (owner « pourquoi mettre des petits LLM locaux pas du tout qualifies pour ces taches ? ») : jury, reparateur
et decomposeur de la veille tournaient sur gemma4/qwen3:8b locaux (CPU) -- le cloud n'etait qu'un repli si le local
se taisait. Regle : GRAND modele gratuit d'abord, par liste ordonnee de fournisseurs (quota epuise -> suivant),
caviardage DLP fail-closed AVANT tout envoi ; deux jures de familles distinctes, jamais celle du redacteur delegue
(GLM) ; le local seulement sur demande explicite (NOKIDO_JURY_LOCAL=1)."""
import inspect

import pytest

from nokido_agent.app import forge_agent_proxy as P
from nokido_agent.app import forge_semantic_firewall as F
from nokido_agent.app import forge_watch_agent as W


@pytest.fixture
def cloud(monkeypatch):
    appels = []

    async def ask(fournisseur, prompt, **k):
        appels.append(fournisseur)
        if fournisseur == "epuise":
            return {"error": "429 quota exceeded", "text": ""}
        # 05/12 : un jure n'accepte qu'une reponse lisible (tableau de verdicts), sinon fournisseur suivant
        return {"text": '[{"n": 1, "verdict": "SUPPORTED", "raison": "VERDICT de %s"}]' % fournisseur,
                "model": "m:" + fournisseur}

    monkeypatch.setattr(P, "ask", ask)
    monkeypatch.setattr(F, "redact_text", lambda t, **k: (t, {}))
    monkeypatch.setattr(W, "_llm_digest_souverain",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("petit modele local appele")))
    return appels


def test_fournisseur_epuise_passe_au_suivant(cloud):
    meta = {}
    txt = W._llm_grand_modele("juge ceci", fournisseurs=("epuise", "bon"), meta=meta)
    assert "VERDICT de bon" in txt and cloud == ["epuise", "bon"], cloud
    assert meta["voie"] == "cloud" and meta["fournisseur"] == "bon" and meta["caviarde"] is True, meta


def test_dlp_en_panne_aucun_envoi(cloud, monkeypatch):
    def panne(t, **k):
        raise RuntimeError("dlp")
    monkeypatch.setattr(F, "redact_text", panne)
    assert W._llm_grand_modele("x", fournisseurs=("bon",)) == "" and cloud == []


def test_jury_par_defaut_grands_modeles_familles_distinctes(cloud, monkeypatch):
    monkeypatch.delenv("NOKIDO_JURY_LOCAL", raising=False)
    jures = W.jury_par_defaut()
    assert len(jures) >= 2
    for j in jures:
        assert "VERDICT de" in j("prompt")
    premiers = [c for c in cloud]
    assert len(set(premiers)) == len(premiers), "deux jures = deux fournisseurs distincts"
    tous = [f for chaine in W._JURY_GRANDS for f in chaine]
    assert not any("glm" in f.lower() for f in tous), "jamais la famille du redacteur delegue"


def test_chaque_fournisseur_existe_dans_le_registre_de_ask():
    """05/12, 1re promotion reelle : les chaines nommaient des fournisseurs du catalogue du hub (openrouter_gpt_oss,
    ollama_cloud_gptoss, ollama_cloud_ultra) que forge_agent_proxy.ask ne connait pas -- 0 jure joint, le test
    simulant `ask` ne l'avait pas vu. Garde sur l'EMETTEUR reel : le registre des classes de forge_agent_proxy."""
    import re
    from pathlib import Path
    src = Path(P.__file__).read_text(encoding="utf-8")
    connus = set(re.findall(r'^\s+name\s*=\s*"([^"]+)"', src, re.M))
    for f in {x for chaine in W._JURY_GRANDS for x in chaine} | set(W._GRANDS_REDACTION):
        assert f in connus, "%s inconnu de forge_agent_proxy.ask" % f


def test_local_seulement_sur_demande(monkeypatch):
    monkeypatch.setenv("NOKIDO_JURY_LOCAL", "1")
    assert all(getattr(j, "func", None) is W._juge_llm_defaut for j in W.jury_par_defaut())


def test_reparateur_et_decomposeur_sur_grand_modele():
    for f in (W._reparateur_defaut, W._decomposeur_defaut):
        assert "_llm_grand_modele(" in inspect.getsource(f), f.__name__
