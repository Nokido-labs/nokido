"""NR 27/11 (choix owner, apport OmniRoute docs/veilles/APPORT_OMNIROUTE_QUOTAS_20261127.md) : le census rendait
`HTTP 402` brut alors que `forge_provider_catalogue.classer_reponse` classe deja (SANS_SOLDE, HORS_PALIER, QUOTA_EPUISE,
DEBIT, CLEF_REFUSEE, MODELE_ABSENT). Anti-dup : le census CONSOMME ce classeur, etendu a 410 / 423 / 5xx / delai.
Census frais job_a27c70fee739 : 6 joignables sur 983 declares, la plupart des echecs en 402."""
import importlib.util
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _charger(nom, fichier):
    for d in (RACINE, RACINE / "app", RACINE / "tools"):
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))
    spec = importlib.util.spec_from_file_location(nom, RACINE / "tools" / fichier)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_classeur_etendu_aux_cas_du_census():
    cat = _charger("catalogue_nr_classe", "forge_provider_catalogue.py")
    assert cat.classer_reponse(410, "") == "MODELE_ABSENT"
    assert cat.classer_reponse(503, "") == "INCONNU"      # la matrice garde INCONNU + motif (test_matrice_cli_et_mammouth)
    assert cat.classer_reponse(402, "") == "SANS_SOLDE"
    assert cat.classer_reponse(429, '{"code":"1113"}') == "SANS_SOLDE"


def test_census_range_chaque_preuve_par_le_classeur():
    cen = _charger("census_nr_classe", "forge_free_tier_census.py")
    assert cen.classe_preuve(True, "") == "JOIGNABLE"
    assert cen.classe_preuve(False, "HTTP 402") == "SANS_SOLDE"
    assert cen.classe_preuve(False, "HTTP 401") == "CLEF_REFUSEE"
    assert cen.classe_preuve(False, "TimeoutError") == "TRANSPORT"
    assert cen.classe_preuve(False, "HTTP 503") == "TRANSPORT"
    assert cen.classe_preuve(False, "HTTP 423") == "TRANSPORT"
    assert cen.classe_preuve(False, "reponse vide") == "INCONNU"
