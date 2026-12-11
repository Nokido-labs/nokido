"""NR 21/11 -- RED_NON_OBSERVE ne recale plus une livraison dont un RED a ete VU rouge (cas de la relance).

Mesure : lot P AGY job_0cee27c1 recale « [RED_NON_OBSERVE] ». Plage : a3109dc1d RED « preuve RED : tests ROUGES », puis a
la relance (avis du conseiller) 4ff06d799 RED « DEJA VERTS » -- le code du 1er tour etait deja dans la branche, le 2e RED
ne pouvait que passer. Un rejeu independant donne 5/6 rouges sur a3109dc1d. La livraison etait TDD-conforme.
Regle : DEJA VERTS sans AUCUNE preuve de RED rouge dans la plage = motif ; une preuve rouge suffit.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as T  # noqa: E402

ROUGE = "preuve RED : tests ROUGES sur le commit RED seul (1 failed) [commit RED abc]"
VERT = "ALERTE : tests DEJA VERTS sur le commit RED seul, le test ne prouve pas le correctif [commit RED def]"


def _depot(tmp_path, messages):
    g = ["git", "-c", "safe.directory=*", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(tmp_path)]
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(g + ["commit", "-q", "--allow-empty", "-m", "base"], check=True)
    base = subprocess.run(g + ["rev-parse", "HEAD"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          check=True).stdout.strip()
    for m in messages:
        subprocess.run(g + ["commit", "-q", "--allow-empty", "-m", "livraison", "-m", m], check=True)
    return base


def test_relance_avec_un_red_vu_rouge_n_est_pas_recalee(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "_RE_EXIGE_TDD", re.compile("TDD"))
    base = _depot(tmp_path, [ROUGE, VERT])
    assert T._red_non_observe("TDD exige", str(tmp_path), (base,)) is None


def test_deja_verts_sans_aucune_preuve_rouge_reste_recale(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "_RE_EXIGE_TDD", re.compile("TDD"))
    base = _depot(tmp_path, [VERT])
    assert "RED_NON_OBSERVE" in (T._red_non_observe("TDD exige", str(tmp_path), (base,)) or "")
