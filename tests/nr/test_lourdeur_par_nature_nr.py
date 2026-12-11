"""NR 25/11 (choix owner « classer par nature » + « passer a 4 lourdes ») : toutes les delegations etaient classees
lourdes par l'historique de l'executeur (duree >= 600 s, RSS >= 1 Go), meme un rapport en lecture seule ; avec 3
lourdes en vol, la file restait bloquee (« attente de capacite : 3/3 ») alors que le CPU reel etait vers 20 %."""
from nokido_agent.app import forge_lane_admission as la

HIST_LOURD = {"duree_moy_s": 900.0, "rss_moy_mo": 1500.0}


def test_rapport_lecture_seule_jamais_lourd(monkeypatch):
    monkeypatch.setattr(la, "_historique_agent", lambda *a, **k: dict(HIST_LOURD))
    r = la.estimer_lourdeur("consigne:x.md@abc -- mesure, lecture seule, rapport seul", "ANTIGRAVITY")
    assert r["est_lourde"] is False and any("lecture seule" in x for x in r["raisons"]), r


def test_vrai_travail_reste_lourd(monkeypatch):
    monkeypatch.setattr(la, "_historique_agent", lambda *a, **k: dict(HIST_LOURD))
    r = la.estimer_lourdeur("consigne:x.md@abc -- corriger le module, NR verts", "ANTIGRAVITY")
    assert r["est_lourde"] is True, r


def test_plafond_par_defaut_4(monkeypatch):
    monkeypatch.delenv("LAFORGE_MAX_HEAVY_IN_FLIGHT", raising=False)
    assert la._plafond_lourdes_en_vol() == 4
