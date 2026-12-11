"""NR 30/11 (owner : « tu peux le partager pour que le pair chatgpt puisse le voir ? » puis « étendre le garde ») :
un fichier NON SUIVI nommé EXPLICITEMENT dans les `fichiers` d'une ouverture owner est lisible par le pair.

Mesure job_7ac63c068907 : soumission 953 copiée dans le dépôt, ajoutée aux `fichiers` de l'ouverture take-home ->
« fichier non suivi hors entrees ouvertes : lecture refusee » : `_contenu_hors_arbre` n'admettait un fichier non suivi
que s'il DÉCLENCHAIT un sujet privé ouvert ; une soumission nettoyée de tout marqueur ne déclenche rien. Contrat : nom
EXACT (jamais un motif) dans une ouverture valide (pair, lecture, échéance) -> lisible et journalisé ; un motif seul
sans déclencheur reste refusé ; échéance passée -> refusé ; autre pair -> refusé. Gardes inchangées (dépôt, secrets,
taille, binaire).
"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REL = "sandbox/workspace/defi_anthropic/soumission/perf_x.py"
SUJETS = {"chemins": [], "mots": [], "erreurs": []}


@pytest.fixture
def pair(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("forge_pair_mcp_nr_nomme", ROOT / "tools" / "forge_pair_mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    depot = tmp_path / "depot"
    (depot / REL).parent.mkdir(parents=True)
    (depot / REL).write_text("CYCLES = 953\n", encoding="utf-8")
    monkeypatch.setattr(m, "ROOT", depot)
    monkeypatch.setattr(m, "_ring_du_pair", lambda client: 2)
    monkeypatch.setattr(m, "_nom_du_client", lambda client: "chatgpt" if client == "id-chatgpt" else "claude")
    monkeypatch.setattr(m, "_sujets", lambda: SUJETS)
    monkeypatch.setattr(m, "dossier_sandbox", lambda: tmp_path)
    monkeypatch.setattr(m, "_contenu_suivi", lambda chemin: None)
    ouvertures = tmp_path / "sujets_ouverts_pairs.json"
    monkeypatch.setattr(m, "_chemin_sujets_ouverts", lambda: ouvertures)
    m._OUVERTURES_PATH = ouvertures
    return m


def _ouvrir(pair, fichiers, jusqu_a="2099-01-01T00:00:00+00:00"):
    pair._OUVERTURES_PATH.write_text(json.dumps({"ouvertures": [{
        "pair": "chatgpt", "entrees": ["mot #2"], "fichiers": fichiers, "mode": "lecture",
        "jusqu_a": jusqu_a, "decision": "owner 30/11"}]}), encoding="utf-8")


def test_fichier_nomme_exactement_lisible(pair):
    _ouvrir(pair, [REL])
    r = pair.lire_vivant("id-chatgpt", REL)
    assert r.get("ok") is True and "953" in r["contenu"], r


def test_motif_seul_sans_declencheur_reste_refuse(pair):
    _ouvrir(pair, ["sandbox/workspace/defi_anthropic/soumission/*.py"])
    r = pair.lire_vivant("id-chatgpt", REL)
    assert r.get("ok") is False and "hors entrees ouvertes" in r["erreur"], r


def test_echeance_passee_refuse(pair):
    _ouvrir(pair, [REL], jusqu_a="2000-01-01T00:00:00+00:00")
    assert pair.lire_vivant("id-chatgpt", REL).get("ok") is False


def test_autre_pair_refuse(pair):
    _ouvrir(pair, [REL])
    assert pair.lire_vivant("id-claude", REL).get("ok") is False
