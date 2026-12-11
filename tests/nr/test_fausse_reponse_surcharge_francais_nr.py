"""NR 29/11 (H1 job_09b0d12e failed a tort) : le mot francais « surcharge » (override) n'est pas une panne fournisseur.

AGY a rendu H1 (9 fichiers, contrat respecte) avec « ... avec surcharge optionnelle par variable d'environnement » :
le motif nu `surcharg` de _RE_FAUSSE_REPONSE l'a lu comme « provider overloaded » -> RIEN_PRODUIT, puis la relecture
dependante est tombee en DEPENDANCE_ECHOUEE. Une vraie surcharge du fournisseur reste detectee.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_task_executor as T  # noqa: E402

PROSE_H1 = ("Les chemins codés en dur des quatre scripts Python (`h1_*.py`) ont été remplacés par des résolutions "
            "relatives au dépôt avec surcharge optionnelle par variable d'environnement.")


def test_surcharge_au_sens_override_n_est_pas_une_fausse_reponse():
    assert not T._RE_FAUSSE_REPONSE.search(PROSE_H1)
    assert not T._RE_FAUSSE_REPONSE.search("la méthode surchargée __eq__ et la surcharge d'opérateur")


def test_vraie_surcharge_fournisseur_reste_detectee():
    for txt in ("provider overloaded", "Le fournisseur est surchargé, réessayez", "serveur surchargé",
                "modèle surchargé (503)", "surcharge du fournisseur", "JSON-RPC error -32603", "<think>x</think>",
                "Internal error"):
        assert T._RE_FAUSSE_REPONSE.search(txt), txt


def test_contrat_fichier_produit_avec_prose_override_respecte(tmp_path):
    effet = ("[effet observe] commits produits : 0 (a..a) ; fichiers non commites : 0 ; fichiers ignores : 1 "
             "[sandbox/workspace/h1/H1.md]")
    contrat = {"type": "fichier", "chemins": ["sandbox/workspace/h1/H1.md"]}
    assert T._verdict_contrat(contrat, PROSE_H1, str(tmp_path), effet) is None
