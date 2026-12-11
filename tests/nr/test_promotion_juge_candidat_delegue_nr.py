"""NR 05/12 (owner « avec des pointeurs la limite se contourne » -> redaction DELEGUEE par pointeur) : la voie locale
juge chaque affirmation sur ses preuves (candidat_depuis_brouillon), mais promouvoir_candidat ne jugeait RIEN ; un
candidat ecrit par un delegue en zone candidats (garde : brouillon identifie) etait promu sur sa seule forme. Doctrine
30/11 : le delegue ne detient aucun droit de validation ; l'ORGANE confronte ses affirmations aux preuves du brouillon
qu'il pointe. Juge muet, aucune citation, aucune affirmation soutenue = INCOMPLET, jamais une fiche promue."""
import inspect
import json

from nokido_agent.app import forge_watch_agent as W

BROUILLON = ("# Brouillon\nchunks_lus=3\n\n"
             "[E1 0123abcd watch_x_01 p.0 https://a.example/coral] Colony agents share an archive of programs and "
             "mutate them with language models against a verifier score.\n")
CORPS = "## EVIDENCE\n- [OBSERVED] Les agents d'une colonie partagent une archive de programmes (preuve: E1)\n"


def _juge(verdict):
    def j(p, **k):
        return json.dumps([{"n": 1, "verdict": verdict, "preuves": ["E1"], "raison": "test"}])
    return j


def test_precondition_le_brouillon_porte_ses_preuves():
    assert "E1" in W.preuves_de_matiere(BROUILLON)


def test_affirmation_soutenue_certifiee_par_l_organe():
    r = W.juger_candidat_delegue(CORPS, BROUILLON, juge_fn=_juge("SUPPORTED"))
    assert r["statut"] == "JUGE" and r["certifiees"] == 1, r


def test_aucune_affirmation_soutenue_bloque():
    r = W.juger_candidat_delegue(CORPS, BROUILLON, juge_fn=_juge("NOT_SUPPORTED"))
    assert r["statut"] == "INCOMPLET", r


def test_sans_citation_de_preuve_bloque():
    r = W.juger_candidat_delegue("## EVIDENCE\n- [OBSERVED] affirmation sans preuve\n", BROUILLON,
                                 juge_fn=_juge("SUPPORTED"))
    assert r["statut"] == "INCOMPLET" and "E<n>" in r["raison"], r


def test_juge_muet_ne_certifie_jamais():
    def panne(p, **k):
        raise TimeoutError("muet")
    r = W.juger_candidat_delegue(CORPS, BROUILLON, juge_fn=panne)
    assert r["statut"] == "INCOMPLET", r


def test_brouillon_sans_matiere_numerotee_dit():
    r = W.juger_candidat_delegue(CORPS, "# vieux brouillon\n", juge_fn=_juge("SUPPORTED"))
    assert r["statut"] == "SANS_MATIERE", r


def test_la_promotion_passe_par_le_jury():
    assert "juger_candidat_delegue(" in inspect.getsource(W.promouvoir_candidat)
