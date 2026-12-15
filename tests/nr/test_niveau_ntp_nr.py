"""NR du contrat docs/maturite/CONTRAT_MATURITE_NTP_TRL.md : niveau de tenue de promesse (NTP) calcule
depuis les preuves (EX-NTP-01..05, 08, 09). Fonction pure, aucune I/O."""
from __future__ import annotations

import importlib.util
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
NOMS = ["envisagee", "declaree", "specifiee", "implementee", "atteignable", "observee", "verifiee", "validee",
        "effet", "durable"]


def _cw():
    spec = importlib.util.spec_from_file_location("cw_ntp", RACINE / "tools" / "forge_capability_crosswalk.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _jusqua(n, **extra):
    p = {k: True for k in NOMS[:n + 1]}
    p.update(extra)
    return p


def test_le_niveau_se_calcule_depuis_les_preuves_et_bouge_avec_elles():
    cw = _cw()
    assert cw.niveau_ntp(_jusqua(3))["verified_ntp"] == 3
    assert cw.niveau_ntp(_jusqua(4))["verified_ntp"] == 4


def test_la_cible_n_est_jamais_presentee_comme_atteinte():
    r = _cw().niveau_ntp(_jusqua(3), target_ntp=9)
    assert r["verified_ntp"] == 3 and r["target_ntp"] == 9


def test_pas_de_saut_un_effet_sans_contrat_reste_au_niveau_1():
    r = _cw().niveau_ntp(_jusqua(1, effet=True, observee=True))
    assert r["verified_ntp"] == 1
    assert r["trou"]["niveau"] == 2


def test_une_preuve_absente_ou_bloquee_n_est_ni_tenue_ni_ratee():
    cw = _cw()
    for etat in ("UNKNOWN", "STALE_EVIDENCE", "DISABLED_BY_POLICY", "BLOCKED", "NOT_IMPLEMENTED", "NOT_REACHABLE",
                 "NOT_OBSERVED", "NOT_VERIFIED"):
        r = cw.niveau_ntp(_jusqua(3, atteignable=etat))
        assert r["verified_ntp"] == 3 and r["trou"] == {"niveau": 4, "etat": etat}, (etat, r)
    r = cw.niveau_ntp(_jusqua(3))
    assert r["trou"] == {"niveau": 4, "etat": "UNKNOWN"}, "preuve ABSENTE = UNKNOWN, jamais NON"


def test_une_valeur_inattendue_ne_tombe_pas_du_cote_sain():
    r = _cw().niveau_ntp(_jusqua(3, atteignable="oui"))
    assert r["verified_ntp"] == 3 and r["trou"] == {"niveau": 4, "etat": "UNKNOWN"}, "liste BLANCHE : seul True prouve"


def test_niveau_6_exige_trois_roles_distincts():
    cw = _cw()
    distincts = {"producteur": "a", "observateur": "b", "verificateur": "c"}
    assert cw.niveau_ntp(_jusqua(6, verifiee=distincts))["verified_ntp"] == 6
    confondus = {"producteur": "a", "observateur": "a", "verificateur": "c"}
    r = cw.niveau_ntp(_jusqua(6, verifiee=confondus))
    assert r["verified_ntp"] == 5 and r["trou"] == {"niveau": 6, "etat": "ROLES_CONFONDUS"}
    r = cw.niveau_ntp(_jusqua(6))   # verifiee=True sans roles : pas d'auto-certification
    assert r["verified_ntp"] == 5 and r["trou"]["etat"] == "ROLES_CONFONDUS"


def test_le_profil_est_borne_par_l_indispensable_le_plus_faible():
    cw = _cw()
    caps = {"c%d" % i: {"verified_ntp": 8} for i in range(9)}
    caps["faible"] = {"verified_ntp": 2}
    caps["optionnelle"] = {"verified_ntp": 0}
    r = cw.niveau_profil(caps, indispensables=[*("c%d" % i for i in range(9)), "faible"])
    assert r["verified_ntp"] == 2 and r["maillon_faible"] == "faible"


def test_un_indispensable_sans_fiche_rend_le_profil_inconnu():
    r = _cw().niveau_profil({"a": {"verified_ntp": 5}}, indispensables=["a", "absente"])
    assert r["verified_ntp"] == "UNKNOWN" and r["maillon_faible"] == "absente"
