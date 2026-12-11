"""NR (decision owner 01/12 « adopter tach ») : graphe d'imports exact, cycles mesures, cliquet.

Paye le 01/12 : un tach.toml naif ne voyait que ~6 % des imports (style dominant `from nokido_agent.app.forge_X`,
1 102 occurrences dans 300 fichiers d'app/, job_26e7cbbb80c3) et annoncait 8 cycles ; graphe canonique : 3 368 aretes,
321 modules en cycle (job_351a5c5e5d44). Regle owner 09/09 : AUCUN codemod du depot -> canonisation sur COPIE.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE.parent, RACINE):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))
_spec = importlib.util.spec_from_file_location("module_wiring_nr_tach", RACINE / "tools" / "forge_module_wiring.py")
mw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mw)

NOMS = {"forge_a": "app", "forge_b": "tools"}


def test_canonisation_des_trois_styles():
    src = ("from nokido_agent.app.forge_a import f\n"
           "from nokido_agent.tools import forge_b\n"
           "import forge_b\n"
           "from forge_a import g\n"
           "import json\n")
    out = mw.canoniser_imports(src, NOMS)
    assert "from app.forge_a import f" in out
    assert "from tools import forge_b" in out
    assert "import tools.forge_b" in out
    assert "from app.forge_a import g" in out
    assert "import json" in out


def test_tach_absent_est_illisible(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "tools").mkdir()
    res = mw.tach_cycles(racine=tmp_path, bac=tmp_path / "bac", tach=tmp_path / "nulle_part" / "tach.exe",
                         sortie=tmp_path / "out.json")
    assert res["etat"] == "ILLISIBLE" and "tach" in res["raison"]


def test_cycle_vu_a_travers_le_namespace(tmp_path):
    tach = RACINE / "sandbox" / "venvs" / "archeo" / "Scripts" / "tach.exe"
    if not tach.exists():
        pytest.skip("tach absent : venv sandbox/venvs/archeo non cree sur cette machine")
    (tmp_path / "app").mkdir()
    (tmp_path / "tools").mkdir()
    (tmp_path / "app" / "forge_a.py").write_text("from nokido_agent.tools.forge_b import h\n", encoding="utf-8")
    (tmp_path / "tools" / "forge_b.py").write_text("import forge_a\n\ndef h():\n    return 1\n", encoding="utf-8")
    res = mw.tach_cycles(racine=tmp_path, bac=tmp_path / "bac", tach=tach, sortie=tmp_path / "out.json")
    assert res["etat"] == "OK", res
    assert res["aretes"] == 2 and set(res["cycles"]) == {"app.forge_a", "tools.forge_b"}
