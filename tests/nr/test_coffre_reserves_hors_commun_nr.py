"""NR etape 2b du coffre (audit 18/12, constats 4 et 25) : noms reserves hors coffre machine commun.

Contrats verifies (coffres factices en tmp_path, jamais le vrai coffre -- SEC-COF-021) :
  1. RESERVE_MACHINE_PATH pointe sur C:\\ProgramData\\NokidoReserveMachine\\coffre_reserve_machine.dat
     et ecriture_coffre_reel_refusee le protege sous pytest ;
  2. vault_set d'un nom reserve ecrit dans RESERVE_MACHINE_PATH, jamais dans machine_vault.dat ;
     dossier absent ou ecriture refusee -> False et message nomme (fail-closed, zero repli) ;
     _garde_copie_reservee (coffre SYSTEM) reste en place ;
  3. vault_set d'un nom non reserve laisse le coffre commun inchange dans son comportement ;
  4. vault_get d'un nom reserve lit RESERVE_MACHINE_PATH d'abord ; repli sur machine_vault.dat
     journalise avec source='coffre_commun_transition' tant que la migration n'est pas faite ;
  5. migrer-reserves a blanc n'ecrit rien et ne liste que des noms ; --appliquer copie, verifie
     par relecture puis retire du commun ; un echec de verification n'en retire aucun ;
  6. constat 25 (POSIX) : vault_delete et vault_list traitent aussi _coffre_machine_posix.
"""
from __future__ import annotations

import importlib
import json
import sys
import types
from pathlib import Path

import pytest

MV = importlib.import_module("nokido_agent.app.forge_machine_vault")
FS = importlib.import_module("nokido_agent.app.forge_secrets")

VAL_RESERVE_1 = "secret-reserve-nr-0001"
VAL_RESERVE_2 = "secret-reserve-nr-0002"
VAL_ORDINAIRE = "secret-ordinaire-nr-0003"


def _faux_protect(plain: bytes, portee_machine: bool = True, entropie=None) -> bytes:
    prefixe = b"M:" if portee_machine else b"U:"
    return prefixe + plain[::-1]


def _faux_unprotect(cipher: bytes) -> bytes:
    if cipher[:2] not in (b"M:", b"U:"):
        raise OSError("CryptUnprotectData failed (err 13)")
    return cipher[2:][::-1]


@pytest.fixture
def coffres(tmp_path, monkeypatch):
    monkeypatch.setattr(MV, "_IS_WIN", True)
    portees: list[bool] = []

    def espion_protect(plain: bytes, portee_machine: bool = True, entropie=None) -> bytes:
        portees.append(portee_machine)
        return _faux_protect(plain, portee_machine=portee_machine, entropie=entropie)

    monkeypatch.setattr(MV, "_protect", espion_protect)
    monkeypatch.setattr(MV, "_unprotect", _faux_unprotect)

    dossier_sys = tmp_path / "NokidoCoffre"
    dossier_sys.mkdir()
    monkeypatch.setattr(MV, "RESERVE_DIR", dossier_sys)
    monkeypatch.setattr(MV, "RESERVE_PATH", dossier_sys / "coffre_reserve.dat")
    monkeypatch.setattr(MV, "_sid_courant", lambda: MV.RESERVE_COMPTE_SID)

    dossier_rm = tmp_path / "NokidoReserveMachine"
    dossier_rm.mkdir()
    monkeypatch.setattr(MV, "RESERVE_MACHINE_DIR", dossier_rm)
    monkeypatch.setattr(MV, "RESERVE_MACHINE_PATH", dossier_rm / "coffre_reserve_machine.dat")
    # Dossier temporaire au proprietaire du test : le controle F-33e81c0799 a son propre NR
    # (test_coffre_reserve_audit_mammouth_nr) ; ici on eprouve la separation reserve/commun.
    monkeypatch.setattr(MV, "_dossier_windows_ferme", lambda d: (True, "nr"))

    monkeypatch.delenv("LAFORGE_VAULT_PATH", raising=False)
    monkeypatch.setattr(MV, "VAULT_PATH", tmp_path / "machine_vault.dat")

    journal = tmp_path / "journal_reserves.jsonl"
    monkeypatch.setattr(FS, "_JOURNAL_RESERVES", journal)
    FS._vider_observations()
    yield tmp_path, portees, journal
    FS._vider_observations()


def _lire_journal(journal: Path) -> list[dict]:
    if not journal.exists():
        return []
    return [json.loads(l) for l in journal.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_constante_reserve_machine_et_garde_sec_cof_021(tmp_path, monkeypatch):
    attendu = Path(r"C:\ProgramData\NokidoReserveMachine\coffre_reserve_machine.dat")
    assert MV.RESERVE_MACHINE_PATH_REEL == attendu
    assert MV.ecriture_coffre_reel_refusee(MV.RESERVE_MACHINE_PATH_REEL) is True
    assert MV.ecriture_coffre_reel_refusee(tmp_path / "coffre_reserve_machine.dat") is False

    # Meme si RESERVE_MACHINE_PATH n'est pas redirige sous pytest, vault_set refuse sans rien ecrire.
    monkeypatch.setattr(MV, "_IS_WIN", True)
    monkeypatch.setattr(MV, "RESERVE_MACHINE_PATH", MV.RESERVE_MACHINE_PATH_REEL)
    assert MV.vault_set("HUB_JWT_SECRET", VAL_RESERVE_1) is False


def test_nom_reserve_ecrit_dans_reserve_machine_jamais_dans_commun(coffres, capsys):
    _tmp, portees, _journal = coffres
    assert MV.vault_set("NOKIDO_NR_ORDINAIRE", VAL_ORDINAIRE) is True
    assert MV.vault_set("HUB_JWT_SECRET", VAL_RESERVE_1) is True

    out = capsys.readouterr().out
    assert VAL_RESERVE_1 not in out and VAL_ORDINAIRE not in out

    assert MV.RESERVE_MACHINE_PATH.exists()
    brut_rm = MV.RESERVE_MACHINE_PATH.read_text(encoding="utf-8")
    assert VAL_RESERVE_1 not in brut_rm
    store_rm = json.loads(brut_rm)
    assert set(store_rm) == {"HUB_JWT_SECRET"}

    store_commun = json.loads(MV.VAULT_PATH.read_text(encoding="utf-8"))
    assert set(store_commun) == {"NOKIDO_NR_ORDINAIRE"}
    assert "HUB_JWT_SECRET" not in store_commun
    assert all(p is True for p in portees), "coffre machine reserve reste DPAPI portee MACHINE"


def test_dossier_absent_ou_ecriture_refusee_fail_closed_sans_repli(coffres, monkeypatch, capsys):
    tmp_path, _portees, _journal = coffres
    assert MV.vault_set("NOKIDO_NR_ORDINAIRE", VAL_ORDINAIRE) is True

    absent = tmp_path / "dossier_inexistant" / "coffre_reserve_machine.dat"
    monkeypatch.setattr(MV, "RESERVE_MACHINE_PATH", absent)
    assert MV.vault_set("FORGE_MCP_TOKEN", VAL_RESERVE_1) is False
    assert not absent.parent.exists(), "le dossier ne doit jamais etre cree (ACL owner)"
    out = capsys.readouterr().out
    assert "FORGE_MCP_TOKEN" in out and "REFUSE" in out
    assert VAL_RESERVE_1 not in out
    assert set(json.loads(MV.VAULT_PATH.read_text(encoding="utf-8"))) == {"NOKIDO_NR_ORDINAIRE"}

    dossier_present = tmp_path / "NokidoReserveMachine"
    monkeypatch.setattr(MV, "RESERVE_MACHINE_PATH", dossier_present / "coffre_reserve_machine.dat")

    def refuse_ecriture(_chemin, _data):
        raise PermissionError("acces refuse")

    monkeypatch.setattr(MV, "_ecrire_fichier_coffre_sans_mkdir", refuse_ecriture)
    assert MV.vault_set("LAFORGE_JWT_SECRET", VAL_RESERVE_2) is False
    out2 = capsys.readouterr().out
    assert "LAFORGE_JWT_SECRET" in out2 and "REFUSE" in out2
    assert VAL_RESERVE_2 not in out2
    assert "LAFORGE_JWT_SECRET" not in json.loads(MV.VAULT_PATH.read_text(encoding="utf-8"))


def test_lecture_reserve_d_abord_puis_repli_commun_journalise(coffres, monkeypatch):
    _tmp, _portees, journal = coffres
    # Pre-migration : la cle est seulement dans le coffre commun.
    import base64
    commun = {
        "HUB_JWT_SECRET": base64.b64encode(_faux_protect(VAL_RESERVE_1.encode("utf-8"))).decode("ascii"),
    }
    MV.VAULT_PATH.write_text(json.dumps(commun), encoding="utf-8")

    assert MV.vault_get("HUB_JWT_SECRET") == VAL_RESERVE_1
    lignes = _lire_journal(journal)
    assert any(
        e.get("cle") == "HUB_JWT_SECRET"
        and e.get("source") == "coffre_commun_transition"
        and e.get("issue") == "TROUVE"
        for e in lignes
    )
    assert VAL_RESERVE_1 not in journal.read_text(encoding="utf-8")

    # Apres ecriture dans RESERVE_MACHINE_PATH : la lecture sert RESERVE_MACHINE_PATH d'abord sans repli.
    assert MV.vault_set("HUB_JWT_SECRET", VAL_RESERVE_2) is True
    FS._vider_observations()
    journal.unlink(missing_ok=True)
    assert MV.vault_get("HUB_JWT_SECRET") == VAL_RESERVE_2
    assert not any(e.get("source") == "coffre_commun_transition" for e in _lire_journal(journal))

    # Compte sans ACL sur RESERVE_MACHINE_PATH pendant la transition : repli commun journalise.
    def acl_refuse(_chemin):
        return {}, "ACCES_REFUSE"

    monkeypatch.setattr(MV, "_lire_store_dpapi_etat", acl_refuse)
    FS._vider_observations()
    journal.unlink(missing_ok=True)
    assert MV.vault_get("HUB_JWT_SECRET") == VAL_RESERVE_1
    assert any(e.get("source") == "coffre_commun_transition" for e in _lire_journal(journal))


def test_garde_copie_reservee_system_reste_en_place(coffres, monkeypatch):
    assert MV.reserve_set("LAFORGE_ADMIN_TOKEN", VAL_RESERVE_1) is True
    monkeypatch.setattr(MV, "_sid_courant", lambda: "S-1-5-21-1-2-3-1009")
    assert MV.vault_set("LAFORGE_ADMIN_TOKEN", VAL_RESERVE_2) is False
    assert not MV.RESERVE_MACHINE_PATH.exists()
    assert not MV.VAULT_PATH.exists()
    assert MV.reserve_lire("LAFORGE_ADMIN_TOKEN") == (VAL_RESERVE_1, MV.RESERVE_TROUVE)


def _peupler_commun_avec_reserves(valeurs: dict[str, str]) -> None:
    import base64
    store = {
        k: base64.b64encode(_faux_protect(v.encode("utf-8"))).decode("ascii")
        for k, v in valeurs.items()
    }
    MV.VAULT_PATH.write_text(json.dumps(store, indent=1, sort_keys=True), encoding="utf-8")


def test_migrer_reserves_a_blanc_n_ecrit_rien_et_ne_liste_que_des_noms(coffres, capsys):
    _peupler_commun_avec_reserves({
        "FORGE_MCP_TOKEN": VAL_RESERVE_1,
        "HUB_JWT_SECRET": VAL_RESERVE_2,
        "NOKIDO_NR_ORDINAIRE": VAL_ORDINAIRE,
    })
    avant = MV.VAULT_PATH.read_text(encoding="utf-8")
    MV.RESERVE_MACHINE_PATH.parent.rmdir()

    assert MV.main(["migrer-reserves"]) == 0
    out = capsys.readouterr().out
    assert "FORGE_MCP_TOKEN" in out and "HUB_JWT_SECRET" in out
    assert "NOKIDO_NR_ORDINAIRE" not in out
    for secret in (VAL_RESERVE_1, VAL_RESERVE_2, VAL_ORDINAIRE):
        assert secret not in out
    assert not MV.RESERVE_MACHINE_PATH.parent.exists()
    assert MV.VAULT_PATH.read_text(encoding="utf-8") == avant


def test_migrer_reserves_appliquer_copie_verifie_et_retire_du_commun(coffres, capsys):
    _peupler_commun_avec_reserves({
        "FORGE_MCP_TOKEN": VAL_RESERVE_1,
        "HUB_JWT_SECRET": VAL_RESERVE_2,
        "NOKIDO_NR_ORDINAIRE": VAL_ORDINAIRE,
    })
    assert MV.main(["migrer-reserves", "--appliquer"]) == 0
    out = capsys.readouterr().out
    for secret in (VAL_RESERVE_1, VAL_RESERVE_2, VAL_ORDINAIRE):
        assert secret not in out

    store_rm = json.loads(MV.RESERVE_MACHINE_PATH.read_text(encoding="utf-8"))
    assert set(store_rm) == {"FORGE_MCP_TOKEN", "HUB_JWT_SECRET"}
    assert MV.vault_get("FORGE_MCP_TOKEN") == VAL_RESERVE_1
    assert MV.vault_get("HUB_JWT_SECRET") == VAL_RESERVE_2

    store_commun = json.loads(MV.VAULT_PATH.read_text(encoding="utf-8"))
    assert set(store_commun) == {"NOKIDO_NR_ORDINAIRE"}
    assert MV.vault_get("NOKIDO_NR_ORDINAIRE") == VAL_ORDINAIRE


def test_migrer_reserves_appliquer_echec_verification_n_en_retire_aucun(coffres, monkeypatch):
    _peupler_commun_avec_reserves({
        "FORGE_MCP_TOKEN": VAL_RESERVE_1,
        "HUB_JWT_SECRET": VAL_RESERVE_2,
        "NOKIDO_NR_ORDINAIRE": VAL_ORDINAIRE,
    })
    vrai_ecrire = MV._ecrire_fichier_coffre_sans_mkdir

    def ecriture_corrompue(chemin: Path, data: str) -> None:
        d = json.loads(data)
        d["HUB_JWT_SECRET"] = "AAAA"  # relecture echouera pour une cle sur deux
        vrai_ecrire(chemin, json.dumps(d))

    monkeypatch.setattr(MV, "_ecrire_fichier_coffre_sans_mkdir", ecriture_corrompue)
    assert MV.main(["migrer-reserves", "--appliquer"]) != 0
    store_commun = json.loads(MV.VAULT_PATH.read_text(encoding="utf-8"))
    assert set(store_commun) == {"FORGE_MCP_TOKEN", "HUB_JWT_SECRET", "NOKIDO_NR_ORDINAIRE"}


def test_posix_vault_delete_et_vault_list_traitent_coffre_machine_posix(tmp_path, monkeypatch):
    monkeypatch.setattr(MV, "_IS_WIN", False)
    monkeypatch.setattr(MV, "VAULT_PATH", tmp_path / "absent_win.dat")
    monkeypatch.delenv("LAFORGE_VAULT_PATH", raising=False)

    posix_dir = tmp_path / "posix_coffre"
    posix_dir.mkdir()
    monkeypatch.setattr(MV, "RESERVE_DIR", posix_dir)
    monkeypatch.setattr(MV, "RESERVE_PATH", posix_dir / "coffre_reserve.json")
    monkeypatch.setattr(MV, "_coffre_utilisateur_posix", lambda: tmp_path / "home" / "user.json")

    faux_kr = types.ModuleType("keyring")
    faux_kr.get_password = lambda _s, _k: None
    faux_kr.set_password = lambda _s, _k, _v: (_ for _ in ()).throw(OSError("pas de trousseau"))
    faux_kr.delete_password = lambda _s, _k: (_ for _ in ()).throw(OSError("pas de trousseau"))
    monkeypatch.setitem(sys.modules, "keyring", faux_kr)

    vrai_ecrire = MV._ecrire_posix
    monkeypatch.setattr(MV, "_ecrire_posix", lambda c, t, m, g=None: vrai_ecrire(c, t, m, None))
    monkeypatch.setattr(MV.os, "geteuid", lambda: 0, raising=False)

    assert MV.vault_set("CLE_POSIX_1", VAL_ORDINAIRE) is True
    assert MV.vault_set("CLE_POSIX_2", VAL_RESERVE_1) is True
    assert MV.vault_list() == ["CLE_POSIX_1", "CLE_POSIX_2"]

    # Non-root voit la liste (0640) mais ne peut pas supprimer du coffre machine root.
    monkeypatch.setattr(MV.os, "geteuid", lambda: 1000, raising=False)
    assert MV.vault_list() == ["CLE_POSIX_1", "CLE_POSIX_2"]
    assert MV.vault_delete("CLE_POSIX_1") is False
    assert MV.vault_get("CLE_POSIX_1") == VAL_ORDINAIRE

    # Root supprime du coffre machine POSIX ; list et get refletent le retrait.
    monkeypatch.setattr(MV.os, "geteuid", lambda: 0, raising=False)
    assert MV.vault_delete("CLE_POSIX_1") is True
    assert MV.vault_list() == ["CLE_POSIX_2"]
    assert MV.vault_get("CLE_POSIX_1") is None
    assert MV.vault_get("CLE_POSIX_2") == VAL_RESERVE_1
    assert MV.vault_delete("CLE_ABSENTE") is False
