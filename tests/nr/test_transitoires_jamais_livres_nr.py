"""NR -- un transitoire n'est jamais livre dans un commit de l'executeur.

19/11 : deux faits mesures. (1) sandbox/token_cache n'est pas ignore par git, et des fichiers de cache
y ont ete committes par un executeur. (2) le commit « preservation orphelin tache 40fc21786fa9 » a
committe `.claude_headless_mcp.json`, configuration ecrite par l'executeur a la racine du worktree.
La regle vit dans la fonction pure `_est_transitoire(chemin, chemins_contrat)`.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(60)

RACINE = Path(__file__).resolve().parents[2]
SOURCE = RACINE / "tools" / "forge_task_executor.py"


def _mod():
    spec = importlib.util.spec_from_file_location("task_exec_transitoires_nr", SOURCE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_sandbox_hors_contrat_est_ecarte():
    m = _mod()
    assert m._est_transitoire("sandbox/token_cache/cache.json", []) is True


def test_sandbox_du_contrat_est_garde():
    m = _mod()
    assert m._est_transitoire("sandbox/rapports/bilan.md", ["sandbox/rapports/bilan.md"]) is False


def test_sandbox_du_contrat_par_prefixe_de_dossier_est_garde():
    m = _mod()
    assert m._est_transitoire("sandbox/consignes/x.md", ["sandbox/consignes/"]) is False


def test_config_mcp_de_l_executeur_est_ecartee():
    m = _mod()
    assert m._est_transitoire(".claude_headless_mcp.json", []) is True


def test_marqueur_d_identite_est_ecarte():
    m = _mod()
    assert m._est_transitoire(".nokido.agent", []) is True


def test_verrou_transitoire_est_ecarte():
    m = _mod()
    assert m._est_transitoire("nokido.lock", []) is True


def test_fichier_de_code_est_garde():
    m = _mod()
    assert m._est_transitoire("tools/forge_task_executor.py", []) is False


def test_fichier_de_test_est_garde():
    m = _mod()
    assert m._est_transitoire("tests/nr/test_transitoires_jamais_livres_nr.py", []) is False


def test_json_ordinaire_sous_docs_est_garde():
    m = _mod()
    assert m._est_transitoire("docs/schema/exemple.json", []) is False
