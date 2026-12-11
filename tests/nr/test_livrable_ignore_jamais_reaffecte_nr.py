"""NR 29/11 : un livrable sous chemin IGNORÉ par git n'est pas une non-livraison — la tâche ne se réaffecte pas.

Payé le 29/11 : D1 (job_1ff5f890, recherche take-home) a livré 6 fichiers sous sandbox/workspace/ (ignoré par git,
sauvegardés par le réconciliateur), mais `_motif_reaffectation_apres` ne lisait que « commits produits : 0 » ->
« NON LIVRE apres delegation (echec sans livraison) » -> réaffectée à ANTIGRAVITY (modèle faible) pour refaire un
travail fait. Récidive du gotcha du 26/11 (génome AGY job_d756ff00). Contrat : des fichiers ignorés RÉELS (hors cache,
journaux, temporaires) valent une livraison existante, qui se RELIT (None) ; seuls des ignorés-déchets laissent la
non-livraison.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_task_executor as T  # noqa: E402

EFFET_D1 = ("[effet observe] commits produits : 0 (af4aa9b80..af4aa9b80) ; fichiers non commites : 0 ; fichiers ignores : 6 "
            "[sandbox/workspace/defi_anthropic/p0s/r1idx/P0S_R1_INDEX.md, sandbox/workspace/defi_anthropic/p0s/r1idx/"
            "mesures_r1idx.json] ; [AUCUN EFFET] 0 commit et aucun pointer_ref verifiable")
EFFET_RIEN = "[effet observe] commits produits : 0 (af4aa9b80..af4aa9b80) ; fichiers non commites : 0"
EFFET_DECHETS = ("[effet observe] commits produits : 0 (a..a) ; fichiers non commites : 0 ; fichiers ignores : 2 "
                 "[tools/__pycache__/x.cpython-312.pyc, logs/run.log]")


def test_livrable_ignore_se_relit_sans_reaffectation():
    assert T._motif_reaffectation_apres(False, EFFET_D1) is None


def test_aucun_fichier_reste_non_livre():
    assert str(T._motif_reaffectation_apres(False, EFFET_RIEN)).startswith("NON LIVRE")


def test_ignores_dechets_restent_non_livre():
    assert str(T._motif_reaffectation_apres(False, EFFET_DECHETS)).startswith("NON LIVRE")


def test_succes_inchange():
    assert T._motif_reaffectation_apres(True, EFFET_D1) is None
