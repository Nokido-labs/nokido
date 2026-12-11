# -*- coding: utf-8 -*-
"""NR owner 06/12 (« les juges, du a AGY et Claude ») : claude_cli et gemini_cli sont servis hors session owner par le
relais :8770 (NokidoAgyRelay, a la demande, endormi apres 15 min). La veille ne le reveillait jamais : les jures
payants tombaient en « backend non pret » et le jury passait en silence au repli gratuit (cohere non discriminant au
canari wj_85270bf503). Un jure dont la chaine commence par un fournisseur du relais REVEILLE le relais d'abord ;
l'etat du reveil est DIT dans meta ; une chaine gratuite ne reveille rien."""
from nokido_agent.app import forge_watch_agent as W


def _brancher(monkeypatch, etat="PRET"):
    vus = {"reveils": 0, "meta": None}

    def reveil():
        vus["reveils"] += 1
        return etat

    def faux_llm(prompt, *, fournisseurs, meta=None, **k):
        vus["meta"] = meta
        return ""

    monkeypatch.setattr(W, "_reveiller_relais_jures", reveil)
    monkeypatch.setattr(W, "_llm_grand_modele", faux_llm)
    return vus


def test_jure_payant_reveille_le_relais(monkeypatch):
    vus = _brancher(monkeypatch)
    m = {}
    W._juge_grand_modele("p", meta=m, fournisseurs=("gemini_cli", "gemini"))
    assert vus["reveils"] == 1 and m.get("relais") == "PRET", m


def test_reveil_en_echec_dit(monkeypatch):
    _brancher(monkeypatch, etat="REVEIL_ECHOUE: URLError")
    m = {}
    W._juge_grand_modele("p", meta=m, fournisseurs=("claude_cli", "cohere"))
    assert m.get("relais") == "REVEIL_ECHOUE: URLError"


def test_chaine_gratuite_ne_reveille_rien(monkeypatch):
    vus = _brancher(monkeypatch)
    W._juge_grand_modele("p", meta={}, fournisseurs=("gemini", "cohere"))
    assert vus["reveils"] == 0


def test_jures_par_defaut_commencent_par_claude_et_agy():
    assert [c[0] for c in W._JURY_GRANDS] == ["claude_cli", "gemini_cli"]
