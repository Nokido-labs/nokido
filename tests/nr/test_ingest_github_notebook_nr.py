"""NR 09/12 : forge_ingest_github_repo lit les notebooks .ipynb (recettes du Claude cookbook).

Paye le 09/12 : owner « elles sont bien dans le rag toutes ces recettes ? » -> non : `.ipynb` hors KEEP_SUFFIXES, le
depot anthropics/claude-cookbooks (presque tout en notebooks) n'aurait rien rendu. Un notebook devient du texte :
cellules Markdown telles quelles, code en bloc ```python, SORTIES ecartees (images base64, journaux).
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _module():
    spec = importlib.util.spec_from_file_location("ingest_github_notebook_nr",
                                                  RACINE / "tools" / "forge_ingest_github_repo.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


NB = {
    "cells": [
        {"cell_type": "markdown", "source": ["# Recette RAG\n", "Etape 1"]},
        {"cell_type": "code", "source": "client.messages.create()",
         "outputs": [{"data": {"image/png": "iVBORw0KGgo" * 500}}]},
        {"cell_type": "raw", "source": "brut"},
    ],
    "metadata": {"kernelspec": {"language": "python"}},
}


def test_le_notebook_est_retenu_et_borne_comme_une_doc():
    m = _module()
    assert m._garder("capabilities/rag/guide.ipynb")
    assert m._max_fichier("capabilities/rag/guide.ipynb") >= 2_000_000


def test_cellules_gardees_sorties_ecartees():
    t = _module().notebook_en_texte(json.dumps(NB))
    assert "# Recette RAG" in t and "Etape 1" in t
    assert "```python\nclient.messages.create()\n```" in t
    assert "iVBORw0KGgo" not in t


def test_notebook_illisible_rend_le_brut_sans_lever():
    assert _module().notebook_en_texte("pas du json") == "pas du json"
