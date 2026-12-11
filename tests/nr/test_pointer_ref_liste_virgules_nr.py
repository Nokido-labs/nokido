"""NR (18/11) : un pointer_ref qui LISTE ses fichiers par virgules se juge fichier par fichier.

Faux echec mesure : tache AGY job_e63c657c, deux commits reels (RED 1c54ef777 + fix fa21360a0) classes « failed » --
« fichier declare absent : tools/forge_organ_pulse.py,app/forge_critical_events.py,tests/nr/... » : la liste
entiere etait cherchee comme UN chemin. La forme composite « <commit> + chemin » reste decoupee.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as te  # noqa: E402


def test_liste_par_virgules_decoupee():
    assert te._morceaux_ref("a/x.py,b/y.py, tests/nr/z_nr.py") == ["a/x.py", "b/y.py", "tests/nr/z_nr.py"]


def test_liste_par_points_virgules_decoupee():
    assert te._morceaux_ref("a/x.py; b/y.py") == ["a/x.py", "b/y.py"]


def test_composite_plus_inchange():
    assert te._morceaux_ref("abc1234 + sandbox/workspace/x.md") == ["abc1234", "sandbox/workspace/x.md"]


def test_chaque_fichier_existant_passe(tmp_path):
    for rel in ("a/x.py", "b/y.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("", encoding="utf-8")
    assert all(te._ref_declare_absent(m, str(tmp_path)) is None for m in te._morceaux_ref("a/x.py,b/y.py"))
