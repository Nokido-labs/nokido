"""NR 08/12 -- coffre UTILISATEUR sous Windows (DPAPI portee utilisateur), lu par la couche « magasin personnel ».

Remede « secrets reserves lisibles par le bac », choix owner « 1 et 2 » : keyring est ABSENT de laforge_py314
(job_53daa7d088e5 sous le bac, refus de migrate_secrets_to_wcm sous LaForgeTrusted) -> la couche WCM de get_secret ne
servait jamais rien. Extension du coffre utilisateur POSIX (549b85d5, 14/10) a Windows : un fichier par compte dans
%LOCALAPPDATA%\\Nokido, chaque valeur chiffree DPAPI portee UTILISATEUR (illisible des autres comptes, et du bac qui
n'a pas de profil). DPAPI simulee ici (meme technique que test_coffre_reserve_nr). Aucune valeur n'est affichee.
"""
from __future__ import annotations

import importlib
import sys

import pytest

MV = importlib.import_module("nokido_agent.app.forge_machine_vault")
FS = importlib.import_module("nokido_agent.app.forge_secrets")
MIG = importlib.import_module("nokido_agent.tools.migrate_secrets_to_wcm")
VALEUR = "valeur-secrete-de-test-coffre-utilisateur"


@pytest.fixture
def coffre(tmp_path, monkeypatch):
    monkeypatch.setattr(MV, "_IS_WIN", True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    vus = []

    def proteger(plain, portee_machine=True):
        vus.append(portee_machine)
        return b"CHIFFRE:" + bytes(reversed(plain))

    def deproteger(cipher):
        assert cipher.startswith(b"CHIFFRE:")
        return bytes(reversed(cipher[len(b"CHIFFRE:"):]))

    monkeypatch.setattr(MV, "_protect", proteger)
    monkeypatch.setattr(MV, "_unprotect", deproteger)
    monkeypatch.setitem(sys.modules, "keyring", None)   # keyring absent, comme mesure
    yield tmp_path, vus


def test_aller_retour_chiffre_en_portee_utilisateur(coffre):
    tmp_path, vus = coffre
    assert MV.utilisateur_set("NOM_TEST", VALEUR) is True
    assert MV.utilisateur_lire("NOM_TEST") == VALEUR
    assert vus and not any(vus), "DPAPI doit etre en portee UTILISATEUR, jamais machine"
    fichiers = list((tmp_path / "local" / "Nokido").glob("*"))
    assert fichiers and all(VALEUR not in f.read_text(encoding="utf-8", errors="replace") for f in fichiers)


def test_nom_absent_vaut_none(coffre):
    assert MV.utilisateur_lire("JAMAIS_POSE") is None


def test_le_magasin_personnel_de_get_secret_lit_ce_coffre_sans_keyring(coffre):
    MV.utilisateur_set("NOM_TEST", VALEUR)
    assert FS._wcm("NOM_TEST") == VALEUR


def test_keyring_qui_refuse_l_ecriture_replie_sur_ce_coffre(coffre):
    """Mesure 08/12 : keyring installe, mais sous LaForgeTrusted (compte de service) set_password leve
    `pywintypes.error` -> ECHEC_ECRITURE 0/4. La copie doit aller au coffre utilisateur, que get_secret lit ensuite."""
    class KrRefuse:
        def get_password(self, _s, _k):
            return None

        def set_password(self, _s, _k, _v):
            raise OSError("trousseau refuse")

    res = MIG.migrer_depuis_coffre_machine(["NOM_TEST"], lire={"NOM_TEST": VALEUR}.get, kr=KrRefuse(),
                                           ecrire=lambda _l: None)
    assert res == {"NOM_TEST": "MIGRE_COFFRE_UTILISATEUR"}
    assert MV.utilisateur_lire("NOM_TEST") == VALEUR


def test_l_echec_dit_le_code_windows_jamais_le_message(coffre, monkeypatch):
    """Mesure 08/12 : sous LaForgeTrusted, trousseau (`pywintypes.error`) ET DPAPI utilisateur (`OSError`) refusent ;
    le type seul ne dit pas pourquoi. L'etat porte le code Windows, jamais le message brut."""
    class ErrTrousseau(Exception):
        def __init__(self):
            super().__init__(1312, "CredWrite", "message-qui-ne-doit-pas-sortir")
            self.winerror = 1312

    class KrRefuse:
        def get_password(self, _s, _k):
            return None

        def set_password(self, _s, _k, _v):
            raise ErrTrousseau()

    def proteger_refuse(plain, portee_machine=True):
        raise OSError("CryptProtectData failed (err 2)")

    monkeypatch.setattr(MV, "_protect", proteger_refuse)
    res = MIG.migrer_depuis_coffre_machine(["NOM_TEST"], lire={"NOM_TEST": VALEUR}.get, kr=KrRefuse(),
                                           ecrire=lambda _l: None)
    etat = res["NOM_TEST"]
    assert "err=1312" in etat and "err=2" in etat, etat
    assert "message-qui-ne-doit-pas-sortir" not in etat and VALEUR not in etat


def test_le_bilan_compte_le_repli_comme_un_succes():
    """08/12 : main() ne comptait pas MIGRE_COFFRE_UTILISATEUR -> une copie reussie par le repli sortait en ECHEC rc 1."""
    assert MIG.bilan({"A": "MIGRE_COFFRE_UTILISATEUR", "B": "MIGRE", "C": "DEJA_PRESENT"}) == (True, 3, 3)
    assert MIG.bilan({"A": "MIGRE_COFFRE_UTILISATEUR", "B": "ECHEC_ECRITURE (error err=1312)"}) == (False, 1, 2)


def test_les_prereglages_nomment_les_reserves_par_compte():
    """09/12 : la copie sous l'owner passe par une commande tray < 80 caracteres ; 5 noms ne tiennent pas en clair."""
    quatre = ["LAFORGE_SUPERVISOR_TOKEN", "MCP_DEV_SECRET", "LAFORGE_ADMIN_TOKEN", "LAFORGE_JWT_SECRET"]
    assert list(MIG.PREREGLAGES["trusted"]) == quatre
    assert list(MIG.PREREGLAGES["owner"]) == quatre + ["FORGE_MCP_TOKEN"]
    assert MIG.noms_demandes("", "owner") == quatre + ["FORGE_MCP_TOKEN"]
    assert MIG.noms_demandes("A, B", "") == ["A", "B"]


def test_la_migration_ecrit_dans_ce_coffre_quand_keyring_manque(coffre):
    res = MIG.migrer_depuis_coffre_machine(["NOM_TEST"], lire={"NOM_TEST": VALEUR}.get, ecrire=lambda _l: None)
    assert res == {"NOM_TEST": "MIGRE"}
    assert MV.utilisateur_lire("NOM_TEST") == VALEUR
