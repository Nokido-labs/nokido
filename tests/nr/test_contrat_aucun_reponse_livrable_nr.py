# -*- coding: utf-8 -*-
"""NR 21/11 (job_1ff00468 MAMMOUTH, job_bff89374 CODEX, job_3d6cafd7 AGY) : sondes « appelle whoami, reponds en une ligne »
au contrat `[LIVRABLE_CONTRAT] {"livrable": {"type": "aucun", "chemins": []}}` classees [AUCUN EFFET] puis REAFFECTEES.
Un contrat `aucun` EXPLICITE : une reponse non vide qui n'annonce pas d'echec EST le livrable. Point de decision unique
`_classer_aucun_effet`, partage par toutes les voies. Une tache SANS contrat garde le comportement actuel."""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "tools"), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as T  # noqa: E402

CONTRAT = 'Appelle l\'outil hub whoami, reponds en une ligne.\n[LIVRABLE_CONTRAT] {"livrable": {"type": "aucun", "chemins": []}}'
SANS_CONTRAT = "Appelle l'outil hub whoami, reponds en une ligne."
VIDE = "[effet observe] commits produits : 0 (aucun) ; fichiers non commites : 0"
REPONSE = "whoami : agent=MAMMOUTH_HEADLESS, ring 2"


def test_contrat_aucun_reponse_non_vide_est_le_livrable():
    ok, effet = T._classer_aucun_effet(True, VIDE, REPONSE, CONTRAT, None)
    assert ok is True
    assert "[AUCUN EFFET]" not in effet
    assert T._statut_livraison(ok, "%s | %s" % (effet, REPONSE)) == "SUCCESS"


def test_sans_contrat_comportement_actuel():
    ok, effet = T._classer_aucun_effet(True, VIDE, REPONSE, SANS_CONTRAT, None)
    assert ok is False and "[AUCUN EFFET]" in effet


def test_reponse_vide_reste_un_echec():
    ok, effet = T._classer_aucun_effet(True, VIDE, "   ", CONTRAT, None)
    assert ok is False and "[AUCUN EFFET]" in effet


def test_intent_err_ou_need_reste_un_echec():
    for intent in ("ERR_INTERNAL", "NEED_HUMAN_APPROVAL"):
        rendu = '{"intent":"%s"}' % intent
        # le juge pose rendu et ok=False en amont ; le classement ne le releve jamais
        assert T._classer_aucun_effet(False, VIDE, rendu, CONTRAT, intent)[0] is False
        ok, _ = T._classer_aucun_effet(True, VIDE, REPONSE + "\n" + rendu, CONTRAT, None)
        assert ok is False


def test_illisible_n_est_jamais_success():
    effet = VIDE + " ; [ILLISIBLE] contrat livrable aucun : FAIT sans SHA"
    ok, effet2 = T._classer_aucun_effet(True, effet, REPONSE, CONTRAT, None)
    assert "[REPONSE LIVRABLE]" not in effet2
    assert T._statut_livraison(ok, "%s | %s" % (effet2, REPONSE)) != "SUCCESS"


def test_contrat_commit_inchange():
    contrat_commit = SANS_CONTRAT + '\n[LIVRABLE_CONTRAT] {"livrable": {"type": "commit", "chemins": []}}'
    ok, effet = T._classer_aucun_effet(True, VIDE, REPONSE, contrat_commit, None)
    assert ok is False and "[AUCUN EFFET]" in effet


def test_toutes_les_voies_passent_par_le_point_unique():
    src = inspect.getsource(T)
    assert "if ok and not rendu and _aucun_effet(effet, detail)" not in src
    assert src.count("_classer_aucun_effet(ok, effet, detail, desc, rendu)") >= 5
