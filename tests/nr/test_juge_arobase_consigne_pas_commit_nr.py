"""23/11 (job_ebde0163, job_aeb482e9, job_69b158b5) : trois livraisons REELLES (2 et 1 commits produits) jugees FAILED
-- « [artefact ABSENT] commit declare introuvable : @ebde01635688 / @4f22f848c64b ». Le juge prenait tout morceau de
pointer_ref finissant par « @<hex> » pour un commit declare ; les delegues y citaient l'EMPREINTE de leur consigne par
pointeur (`consigne:<nom>.md@<sha12>`, regle 20/11) ou un fragment de leur id de tache. Un « @<hex> » NU ou
« <nom>.md@<sha12> » (sans dossier) n'est pas un commit declare ; « chemin/fichier@<sha> » le reste."""
# pylint: disable=wrong-import-position,import-error
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as T  # noqa: E402


def _depot(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    return str(tmp_path)


def test_arobase_nu_n_est_pas_un_commit_declare(tmp_path):
    assert T._ref_declare_absent("@4f22f848c64b", _depot(tmp_path)) is None


def test_empreinte_de_consigne_n_est_pas_un_commit_declare(tmp_path):
    w = _depot(tmp_path)
    assert T._ref_declare_absent("pipelines_incontournables_20261123.md@4f22f848c64b", w) is None


def test_fichier_a_un_commit_inexistant_reste_juge(tmp_path):
    motif = T._ref_declare_absent("tools/forge_x.py@deadbeefcafe", _depot(tmp_path))
    assert motif and "commit declare introuvable" in motif, motif
