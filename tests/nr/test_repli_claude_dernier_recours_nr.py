"""NR 21/11 (owner : « allège la charge sur Claude, son quota est un peu trop utilisé ») : hors famille OpenCode, la
reaffectation sert Claude en DERNIER recours. Mesure du jour : quota Codex 10/10 -> repli CLAUDE_HEADLESS_OAUTH en
tete de _ORDRE_HORS_OPENCODE (job_f52267dd, 0,29 $) ; une revue MISTRAL servie a Claude, auteur du lot (job_55c9ab85).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_task_executor as M  # noqa: E402


def test_claude_en_dernier_dans_le_repli_hors_opencode():
    ordre = tuple(M._ORDRE_HORS_OPENCODE)
    assert ordre[-1] == "CLAUDE_HEADLESS_OAUTH", ordre
    assert ordre.count("CLAUDE_HEADLESS_OAUTH") == 1


def test_surfaces_non_claude_servies_avant_claude():
    ordre = tuple(M._ORDRE_HORS_OPENCODE)
    i_claude = ordre.index("CLAUDE_HEADLESS_OAUTH")
    # 22/11 (owner, « Mammouth en REVUE SEULE ») : MAMMOUTH_HEADLESS hors cascade (test_executeur_mammouth_nr::
    # hors_cascade) ; ce NR du 21/11 l'exigeait encore -- realigne le 25/11.
    for a in ("ANTIGRAVITY", "MISTRAL"):
        assert a in ordre and ordre.index(a) < i_claude, (a, ordre)
    assert "MAMMOUTH_HEADLESS" not in ordre


def test_repli_par_defaut_sans_claude():
    assert not any(a.startswith("CLAUDE") for a in M._ORDRE_REPLI_DEFAUT.split(","))
