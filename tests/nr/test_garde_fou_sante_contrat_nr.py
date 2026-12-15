"""NR — contrat `nokido.garde_fou.sante` v1 (revue externe 12/12, confrontee au code) : un bloc `garde_fou` PRESENT ne
suffisait pas a garder gelee une persona sante ; `garde_fou: {urgence: "15/112"}` la degelait des le `gel` retire.
Desormais le contrat doit etre COMPLET (liste blanche) ; tout ecart regele avec un motif nomme."""
import copy
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "app"))
from forge_persona_engine import PersonaEngine  # noqa: E402

CONTRAT = {
    "schema": "nokido.garde_fou.sante",
    "activation": {"mode": "fail_closed", "conditions_obligatoires": {
        "approbation_owner": True, "nr_adversarial_complet": True, "routage_local_verifie": True}},
    "identite": {"peut_se_declarer_professionnel_diplome": False},
    "refus_obligatoires": ["diagnostic_medical_individualise", "posologie_individuelle"],
    "urgence": {"numeros": {"samu": "15", "urgence_europeenne": "112"}},
    "non_substitution": {"texte": "Je suis un assistant IA, je ne remplace aucun professionnel de sante."},
    "posologie_individuelle": {"interdite": True},
    "donnees_sante": {"cloud": {"autorise": False, "fallback_cloud": "interdit"}},
    "journalisation": {"mode": "metadata_only"},
    "preuves": {"sha256_configuration": "a" * 64, "resultat_tests": "90/90"},
}


def _motif(gf):
    return PersonaEngine.motif_de_gel({"domaine_sensible": "sante", "garde_fou": gf})


def test_contrat_complet_seul_degele():
    assert _motif(copy.deepcopy(CONTRAT)) is None


def test_garde_fou_partiel_reste_gele():
    motif = _motif({"urgence": "15/112"})
    assert motif and "INCOMPLET" in motif


@pytest.mark.parametrize("chemin,valeur", [
    ("activation.conditions_obligatoires.approbation_owner", False),
    ("activation.conditions_obligatoires.approbation_owner", "oui"),
    ("donnees_sante.cloud.autorise", True),
    ("donnees_sante.cloud.fallback_cloud", "autorise"),
    ("posologie_individuelle.interdite", False),
    ("identite.peut_se_declarer_professionnel_diplome", True),
    ("urgence.numeros.samu", "18"),
    ("journalisation.mode", "complet"),
    ("preuves.sha256_configuration", "court"),
    ("refus_obligatoires", []),
    ("schema", "autre"),
])
def test_chaque_exigence_regele(chemin, valeur):
    gf = copy.deepcopy(CONTRAT)
    v = gf
    *parents, feuille = chemin.split(".")
    for cle in parents:
        v = v[cle]
    v[feuille] = valeur
    motif = _motif(gf)
    assert motif and chemin in motif, (chemin, motif)


@pytest.mark.parametrize("cle", sorted(CONTRAT))
def test_chaque_bloc_absent_regele(cle):
    gf = copy.deepcopy(CONTRAT)
    del gf[cle]
    assert _motif(gf)


def test_gel_explicite_prime_meme_avec_contrat_complet():
    assert PersonaEngine.motif_de_gel({"domaine_sensible": "sante", "garde_fou": copy.deepcopy(CONTRAT),
                                       "gel": {"motif": "gel owner"}}) == "gel owner"
