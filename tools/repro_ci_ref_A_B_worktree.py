"""Reproduction sans CI des groupes A et B dans un worktree jetable hors de l'arbre principal.

Usage:
    python tools/repro_ci_ref_A_B_worktree.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TESTS_A_B = [
    "tests/nr/test_constantes_du_corps_lecture_seule_nr.py",
    "tests/nr/test_lean_takehome_identites_nr.py",
    "tests/nr/test_lean_takehome_round_nr.py",
]


def main() -> int:
    wt_dir = Path(tempfile.mkdtemp(prefix="repro_ci_ab_"))
    try:
        subprocess.run(
            ["git", "-C", str(ROOT), "worktree", "add", "--detach", str(wt_dir), "HEAD"],
            check=True,
        )
        env = dict(os.environ, LAFORGE_PREUVE_ROLE="baseline", PYTHONUNBUFFERED="1")
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            *TESTS_A_B,
            "-v",
            "--tb=short",
        ]
        print(f"[repro] worktree={wt_dir}")
        proc = subprocess.run(cmd, cwd=str(wt_dir), env=env, capture_output=True, text=True, errors="replace")
        sortie = (proc.stdout or "") + "\n" + (proc.stderr or "")
        print(sortie)
        for ligne in sortie.splitlines():
            if "EXG-C15" in ligne or "error" in ligne.lower() or "lake" in ligne.lower():
                print("[DIAG]", ligne)
        return proc.returncode
    finally:
        subprocess.run(
            ["git", "-C", str(ROOT), "worktree", "remove", "--force", str(wt_dir)],
            check=False,
        )
        shutil.rmtree(wt_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
