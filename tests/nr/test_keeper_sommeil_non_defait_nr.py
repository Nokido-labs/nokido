"""NR 09/12 23:09 : le keeper a relance :8099 13 s apres un STOP de l'owner, sur une intention ANTERIEURE.
Aucun service reel touche : ensure, superviseur et drapeaux sont simules."""
import os
import time

import pytest

from nokido_agent.tools import forge_ensure_service, forge_llama_keeper as keeper


@pytest.fixture()
def bac(monkeypatch, tmp_path):
    drapeau = tmp_path / "embed.wanted"
    drapeau.write_text("x", encoding="utf-8")
    _dater(drapeau, time.time() - 157)
    etat = {"claimed": {8099: 1}, "ensure": []}
    monkeypatch.setattr(keeper, "_REPERTOIRE_INTENTIONS", tmp_path)
    monkeypatch.setattr(keeper, "_UP_DERNIER", {})
    monkeypatch.setattr(keeper, "_SUPERVISEUR_LU", True)
    monkeypatch.setattr(keeper, "_PILIERS", [("NokidoLlamaEmbed", 8099, "embed.wanted")])
    monkeypatch.setattr(keeper, "_supervisor_claimed", lambda: etat["claimed"])
    for nom in ("_observer_signal", "_transduire_signal"):
        monkeypatch.setattr(keeper, nom, lambda _d: None)
    monkeypatch.setattr(keeper, "_intention_voulue", lambda _d: True)
    monkeypatch.setattr(keeper, "_pilier_accorde", lambda _d: True)
    monkeypatch.setattr(keeper, "_conns_port", lambda _p: 0)
    monkeypatch.setattr(keeper, "_activite_recente", lambda _p: False)
    monkeypatch.setattr(keeper, "_pilier_inutile", lambda *a: False)
    monkeypatch.setattr(keeper, "MONITOR_ONLY", False)
    monkeypatch.setattr(forge_ensure_service, "ensure",
                        lambda n, e: etat["ensure"].append((n, e)) or {"success": True})
    return etat, drapeau


def _dater(chemin, t):
    os.utime(chemin, (t, t))


def test_intention_anterieure_au_sommeil_ne_reveille_pas(bac):
    etat, _ = bac
    keeper._piliers_on_demand(ram=50.0)
    etat["claimed"] = {}
    keeper._piliers_on_demand(ram=50.0)
    keeper._piliers_on_demand(ram=50.0)
    assert etat["ensure"] == []


def test_intention_posterieure_reveille(bac):
    etat, drapeau = bac
    keeper._piliers_on_demand(ram=50.0)
    etat["claimed"] = {}
    keeper._piliers_on_demand(ram=50.0)
    _dater(drapeau, time.time() + 5)
    keeper._piliers_on_demand(ram=50.0)
    assert etat["ensure"] == [("NokidoLlamaEmbed", "running")]


def test_superviseur_illisible_ne_marque_aucun_arret(bac, monkeypatch):
    etat, drapeau = bac
    keeper._piliers_on_demand(ram=50.0)
    monkeypatch.setattr(keeper, "_SUPERVISEUR_LU", False)
    etat["claimed"] = {}
    keeper._piliers_on_demand(ram=50.0)
    assert not (drapeau.parent / "embed.wanted.arret_externe").exists()


def test_arret_decide_par_le_keeper_ne_marque_rien(bac, monkeypatch):
    etat, drapeau = bac
    monkeypatch.setattr(keeper, "_intention_voulue", lambda _d: False)
    monkeypatch.setattr(keeper, "_pilier_inutile", lambda *a: True)
    keeper._piliers_on_demand(ram=50.0)
    etat["claimed"] = {}
    keeper._piliers_on_demand(ram=50.0)
    assert not (drapeau.parent / "embed.wanted.arret_externe").exists()


@pytest.mark.parametrize("politique,attendu", [(("DEPORTEE", "kaggle"), True), (("AUCUNE", ""), False)])
def test_dette_ne_retient_l_embedder_que_si_la_vectorisation_est_locale(monkeypatch, politique, attendu):
    monkeypatch.setattr(keeper, "_politique_vectorisation", lambda: politique)
    monkeypatch.setattr(keeper, "_pilier_accorde", lambda _d: True)
    monkeypatch.setattr(keeper, "_intention_perimee", lambda _d: True)
    monkeypatch.setattr(keeper, "_dette_embed", lambda: 700000)
    monkeypatch.setattr(keeper, "_activite_recente", lambda _p: False)
    assert keeper._pilier_inutile("NokidoLlamaEmbed", 8099, "embed.wanted", 0, True) is attendu
