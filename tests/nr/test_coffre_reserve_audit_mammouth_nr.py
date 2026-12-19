"""NR audit Cloudflare 18/12 (second controle Mammouth, confirmes sur alpha) :
- F-87e06a4fc1 : vault_delete ne rend plus True quand une copie RESERVEE subsiste (get_secret la lit en premier) ;
- F-ea13b87582 : sous POSIX root, un nom reserve n'est jamais ecrit au coffre machine (0640, groupe des bacs).
Aucun vrai coffre touche : tout I/O de coffre est remplace."""
import os

import pytest

try:
    from nokido_agent.app import forge_machine_vault as mv
except ImportError:  # pragma: no cover
    import forge_machine_vault as mv


@pytest.fixture
def reserve_presente(monkeypatch):
    monkeypatch.setattr(mv, "reserve_list", lambda: (["CLE_RESERVEE"], mv.RESERVE_TROUVE))
    monkeypatch.setattr(mv, "_vault_delete_hors_reserve", lambda key: True)


def test_delete_copie_reservee_non_retiree_rend_false(reserve_presente, monkeypatch):
    monkeypatch.setattr(mv, "reserve_delete", lambda key: False)
    assert mv.vault_delete("CLE_RESERVEE") is False, "revocation annoncee alors que la copie reservee reste servie"


def test_delete_copie_reservee_retiree_rend_true(reserve_presente, monkeypatch):
    appels = []
    monkeypatch.setattr(mv, "reserve_delete", lambda key: appels.append(key) or True)
    assert mv.vault_delete("CLE_RESERVEE") is True
    assert appels == ["CLE_RESERVEE"]


def test_delete_sans_copie_reservee_inchange(monkeypatch):
    monkeypatch.setattr(mv, "reserve_list", lambda: ([], mv.RESERVE_COFFRE_ABSENT))
    monkeypatch.setattr(mv, "_vault_delete_hors_reserve", lambda key: True)
    monkeypatch.setattr(mv, "reserve_delete", lambda key: pytest.fail("reserve_delete appele sans copie reservee"))
    assert mv.vault_delete("AUTRE") is True


def test_reserve_delete_refuse_hors_system(monkeypatch, tmp_path):
    monkeypatch.setattr(mv, "ecriture_coffre_reel_refusee", lambda p: False)
    monkeypatch.setattr(mv, "_IS_WIN", True)
    monkeypatch.setattr(mv, "_sid_courant", lambda: "S-1-5-21-UTILISATEUR")
    monkeypatch.setattr(mv, "_lire_store_reserve", lambda: pytest.fail("store lu par un compte non SYSTEM"))
    assert mv.reserve_delete("CLE_RESERVEE") is False


@pytest.fixture
def windows_reserve(monkeypatch, tmp_path):
    """F-33e81c0799 : ecriture d'un nom reserve sous Windows vers un dossier temporaire, coffre simule."""
    monkeypatch.setattr(mv, "_IS_WIN", True)
    monkeypatch.setattr(mv, "ecriture_coffre_reel_refusee", lambda p: False)
    monkeypatch.setattr(mv, "_garde_copie_reservee", lambda k, v: None)
    monkeypatch.setattr(mv, "_est_nom_reserve", lambda k: True)
    d = tmp_path / "NokidoReserveMachine"
    d.mkdir()
    monkeypatch.setattr(mv, "RESERVE_MACHINE_PATH", d / "reserve_machine.dat")
    ecrits = []
    monkeypatch.setattr(mv, "_lire_store_dpapi_etat", lambda p: ({}, "ABSENT"))
    monkeypatch.setattr(mv, "_ecrire_fichier_coffre_sans_mkdir", lambda p, t: ecrits.append(str(p)))
    return ecrits


def test_dossier_reserve_au_mauvais_proprietaire_refuse(windows_reserve, monkeypatch):
    monkeypatch.setattr(mv, "_dossier_windows_ferme", lambda d: (False, "proprietaire S-1-5-21-X"))
    assert mv.vault_set("CLE_RESERVEE", "valeur-factice") is False
    assert not windows_reserve, "blob reserve ecrit dans un dossier cree par un autre compte"


def test_dossier_reserve_ferme_ecrit(windows_reserve, monkeypatch):
    monkeypatch.setattr(mv, "_dossier_windows_ferme", lambda d: (True, "S-1-5-32-544"))
    monkeypatch.setattr(mv, "_protect", lambda b: b)
    mv.vault_set("CLE_RESERVEE", "valeur-factice")
    assert windows_reserve, "dossier sur : l'ecriture doit avoir lieu"


def test_controle_refuse_une_jonction(tmp_path, monkeypatch):
    d = tmp_path / "j"
    d.mkdir()
    monkeypatch.setattr(mv.os.path, "islink", lambda p: True)
    ok, motif = mv._dossier_windows_ferme(d)
    assert ok is False and "lien" in motif


@pytest.fixture
def posix_root(monkeypatch, tmp_path):
    monkeypatch.setattr(mv, "_IS_WIN", False)
    monkeypatch.setattr(os, "geteuid", lambda: 0, raising=False)
    monkeypatch.setattr(mv, "ecriture_coffre_reel_refusee", lambda p: False)
    monkeypatch.setattr(mv, "_garde_copie_reservee", lambda k, v: None)
    cible = tmp_path / "coffre_machine.json"
    monkeypatch.setattr(mv, "_coffre_machine_posix", lambda: cible)
    ecrits = {}
    monkeypatch.setattr(mv, "_ecrire_posix", lambda chemin, texte, *a, **k: ecrits.update({str(chemin): texte}))
    return cible, ecrits


def test_posix_root_nom_reserve_refuse(posix_root, monkeypatch):
    cible, ecrits = posix_root
    monkeypatch.setattr(mv, "_est_nom_reserve", lambda k: True)
    assert mv.vault_set("CLE_RESERVEE", "valeur-factice") is False
    assert not ecrits, "nom reserve ecrit au coffre machine lisible par le groupe des bacs"


def test_posix_root_nom_ordinaire_ecrit(posix_root, monkeypatch):
    cible, ecrits = posix_root
    monkeypatch.setattr(mv, "_est_nom_reserve", lambda k: False)
    monkeypatch.setattr(mv, "_vault_get_brut", lambda k: "valeur-factice")
    assert mv.vault_set("CLE_ORDINAIRE", "valeur-factice") is True
    assert str(cible) in ecrits
