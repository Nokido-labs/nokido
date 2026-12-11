"""NR : invariants mathematiques du PPR canonique (app/forge_graph_ppr.py).

Audit du 2026-11-19 (verifie dans le code) : `ppr` perdait la masse envoyee vers un voisin absent des cles du graphe
(`if nb in new_scores`) puis renormalisait -- classement plausible, calcul faux ; une graine absente rendait `{}`, que
rien ne distingue de « aucun voisin » ; `alpha` voulait dire PROPAGATION ici et TELEPORTATION dans forge_graph_rag.
Decision owner 19/11 : un seul PPR fiable d'abord, invariants prouves avant toute optimisation du classement.
Contrat : `ppr_multi(graph, graines, propagation_probability=... | restart_probability=..., max_iter, tol)` rend
{etat, motif, scores, iterations, converge, delta, masse, noeuds_implicites} ; `ppr(graph, seed, alpha)` reste, corrige.
"""
from __future__ import annotations

import pytest

from nokido_agent.app.forge_graph_ppr import classer, ppr, ppr_multi

TOL = 1e-9


def test_la_masse_vaut_un_avec_un_noeud_pendant():
    g = {"a": ["b", "c"], "b": ["c"], "c": []}
    r = ppr_multi(g, "a")
    assert r["etat"] == "OK"
    assert abs(sum(r["scores"].values()) - 1.0) < TOL
    assert abs(r["masse"] - 1.0) < TOL


def test_un_voisin_absent_des_cles_ne_fait_pas_fuir_la_masse():
    g = {"a": ["b", "fantome"], "b": ["a"]}
    r = ppr_multi(g, "a")
    assert r["noeuds_implicites"] == 1
    assert r["scores"].get("fantome", 0.0) > 0.0, "le voisin existe : il recoit sa part, il n'est pas efface"
    assert abs(sum(r["scores"].values()) - 1.0) < TOL
    # l'ancienne entree est corrigee aussi : plus de masse perdue puis renormalisee
    anciens = ppr(g, "a")
    assert anciens.get("fantome", 0.0) > 0.0
    assert abs(sum(anciens.values()) - 1.0) < TOL


def test_une_graine_absente_rend_unknown_pas_une_liste_vide():
    r = ppr_multi({"a": ["b"], "b": []}, "inconnue")
    assert r["etat"] == "UNKNOWN"
    assert r["scores"] == {}
    assert "inconnue" in r["motif"]


def test_des_graines_partiellement_absentes_se_disent():
    r = ppr_multi({"a": ["b"], "b": []}, {"a": 1.0, "inconnue": 1.0})
    assert r["etat"] == "PARTIAL"
    assert "inconnue" in r["motif"]
    assert abs(sum(r["scores"].values()) - 1.0) < TOL


def test_une_graine_isolee_garde_toute_la_masse():
    r = ppr_multi({"a": [], "b": ["a"]}, "a")
    assert r["etat"] == "OK"
    assert abs(r["scores"]["a"] - 1.0) < TOL


def test_les_deux_noms_du_parametre_sont_equivalents_et_exclusifs():
    g = {"a": ["b"], "b": ["c"], "c": ["a"]}
    p = ppr_multi(g, "a", propagation_probability=0.7)["scores"]
    q = ppr_multi(g, "a", restart_probability=0.3)["scores"]
    assert all(abs(p[n] - q[n]) < TOL for n in g)
    with pytest.raises(ValueError):
        ppr_multi(g, "a", propagation_probability=0.7, restart_probability=0.7)
    for mauvais in (0.0, 1.0, -0.1, 1.5):
        with pytest.raises(ValueError):
            ppr_multi(g, "a", propagation_probability=mauvais)


def test_plus_de_retour_concentre_la_masse_sur_la_graine():
    g = {"a": ["b"], "b": ["c"], "c": ["a"]}
    loin = ppr_multi(g, "a", restart_probability=0.1)["scores"]["a"]
    pres = ppr_multi(g, "a", restart_probability=0.9)["scores"]["a"]
    assert pres > loin


def test_plusieurs_graines_la_personnalisation_est_normalisee():
    # deux composantes disjointes : la masse de chacune vaut exactement le poids normalise de sa graine
    g = {"a": ["b"], "b": ["a"], "x": ["y"], "y": ["x"]}
    r = ppr_multi(g, {"a": 3.0, "x": 1.0})
    s = r["scores"]
    assert abs((s["a"] + s["b"]) - 0.75) < 1e-6
    assert abs((s["x"] + s["y"]) - 0.25) < 1e-6
    with pytest.raises(ValueError):
        ppr_multi(g, {"a": -1.0, "x": 2.0})


def test_les_poids_d_arete_pesent():
    g = {"a": {"lourd": 9.0, "leger": 1.0}, "lourd": {}, "leger": {}}
    s = ppr_multi(g, "a")["scores"]
    assert s["lourd"] > s["leger"] > 0.0
    with pytest.raises(ValueError):
        ppr_multi({"a": {"b": -2.0}, "b": {}}, "a")


def test_le_sens_des_aretes_est_respecte():
    s = ppr_multi({"a": ["b"], "b": []}, "b")["scores"]
    assert s.get("a", 0.0) == 0.0, "b ne pointe pas vers a : aucune masse ne remonte"


def test_la_convergence_se_mesure_et_se_dit():
    g = {"a": ["b"], "b": ["c"], "c": ["a"]}
    r = ppr_multi(g, "a", max_iter=500, tol=1e-12)
    assert r["converge"] is True and r["iterations"] < 500 and r["delta"] < 1e-12
    court = ppr_multi(g, "a", max_iter=1, tol=1e-12)
    assert court["converge"] is False and court["iterations"] == 1
    assert abs(sum(court["scores"].values()) - 1.0) < TOL, "la masse est conservee a CHAQUE iteration"


def test_le_resultat_ne_depend_pas_de_l_ordre_d_insertion():
    g1 = {"a": ["b", "c"], "b": ["a"], "c": ["a"]}
    g2 = {"c": ["a"], "b": ["a"], "a": ["c", "b"]}
    s1, s2 = ppr_multi(g1, "a")["scores"], ppr_multi(g2, "a")["scores"]
    assert all(abs(s1[n] - s2[n]) < TOL for n in g1)
    assert abs(s1["b"] - s1["c"]) < TOL
    # egalite de score : le depart se fait par le nom, jamais par l'ordre du dictionnaire
    assert classer(s1, 3, sauf=("a",)) == classer(s2, 3, sauf=("a",)) == ["b", "c"]


def test_l_ancienne_entree_garde_sa_convention():
    # `ppr(graph, seed, alpha)` : alpha = PROPAGATION (historique), graine absente = {} (consommateurs existants)
    g = {"a": ["b"], "b": ["c"], "c": ["a"]}
    anciens = ppr(g, "a", alpha=0.7)
    neufs = ppr_multi(g, "a", propagation_probability=0.7)["scores"]
    assert all(abs(anciens[n] - neufs[n]) < 1e-6 for n in g)
    assert ppr(g, "inconnue") == {}
