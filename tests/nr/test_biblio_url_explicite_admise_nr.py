"""NR owner 30/11 : une URL fournie EXPRES a une veille passe la liste blanche du sanitizer biblio.

Mesure 30/11 : 5 relances par URL (wikipedia.org, apache.org, brendangregg.com) crawlees et ingerees (41 fragments
pour l'une) puis 0 source retenue au `store` : refus `url_blacklist` pour simple absence de la liste blanche.
Choix owner « URL explicites admises » : liste blanche levee pour `url_explicite`, liste NOIRE et https maintenues ;
les URL trouvees par la recherche gardent la liste blanche.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _charger(nom, rel):
    spec = importlib.util.spec_from_file_location(nom, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _san():
    return _charger("nr_biblio_sanitizer", "app/forge_biblio_sanitizer.py")


def _entree(url, explicite):
    e = {"type": "url", "title": "Retiming (Wikipedia)", "url": url, "description": "page",
         "triggered_by_idea_id": "veille_active", "source_kind": "agent_research"}
    if explicite:
        e["url_explicite"] = True
    return e


def test_url_explicite_hors_liste_blanche_admise():
    assert _san().sanitize_entry(_entree("https://en.wikipedia.org/wiki/Retiming", True)) == (True, "")


def test_url_trouvee_par_recherche_garde_la_liste_blanche():
    assert _san().sanitize_entry(_entree("https://en.wikipedia.org/wiki/Retiming", False)) == (False, "url_blacklist")


def test_liste_noire_tient_meme_explicite():
    assert _san().sanitize_entry(_entree("https://medium.com/x/y", True)) == (False, "url_blacklist")


def test_http_refuse_meme_explicite():
    assert _san().is_url_whitelisted("http://example.org/a", explicite=True) == (False, "http_not_allowed")


def test_entree_biblio_marque_seulement_source_owner():
    src = (ROOT / "app" / "forge_watch_agent.py").read_text(encoding="utf-8")
    assert 'if r.get("source") == "owner":' in src and 'entree["url_explicite"] = True' in src
