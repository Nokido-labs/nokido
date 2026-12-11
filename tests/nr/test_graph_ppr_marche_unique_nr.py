"""NR 19/11 : le voisinage d'un module se calcule en UNE marche qui suit les imports dans les deux sens.

Mesure (C:/tmp/laforge_jobs/ppr_ablation_freres_20261119.py, poids choisis sur la moitie ancienne des commits, juges
sur la moitie recente) : deux marches separees (aval, puis amont) sommees = 53,1 % de touche@5 et 71,9 % de bons
voisins dans les 200 premiers ; une marche sur les deux types d'arete = 57,0 % et 84,4 % (NDCG@10 0,349 -> 0,381).
Deux modules FRERES (meme dependance, ou meme importeur) n'etaient joignables par aucune des deux marches.
Refute par la meme mesure : des aretes « freres » explicites n'ajoutent rien (57,0 %), et les sur-ponderer degrade.
Les imports restent diriges et types : chaque voisin dit son sens (aval, amont, ou indirect).
"""
from __future__ import annotations

import pytest

from nokido_agent.app import forge_panorama_builder
from nokido_agent.app.forge_graph_ppr import voisinage_module

GRAPHE = {
    "forge_a": {"forge_x"},            # a importe x
    "forge_b": {"forge_x"},            # b importe x aussi : frere de a par la dependance
    "forge_p": {"forge_a", "forge_c"},  # p importe a et c : c est frere de a par l'importeur
    "forge_c": set(), "forge_x": set(),
    "forge_loin": {"forge_seul"}, "forge_seul": set(),
}


@pytest.fixture(autouse=True)
def _graphe(monkeypatch):
    monkeypatch.setattr(forge_panorama_builder, "scan_forge_modules", lambda include_tools=True: {k: set(v) for k, v in GRAPHE.items()})


# CONTRE-MESURE du meme jour (job_10c6a4fa8418) : sur la moitie tenue a part la marche unique classe moins bien les
# premiers rangs (MRR 0,374 -> 0,350 ; verite forte 0,450 -> 0,304). Elle est donc ETEINTE par defaut ; ces tests
# verrouillent son comportement quand on l'allume, et le defaut.


def test_les_freres_sont_atteints(monkeypatch):
    monkeypatch.setenv("LAFORGE_PPR_MARCHE_UNIQUE", "1")
    r = voisinage_module("forge_a")
    noms = [n["node"] for n in r["top_nodes"]]
    assert {"forge_x", "forge_p"} <= set(noms), "les voisins directs restent"
    assert {"forge_b", "forge_c"} <= set(noms), "les freres (meme dependance, meme importeur) sont joignables"
    assert "forge_loin" not in noms and "forge_seul" not in noms, "une composante sans lien ne remonte pas"


def test_chaque_voisin_dit_son_sens(monkeypatch):
    monkeypatch.setenv("LAFORGE_PPR_MARCHE_UNIQUE", "1")
    sens = {n["node"]: n["sens"] for n in voisinage_module("forge_a")["top_nodes"]}
    assert sens["forge_x"] == "aval"
    assert sens["forge_p"] == "amont"
    assert sens["forge_b"] == "indirect" and sens["forge_c"] == "indirect"


def test_les_directs_passent_avant_les_freres(monkeypatch):
    monkeypatch.setenv("LAFORGE_PPR_MARCHE_UNIQUE", "1")
    noms = [n["node"] for n in voisinage_module("forge_a")["top_nodes"]]
    assert set(noms[:2]) == {"forge_x", "forge_p"}


def test_par_defaut_c_est_l_ancien_calcul(monkeypatch):
    monkeypatch.delenv("LAFORGE_PPR_MARCHE_UNIQUE", raising=False)
    r = voisinage_module("forge_a")
    assert {n["node"] for n in r["top_nodes"]} == {"forge_x", "forge_p"}
    assert r["marche"] == "deux_sens_sommes"
    monkeypatch.setenv("LAFORGE_PPR_MARCHE_UNIQUE", "0")
    assert {n["node"] for n in voisinage_module("forge_a")["top_nodes"]} == {"forge_x", "forge_p"}


def test_un_germe_absent_garde_son_motif(monkeypatch):
    monkeypatch.delenv("LAFORGE_PPR_MARCHE_UNIQUE", raising=False)
    r = voisinage_module("forge_inconnu")
    assert r["top_nodes"] == [] and r.get("motif")
