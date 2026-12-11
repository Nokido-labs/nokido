# -*- coding: utf-8 -*-
"""NR -- 24/11 ouverture de sujet prive PAR FICHIER au pair ChatGPT web (choix owner).

Un tag (« chemin #16 », « mot #2 ») ouvre tout ce qu'il couvre : 15 bancs, 46 NR, des fichiers hors take-home.
Une entree de config/sujets_ouverts_pairs.json qui porte `fichiers` n'ouvre donc ses tags QUE pour ces chemins.
Verifie :
(a) le fichier liste est lu, un autre fichier du meme tag reste refuse ;
(b) `fichiers` qui n'est pas une liste -> l'entree est ignoree (fail-closed) ;
(c) une entree sans `fichiers` garde son effet global (retrocompatible) ;
(d) un autre pair reste refuse meme pour un fichier liste.
"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SUJETS = {
    "chemins": ["app/forge_banc_prive*.py"],
    "mots": [r"projet\s*zeta"],
    "caviarder": [],
    "retirer": [],
    "erreurs": [],
}


@pytest.fixture()
def pair(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("forge_pair_mcp_nr_par_fichier", ROOT / "tools" / "forge_pair_mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "_ring_du_pair", lambda client: 2)
    monkeypatch.setattr(m, "_nom_du_client", lambda client: "chatgpt" if client == "id-chatgpt" else "claude")
    monkeypatch.setattr(m, "_sujets", lambda: SUJETS)
    monkeypatch.setattr(m, "dossier_sandbox", lambda: tmp_path)
    textes = {
        "app/forge_banc_prive_x.py": "x = 1\n",
        "app/forge_banc_prive_y.py": "y = 1\n",
    }
    monkeypatch.setattr(m, "_contenu_suivi", lambda chemin: ("abc123", textes.get(chemin, "z = 1\n")))
    ouvertures = tmp_path / "sujets_ouverts_pairs.json"
    monkeypatch.setattr(m, "_chemin_sujets_ouverts", lambda: ouvertures)
    m._OUVERTURES_PATH = ouvertures
    return m


def _ouvrir(pair, **extra):
    entree = {
        "pair": "chatgpt",
        "entrees": ["chemin #1"],
        "mode": "lecture",
        "jusqu_a": "2099-01-01T00:00:00+00:00",
        "decision": "owner 24/11",
    }
    entree.update(extra)
    pair._OUVERTURES_PATH.write_text(json.dumps({"ouvertures": [entree]}), encoding="utf-8")


def test_fichier_liste_lu_autre_fichier_du_tag_refuse(pair):
    _ouvrir(pair, fichiers=["app/forge_banc_prive_x.py"])
    assert pair.lire_vivant("id-chatgpt", "app/forge_banc_prive_x.py")["ok"] is True
    r = pair.lire_vivant("id-chatgpt", "app/forge_banc_prive_y.py")
    assert r["ok"] is False and "chemin #1" in r["erreur"]


def test_fichiers_pas_une_liste_entree_ignoree(pair):
    _ouvrir(pair, fichiers="app/forge_banc_prive_x.py")
    r = pair.lire_vivant("id-chatgpt", "app/forge_banc_prive_x.py")
    assert r["ok"] is False and "chemin #1" in r["erreur"]


def test_entree_sans_fichiers_reste_globale(pair):
    _ouvrir(pair)
    assert pair.lire_vivant("id-chatgpt", "app/forge_banc_prive_y.py")["ok"] is True


def test_echeance_illisible_refus_et_trace(pair, caplog):
    _ouvrir(pair, jusqu_a="pas-une-date")
    with caplog.at_level("WARNING"):
        r = pair.lire_vivant("id-chatgpt", "app/forge_banc_prive_y.py")
    assert r["ok"] is False
    assert any("echeance illisible" in rec.getMessage() for rec in caplog.records)


def test_autre_pair_refuse_meme_fichier_liste(pair):
    _ouvrir(pair, fichiers=["app/forge_banc_prive_x.py"])
    r = pair.lire_vivant("id-claude", "app/forge_banc_prive_x.py")
    assert r["ok"] is False and "chemin #1" in r["erreur"]
