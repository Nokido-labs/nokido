"""NR : l'outil d'application des verifications de roadmap comprend le tri delegue du 13/11.

`normaliser` ramene les champs du tri (cle, CLOS_PROUVE / SANS_OBJET / RESTE_REEL, preuve_sha, preuve_test,
reste_exact, recommande) au format historique {key, verdict, preuves, reste}. Regle figee : une cloture annoncee
exige un sha ancetre d'alpha ET un fichier tests/...py present (preuves TYPEES) ; une seule preuve laisse l'item
PARTIEL, aucune le laisse a verifier (VERIF_A_FAIRE). Purs : verificateurs injectes.
"""
import os
import sys

import pytest

_TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

outil = pytest.importorskip("forge_roadmap_verif_appliquer", reason="outil non importable")

VRAIS_SHA = {"abc1234"}
VRAIS_TESTS = {"tests/nr/test_x_nr.py"}


def _verif_sha(p):
    return str(p) in VRAIS_SHA


def _verif_test(p):
    return str(p) in VRAIS_TESTS


def test_cloture_a_double_preuve_devient_fait():
    d = outil.normaliser({"cle": "k1", "verdict": "clos_prouve", "preuve_sha": "abc1234",
                          "preuve_test": "tests/nr/test_x_nr.py"}, _verif_sha, _verif_test)
    assert d["key"] == "k1" and d["verdict"] == "FAIT"
    assert d["preuves"] == ["abc1234", "tests/nr/test_x_nr.py"]
    assert outil.prefixe(d["verdict"], d["preuves"], d["reste"], "2026-11-13", "src").startswith("[CLOS 2026-11-13")


@pytest.mark.parametrize("item", [
    {"cle": "k", "verdict": "CLOS_PROUVE", "preuve_sha": "abc1234"},
    {"cle": "k", "verdict": "CLOS_PROUVE", "preuve_test": "tests/nr/test_x_nr.py"},
    {"cle": "k", "verdict": "CLOS_PROUVE", "preuve_sha": "fffffff", "preuve_test": "tests/nr/test_x_nr.py"},
    {"cle": "k", "verdict": "CLOS_PROUVE", "preuve_sha": "abc1234", "preuve_test": "tests/nr/absent_nr.py"},
    # revue du 13/11 : deux chemins sans aucun sha, ou un sha cite comme test, ne prouvent qu'une moitie
    {"cle": "k", "verdict": "CLOS_PROUVE", "preuve_sha": "tests/nr/test_x_nr.py", "preuve_test": "tests/nr/test_x_nr.py"},
    {"cle": "k", "verdict": "CLOS_PROUVE", "preuve_sha": "abc1234", "preuve_test": "abc1234"},
])
def test_cloture_sans_double_preuve_reste_partielle(item):
    d = outil.normaliser(item, _verif_sha, _verif_test)
    assert d["verdict"] == "PARTIEL"
    assert "sans double preuve" in d["reste"]
    assert not outil.prefixe(d["verdict"], [], d["reste"], "2026-11-13", "src").startswith("[CLOS")


def test_sans_objet_devient_perime_et_exige_un_pointeur():
    d = outil.normaliser({"cle": "k", "verdict": "SANS_OBJET", "remplace_par": "autre_cle"}, _verif_sha, _verif_test)
    assert d["verdict"] == "PERIME" and d["preuves"] == ["autre_cle"]
    assert outil.prefixe("PERIME", [], "", "2026-11-13", "src").startswith("[VERIF_A_FAIRE"), \
        "un PERIME sans preuve verifiee ne clot rien"


def test_reste_reel_porte_le_reste_et_le_premier_geste():
    d = outil.normaliser({"cle": "k", "verdict": "RESTE_REEL", "reste_exact": "ecrire f()",
                          "premier_geste": "lire g()"}, _verif_sha, _verif_test)
    assert d["verdict"] == "PARTIEL"
    assert "ecrire f()" in d["reste"] and "premier geste : lire g()" in d["reste"]


def test_decision_owner_consigne_l_option_recommandee():
    d = outil.normaliser({"cle": "k", "verdict": "OWNER", "recommande": "option B", "reste_exact": "appliquer B"}, _verif_sha, _verif_test)
    # Mandat applique : etat conserve (PARTIEL ici, resolu par etat_conserve) ; `[OWNER ...]` sortait SANS_MARQUEUR.
    assert d["verdict"] == "PARTIEL" and d["mandat_owner"] is True
    assert "option recommandee retenue (mandat owner 2026-11-13) : option B" in d["reste"]


@pytest.mark.parametrize("valeur, brut, verdict, attendu", [
    ("[OUVERT 2026-10-21 ; reste = tout] Atlas", "RESTE_REEL", "PARTIEL", "OUVERT"),
    ("  [ouvert 2026-10-21] Atlas", "reste_reel", "PARTIEL", "OUVERT"),
    ("[PARTIEL 2026-10-21 ; reste = x] Atlas", "RESTE_REEL", "PARTIEL", "PARTIEL"),
    ("[OUVERT 2026-10-21] Atlas", "CLOS_PROUVE", "FAIT", "FAIT"),
    ("[OUVERT 2026-10-21] Atlas", "PARTIEL", "PARTIEL", "PARTIEL"),
    (None, "RESTE_REEL", "PARTIEL", "PARTIEL"),
    ('{"intent": "ROADMAP_ITEM", "etat": "OUVERT", "titre": "Atlas"}', "RESTE_REEL", "PARTIEL", "OUVERT"),
    ('{"intent": "ROADMAP_ITEM", "etat": "PARTIEL", "titre": "Atlas"}', "RESTE_REEL", "PARTIEL", "PARTIEL"),
])
def test_un_reste_reel_ne_fait_pas_fondre_les_ouverts(valeur, brut, verdict, attendu):
    assert outil.etat_conserve(valeur, verdict, brut) == attendu


def test_cloture_sans_aucune_preuve_garde_un_item_ouvert():
    # Revue du 13/11 (contradicteur, job_4f9453204fba) : zero preuve ne doit pas faire quitter les OUVERTS.
    # VERIF_A_FAIRE, essaye d'abord, est lu SANS_MARQUEUR par le decompte : il les faisait fondre aussi.
    for item in ({"cle": "k", "verdict": "CLOS_PROUVE", "preuve_sha": "0123abc", "preuve_test": "tests/nr/absent_nr.py"},
                 {"cle": "k", "verdict": "CLOS_PROUVE"}):
        d = outil.normaliser(item, _verif_sha, _verif_test)
        assert d["verdict"] == "PARTIEL" and d.get("sans_preuve") is True
        assert "aucune preuve verifiee" in d["reste"]
        assert outil.etat_conserve("[OUVERT] faire la chose", d["verdict"], "CLOS_PROUVE", sans_preuve=True) == "OUVERT"
        assert outil.etat_conserve('{"etat": "OUVERT", "titre": "x"}', d["verdict"], "CLOS_PROUVE",
                                   sans_preuve=True) == "OUVERT"
    # Temoin : une seule preuve verifiee, c'est un PARTIEL (une moitie est prouvee).
    d = outil.normaliser({"cle": "k", "verdict": "CLOS_PROUVE", "preuve_sha": "abc1234"}, _verif_sha, _verif_test)
    assert d["verdict"] == "PARTIEL" and not d.get("sans_preuve")
    assert outil.etat_conserve("[OUVERT] x", d["verdict"], "CLOS_PROUVE", sans_preuve=False) == "PARTIEL"


@pytest.mark.parametrize("texte, attendu", [
    ("abc1234", ["abc1234"]),
    ("commit 0123456789abcdef0123456789abcdef01234567 fin", ["0123456789abcdef0123456789abcdef01234567"]),
    ("abc123", []),
    ("tests/nr/test_x_nr.py", []),
])
def test_un_sha_complet_est_reconnu(texte, attendu):
    assert outil._jetons_sha(texte) == attendu


def test_format_historique_inchange():
    d = outil.normaliser({"key": "k", "verdict": "FAIT", "preuves": ["abc1234"], "reste": "r"}, _verif_sha, _verif_test)
    assert d == {"key": "k", "verdict": "FAIT", "preuves": ["abc1234"], "reste": "r"}
