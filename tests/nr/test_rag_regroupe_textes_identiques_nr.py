"""NR : la restitution du RAG fond les textes IDENTIQUES en un seul resultat, qui garde la trace de ses copies.

Mesure du 2026-11-19 (jobs job_1d63995242a8 et job_95d64f8e939a) : 23,1 % des places du top 10 lexical etaient un
texte deja rendu plus haut (44,8 % dans sdk_gitingest, 24,2 % dans reference). Ce ne sont pas des re-ingestions : le
MEME texte est range sous des sources differentes (une page de docset repetee sous 69 a 95 symboles, le meme fichier
dans des forks). Un fragment distinct qui porte la phrase cherchee etait noye au-dela des 200 rendus.
Choix owner 19/11 : regrouper a la restitution, sans ecrire dans la base.
"""
from nokido_agent.app.forge_rag_qualify import regrouper_textes_identiques


def _chunks():
    return [
        {"id": "a", "text": "Page  commune du docset\nGo simd", "source": "docset:Go#simd.Abs"},
        {"id": "b", "text": "page commune du docset go simd", "source": "docset:Go#simd.Add"},
        {"id": "c", "text": "Un texte propre a ce fragment", "source": "docset:Go#simd.Unique"},
        {"id": "d", "text": "Page commune du docset Go simd ", "source": "docset:Go#simd.Sub"},
        {"id": "e", "text": "", "source": "vide:1"},
        {"id": "f", "text": "", "source": "vide:2"},
    ]


def test_les_copies_sont_fondues_dans_le_mieux_classe():
    cands = [(0, 0.9), (1, 0.8), (2, 0.7), (3, 0.6)]
    uniques, copies = regrouper_textes_identiques(cands, _chunks())
    assert uniques == [(0, 0.9), (2, 0.7)], "le premier de chaque texte reste, a son score, dans l'ordre"
    assert copies == {0: [1, 3]}, "les copies fondues restent tracables par leur indice"


def test_un_texte_distinct_n_est_jamais_fondu():
    cands = [(2, 0.9), (0, 0.5)]
    uniques, copies = regrouper_textes_identiques(cands, _chunks())
    assert uniques == cands
    assert copies == {}


def test_les_textes_vides_ne_se_fondent_pas_entre_eux():
    # Deux fragments sans texte ne sont pas « le meme document » : rien ne prouve leur identite.
    cands = [(4, 0.9), (5, 0.8)]
    uniques, copies = regrouper_textes_identiques(cands, _chunks())
    assert uniques == cands
    assert copies == {}


def test_un_indice_hors_bornes_est_garde_tel_quel():
    cands = [(99, 0.9), (0, 0.8)]
    uniques, copies = regrouper_textes_identiques(cands, _chunks())
    assert uniques == cands
    assert copies == {}


def test_l_interrupteur_se_lit_a_chaque_appel(monkeypatch):
    cands = [(0, 0.9), (1, 0.8)]
    monkeypatch.setenv("LAFORGE_RAG_REGROUPER_IDENTIQUES", "0")
    assert regrouper_textes_identiques(cands, _chunks()) == (cands, {})
    monkeypatch.setenv("LAFORGE_RAG_REGROUPER_IDENTIQUES", "1")
    assert regrouper_textes_identiques(cands, _chunks()) == ([(0, 0.9)], {0: [1]})


def test_la_recherche_passe_par_le_regroupement():
    # Chemin reel : `RAGEngine.search` doit appeler la fonction, sinon elle n'est qu'un mecanisme non cable.
    import inspect

    from nokido_agent.app import forge_rag_engine

    source = inspect.getsource(forge_rag_engine.RAGEngine.search)
    assert "regrouper_textes_identiques" in source
    assert '"copies"' in source and '"autres_sources"' in source
