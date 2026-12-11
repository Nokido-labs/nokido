"""NR : un verdict OWNER applique par l'outil de cloture ecrit un marqueur LU par le decompte.

Vecu 13/11 : sous le mandat owner (option recommandee retenue), `prefixe` ecrivait `[OWNER 2026-11-13 : ...]`,
marqueur inconnu de `forge_ssot_maintainer.etat_roadmap_fin` -> 4 items PARTIEL devenus SANS_MARQUEUR.
Regle : mandat applique = decision prise, travail non prouve -> etat CONSERVE (PARTIEL reste PARTIEL, sinon
OUVERT) ; OWNER sans option recommandee = `[DECISION OWNER ...]` (decision a prendre). Purs.
"""
import json
import os
import sys

import pytest

_RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _d in (os.path.join(_RACINE, "tools"), os.path.join(_RACINE, "app")):
    if _d not in sys.path:
        sys.path.insert(0, _d)

outil = pytest.importorskip("forge_roadmap_verif_appliquer", reason="outil non importable")
ssot = pytest.importorskip("forge_ssot_maintainer", reason="decompte non importable")
keeper = pytest.importorskip("forge_roadmap_keeper", reason="arbre non importable")


def _appliquer(valeur, item):
    brut = item.get("verdict")
    d = outil.normaliser(item, lambda p: False, lambda p: False)
    v = outil.etat_conserve(valeur, d["verdict"], brut, sans_preuve=bool(d.get("sans_preuve")),
                            mandat=bool(d.get("mandat_owner")))
    return outil.nouvelle_valeur(valeur, outil.prefixe(v, [], d["reste"], "2026-11-13", "src"))


@pytest.mark.parametrize("valeur, attendu", [
    ("[PARTIEL 2026-10-20 : reste x] item", "PARTIEL"),
    ("[OUVERT 2026-10-20] item", "OUVERT"),
    ('{"etat": "OUVERT", "titre": "t"}', "OUVERT"),
    ('{"etat": "PARTIEL", "titre": "t"}', "PARTIEL"),
])
def test_mandat_owner_conserve_l_etat(valeur, attendu):
    nouvelle = _appliquer(valeur, {"cle": "k", "verdict": "OWNER", "recommande": "option A"})
    assert ssot.etat_roadmap_fin(nouvelle) == attendu, nouvelle
    assert "option recommandee retenue" in nouvelle


def test_owner_sans_recommande_reste_une_decision():
    nouvelle = _appliquer("[PARTIEL 2026-10-20] item", {"cle": "k", "verdict": "OWNER"})
    assert ssot.etat_roadmap_fin(nouvelle) == "DECISION", nouvelle


@pytest.mark.parametrize("valeur", ["[PARTIEL 2026-10-20] item", '{"etat": "OUVERT", "titre": "t"}'])
@pytest.mark.parametrize("item", [{"cle": "k", "verdict": "OWNER", "recommande": "A"},
                                  {"cle": "k", "verdict": "OWNER"}])
def test_aucun_verdict_owner_ne_sort_sans_marqueur_pour_les_deux_lecteurs(valeur, item):
    # Vecu 13/11 : JSON `etat: "DECISION"` lu DECISION par le SSoT mais SANS_MARQUEUR par l'arbre.
    nouvelle = _appliquer(valeur, item)
    assert ssot.etat_roadmap_fin(nouvelle) != "SANS_MARQUEUR", nouvelle
    assert _lecteur_arbre(nouvelle) != "SANS_MARQUEUR", nouvelle


def _lecteur_arbre(valeur):
    """Lecture de `forge_roadmap_keeper.arbre` : `etat` d'un JSON s'il est un etat de l'arbre, sinon le marqueur."""
    try:
        etat = json.loads(valeur).get("etat")
    except (ValueError, AttributeError):
        etat = None
    return etat if etat in keeper._ETATS_ARBRE else keeper._etat_arbre(valeur)
