# -*- coding: utf-8 -*-
"""NR critique externe 06/12 (question 5) : manifeste COMPACT dans la fiche, detail au journal de promotion. La fiche
du canari (wj_85270bf503) ne portait ni modele servi, ni sha du code juge, ni bilan des jurys : illisible sans le
journal. Une ligne, idempotente, posee AVANT le pied de couverture ; valeur absente = ILLISIBLE, jamais devinee."""
from nokido_agent.app import forge_watch_agent as W

# 06/12 (rejeu v22, job_814cb6ea6dc3 : « preuves ILLISIBLE ») : trace["jury"] est le BILAN TEXTE de
# juger_candidat_delegue -- la fixture d'origine inventait un dict que personne n'emet
TRACE = {"ts": "2026-12-06T10:00:00+00:00",
         "jury": "9/10 certifiees par le jury de l'organe, 0 secours, 1 non soutenues",
         "jury_code": {"affirmations": 6, "certifiees": 5, "hors_sujet": 1, "code_head": "0123456789abcdef"},
         "jury_lacunes": {"lacunes": 2, "gardees": 0, "unknown": 2}, "couverture": {"statut": "PARTIAL"}}
TETE = {"modele": "gemini-flash-lite-latest", "job_id": "wj_85270bf503"}


def test_ligne_compacte_et_pointeur_journal():
    l = W.ligne_manifeste(TRACE, TETE)
    for attendu in ("gemini-flash-lite-latest", "@0123456789ab", "preuves 9/10", "code 5/6", "hors sujet 1",
                    "lacunes 0/2", "PARTIAL", "2026-12-06T10:00:00"):
        assert attendu in l, (attendu, l)


def test_valeur_absente_illisible():
    l = W.ligne_manifeste({"ts": "t"}, {})
    assert "modele ILLISIBLE" in l and "preuves ILLISIBLE" in l


def test_idempotent_et_avant_le_pied_de_couverture():
    c = W.corps_avec_manifeste("## DECISION\nvaleur: NOUVEAU\n", TRACE, TETE)
    c = W.corps_avec_manifeste(c, TRACE, TETE)
    assert c.count(W._LIGNE_MANIFESTE) == 1
    c = W.corps_avec_couverture(c, {"etat": "SANS_MATIERE"})
    assert c.index(W._LIGNE_MANIFESTE) < c.index(W._PIED_COUVERTURE)
    c2 = W.corps_avec_couverture(W.corps_avec_manifeste(c, TRACE, TETE), {"etat": "SANS_MATIERE"})
    assert c2.count(W._LIGNE_MANIFESTE) == 1 and c2.count(W._PIED_COUVERTURE) == 1
