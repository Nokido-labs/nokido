"""NR 01/12 (choix owner « repli si SearXNG pauvre ») : la veille consulte Tavily quand le web est PAUVRE.

Mesure : le noeud search de la veille (forge_chain_executor._call_search) n'interrogeait que SearXNG, OpenAlex/arXiv et
GitHub ; Tavily vivait seulement dans forge_web_fallback._cascade (et seulement a ZERO resultat SearXNG). 3 veilles du
01/12 finies vides (Optuna, Merlin, Berkeley ABC). Regle : moins de 3 resultats web -> UN appel a l'etage Tavily
gouverne (tavily_garde : coupure globale, sujet prive, budget mensuel, compteur, pare-feu). Aucun reseau ici."""
import asyncio

from nokido_agent.app import forge_chain_executor as fce
from nokido_agent.app import forge_watch_agent as fwa
from nokido_agent.app import forge_web_fallback as fwf


def _sources(monkeypatch, n_searx):
    monkeypatch.setattr(fwa, "_ensure_searxng", lambda *a, **k: True)
    monkeypatch.setattr(fwa, "_academic_search", lambda k, m: [])
    monkeypatch.setattr(fwa, "_github_search", lambda k, m, leve=False: [])
    monkeypatch.setattr(fwa, "_searxng", lambda k, m: [{"url": f"https://s/{k}/{i}", "title": "t", "content": "c"}
                                                       for i in range(n_searx)])


def _appel(ctx):
    return asyncio.run(fce.ChainExecutor._call_search(object(), ctx, "wj_t"))


def test_web_pauvre_appelle_tavily_une_fois(monkeypatch):
    _sources(monkeypatch, 0)
    appels = []

    def faux(q, n):
        appels.append(q)
        return [{"url": "https://tavily/1", "title": "T", "content": "C", "_source": "tavily"}], [], []

    monkeypatch.setattr(fwf, "tavily_garde", faux)
    monkeypatch.setenv("LAFORGE_VEILLE_TAVILY", "1")
    r = _appel({"theme": "Optuna multi-objective", "keywords_verified": ["optuna tpe", "optuna nsga"]})
    assert len(appels) == 1
    assert any(x.get("engine") == "tavily" for x in r)


def test_web_suffisant_n_appelle_pas_tavily(monkeypatch):
    _sources(monkeypatch, 3)
    monkeypatch.setattr(fwf, "tavily_garde", lambda q, n: (_ for _ in ()).throw(AssertionError("Tavily appele")))
    monkeypatch.setenv("LAFORGE_VEILLE_TAVILY", "1")
    r = _appel({"theme": "x", "keywords_verified": ["k"]})
    assert not any(x.get("engine") == "tavily" for x in r)


def test_tavily_garde_respecte_sujet_prive_et_budget(monkeypatch):
    monkeypatch.setenv("LAFORGE_WEB_TAVILY", "1")
    monkeypatch.setattr(fwf, "_tavily_diag", lambda q, n: (_ for _ in ()).throw(AssertionError("envoye")))
    monkeypatch.setattr(fwf, "sujet_prive", lambda q: True)
    res, err, _ = fwf.tavily_garde("secret", 5)
    assert res == [] and any("prive" in e for e in err)
    monkeypatch.setattr(fwf, "sujet_prive", lambda q: False)
    monkeypatch.setattr(fwf, "_tavily_budget", lambda: (False, "tavily: budget mensuel epuise", None))
    res, err, _ = fwf.tavily_garde("public", 5)
    assert res == [] and any("budget" in e for e in err)


def test_tavily_garde_coupure_globale(monkeypatch):
    monkeypatch.setenv("LAFORGE_WEB_TAVILY", "0")
    monkeypatch.setattr(fwf, "_tavily_diag", lambda q, n: (_ for _ in ()).throw(AssertionError("envoye")))
    assert fwf.tavily_garde("public", 5) == ([], [], [])
