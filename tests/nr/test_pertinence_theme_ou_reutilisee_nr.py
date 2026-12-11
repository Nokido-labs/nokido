# -*- coding: utf-8 -*-
"""NR 06/12 (decision owner « Theme OU reutilisee ») : rejeux v22 (job_1a3eb4351230, job_8dd5e426f485,
job_4ee41c110d62) -- Claude rendait HORS_SUJET a chaque fois sur les briques d'infrastructure (_llm_grand_modele,
_code_head...) que l'EXPERIENCE de la fiche reutilise nommement, AGY SUPPORTED : desaccord systematique. Le jury du
code recoit le theme ET l'experience/decision de la fiche ; une brique reutilisee nommement est EN RAPPORT."""
from nokido_agent.app import forge_watch_agent as W

AFF = [{"n": 1, "affirmation": "`_llm_grand_modele` caviarde avant envoi", "ids": ["C1"]}]
PRE = {"C1": "def _llm_grand_modele(prompt): ..."}


def test_prompt_porte_theme_et_reutilisation():
    p = W.prompt_juge(AFF, PRE, nature="code", theme="optimisation par traces",
                      reutilise="Mutation : passe par `_llm_grand_modele`.")
    assert "optimisation par traces" in p and "Mutation : passe par `_llm_grand_modele`." in p
    assert "reutilise" in p.lower() and "EN RAPPORT" in p


def test_sans_theme_aucune_pertinence():
    assert "HORS_SUJET" not in W.prompt_juge(AFF, PRE, nature="code", theme="", reutilise="x")


def test_verifier_transmet_experience_et_decision(monkeypatch):
    vus = []
    corps = ("## NOKIDO_EXISTING\n- [OBSERVED] `_llm_grand_modele` caviarde (source: app/forge_watch_agent.py:1)\n\n"
             "## MINIMAL_EXPERIMENT\n- Mutation : passe par `_llm_grand_modele`.\n\n## NR\n- n\n\n"
             "## DECISION\nvaleur: EXPERIENCE\n")
    monkeypatch.setattr(W, "preuves_de_code", lambda c, **k: {"code_head": "a" * 40, "manifeste": [],
                                                              "affirmations": AFF, "preuves": PRE,
                                                              "puces": [{"debut": 0, "fin": 0, "prefixe": "- ",
                                                                         "qual": "OBSERVED", "texte": "t"}]})

    def juge(aff, pre, juge_fn=None, prompt_fn=None, meta=None):
        vus.append(prompt_fn(aff, pre))
        return [{"verdict": "SUPPORTED", "certifie": True, "voie": "llm", "raison": ""}]
    monkeypatch.setattr(W, "juger_par_preuves", juge)
    W.verifier_affirmations_code(corps, juge_fn=lambda p: "", theme="optimisation par traces")
    assert "Mutation : passe par `_llm_grand_modele`." in vus[0] and "valeur: EXPERIENCE" in vus[0]
