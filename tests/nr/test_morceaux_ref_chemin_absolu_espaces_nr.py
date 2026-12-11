"""22/11 (job_9879972b, L3 roadmap v2) : tache marquee FAILED alors que 2 commits etaient produits -- « [artefact ABSENT]
fichier declare absent : %USERPROFILE%\\Script ». Le pointer_ref etait de la PROSE contenant un chemin absolu a
espaces (« Script python IA ») : `_morceaux_ref` decoupait le morceau a l'espace. La garde du 19/11 ne couvrait que le
morceau qui COMMENCE par le chemin. Un chemin absolu cite DANS une phrase garde son entier."""
# pylint: disable=wrong-import-position,import-error
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as T  # noqa: E402


def test_chemin_absolu_a_espaces_dans_la_prose_reste_entier(tmp_path):
    dossier = tmp_path / "Script python IA" / "Nokido"
    dossier.mkdir(parents=True)
    f = dossier / "rapport.md"
    f.write_text("x", encoding="utf-8")
    ref = "livrable ecrit dans %s puis verifie" % f
    morceaux = T._morceaux_ref(ref)
    assert str(f) in morceaux, morceaux
    assert not any(m.endswith("Script") for m in morceaux), morceaux


def test_chemin_relatif_dans_la_prose_inchange():
    assert "sandbox/rapports/x.md" in T._morceaux_ref("rapport ecrit : sandbox/rapports/x.md (fini)")
