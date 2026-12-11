"""NR 20/11 : le contexte allege servi aux delegues autorise le shell DU HUB (git sans push, tests) et n'interdit que le
shell NATIF. Avant : « aucune commande shell » etait lu comme « aucun shell du tout » -> AGY refusait git et tests
(job_c4d8c55c, job_67ef1937, 4 livraisons sans NR execute). Owner 20/11 : « il doit agir comme toi de facon gouvernee
via Nokido (et toutes les autres surfaces) ».
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for p in (RACINE / "tools", RACINE / "app", RACINE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_task_executor as T  # noqa: E402


def test_le_shell_interdit_est_le_shell_natif_pas_celui_du_hub():
    txt = T._CONTEXTE_ALLEGE
    assert "aucune commande shell NATIVE" in txt
    assert "outil `run` du hub" in txt
    assert "git (jamais push)" in txt


def test_run_job_des_nr_a_la_forme_exacte():
    txt = T._CONTEXTE_ALLEGE
    assert "tools/forge_nr_worktree.py" in txt
    assert "script_args est UNE chaine" in txt
