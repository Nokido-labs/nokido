"""NR du compteur unique des matrices de conformite (tools/forge_conformite_decompte.py).

Positif : statuts reconnus (PASS, FAIL, PARTIEL, UNKNOWN, SATISFAIT / NON SATISFAIT, OUI / NON) comptes par matrice,
derniere occurrence d'un identifiant l'emporte.
Negatif : une ligne d'exigence SANS statut reconnu n'est JAMAIS ecartee en silence (ILLISIBLE, ligne citee) ;
une matrice absente est ILLISIBLE, jamais 0 exigence.
"""
import importlib.util
import pathlib

RACINE = pathlib.Path(__file__).resolve().parents[2]


def _module():
    spec = importlib.util.spec_from_file_location("forge_conformite_decompte",
                                                  RACINE / "tools" / "forge_conformite_decompte.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MATRICE = """# Matrice factice

| Id | Exigence | Statut |
|---|---|---|
| ABC-REL-001 | signer | PASS |
| ABC-REL-002 | verifier | **FAIL** |
| ABC-REL-003 | mesurer | `UNKNOWN` |
| ABC-REL-004 | publier | NON SATISFAIT |
| ABC-REL-005 | tracer | SATISFAIT |
| ABC-REL-006 | ranger | a revoir plus tard |
| ABC-REL-002 | verifier (requalifie) | PASS |
| SEC-COF-001 | coffre | NON |
"""


def test_statuts_comptes_et_derniere_occurrence(tmp_path):
    mod = _module()
    m = tmp_path / "MATRICE_X.md"
    m.write_text(MATRICE, encoding="utf-8")
    r = mod.decompter_matrice(m)
    assert r["statuts"]["ABC-REL-001"]["statut"] == "PASS"
    assert r["statuts"]["ABC-REL-002"]["statut"] == "PASS"      # requalifiee plus bas : derniere occurrence
    assert r["statuts"]["ABC-REL-003"]["statut"] == "UNKNOWN"
    assert r["statuts"]["ABC-REL-004"]["statut"] == "FAIL"
    assert r["statuts"]["ABC-REL-005"]["statut"] == "PASS"
    assert r["statuts"]["SEC-COF-001"]["statut"] == "FAIL"      # vocabulaire OUI/NON de la spec du coffre
    assert r["compte"]["PASS"] == 3


def test_ligne_sans_statut_jamais_ecartee_en_silence(tmp_path):
    mod = _module()
    m = tmp_path / "MATRICE_X.md"
    m.write_text(MATRICE, encoding="utf-8")
    r = mod.decompter_matrice(m)
    assert r["statuts"]["ABC-REL-006"]["statut"] == "ILLISIBLE"
    assert r["statuts"]["ABC-REL-006"]["ligne"] > 0
    assert r["total"] == 7                                       # 7 identifiants distincts, ILLISIBLE compris


REFERENTIELS = """# Referentiels externes (badge OpenSSF, OSPS Baseline)

| Critere | Niveau | Etat | Preuve |
|---|---|---|---|
| OSPS-AC-01.01 | MUST | Unknown | mfa a verifier |
| OSPS-DO-01.01 | MUST | Met | guides |
| delivery_mitm | MUST | Unmet | https a verifier |
| crypto_pfs | SHOULD | N/A | pas de crypto propre |
| build | MUST | Met | pyproject |
| 2 | tous les MUST L1 | PAS | ligne de titre numerotee |

| Point | Constat |
|---|---|
| reglage_x | valeur sans niveau normatif |
| ABC-REL-020 | **FAIL** | Met par ailleurs, prose libre |
"""


def test_referentiels_externes_comptes_jamais_ecartes(tmp_path):
    """17/12 (decision owner) : 79 exigences OSPS / badge OpenSSF etaient ecartees EN SILENCE (ID a point ou en
    minuscules, statut Met/Unknown). Elles comptent ; un tableau ordinaire sans niveau normatif ne compte pas ; une
    ligne a ID classique garde sa regle (la prose « Met » ne l'emporte pas sur **FAIL**)."""
    mod = _module()
    m = tmp_path / "MATRICE_R.md"
    m.write_text(REFERENTIELS, encoding="utf-8")
    s = mod.decompter_matrice(m)["statuts"]
    assert s["OSPS-AC-01.01"]["statut"] == "UNKNOWN"
    assert s["OSPS-DO-01.01"]["statut"] == "PASS"
    assert s["delivery_mitm"]["statut"] == "FAIL"
    assert s["crypto_pfs"]["statut"] == "NOT_APPLICABLE"
    assert s["build"]["statut"] == "PASS"
    assert s["ABC-REL-020"]["statut"] == "FAIL"
    assert "2" not in s and "reglage_x" not in s and "Point" not in s and "Critere" not in s
    assert len(s) == 6


def test_rappel_sans_statut_n_ecrase_pas_un_statut(tmp_path):
    """Un tableau recapitulatif plus bas qui cite l'id SANS statut ne doit pas le rendre ILLISIBLE."""
    mod = _module()
    m = tmp_path / "MATRICE_X.md"
    m.write_text(MATRICE + "\n## Recapitulatif\n\n| Id | Lot |\n|---|---|\n| ABC-REL-001 | C2 |\n", encoding="utf-8")
    r = mod.decompter_matrice(m)
    assert r["statuts"]["ABC-REL-001"]["statut"] == "PASS"


def test_total_global_inconnu_si_une_matrice_manque(tmp_path):
    """Une matrice absente rend le total GLOBAL inconnu (minimum seulement), jamais un total plus petit en silence ;
    chaque matrice lue porte l'empreinte de son contenu (base de mesure identifiable)."""
    mod = _module()
    (tmp_path / "A.md").write_text(MATRICE, encoding="utf-8")
    d = mod.decompter(racine=tmp_path, matrices=("A.md", "ABSENTE.md"))
    assert d["total"] is None
    assert d["total_minimum"] == 7
    assert d["lisibles"] == 6                                   # 7 identifiants dont 1 ILLISIBLE
    assert d["illisibles"] == [str(tmp_path / "ABSENTE.md")]
    lue = d["matrices"][0]
    assert len(lue["sha256"]) == 64


def test_matrice_absente_illisible_jamais_zero(tmp_path):
    mod = _module()
    r = mod.decompter_matrice(tmp_path / "ABSENTE.md")
    assert r["etat"] == "ILLISIBLE"
    assert r["total"] is None
