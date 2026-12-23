# -*- coding: utf-8 -*-
"""NR 17/12 (SEC-COF-020, famille) : jeton_pour ne rend JAMAIS le credential statique a un principal non fiable.

Vecu 17/12 : le retrait du repli FORGE_TOKEN_* dans forge_rss_watcher (9bd0e9bda, AGY) laissait le trou ouvert --
jeton_pour lui-meme rendait le statique (`STATIQUE_REPLI`, credential permanent sans expiration ni revocation) quand
l'echange echouait. Principal non fiable = processus sous un compte de bac ; compte illisible = non fiable."""
import pytest

from nokido_agent.app import forge_agent_credential as AC


@pytest.fixture(name="echange_rate")
def _echange_rate(monkeypatch):
    """Etat isole : rien en cache, rien d'injecte, secret statique present, echange en echec."""
    monkeypatch.setattr(AC, "_CACHE", {})
    monkeypatch.setattr(AC, "_ETAT", {})
    monkeypatch.setattr(AC, "_servir_injecte", lambda cle: "")
    monkeypatch.setattr(AC, "repli_bloque", lambda: False)
    monkeypatch.setattr(AC, "_echanger", lambda cle, secret: ("", 0))
    monkeypatch.setattr(AC, "_statique", lambda agent: "statique-factice")
    return monkeypatch


def test_principal_de_bac_n_obtient_pas_le_statique(echange_rate):
    """Echange rate sous un compte de bac : chaine vide, etat REFUS nomme, jamais le statique."""
    echange_rate.setattr(AC, "_principal_non_fiable", lambda: True)
    assert AC.jeton_pour("RSS_WATCHER") == ""
    assert AC._ETAT["RSS_WATCHER"]["mode"] == "REFUS_STATIQUE_NON_FIABLE"


def test_principal_de_confiance_garde_le_repli_declare(echange_rate):
    """Hors bac : le repli declare existant est inchange (STATIQUE_REPLI, nomme)."""
    echange_rate.setattr(AC, "_principal_non_fiable", lambda: False)
    assert AC.jeton_pour("HUB_INTERNE") == "statique-factice"
    assert AC._ETAT["HUB_INTERNE"]["mode"] == "STATIQUE_REPLI"


def test_compte_illisible_est_non_fiable(monkeypatch):
    """Lecture du compte qui leve -> non fiable (fail-closed : pas de statique sur une identite inconnue)."""
    def refus():
        raise OSError("jeton")
    monkeypatch.setattr(AC, "_compte_du_processus", refus)
    assert AC._principal_non_fiable() is True


def test_comptes_de_bac_reconnus(monkeypatch):
    """Les trois comptes de bac sont non fiables, l'owner ou SYSTEM non."""
    for nom, attendu in (("LaForgeSbxOnline", True), ("laforgesbxoffline", True), ("LaForgeSbxExec", True),
                         ("user", False), ("SYSTEM", False)):
        monkeypatch.setattr(AC, "_compte_du_processus", lambda n=nom: n)
        assert AC._principal_non_fiable() is attendu, nom
