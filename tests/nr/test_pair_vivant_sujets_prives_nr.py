# -*- coding: utf-8 -*-
"""NR -- lire_vivant (pair ring 2) ne sert JAMAIS un sujet prive, et le journal d'acces dit QUEL chemin a ete lu.

Mesure 2026-11-18 : config/sujets_prives.txt est SUIVI sur alpha ; _refus_chemin_vivant ne l'excluait pas (motif
secret|coffre|vault|credential|passw seulement) ; ChatGPT et claude.ai (ring 2) pouvaient le lire, ainsi que tout
fichier prive (chemin) ou portant un mot prive. pair_acces.jsonl : 200 lire_vivant « allow » sans chemin -> savoir ce
qui a ete servi = ILLISIBLE. Fail-closed : liste illisible = refus. Le refus NOMME le declencheur (« mot #1 ») sans
recopier la valeur privee. Pur : sujets fictifs, git et rings simules.
"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SUJETS = {"chemins": ["app/forge_banc_prive*.py"], "mots": [r"projet\s*zeta"], "caviarder": [], "retirer": [],
          "erreurs": []}


@pytest.fixture()
def pair(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("forge_pair_mcp_nr_vivant_prive", ROOT / "tools" / "forge_pair_mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "_ring_du_pair", lambda client: 2)
    monkeypatch.setattr(m, "_sujets", lambda: SUJETS)
    monkeypatch.setattr(m, "dossier_sandbox", lambda: tmp_path)
    m._TEXTES = {}
    monkeypatch.setattr(m, "_contenu_suivi", lambda chemin: ("abc123", m._TEXTES.get(chemin, "x = 1\n")))
    return m


def test_la_liste_des_sujets_prives_n_est_jamais_servie(pair):
    r = pair.lire_vivant("gpt", "config/sujets_prives.txt")
    assert r["ok"] is False and "sujets prives" in r["erreur"]


def test_un_chemin_prive_est_refuse(pair):
    r = pair.lire_vivant("gpt", "app/forge_banc_prive_x.py")
    assert r["ok"] is False and "chemin #1" in r["erreur"]


def test_un_contenu_portant_un_mot_prive_est_refuse_sans_recopier_le_mot(pair):
    pair._TEXTES["tools/forge_ordinaire.py"] = "# lie au Projet Zeta\n"
    r = pair.lire_vivant("gpt", "tools/forge_ordinaire.py")
    assert r["ok"] is False and "mot #1" in r["erreur"]
    assert "zeta" not in json.dumps(r).lower()


def test_un_fichier_ordinaire_est_servi(pair):
    r = pair.lire_vivant("gpt", "tools/forge_ordinaire.py")
    assert r["ok"] is True and r["contenu"]


@pytest.mark.parametrize("sujets", [None, {**SUJETS, "erreurs": ["ligne 3 : entree invalide"]}])
def test_liste_illisible_refus_fail_closed(pair, monkeypatch, sujets):
    def illisible():
        if sujets is None:
            raise OSError("illisible")
        return sujets
    monkeypatch.setattr(pair, "_sujets", illisible)
    r = pair.lire_vivant("gpt", "tools/forge_ordinaire.py")
    assert r["ok"] is False and "fail-closed" in r["erreur"]


def test_le_journal_d_acces_porte_le_chemin_et_l_issue(pair, tmp_path):
    pair._ecrire_acces("gpt", "lire_vivant", "allow", 200, chemin="tools/forge_ordinaire.py", ok=False)
    ligne = json.loads((tmp_path / "logs" / "pair_acces.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert ligne["chemin"] == "tools/forge_ordinaire.py" and ligne["ok"] is False
