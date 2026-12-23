# -*- coding: utf-8 -*-
"""NR -- sous contrat de livrable, zero commit et zero fichier = RIEN_PRODUIT, meme si la reponse pointe un fichier.

Mesure 17/12 (reliquat C10, job_809b4a76) : SUCCESS rendu SANS COMMIT ; le lot n'etait pas fini (job_9fc68f83217f).
Le contrat `tests_verts` designait un test DEJA vert et la reponse pointait ce chemin : `_rien_produit` lachait sur
le pointeur, puis le contrat etait satisfait par l'existant. Un artefact pre-existant ne prouve pas une livraison.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as fte  # noqa: E402

EFFET_VIDE = "[effet observe] commits produits : 0 (3991c52d5..3991c52d5) ; fichiers non commites : 0 ;"
REPONSE = json.dumps({"intent": "OK_DONE", "status_code": "SUCCESS",
                      "pointer_ref": "tests/nr/test_ci_hygiene_c10_nr.py"})


def _desc(contrat):
    return ("LOT X taille: M.\n[LIVRABLE_CONTRAT] " + json.dumps({"livrable": contrat}) + "\nfaire le travail")


def test_contrat_tests_verts_sans_effet_est_rien_produit():
    d = _desc({"type": "tests_verts", "chemins": ["tests/nr/test_ci_hygiene_c10_nr.py"]})
    v = fte._rien_produit(EFFET_VIDE, REPONSE, d)
    assert v and "RIEN_PRODUIT" in v


def test_contrat_commit_ou_fichier_sans_effet_est_rien_produit():
    for t in ("commit", "fichier"):
        v = fte._rien_produit(EFFET_VIDE, REPONSE, _desc({"type": t, "chemins": ["docs/x.md"]}))
        assert v and "RIEN_PRODUIT" in v, t


def test_sans_contrat_le_pointeur_de_fichier_reste_juge_par_les_gardes_d_artefact():
    assert fte._rien_produit(EFFET_VIDE, REPONSE, "tache sans contrat de livrable") is None


def test_contrat_aucun_inchange():
    assert fte._rien_produit(EFFET_VIDE, REPONSE, _desc({"type": "aucun"})) is None


def test_avec_un_commit_jamais_rien_produit():
    effet = "[effet observe] commits produits : 1 (a..b) ; fichiers non commites : 0 ;"
    d = _desc({"type": "tests_verts", "chemins": ["tests/nr/t.py"]})
    assert fte._rien_produit(effet, REPONSE, d) is None
