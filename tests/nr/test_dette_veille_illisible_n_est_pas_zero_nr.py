"""NR 04/12 (constitution UNKNOWN ≠ NO) : une base des veilles ILLISIBLE n'est pas « aucune dette ».

Constat : `dette_digestion_veilles` rendait {"ok": True, "count": 0} quand `_get_conn_ro()` échouait, et
`ligne_dette_digestion` rendait alors "" — la ligne de démarrage se taisait, lue « tout va bien », le jour même où
l'owner découvrait des centaines de veilles non exploitées."""
from nokido_agent.app import forge_watch_agent as W


def test_base_illisible_dit_illisible(monkeypatch):
    monkeypatch.setattr(W, "_get_conn_ro", lambda: None)
    d = W.dette_digestion_veilles()
    assert d.get("ok") is False and d.get("etat") == "ILLISIBLE" and d.get("count") is None, d


def test_ligne_de_demarrage_parle_quand_illisible(monkeypatch):
    monkeypatch.setattr(W, "_get_conn_ro", lambda: None)
    assert "ILLISIBLE" in W.ligne_dette_digestion()
