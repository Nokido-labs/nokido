"""NR 04/12 ~22 h 15 (choix owner « Double juge ») : recette etendue job_7fa416aa6ebc (30 cas) -- gemma4 (independant du
redacteur qwen2.5-coder) a CERTIFIE une inversion de roles ; qwen3:8b 29/30 sans faux positif mais meme famille que le
redacteur. Jury : une affirmation n'est certifiee que si TOUS les juges la certifient ; desaccord ou juge en panne =
non certifiee et DIT. Ce fichier teste le contrat, la justesse des vrais modeles se mesure par recette."""
import json

from nokido_agent.app import forge_watch_agent as W

PREUVE = "The scheduler preempts low-priority tasks to make room for high-priority ones."
AFF = "The scheduler preempts high-priority tasks to make room for low-priority ones."


def _aff(ids=("E1",)):
    return [{"n": 1, "qual": "DECLARED", "affirmation": AFF, "ids": list(ids)}]


def _juge(verdict, modele):
    def fn(prompt, meta=None, **_k):
        if meta is not None:
            meta.update({"modele_servi": modele, "voie": "ollama"})
        return json.dumps([{"n": 1, "verdict": verdict, "preuves": ["E1"], "raison": "ok"}])
    return fn


def _panne(prompt, meta=None, **_k):
    raise TimeoutError("ollama muet")


def test_desaccord_ne_certifie_pas_et_le_dit():
    meta = {}
    v = W.juger_en_jury(_aff(), {"E1": PREUVE}, [_juge("SUPPORTED", "gemma4:e4b"), _juge("CONTRADICTED", "qwen3:8b")],
                        meta=meta)
    assert not v[0]["certifie"] and v[0]["verdict"] == "DESACCORD" and v[0]["voie"] == "llm", v
    assert "gemma4:e4b=SUPPORTED" in v[0]["raison"] and "qwen3:8b=CONTRADICTED" in v[0]["raison"], v
    assert meta["modele_servi"] == "gemma4:e4b+qwen3:8b", meta


def test_accord_certifie():
    v = W.juger_en_jury(_aff(), {"E1": PREUVE}, [_juge("SUPPORTED", "a"), _juge("SUPPORTED", "b")])
    assert v[0]["certifie"] and v[0]["verdict"] == "SUPPORTED", v


def test_accord_partiel_garde_le_plus_faible():
    v = W.juger_en_jury(_aff(), {"E1": PREUVE}, [_juge("SUPPORTED", "a"), _juge("PARTIALLY_SUPPORTED", "b")])
    assert v[0]["certifie"] and v[0]["verdict"] == "PARTIALLY_SUPPORTED", v


def test_un_juge_en_panne_ne_certifie_jamais():
    v = W.juger_en_jury(_aff(), {"E1": PREUVE}, [_juge("SUPPORTED", "a"), _panne])
    assert not v[0]["certifie"] and v[0]["verdict"] == "JURY_INCOMPLET", v


def test_tous_en_panne_reste_au_secours():
    v = W.juger_en_jury(_aff(), {"E1": PREUVE}, [_panne, _panne])
    assert not v[0]["certifie"] and v[0]["voie"] == "secours", v


def test_preuve_inexistante_reste_deterministe():
    appels = []

    def fn(prompt, **_k):
        appels.append(prompt)
        return "[]"
    v = W.juger_en_jury(_aff(ids=("E9",)), {"E1": PREUVE}, [fn, fn])
    assert v[0]["voie"] == "deterministe" and not v[0]["certifie"] and not appels, v


def test_jury_par_defaut_gemma4_et_qwen3(monkeypatch):
    monkeypatch.delenv("NOKIDO_JUGE_MODELE", raising=False)
    assert W.modeles_jury() == ["gemma4:e4b-it-q4_K_M", "qwen3:8b"]
    monkeypatch.setenv("NOKIDO_JUGE_MODELE", "x:1, y:2")
    assert W.modeles_jury() == ["x:1", "y:2"]
    assert len(W.jury_par_defaut()) == 2


def test_independance_du_jury_comptee():
    red = {"modele_servi": "qwen2.5-coder:latest"}
    assert W._independance_juge(red, {"modele_servi": "gemma4:e4b-it-q4_K_M+qwen3:8b"}) == "oui (1/2)"
    assert W._independance_juge(red, {"modele_servi": "qwen3:8b"}) == "non"


def test_step_digest_juge_en_jury_par_defaut():
    import inspect
    src = inspect.getsource(W)
    assert "juges=None if juge_fn else jury_par_defaut()" in src
