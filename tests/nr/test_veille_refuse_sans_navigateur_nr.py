"""NR -- Poka-Yoke de la veille : sans crawl4ai, l'ingestion REFUSE de demarrer (sauf repli demande explicitement).

16/10 (owner : « je ne t'ai pas vu faire les veilles avec crawl4ai ») : 129 pages ingerees par repli urllib malgre
« CRAWL4AI INJOIGNABLE » imprime a chaque lot ; rattrapage mesure le meme jour : 123/129 pages ENRICHIES par
crawl4ai (Three Amigos 4 -> 86 fragments). Un avertissement qu'on peut ignorer ne protege rien : le refus rend
l'erreur impossible, et le remede est dans le message.
"""
import os
import sys

_TOOLS = os.path.join(os.path.dirname(__file__), "..", "..", "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import forge_ingest_llms_txt as I  # noqa: E402


def _lancer(monkeypatch, joignable, *drapeaux):
    appels = []
    # 05/12 soir : depuis le 16/11 le refus RECLAME crawl4ai (crawl4ai.wanted, keeper reel) puis attend 180 s -> ce NR
    # depassait le delai pytest (120 s, session entiere tuee sans resume, job_cdb664481e4c) et reveillait Docker pendant
    # un test. Budget nul + reclamation neutralisee : seul le refus est teste ici (le reveil : test_llms_txt_reveille_crawl4ai_nr).
    monkeypatch.setenv("LAFORGE_CRAWL4AI_REVEIL_S", "0")
    reclamations = []
    for _mod in ("nokido_agent.app.forge_docker_agent", "forge_docker_agent"):
        try:
            _da = __import__(_mod, fromlist=["demander_crawl4ai"])
        except ImportError:
            continue
        monkeypatch.setattr(_da, "demander_crawl4ai", lambda **k: reclamations.append(k))
    monkeypatch.setattr(I.time, "sleep", lambda s: None)
    monkeypatch.setattr(I, "_crawl4ai_joignable", lambda: joignable)
    monkeypatch.setattr(I, "ingerer", lambda *a, **k: appels.append(a) or {"pages_total": 1})
    monkeypatch.setattr(sys, "argv", ["forge_ingest_llms_txt.py", "--urls", "https://exemple.invalid/p", *drapeaux])
    return I.main(), appels


def test_sans_navigateur_la_veille_refuse_de_demarrer(monkeypatch):
    rc, appels = _lancer(monkeypatch, False)
    assert (rc, appels) == (4, [])


def test_le_repli_urllib_reste_possible_sur_demande_explicite(monkeypatch):
    rc, appels = _lancer(monkeypatch, False, "--sans-navigateur")
    assert (rc, len(appels)) == (0, 1)


def test_navigateur_joignable_la_veille_demarre(monkeypatch):
    rc, appels = _lancer(monkeypatch, True)
    assert (rc, len(appels)) == (0, 1)
