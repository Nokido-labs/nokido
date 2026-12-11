"""NR 19/11 : le contexte allege d'un worktree de tache ne contredit plus la consigne de l'executeur.

Mesure (tache Codex job_8a065d27, 40 826 jetons, 0 fichier) : le texte minimal pose dans le worktree disait « aucune
commande shell ; agir par les outils du hub », la consigne Codex disait « ecris NATIVEMENT, n'appelle PAS governed_edit ».
Codex a rendu ERR_INTERNAL : « je n'ai pas trouve d'outil d'edition qui respecte ces deux consignes a la fois ».
Au 3e essai (job_c59438fb) il a rendu la main pendant que son job de tests tournait encore : l'attente du verdict
n'etait dite nulle part.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import forge_task_executor as fte  # noqa: E402


def test_l_ecriture_native_n_est_pas_interdite_par_le_contexte_allege():
    texte = fte._CONTEXTE_ALLEGE
    assert "ecriture native" in texte, "le contexte allege doit dire que l'ecriture native du worktree est permise"
    assert "agir par les outils du hub" not in texte, "formule qui interdisait toute ecriture hors hub"
    assert "aucune commande shell" in texte, "l'interdit du shell reste"


def test_le_verdict_des_tests_s_attend():
    texte = fte._CONTEXTE_ALLEGE
    assert "forge_nr_worktree.py" in texte
    assert "job_status" in texte, "dire d'attendre le verdict du job de tests avant de rendre la main"


def test_la_consigne_codex_et_le_contexte_allege_disent_la_meme_chose():
    assert "NATIVEMENT" in fte._CONSIGNE_WORKTREE_CODEX
    assert "consigne de l'executeur fait foi" in fte._CONTEXTE_ALLEGE
