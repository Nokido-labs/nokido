# -*- coding: utf-8 -*-
"""NR -- Ouverture temporaire (7 j, lecture seule) d'un sujet prive a ChatGPT web.

Verifie :
(a) ChatGPT web lit une entree ouverte avant echeance et la lecture est journalisee ;
(b) apres echeance -> refus ;
(c) un autre pair -> refus ;
(d) depot / ecriture -> toujours quarantaine / refus ;
(e) forge_git_egress.sujets_prives() inchange (le push public reste bloque) ;
(f) fichier d'ouvertures illisible -> refus (fail-closed).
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
    spec = importlib.util.spec_from_file_location("forge_pair_mcp_nr_ouverture", ROOT / "tools" / "forge_pair_mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "_ring_du_pair", lambda client: 2)
    monkeypatch.setattr(m, "_nom_du_client", lambda client: "chatgpt" if client == "id-chatgpt" else "claude")
    monkeypatch.setattr(m, "_sujets", lambda: SUJETS)
    monkeypatch.setattr(m, "dossier_sandbox", lambda: tmp_path)
    m._TEXTES = {
        "tools/forge_ordinaire.py": "# lie au Projet Zeta\n",
        "app/forge_banc_prive_x.py": "x = 1\n",
    }
    monkeypatch.setattr(m, "_contenu_suivi", lambda chemin: ("abc123", m._TEXTES.get(chemin, "x = 1\n")))
    ouvertures = tmp_path / "sujets_ouverts_pairs.json"
    ouvertures.write_text(
        json.dumps(
            {
                "ouvertures": [
                    {
                        "pair": "chatgpt",
                        "entrees": ["mot #1", "chemin #1"],
                        "mode": "lecture",
                        "jusqu_a": "2099-01-01T00:00:00+00:00",
                        "decision": "owner 24/11",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(m, "_chemin_sujets_ouverts", lambda: ouvertures)
    m._OUVERTURES_PATH = ouvertures
    return m


def test_chatgpt_lit_entree_ouverte_avant_echeance_et_journalise(pair, tmp_path):
    r = pair.lire_vivant("id-chatgpt", "tools/forge_ordinaire.py")
    assert r["ok"] is True
    journal = tmp_path / "logs" / "pair_sujets_ouverts.jsonl"
    assert journal.exists()
    ligne = json.loads(journal.read_text(encoding="utf-8").splitlines()[-1])
    assert ligne["pair"] == "chatgpt"
    assert ligne["outil"] == "lire_vivant"
    assert ligne["chemin"] == "tools/forge_ordinaire.py"
    assert ligne["entree"] == "mot #1"


def test_apres_echeance_refus(pair):
    pair._OUVERTURES_PATH.write_text(
        json.dumps(
            {
                "ouvertures": [
                    {
                        "pair": "chatgpt",
                        "entrees": ["mot #1"],
                        "mode": "lecture",
                        "jusqu_a": "2020-01-01T00:00:00+00:00",
                        "decision": "owner 24/11",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    r = pair.lire_vivant("id-chatgpt", "tools/forge_ordinaire.py")
    assert r["ok"] is False and "mot #1" in r["erreur"]


def test_autre_pair_refus(pair):
    r = pair.lire_vivant("id-claude", "tools/forge_ordinaire.py")
    assert r["ok"] is False and "mot #1" in r["erreur"]


def test_depot_ecriture_reste_en_quarantaine(pair):
    r = pair.deposer_fait("id-chatgpt", "fait test", "general")
    assert r["ok"] is False or r.get("quarantaine") is True or r.get("statut") == "quarantaine"


def test_forge_git_egress_sujets_prives_inchange():
    from nokido_agent.app.forge_git_egress import sujets_prives

    sp = sujets_prives()
    assert not sp.get("erreurs")
    assert sp.get("chemins") and sp.get("mots")


def test_fichier_ouvertures_illisible_refus_fail_closed(pair):
    pair._OUVERTURES_PATH.write_text("{json invalide", encoding="utf-8")
    r = pair.lire_vivant("id-chatgpt", "tools/forge_ordinaire.py")
    assert r["ok"] is False and "mot #1" in r["erreur"]


def _setup_hors_arbre(pair, monkeypatch, tmp_path):
    monkeypatch.setattr(pair, "ROOT", tmp_path)
    monkeypatch.setattr(pair, "_contenu_suivi", lambda chemin: None)
    cible = tmp_path / "app" / "forge_banc_prive_hors.py"
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_text("x = 42\n", encoding="utf-8")
    hors_entree = tmp_path / "tools" / "non_suivi_ordinaire.py"
    hors_entree.parent.mkdir(parents=True, exist_ok=True)
    hors_entree.write_text("y = 1\n", encoding="utf-8")
    return cible, hors_entree


def test_hors_arbre_servi_si_entree_ouverte_et_journalise(pair, monkeypatch, tmp_path):
    _setup_hors_arbre(pair, monkeypatch, tmp_path)
    r = pair.lire_vivant("id-chatgpt", "app/forge_banc_prive_hors.py")
    assert r["ok"] is True
    assert "x = 42" in r["contenu"]
    journal = tmp_path / "logs" / "pair_sujets_ouverts.jsonl"
    ligne = json.loads(journal.read_text(encoding="utf-8").splitlines()[-1])
    assert ligne["pair"] == "chatgpt"
    assert ligne["entree"] == "chemin #1"
    assert ligne["suivi"] is False


def test_hors_arbre_refuse_hors_entree(pair, monkeypatch, tmp_path):
    _setup_hors_arbre(pair, monkeypatch, tmp_path)
    r = pair.lire_vivant("id-chatgpt", "tools/non_suivi_ordinaire.py")
    assert r["ok"] is False


def test_hors_arbre_refuse_si_realpath_sort(pair, monkeypatch, tmp_path):
    _setup_hors_arbre(pair, monkeypatch, tmp_path)
    dehors = tmp_path.parent / "dehors_secret.py"
    orig_realpath = pair.os.path.realpath
    monkeypatch.setattr(
        pair.os.path,
        "realpath",
        lambda p: str(dehors) if "forge_banc_prive_hors.py" in str(p) else orig_realpath(p),
    )
    r = pair.lire_vivant("id-chatgpt", "app/forge_banc_prive_hors.py")
    assert r["ok"] is False


def test_hors_arbre_refuse_si_secret(pair, monkeypatch, tmp_path):
    cible, _ = _setup_hors_arbre(pair, monkeypatch, tmp_path)
    # chaines adjacentes : le fichier ecrit porte la cle factice entiere, le source de ce test non (rapport
    # codeclanker 13/12 ; NR tests/nr/test_leurres_sans_motif_de_secret_nr.py)
    cible.write_text("API_KEY = 'sk-" "proj-1234567890abcdef1234567890abcdef'\n", encoding="utf-8")
    r = pair.lire_vivant("id-chatgpt", "app/forge_banc_prive_hors.py")
    assert r["ok"] is False
    assert "secret" in r["erreur"].lower()
    assert "sk-proj-" not in r["erreur"]


def test_hors_arbre_refuse_apres_echeance(pair, monkeypatch, tmp_path):
    _setup_hors_arbre(pair, monkeypatch, tmp_path)
    pair._OUVERTURES_PATH.write_text(
        json.dumps(
            {
                "ouvertures": [
                    {
                        "pair": "chatgpt",
                        "entrees": ["chemin #1"],
                        "mode": "lecture",
                        "jusqu_a": "2020-01-01T00:00:00+00:00",
                        "decision": "owner 24/11",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    r = pair.lire_vivant("id-chatgpt", "app/forge_banc_prive_hors.py")
    assert r["ok"] is False


def test_hors_arbre_refuse_autre_pair(pair, monkeypatch, tmp_path):
    _setup_hors_arbre(pair, monkeypatch, tmp_path)
    r = pair.lire_vivant("id-claude", "app/forge_banc_prive_hors.py")
    assert r["ok"] is False
