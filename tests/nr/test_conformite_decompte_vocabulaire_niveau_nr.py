"""NR 19/12 : compteur unique des matrices (tools/forge_conformite_decompte.py) -- perimetre, vocabulaire, niveau.

Releve externe confirme (job_7eab06f2a154, SHA 7a841df97d53) : la matrice du bus etait hors perimetre et son
vocabulaire (SATISFAITE / PARTIELLE / ABSENTE) n'etait pas reconnu ; un pilotage a 99/226 a ete annonce a partir d'un
script jetable au lieu de ce compteur. Desormais : la matrice bus compte, ses statuts sont normalises en gardant le
statut ORIGINAL, et chaque exigence porte son niveau normatif (un MAY ne pese pas un MUST).
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))

import forge_conformite_decompte as fcd  # noqa: E402


def test_matrice_bus_dans_le_perimetre_et_maturite_hors():
    assert "docs/gouvernance/MATRICE_BUS_CORPS_2026-12-16.md" in fcd.MATRICES
    assert not any("MATURITE_PHYSIOLOGIQUE" in m for m in fcd.MATRICES)


def test_vocabulaire_du_bus_normalise_avec_original():
    assert fcd._lire_statut(["E-001", "x", "SATISFAITE"]) == ("PASS", "SATISFAITE")
    assert fcd._lire_statut(["E-002", "x", "PARTIELLE"]) == ("PARTIEL", "PARTIELLE")
    assert fcd._lire_statut(["E-003", "x", "ABSENTE"]) == ("FAIL", "ABSENTE")
    assert fcd._lire_statut(["E-004", "x", "INCONNUE"]) == ("UNKNOWN", "INCONNUE")
    assert fcd._lire_statut(["E-005", "x", "NON SATISFAITE"]) == ("FAIL", "NON SATISFAITE")


def test_statut_de_ligne_inchange_pour_l_existant():
    assert fcd._statut_de_ligne(["SEC-001", "x", "PASS"]) == "PASS"
    assert fcd._statut_de_ligne(["SEC-002", "x", "NON"]) == "FAIL"
    assert fcd._statut_de_ligne(["crypto_pfs", "SHOULD", "Met", "note"], referentiel=True) == "PASS"


def test_niveau_normatif_porte_par_exigence(tmp_path):
    m = tmp_path / "MATRICE_T.md"
    m.write_text("| Id | Niveau | Statut |\n|---|---|---|\n| REQ-A1 | MUST | PASS |\n| REQ-A2 | MAY | ABSENTE |\n"
                 "| REQ-A3 | sans niveau | PARTIELLE |\n", encoding="utf-8")
    r = fcd.decompter_matrice(m)
    assert r["statuts"]["REQ-A1"]["niveau"] == "MUST"
    assert r["statuts"]["REQ-A2"] == {"statut": "FAIL", "statut_original": "ABSENTE", "niveau": "MAY", "ligne": 4}
    assert r["statuts"]["REQ-A3"]["niveau"] == ""
    d = fcd.decompter(tmp_path, ["MATRICE_T.md"])
    assert d["par_niveau"]["MUST"] == {"PASS": 1}
    assert d["par_niveau"]["MAY"] == {"FAIL": 1}
    assert d["par_niveau"]["NON_ECRIT"] == {"PARTIEL": 1}
