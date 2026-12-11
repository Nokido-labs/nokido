"""NR 06/12 (5e critique ChatGPT, item 3 : « SearXNG est un COLLECTEUR, pas un moteur amont »).

_call_search rangeait dans `engine` le moteur amont rendu par SearXNG (duckduckgo, docker hub...) : le collecteur
disparaissait, et ma mesure de provenance (job_76fce254a63b) a conclu « aucun SearXNG » a tort. Le decompte affiche
rangeait aussi Tavily sous « searxng ». Contrat : chaque resultat dit son COLLECTEUR et son MOTEUR amont ; la
ventilation les compte separement ; un repli Tavily est compte Tavily.
"""
from __future__ import annotations

from nokido_agent.app import forge_chain_executor as E


def test_searxng_est_le_collecteur_et_le_moteur_reste_l_amont():
    v = E._ventiler_provenance([
        {"url": "u1", "engine": "duckduckgo", "collecteur": "searxng"},
        {"url": "u2", "engine": "docker hub"},            # resultat SearXNG d'avant le correctif : collecteur deduit
        {"url": "u3", "engine": "openalex"},
        {"url": "u4", "engine": "tavily"},
        {"url": "u5", "engine": "theme_url"},
    ])
    assert v["collecteurs"] == {"searxng": 2, "openalex": 1, "tavily": 1, "theme_url": 1}, v
    assert v["moteurs"]["duckduckgo"] == 1 and v["moteurs"]["docker hub"] == 1, v
    assert "searxng" not in v["moteurs"], v


def test_un_resultat_sans_engine_est_dit_inconnu_pas_searxng():
    v = E._ventiler_provenance([{"url": "u"}])
    assert v["collecteurs"] == {"INCONNU": 1} and v["moteurs"] == {"INCONNU": 1}, v
