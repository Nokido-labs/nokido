# -*- coding: utf-8 -*-
"""NR - la suite de tests ne prechauffe JAMAIS le cache dense RAG (balayage de la vraie base).

Pre-vols du 13/11 (job_bc51753a30e6, job_b68301842a14, job_fd5b6b995a72) tues par le plafond RSS a 6, 7 puis 9 Go.
Releve par processus : UN worker xdist montait de 1,2 a 5,3 Go. Rejeu instrumente (job_0e54cfe522be) : le fil
`rag-dense-prewarm`, lance par `get_registry()` (10 fichiers de test l'appellent), executait `_load_dense_cache` ;
faute de sidecar vectoriel joignable, il parcourait TOUTE la table `rag_chunks` de `RAG/embeddings.db` (la vraie
base, ~45 Go) pour remplir une matrice de 4,7 Go. Double faute : fuite memoire qui tue la CI, et balayage massif de
la base RAG, interdit (RULES_SHARED, owner 24/10). Le patch d'origine (tools/forge_patch_rag_prewarm.py) promettait
que les tests n'appelaient pas get_registry() : la promesse ne tenait plus.

Contrat fige : (1) tests/conftest.py FORCE LAFORGE_RAG_PREWARM=0 dans tout process de test ; (2) get_registry()
respecte ce reglage. Ce NR n'ouvre jamais la vraie base : le registre y est double.
"""
import os
import sys
import threading
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

REG = pytest.importorskip("nokido_agent.app.forge_mcp_registry")


class _RegistreDouble:
    """Remplace ToolRegistry : aucune base ouverte, aucun fil ; compte les prechauffages demandes."""

    prechauffages = 0

    def _dense_refresh_bg(self):
        type(self).prechauffages += 1


@pytest.fixture
def registre_double(monkeypatch):
    _RegistreDouble.prechauffages = 0
    monkeypatch.setattr(REG, "ToolRegistry", _RegistreDouble)
    monkeypatch.setattr(REG, "_registry", None)  # singleton neuf ; l'ancien est rendu au teardown
    return _RegistreDouble


def test_tout_process_de_test_coupe_le_prechauffage():
    assert os.environ.get("LAFORGE_RAG_PREWARM") == "0", (
        "tests/conftest.py doit FORCER LAFORGE_RAG_PREWARM=0 : sinon get_registry() balaie la vraie base RAG")


def test_get_registry_ne_prechauffe_pas_sous_pytest(registre_double):
    REG.get_registry()
    assert registre_double.prechauffages == 0


def test_contre_epreuve_le_reglage_est_bien_lu(registre_double, monkeypatch):
    # Sans elle, un get_registry() qui ne lirait plus du tout le reglage passerait le test precedent.
    monkeypatch.setenv("LAFORGE_RAG_PREWARM", "1")
    REG.get_registry()
    assert registre_double.prechauffages == 1


def test_aucun_fil_de_prechauffage_vivant_dans_ce_worker():
    vivants = [t.name for t in threading.enumerate() if t.name == "rag-dense-prewarm"]
    assert not vivants, "un fil rag-dense-prewarm tourne dans ce worker : un test a contourne la garde"
