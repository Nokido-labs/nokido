"""NR rejeu 4d898603f -- le cliquet duplication signalait un clone INTERNE a ces deux fichiers (cle = le fichier)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

detecteur = pytest.importorskip("forge_dup_detector")


def test_les_nr_des_correctifs_4d89_sont_collectes_par_la_suite_pure():
    import importlib

    purs = set(importlib.import_module("ci_local").PURE_TESTS)
    attendus = ["test_ci_env_lock_nr", "test_secret_source_cliquet_nr", "test_ui_campaign_page_figee_bornee_nr",
                "test_clones_intra_fichier_rejeu_4d89_nr"]
    assert [n for n in attendus if "tests/nr/%s.py" % n not in purs] == []


def test_aucune_fonction_en_double_dans_la_publication_dist():
    res = detecteur.scanner([str(ROOT / "tools" / "forge_dist_publish.py")])
    assert res["fichiers_lus"] == 1, res
    assert [[(c["fonction"], c["ligne"]) for c in g["copies"]] for g in res["groupes"]] == []
