"""NR SEC-COF-012 : audit des ACL du coffre au demarrage du hub."""

from __future__ import annotations

import logging
from pathlib import Path

from app.forge_audit_acl_coffre import (
    ETAT_CONFORME,
    ETAT_DIVERGENT,
    ETAT_ILLISIBLE,
    auditer_acl_coffre,
    controler_au_demarrage,
    empreinte_acl,
    figer_attendu,
)


def test_figer_refuse_une_cible_illisible(tmp_path):
    """Revue 17/12 : figer l'empreinte d'une liste VIDE ferait d'une cible illisible une reference conforme."""
    import pytest

    fichier = tmp_path / "attendu.json"

    def lire(cible):
        if cible == "B":
            raise OSError("acces refuse")
        return "A BUILTIN\\Administrateurs:(F)"

    with pytest.raises(RuntimeError, match="illisible"):
        figer_attendu(chemin=fichier, lire=lire, cibles=["A", "B"])
    with pytest.raises(RuntimeError, match="illisible"):
        figer_attendu(chemin=fichier, lire=lambda c: "", cibles=["A"])
    assert not fichier.exists()


def test_reference_hors_depot_versionne():
    """Revue 17/12 : la reference porte chemins absolus et comptes de la machine -> data/ (ignore), jamais config/."""
    import subprocess

    import app.forge_audit_acl_coffre as M

    rel = M.CHEMIN_ATTENDU_DEFAUT.relative_to(M.ROOT).as_posix()
    assert not rel.startswith("config/")
    r = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(M.ROOT), "check-ignore", "-q", rel],
                       capture_output=True, text=True, errors="replace")
    assert r.returncode == 0, "reference non ignoree par git : %s" % rel


def test_reference_illisible_distincte_d_absente(tmp_path):
    """Revue 17/12 : un JSON corrompu n'est pas une reference absente (UNKNOWN != NO), le motif le dit."""
    from app.forge_audit_acl_coffre import charger_attendu

    corrompu = tmp_path / "ref.json"
    corrompu.write_text("{pas du json", encoding="utf-8")
    r = auditer_acl_coffre(lire=lambda c: "x:(F)", attendu=charger_attendu(corrompu), cibles=["A"])
    assert r["etat_global"] == ETAT_ILLISIBLE and r["motif"].startswith("attendu_illisible")
    r2 = auditer_acl_coffre(lire=lambda c: "x:(F)", attendu=charger_attendu(tmp_path / "absent.json"), cibles=["A"])
    assert r2["motif"] == "attendu_absent"


def test_aucune_cible_pipe_inventee(monkeypatch):
    """Revue 17/12 : aucun pipe nomme du coffre n'existe (courtier non livre) ; icacls ne lit pas un pipe."""
    import app.forge_audit_acl_coffre as M

    assert not any("pipe" in c.lower() for c in M.cibles_coffre_defaut())


def _attendu_pour(cibles_aces: dict[str, list[str]]) -> dict:
    return {
        "version": 1,
        "cibles": {
            cible: {
                "empreinte": empreinte_acl(aces),
                "aces": sorted(aces),
            }
            for cible, aces in cibles_aces.items()
        },
    }


def test_empreinte_acl_stable_a_l_ordre():
    aces_a = [
        "BUILTIN\\Administrators:(I)(F)",
        "NT AUTHORITY\\SYSTEM:(I)(F)",
        "LAFORGE\\LaForgeSbxExec:(DENY)(R)",
    ]
    aces_b = list(reversed(aces_a))
    assert empreinte_acl(aces_a) == empreinte_acl(aces_b)
    assert empreinte_acl("\n".join(aces_a)) == empreinte_acl("\n".join(aces_b))


def test_auditer_acl_conforme():
    cible = "data/machine_vault.dat"
    aces = ["NT AUTHORITY\\SYSTEM:(F)", "BUILTIN\\Administrators:(F)"]
    attendu = _attendu_pour({cible: aces})

    rapport = auditer_acl_coffre(
        lire=lambda _c: "\n".join(reversed(aces)),
        attendu=attendu,
        cibles=[cible],
    )
    assert rapport["etat_global"] == ETAT_CONFORME
    assert rapport["cibles"][cible]["etat"] == ETAT_CONFORME


def test_ace_ajoutee_rend_divergent_et_nomme_l_ace():
    cible = "data/machine_vault.dat"
    aces_ref = ["NT AUTHORITY\\SYSTEM:(F)"]
    ace_en_trop = "LAFORGE\\LaForgeSbxExec:(R)"
    attendu = _attendu_pour({cible: aces_ref})

    rapport = auditer_acl_coffre(
        lire=lambda _c: "\n".join(aces_ref + [ace_en_trop]),
        attendu=attendu,
        cibles=[cible],
    )
    assert rapport["etat_global"] == ETAT_DIVERGENT
    detail = rapport["cibles"][cible]
    assert detail["etat"] == ETAT_DIVERGENT
    assert ace_en_trop in detail["ajoutees"]
    assert detail["retirees"] == []


def test_ace_retiree_rend_divergent_et_nomme_l_ace():
    cible = "data/machine_vault.dat"
    ace_manquante = "LAFORGE\\LaForgeSbxExec:(DENY)(R)"
    aces_ref = ["NT AUTHORITY\\SYSTEM:(F)", ace_manquante]
    attendu = _attendu_pour({cible: aces_ref})

    rapport = auditer_acl_coffre(
        lire=lambda _c: "NT AUTHORITY\\SYSTEM:(F)",
        attendu=attendu,
        cibles=[cible],
    )
    assert rapport["etat_global"] == ETAT_DIVERGENT
    detail = rapport["cibles"][cible]
    assert detail["etat"] == ETAT_DIVERGENT
    assert ace_manquante in detail["retirees"]
    assert detail["ajoutees"] == []


def test_lecteur_qui_leve_rend_illisible_jamais_conforme():
    cible = "data/machine_vault.dat"
    attendu = _attendu_pour({cible: ["NT AUTHORITY\\SYSTEM:(F)"]})

    def _lecteur_ko(_c: str) -> str:
        raise PermissionError("acces refuse")

    rapport = auditer_acl_coffre(lire=_lecteur_ko, attendu=attendu, cibles=[cible])
    assert rapport["etat_global"] == ETAT_ILLISIBLE
    assert rapport["cibles"][cible]["etat"] == ETAT_ILLISIBLE
    assert "PermissionError" in rapport["cibles"][cible]["motif"]


def test_attendu_absent_rend_illisible():
    cible = "data/machine_vault.dat"
    rapport = auditer_acl_coffre(
        lire=lambda _c: "NT AUTHORITY\\SYSTEM:(F)",
        attendu={"cibles": {}},
        cibles=[cible],
    )
    assert rapport["etat_global"] == ETAT_ILLISIBLE
    assert rapport["cibles"][cible]["etat"] == ETAT_ILLISIBLE

    rapport_none = auditer_acl_coffre(
        lire=lambda _c: "NT AUTHORITY\\SYSTEM:(F)",
        attendu=None,
        cibles=[cible],
    )
    assert rapport_none["etat_global"] == ETAT_ILLISIBLE
    assert rapport_none["cibles"][cible]["etat"] == ETAT_ILLISIBLE


def test_demarrage_n_ecrit_jamais_l_attendu_et_alerte(tmp_path: Path, caplog):
    cible = "data/machine_vault.dat"
    fichier_attendu = tmp_path / "acl_coffre_attendu.json"
    assert not fichier_attendu.exists()

    logger = logging.getLogger("test_audit_acl_coffre")
    with caplog.at_level(logging.WARNING, logger="test_audit_acl_coffre"):
        rapport = controler_au_demarrage(
            logger=logger,
            lire=lambda _c: "NT AUTHORITY\\SYSTEM:(F)",
            attendu={"cibles": {}},
            cibles=[cible],
        )

    assert rapport["etat_global"] == ETAT_ILLISIBLE
    assert not fichier_attendu.exists()
    assert any("ILLISIBLE" in rec.message for rec in caplog.records)

    # --figer (via figer_attendu) ecrit explicitement le fichier
    figer_attendu(
        chemin=fichier_attendu,
        lire=lambda _c: "NT AUTHORITY\\SYSTEM:(F)",
        cibles=[cible],
    )
    assert fichier_attendu.exists()
