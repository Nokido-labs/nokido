"""REL-DIST-IMPORT-001 (docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md, R5.4 bis) : aucun test du dist public
n'importe un module du depot ABSENT du dist.

Revue CI 15/12 : la Suite pure publique (run 49577664939) etait rouge par construction -- 6 tests importaient
`tools.forge_takehome_evolution`, `tools.bancs.banc_rappel_lexical`, `nokido_agent.app.forge_soif_instruments_prives`,
modules prives exclus du dist. Le constructeur retire ces tests et les DIT ; un module tiers n'est jamais juge ; un
import protege par `try` (optionnel) est tolere.
"""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE / "tools") not in sys.path:
    sys.path.insert(0, str(RACINE / "tools"))
import forge_dist_publish as fdp  # noqa: E402


def _dist(tmp_path, tests: dict) -> Path:
    d = tmp_path / "dist"
    (d / "app").mkdir(parents=True)
    (d / "app" / "forge_public.py").write_text("X = 1\n", encoding="utf-8")
    (d / "tools" / "bancs").mkdir(parents=True)
    (d / "tools" / "bancs" / "banc_public.py").write_text("", encoding="utf-8")
    (d / "tests" / "nr").mkdir(parents=True)
    for nom, src in tests.items():
        (d / "tests" / "nr" / nom).write_text(src, encoding="utf-8")
    return d


def test_rel_dist_import_001_retire_les_tests_qui_importent_un_module_prive(tmp_path):
    d = _dist(tmp_path, {
        "test_prive_tools.py": "from tools.forge_takehome_evolution import x\n",
        "test_prive_banc.py": "from tools.bancs.banc_rappel_lexical import y\n",
        "test_prive_app.py": "from nokido_agent.app import forge_soif_instruments_prives\n",
        "test_prive_nu.py": "import forge_absent_du_dist\n",
    })
    retires = fdp._retirer_tests_orphelins(d)
    assert sorted(retires) == ["tests/nr/test_prive_app.py", "tests/nr/test_prive_banc.py",
                               "tests/nr/test_prive_nu.py", "tests/nr/test_prive_tools.py"]
    assert not list((d / "tests" / "nr").glob("test_prive_*.py"))


def test_rel_dist_import_001_garde_les_tests_valides_tiers_et_optionnels(tmp_path):
    d = _dist(tmp_path, {
        "test_public.py": "from nokido_agent.app import forge_public\nimport forge_public\n",
        "test_banc_public.py": "from tools.bancs.banc_public import z\n",
        "test_tiers.py": "import pytest\nimport numpy as np\nfrom hypothesis import given\n",
        "test_optionnel.py": "try:\n    import forge_absent_du_dist\nexcept ImportError:\n    forge_absent_du_dist = None\n",
        "test_paquet.py": "from nokido_agent import app\n",
        # mesure 15/12 (job_ef573d2a69f9) : `forge_call_dynamic` est une FONCTION de forge_tool_forger, pas un
        # sous-module -- un nom n'est juge comme sous-module que si le module importe est un PAQUET (dossier)
        "test_fonction.py": "from nokido_agent.app.forge_public import forge_fonction_du_module\n",
    })
    assert fdp._retirer_tests_orphelins(d) == []
    assert len(list((d / "tests" / "nr").glob("test_*.py"))) == 6


def test_rel_dist_import_001_branche_dans_le_constructeur_du_dist():
    """Chemin reel : sync_snapshot l'appelle apres les gardes qui retirent les modules prives."""
    src = inspect.getsource(fdp.sync_snapshot)
    assert src.index("_retirer_tests_orphelins(dist)") > src.index("_verifier_sujets_prives(dist)")
