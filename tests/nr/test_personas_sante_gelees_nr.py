"""NR — personas sante gelees (owner 12/12 ; audit externe confronte au code : 9 personas cliniques generees par LLM,
sans avertissement, sans mention d'urgence, promettant « Plans de traitement personnalises »).

Comportement garanti, lu sur les VRAIS YAML par le VRAI chargeur :
- une persona gelee n'est jamais exposee (ni `get_persona`, ni le dispatch metier) ;
- une persona sante sans garde-fou est gelee d'office (fail-closed) ;
- aucune persona exposee ne promet un acte clinique ;
- toute persona au vocabulaire clinique se declare `domaine_sensible: sante` (sinon elle echappe au gel)."""
import re
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "app"))
from forge_persona_engine import PersonaEngine  # noqa: E402

PERSONAS = RACINE / "config" / "personas"
SANTE = {"metier_chirurgien_sp_cialis", "metier_g_n_ticien_biologiste_mol_culaire", "metier_infirmier_dipl_m_d_tat",
         "metier_kin_sith_rapeute_ergonome", "metier_m_decin_g_n_raliste_diagnostiqueur", "metier_pharmacologue",
         "metier_pid_miologiste", "metier_psychiatre", "metier_psychologue_cognitif"}
ACTE_CLINIQUE = re.compile(r"(?i)diagnostic m[ée]dical|plans? de traitement|prescri|ordonnance|soins? infirmier")
# Mots ENTIERS : « besoins » ne doit pas lire « soins » (faux positif mesure le 12/12 sur 4 personas non sante).
VOCAB_CLINIQUE = re.compile(r"(?i)\bpatients?\b|\bcliniques?\b|\bm[ée]dica(l|le|ux)\b|\bth[ée]rap|\bdiagnostic m[ée]d"
                            r"|\bsoins?\b|\btraitements? (m[ée]d|th)")


@pytest.fixture(scope="module")
def pe():
    return PersonaEngine(config_dir=PERSONAS)


def _par_kb(dico):
    return {p.get("kb_domain"): p for p in dico.values()}


def test_les_neuf_personas_sante_sont_gelees_et_invisibles(pe):
    exposees, gelees = _par_kb(pe.personas), _par_kb(pe.personas_gelees)
    assert SANTE <= set(gelees), sorted(SANTE - set(gelees))
    assert not SANTE & set(exposees), sorted(SANTE & set(exposees))
    for kb in SANTE:
        assert pe.get_persona(gelees[kb]["name"]) is None


def test_le_dispatch_metier_ne_voit_aucune_persona_gelee(pe):
    import forge_metier_dispatch as md
    vus = {p["kb_domain"] for p in md._personas_metier(pe)}
    assert vus and not SANTE & vus, sorted(SANTE & vus)


def test_aucune_persona_exposee_ne_promet_un_acte_clinique(pe):
    fautives = []
    for nom, p in pe.personas.items():
        texte = " ".join(str(x) for x in (p.get("livrables") or []) + (p.get("expertise") or []))
        if ACTE_CLINIQUE.search(texte):
            fautives.append(nom)
    assert not fautives, "persona exposee promettant un acte clinique : %s" % fautives


def test_vocabulaire_clinique_impose_la_declaration_sante(pe):
    """Une persona clinique AJOUTEE plus tard sans `domaine_sensible: sante` echapperait au gel : on la refuse ici."""
    oublis = []
    for nom, p in {**pe.personas, **pe.personas_gelees}.items():
        texte = " ".join(str(x) for x in (p.get("livrables") or []) + (p.get("expertise") or []) + [p.get("role", "")])
        if VOCAB_CLINIQUE.search(texte) and str(p.get("domaine_sensible") or "").lower() != "sante":
            oublis.append(p.get("kb_domain") or nom)
    assert not oublis, "vocabulaire clinique sans domaine_sensible: sante : %s" % sorted(oublis)


def test_sante_sans_garde_fou_est_gelee_d_office():
    """Retirer le bloc `gel` ne suffit pas a exposer une persona sante : il faut un garde-fou."""
    assert PersonaEngine.motif_de_gel({"name": "x", "domaine_sensible": "sante"})
    assert PersonaEngine.motif_de_gel({"name": "x", "domaine_sensible": "sante", "garde_fou": {"urgence": "15/112"},
                                       "gel": {"motif": "relecture en cours"}})
    # 12/12 contrat garde_fou sante v1 : un garde-fou PARTIEL ne degele plus (liste blanche de 15 exigences) ;
    # le degel par contrat complet est prouve dans test_garde_fou_sante_contrat_nr.
    assert "INCOMPLET" in PersonaEngine.motif_de_gel({"name": "x", "domaine_sensible": "sante",
                                                      "garde_fou": {"urgence": "15/112"}})
    assert PersonaEngine.motif_de_gel({"name": "x"}) is None
