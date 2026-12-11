# -*- coding: utf-8 -*-
"""NR : la sante d'un modele AGY se prouve par l'EFFET (commits, sans erreur de quota), pas par l'acceptation.

Diagnostic du 22/11 (owner : « elucide le blocage des assignations AGY ») : les taches taille L restaient `pending`
sans fin (job_77dbd901 : 12 cycles, « aucune preuve recente (< 6 h) que gemini-4-hydrogen-high est sain »).
Registre : HYDROGEN-HIGH ok il y a 21,5 h, HYDROGEN-LOW 14,1 h. Pourtant le gain 4 (taille M, hydrogen-low) avait
LIVRE 3 commits a 14 h 36 -- marque `failed` par [CONTEXTE_NON_SERVI], donc `_noter_succes_agy` jamais appele
(`if ok and ...`). Un garde de livraison en aval empechait toute preuve de sante : cercle vicieux.
Constitution : TRANSPORT != APPLICATIF != CAPACITE -- un refus de livraison ne dit rien de la sante du modele.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as te  # noqa: E402


def test_commits_produits_prouvent_la_sante_meme_livraison_refusee():
    effet = "[effet observe] commits produits : 3 (1e28fc93a..7c3b91344) ; fichiers non commites : 0 ; [CONTEXTE_NON_SERVI]"
    assert te._preuve_sante_agy(False, effet, "rendu normal") is True


def test_zero_commit_ne_prouve_rien():
    effet = "[effet observe] commits produits : 0 ; fichiers non commites : 0"
    assert te._preuve_sante_agy(False, effet, "rendu") is False


def test_effet_illisible_ne_prouve_rien():
    assert te._preuve_sante_agy(False, "", "") is False


def test_quota_epuise_jamais_une_preuve(monkeypatch):
    monkeypatch.setattr(te, "_est_quota_epuise", lambda d: True)
    effet = "[effet observe] commits produits : 2 ; fichiers non commites : 0"
    assert te._preuve_sante_agy(True, effet, "quota") is False


def test_livraison_acceptee_reste_une_preuve(monkeypatch):
    monkeypatch.setattr(te, "_est_quota_epuise", lambda d: False)
    assert te._preuve_sante_agy(True, "[effet observe] commits produits : 0", "avis ecrit") is True
