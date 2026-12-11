# -*- coding: utf-8 -*-
"""NR critique externe 06/12 (question 2) : statut GLOBAL de couverture, par liste blanche.
COMPLETE = la ligne de tri du brouillon PROUVE 0 fragment ecarte au budget ET tout est montre en entier au modele ;
SAMPLED = tout le retenu montre, mais le tri a ecarte de la matiere ; PARTIAL = fragment tronque ou non montre ;
ILLISIBLE = rien ne permet de savoir si la selection a ecarte (UNKNOWN != NO)."""
from nokido_agent.app import forge_watch_agent as W

TRI = ("\n_tri deterministe : 3 fragment(s) avec prose, 0 doublon(s) ecarte(s), 2 retenu(s) de 1/1 source(s), "
       "%d ecarte(s) au budget 9000 car._\n")
MAT = ("# Brouillon pipeline B -- theme\nveille wj_ab12cd34ef\n## 0. MATIERE\n"
       "[E1 0123abcd https://a.org] alpha alpha\n[E2 0123abce https://a.org] beta beta\n")


def test_complete_si_rien_ecarte_et_tout_vu():
    c = W.couverture_matiere(MAT + TRI % 0, "x (preuve: E1)")
    assert c["statut"] == "COMPLETE", c


def test_sampled_si_le_tri_a_ecarte():
    c = W.couverture_matiere(MAT + TRI % 2, "x (preuve: E1)")
    assert c["statut"] == "SAMPLED" and c["ecartes_tri"] == 2, c


def test_partial_si_fragment_non_montre(monkeypatch):
    monkeypatch.setattr(W, "_CAP_BROUILLON_PROMPT", 20)
    c = W.couverture_matiere(MAT + "[E3 0123abcf https://b.org] " + "g" * 200 + "\n" + TRI % 0, "x (preuve: E1)")
    assert c["statut"] == "PARTIAL", c


def test_illisible_sans_ligne_de_tri():
    c = W.couverture_matiere(MAT, "x (preuve: E1)")
    assert c["statut"] == "ILLISIBLE", c


def test_pied_de_fiche_porte_le_statut():
    c = W.couverture_matiere(MAT + TRI % 2, "x (preuve: E1)")
    assert "SAMPLED" in W.corps_avec_couverture("corps", c)
