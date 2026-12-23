"""NR 16/12 : un livrable PARTIEL (commits produits) ne compte pas comme echec au coupe-circuit d'un executeur.
Mesure : GPTOSS 11785caa6 (vert, integre 97b8d447e) classe failed « PARTIEL ; cause=INCONNU » et compte au coupe-circuit.
Enquete AGY essai_c84eaf1615314a3f (worktree antigravity_essaic841921, 6e5a9db26..f57f5ed5d) : appelants
_delegate_to_opencode et _delegate_to_mammouth ; garde reprise ici sans le rendu passe a la place de l'intent.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as te


def test_partiel_avec_commits_est_livre():
    assert te._est_partiel_livre(False, "commits produits : 2 (6e5a9db26..f57f5ed5d) ; fichiers non commites : 0") is True


def test_rien_produit_n_est_pas_livre():
    assert te._est_partiel_livre(False, "[RIEN PRODUIT] commits produits : 0 ; fichiers non commites : 0") is False


def test_succes_n_est_pas_un_partiel():
    assert te._est_partiel_livre(True, "commits produits : 1") is False


def _corps(src, fn):
    debut = src.index("def %s(" % fn)
    fin = src.index("\ndef ", debut + 10)
    return src[debut:fin]


def test_les_deux_appelants_du_coupe_circuit_epargnent_le_partiel_livre():
    """Lot C6 : la garde vit desormais dans `_fin_de_voie`, fin commune des voies ; les deux appelants historiques
    y passent (aucun ne compte plus au coupe-circuit par une regle a lui)."""
    src = (ROOT / "tools" / "forge_task_executor.py").read_text(encoding="utf-8", errors="replace")
    assert re.search(r"_compte_au_coupe_circuit\(detail\) and not _est_partiel_livre\(ok, effet\)",
                     _corps(src, "_fin_de_voie"))
    for fn in ("_delegate_to_opencode", "_delegate_to_mammouth"):
        corps = _corps(src, fn)
        assert "_fin_de_voie(task_id, inst," in corps and "enregistrer_echec_executeur(" not in corps, fn
