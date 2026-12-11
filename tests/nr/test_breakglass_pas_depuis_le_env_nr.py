# -*- coding: utf-8 -*-
"""NR : le contournement d'urgence de l'autorite ne s'arme pas depuis Nokido.env.

Mesure du 2026-11-13 (audit externe v0.21.0, mesure v2 des sources de cles) : la ligne
LAFORGE_AUTHORITY_BYPASS vivait dans Nokido.env, et la doc de `_check_authority` annoncait
« dans .env ». Or un fichier en clair qui desarme un garde-fou est une porte : la propriete
qui la ferme tient a UN classement (`est_un_secret` vrai pour ce nom), et rien ne la disait.

Ce NR la fixe par le chemin reel du chargeur : `injecter_env_depuis_coffre` ne recopie jamais
ce nom depuis le fichier ; il le rend dans `absentes`. Un reglage ordinaire, lui, est recopie.
Aucun vrai coffre n'est lu : les sources sont simulees.
"""
import importlib

fs = importlib.import_module("app.forge_secrets")

NOM = "LAFORGE_AUTHORITY_BYPASS"


def _fichier(tmp_path):
    chemin = tmp_path / "Nokido.env"
    chemin.write_text("%s=true\nLAFORGE_UN_REGLAGE_DE_TEST=42\n" % NOM, encoding="utf-8")
    return chemin


def test_le_nom_du_breakglass_est_classe_secret():
    assert fs.est_un_secret(NOM) is True


def test_le_chargeur_n_injecte_pas_le_breakglass_depuis_le_fichier(tmp_path, monkeypatch):
    monkeypatch.setattr(fs, "_sonder", lambda source, cle: (None, False))  # ni coffre ni WCM
    env = {}
    bilan = fs.injecter_env_depuis_coffre(chemin=_fichier(tmp_path), environ=env)
    assert NOM not in env, "le fichier en clair a arme le contournement d'urgence"
    assert NOM in bilan["absentes"], "un nom non injecte doit etre NOMME, jamais perdu en silence"
    # le reglage voisin, lui, garde sa valeur du fichier
    assert env.get("LAFORGE_UN_REGLAGE_DE_TEST") == "42"
    assert bilan["reglages"] == 1


def test_une_variable_d_environnement_deja_posee_reste_la_seule_voie(tmp_path, monkeypatch):
    monkeypatch.setattr(fs, "_sonder", lambda source, cle: (None, False))
    env = {NOM: "false"}  # posee par l'owner au lancement : le fichier ne la remplace pas
    bilan = fs.injecter_env_depuis_coffre(chemin=_fichier(tmp_path), environ=env)
    assert env[NOM] == "false"
    assert bilan["deja_posees"] == 1
