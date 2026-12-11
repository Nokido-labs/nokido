"""NR (19/11) : la voie « prose » du jugement de pointer_ref (5ee726ce3) n'invente pas de fichier et ne perd pas les commits.

(1) un nombre decimal dans la prose (« rejeu exact a 0.6 ») n'est pas un nom de fichier : l'extension commence par une lettre ;
(2) « commit <sha> » contient une espace mais n'est PAS de la prose : un commit declare inexistant reste signale.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as te  # noqa: E402


def test_nombre_decimal_n_est_pas_un_fichier(tmp_path):
    assert te._ref_declare_absent("rejeu exact a 0.6 et score 2.1", str(tmp_path)) is None
    assert te._tokens_chemin("rejeu exact a 0.6") == []


def test_fichier_cite_dans_la_prose_reste_juge(tmp_path):
    assert te._ref_declare_absent("voir app/absent.py pour le detail", str(tmp_path)) == \
        "fichier declare absent : app/absent.py"


def test_fichier_diese_symbole_designe_le_fichier(tmp_path):
    # 19/11 (job_18c64852) : « tools/x.py#_piliers_on_demand » etait cherche comme un nom de fichier.
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "x.py").write_text("", encoding="utf-8")
    assert te._ref_declare_absent("tools/x.py#_piliers_on_demand", str(tmp_path)) is None


def test_commit_inexistant_reste_signale(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=str(tmp_path), check=True, capture_output=True)
    motif = te._ref_declare_absent("commit deadbeefdeadbeef", str(tmp_path))
    assert motif and motif.startswith("commit declare introuvable")
    assert any(m.startswith("commit ") for m in te._morceaux_ref("commit deadbeefdeadbeef"))
