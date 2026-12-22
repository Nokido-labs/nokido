# -*- coding: utf-8 -*-
"""NR 17/12 (SEC-COF-003/013, mediation NokidoRSSWatcher) : un principal de bac ne TENTE plus de lire le coffre.

Choix owner 17/12 : DENY des secrets pour les trois comptes du bac (mesure job_8f7decc549ff / job_1e99d78d767a :
machine_vault.dat et Nokido.env REFUSES sous Online et Offline). Le code lisait encore le coffre sous bac a deux
endroits : jeton_pour -> _statique (credential a echanger) et forge_rss_watcher._github_token (GITHUB_TOKEN). Une
tentative refusee par l'ACL est un echec muet a chaque passage ; le service doit vivre du jeton INJECTE par le
lanceur (renouvele par le hub) et aller sur GitHub sans jeton, en le disant."""
import pytest

from nokido_agent.app import forge_agent_credential as AC


def _interdit(*_a, **_k):
    raise AssertionError("lecture du coffre tentee sous un principal de bac")


@pytest.fixture(name="sans_injecte")
def _sans_injecte(monkeypatch):
    monkeypatch.setattr(AC, "_CACHE", {})
    monkeypatch.setattr(AC, "_ETAT", {})
    monkeypatch.setattr(AC, "_servir_injecte", lambda cle: "")
    monkeypatch.setattr(AC, "repli_bloque", lambda: False)
    monkeypatch.setattr(AC, "_echanger", lambda cle, secret: ("", 0))
    return monkeypatch


def test_jeton_pour_ne_lit_pas_le_statique_sous_bac(sans_injecte):
    sans_injecte.setattr(AC, "_principal_non_fiable", lambda: True)
    sans_injecte.setattr(AC, "_statique", _interdit)
    assert AC.jeton_pour("RSS_WATCHER") == ""
    etat = AC._ETAT["RSS_WATCHER"]
    assert etat["mode"] == "REFUS_STATIQUE_NON_FIABLE"
    assert "coffre" in etat["motif"]


def test_jeton_pour_hors_bac_lit_toujours_le_statique(sans_injecte):
    lus = []
    sans_injecte.setattr(AC, "_principal_non_fiable", lambda: False)
    sans_injecte.setattr(AC, "_statique", lambda agent: lus.append(agent) or "statique-factice")
    assert AC.jeton_pour("HUB_INTERNE") == "statique-factice"
    assert lus == ["HUB_INTERNE"]


def test_github_token_sans_coffre_sous_bac(monkeypatch):
    from nokido_agent.app import forge_rss_watcher as W
    from nokido_agent.app import forge_secrets as S

    monkeypatch.setattr(AC, "_principal_non_fiable", lambda: True)
    monkeypatch.setattr(S, "get_secret", _interdit)
    assert W._github_token() == {}


def test_github_token_hors_bac_lit_le_coffre(monkeypatch):
    from nokido_agent.app import forge_rss_watcher as W
    from nokido_agent.app import forge_secrets as S

    monkeypatch.setattr(AC, "_principal_non_fiable", lambda: False)
    monkeypatch.setattr(S, "get_secret", lambda nom: "jeton-factice" if nom == "GITHUB_TOKEN" else "")
    assert W._github_token() == {"Authorization": "Bearer jeton-factice"}
