"""app/forge_machine_vault.py - coffre de secrets cross-OS.

POURQUOI UN NOUVEAU MODULE (anti-duplication) :
  forge_secrets.py est une FACADE haut-niveau (chaine de priorite). Le
  stockage backend est ce module bas-niveau qui merite son unite testable.

BACKENDS PAR OS :
  - Windows : DPAPI avec flag CRYPTPROTECT_LOCAL_MACHINE (ctypes pur, zero dep).
              Chiffre avec la cle MACHINE -> dechiffrable par tout compte local.
              Permet aux comptes service sandbox de lire sans WCM per-user.
  - macOS / Linux, process root (installation systeme) : fichier 0640
              root:nokido-sbx (`_coffre_machine_posix`), voir plus bas.
  - macOS / Linux, utilisateur : trousseau via `keyring` (service="Nokido_Vault" :
              Keychain, Secret Service). Quand le trousseau REFUSE (poste sans
              session graphique, CI, conteneur : mesure du 2026-10-14, parcours
              paquet Ubuntu et macOS), repli sur un fichier 0600 de l'utilisateur
              (`_coffre_utilisateur_posix`), DIT a la premiere ecriture. Base64 :
              un encodage, la protection est le mode -- comme le fichier root.
              (L'ancien texte promettait un repli AES-GCM derive de
              `LAFORGE_VAULT_KEY` : il n'a jamais ete ecrit.)

STORE : `data/machine_vault.dat` — JSON {cle: base64(blob_chiffre)}. Toujours
  utilise sur Windows pour partager entre comptes service.

COFFRE RESERVE (2026-09-28) : `C:/ProgramData/NokidoCoffre/coffre_reserve.dat`,
  meme format, mais scelle en portee UTILISATEUR sous SYSTEM, dans un dossier a
  ACL SYSTEM + Administrateurs posee par l'owner. Pour les seuls noms reserves
  (jeton maitre, jetons admin et superviseur, secret JWT, cles dediees). Voir
  `reserve_lire` / `reserve_set` / `_garde_copie_reservee`.

CLI :
  python -m app.forge_machine_vault test          # roundtrip
  python -m app.forge_machine_vault list
  python -m app.forge_machine_vault get -k CLE
  python -m app.forge_machine_vault set -k CLE
  python -m app.forge_machine_vault del -k CLE
  python -m app.forge_machine_vault migrer-reserves [--appliquer]

API ajoutee depuis le 2026-09-22 (premiere ligne de la docstring de chaque symbole) :
- `reserve_lire` — (valeur, etat) d'une cle du coffre reserve. Ne leve jamais.
- `reserve_list` — (noms, etat) du coffre reserve -- jamais les valeurs.
- `reserve_set` — Scelle `value` dans le coffre reserve (SYSTEM). True ssi verifie par relecture.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
from ctypes import wintypes
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
VAULT_PATH = ROOT / "data" / "machine_vault.dat"
# SEC-COF-021 : le chemin REEL, fige au chargement. Un test qui redirige `VAULT_PATH` (monkeypatch) ecrit ailleurs ;
# un test qui ne le redirige pas ne doit jamais atteindre celui-ci.
VAULT_PATH_REEL = VAULT_PATH

# Etape 2b (decision owner 18/12) : second fichier machine a ACL (SYSTEM, Administrateurs, user en modification,
# LaForgeTrusted en lecture ; AUCUN compte de bac) pour les noms reserves (`forge_secrets.NOMS_RESERVES`).
RESERVE_MACHINE_DIR = Path(r"C:\ProgramData\NokidoReserveMachine")
RESERVE_MACHINE_PATH = RESERVE_MACHINE_DIR / "coffre_reserve_machine.dat"
RESERVE_MACHINE_PATH_REEL = RESERVE_MACHINE_PATH


def _resoudre_chemin_ref(chemin: Path) -> Path:
    try:
        return Path(chemin).resolve()
    except OSError:
        return Path(os.path.abspath(os.fspath(chemin)))


def ecriture_coffre_reel_refusee(chemin) -> bool:
    """SEC-COF-021 : sous pytest (PYTEST_CURRENT_TEST pose), toute ecriture vers le VRAI coffre machine
    (commun ou reserve machine) est refusee.
    Mesure 15/12 : des tests lisaient/ecrivaient le vrai coffre faute de redirection. Hors pytest : False (inchange)."""
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        return False
    try:
        cible = Path(chemin).resolve()
    except OSError:
        return True  # chemin illisible sous pytest : fail-closed
    reels = {_resoudre_chemin_ref(VAULT_PATH_REEL), _resoudre_chemin_ref(RESERVE_MACHINE_PATH_REEL)}
    return cible in reels

_IS_WIN = sys.platform == "win32"
_IS_MAC = sys.platform == "darwin"
_IS_LINUX = sys.platform.startswith("linux")
_KEYRING_SERVICE = "Nokido_Vault"  # macOS Keychain / Linux Secret Service service name
# Pourquoi le dernier `_keyring_set` a echoue (type d'exception, jamais son texte) : le repli le dit.
_KEYRING_ECHEC: dict = {"raison": None}

CRYPTPROTECT_UI_FORBIDDEN = 0x01
CRYPTPROTECT_LOCAL_MACHINE = 0x04


def _keyring_get(key: str) -> Optional[str]:
    """Backend macOS Keychain / Linux libsecret via `keyring`. None si lib absente."""
    try:
        import keyring  # type: ignore

        return keyring.get_password(_KEYRING_SERVICE, key)
    except Exception:
        return None


def _keyring_set(key: str, value: str) -> bool:
    try:
        import keyring  # type: ignore

        keyring.set_password(_KEYRING_SERVICE, key, value)
        if _keyring_get(key) == value:
            return True
        _KEYRING_ECHEC["raison"] = "relecture differente"
        return False
    except Exception as e:  # noqa: BLE001 -- trousseau absent ou verrouille : la raison est gardee pour le repli
        _KEYRING_ECHEC["raison"] = type(e).__name__
        return False


def _keyring_delete(key: str) -> bool:
    try:
        import keyring  # type: ignore

        keyring.delete_password(_KEYRING_SERVICE, key)
        return True
    except Exception:
        return False


class _Blob(ctypes.Structure):
    """DATA_BLOB — paire (taille, pointeur) attendue par l'API DPAPI."""

    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _drapeaux_protection(portee_machine: bool = True) -> int:
    """Drapeaux de `CryptProtectData`. Portee MACHINE : tout compte local dechiffre.
    Portee UTILISATEUR (coffre reserve) : seul le compte qui a scelle dechiffre."""
    return (CRYPTPROTECT_LOCAL_MACHINE if portee_machine else 0) | CRYPTPROTECT_UI_FORBIDDEN


# MEM-DPAPI-001 (17/12) : entropie supplementaire (`pOptionalEntropy`) des nouvelles ecritures qui la demandent
# (originaux de la membrane) ; `_unprotect` l'essaie toujours en premier. Constante
# NON secrete, par construction : elle lie le blob a ce code (un autre programme du meme compte qui appelle
# CryptUnprotectData sans elle est refuse) ; elle ne remplace ni la portee ni l'ACL. Changer cette valeur rend
# illisibles les blobs scelles avec elle : ne jamais la modifier sans migration.
ENTROPIE_DPAPI = b"nokido/forge_machine_vault/dpapi-entropie/v1"


def _blob_de(octets: Optional[bytes]):
    """(DATA_BLOB, buffer) ; le buffer DOIT rester vivant pendant l'appel API (piege ctypes)."""
    if octets is None:
        return None, None
    buf = ctypes.create_string_buffer(octets, len(octets))
    return _Blob(len(octets), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


# OpenSSF crypto_floss (owner 19/12 « la solution la plus securisee ») : hors Windows, pas de DPAPI -> MISE AU COFFRE.
# Cle d'enveloppe AES-256 conservee au TROUSSEAU du systeme (libsecret via `keyring`, libre), jamais dans un fichier ni
# une variable ; trousseau absent = refus (fail-closed). Windows garde DPAPI (cle liee au compte/machine, non extractible).
_NKV_PREFIXE = b"NKV1"
_NKV_CLE = "NOKIDO_CLE_ENVELOPPE_V1"


def _cle_enveloppe(creer: bool) -> bytes:
    import base64
    import secrets as _sec
    try:
        import keyring  # type: ignore
        valeur = keyring.get_password(_KEYRING_SERVICE, _NKV_CLE)
        if not valeur and creer:
            keyring.set_password(_KEYRING_SERVICE, _NKV_CLE, base64.b64encode(_sec.token_bytes(32)).decode("ascii"))
            valeur = keyring.get_password(_KEYRING_SERVICE, _NKV_CLE)  # relecture : la valeur conservee fait foi
    except Exception as exc:
        raise OSError(f"trousseau du systeme indisponible ({type(exc).__name__})") from exc
    if not valeur:
        raise OSError("cle d'enveloppe absente du trousseau")
    cle = base64.b64decode(valeur)
    if len(cle) != 32:
        raise OSError("cle d'enveloppe invalide")
    return cle


def _enveloppe_chiffrer(plain: bytes, entropie: Optional[bytes]) -> bytes:
    """`NKV1` + drapeau entropie + nonce 96 bits + AES-256-GCM(cle d'enveloppe), l'entropie servant d'AAD."""
    import secrets as _sec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = _sec.token_bytes(12)
    ct = AESGCM(_cle_enveloppe(True)).encrypt(nonce, bytes(plain), entropie or b"")
    return _NKV_PREFIXE + (b"\x01" if entropie else b"\x00") + nonce + ct


def _enveloppe_dechiffrer(blob: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if len(blob) < len(_NKV_PREFIXE) + 1 + 12 + 16:
        raise OSError("blob d'enveloppe tronque")
    drapeau, nonce, ct = blob[4:5], blob[5:17], blob[17:]
    aad = ENTROPIE_DPAPI if drapeau == b"\x01" else b""
    return AESGCM(_cle_enveloppe(False)).decrypt(nonce, ct, aad)


def _protect(plain: bytes, portee_machine: bool = True, entropie: Optional[bytes] = None) -> bytes:
    """Chiffre via DPAPI, scope MACHINE par defaut (le coffre machine est lu par d'autres comptes locaux :
    runner CI, comptes de bac -- contrat dit dans `resoudre_chemin_coffre`), UTILISATEUR pour le coffre
    reserve et les originaux de la membrane. Entropie : OPT-IN par appelant (`ENTROPIE_DPAPI`, MEM-DPAPI-001,
    les originaux de la membrane). Pas par defaut : un lecteur sur un code anterieur (runner CI sur un vieux
    commit, process non redemarre) rendrait « secret absent » sur un blob neuf du coffre machine.
    Hors Windows : mise au coffre (`_enveloppe_chiffrer`, cle au trousseau du systeme), crypto_floss 19/12."""
    import sys as _sys
    if _sys.platform != "win32":
        return _enveloppe_chiffrer(plain, entropie)
    blob_in, _buf = _blob_de(plain)
    blob_ent, _buf_ent = _blob_de(entropie)
    blob_out = _Blob()
    flags = _drapeaux_protection(portee_machine)
    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(blob_in), None, ctypes.byref(blob_ent) if blob_ent is not None else None,
        None, None, flags, ctypes.byref(blob_out)
    )
    if not ok:
        raise OSError(f"CryptProtectData failed (err {ctypes.GetLastError()})")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def _dpapi_dechiffrer(cipher: bytes, entropie: Optional[bytes]) -> bytes:
    """Un seul essai de CryptUnprotectData avec `entropie` donnee (None = sans). OSError si refuse."""
    blob_in, _buf = _blob_de(cipher)
    blob_ent, _buf_ent = _blob_de(entropie)
    blob_out = _Blob()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(blob_in), None, ctypes.byref(blob_ent) if blob_ent is not None else None,
        None, None, CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(blob_out)
    )
    if not ok:
        raise OSError(f"CryptUnprotectData failed (err {ctypes.GetLastError()})")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def _unprotect(cipher: bytes) -> bytes:
    """Dechiffre un blob DPAPI. Essai AVEC l'entropie (blobs neufs, MEM-DPAPI-001), puis SANS : les blobs
    scelles avant le 17/12 (sans entropie, portee machine) restent lisibles -- la portee est inscrite dans le
    blob, la lecture n'a pas a la connaitre. Aucune migration : un blob ancien n'est reecrit qu'a sa
    prochaine ecriture. Blob `NKV1` = mise au coffre hors Windows (cle d'enveloppe au trousseau)."""
    import sys as _sys
    if bytes(cipher).startswith(_NKV_PREFIXE):
        return _enveloppe_dechiffrer(bytes(cipher))
    if _sys.platform != "win32":
        raise OSError("blob DPAPI illisible hors Windows")
    try:
        return _dpapi_dechiffrer(cipher, ENTROPIE_DPAPI)
    except OSError:
        return _dpapi_dechiffrer(cipher, None)


# Variable d'environnement qui dit OU LIRE le coffre quand le module ne vit pas
# a cote de lui. Elle ne transporte JAMAIS de valeur : un chemin, rien d'autre.
_ENV_CHEMIN_COFFRE = "LAFORGE_VAULT_PATH"


def resoudre_chemin_coffre(defaut, override, existe):
    """(chemin, motif) — ou LIRE le coffre. Aucune valeur de secret n'entre ici.

    MESURE 2026-09-16, et c'est le chainon manquant de la CI. `VAULT_PATH` est
    calcule a cote du MODULE (`ROOT = Path(__file__).parent.parent`), or en CI
    le depot est clone dans le repertoire de travail du runner et `data/` est
    ignore par git : le coffre y est ABSENT. `forge_secrets.get_secret` descend
    alors ses quatre couches jusqu'a `os.environ`, donc jusqu'au secret CI --
    qui datait du 2026-07-03 et n'avait jamais ete renouvele. Le gate UI
    rapportait `TENTE_ET_REFUSE` la ou le meme jeton du coffre ETABLIT le login
    en local.

    CE QUI REND CE CORRECTIF SUR : le coffre est chiffre avec
    `CRYPTPROTECT_LOCAL_MACHINE`, donc tout compte de CETTE machine sait le
    dechiffrer, runner self-hosted compris. Ce qui manquait n'etait pas un
    secret mais un CHEMIN -- on cesse donc de faire voyager une valeur.

    DEUX REFUS, et ils sont dits plutot que silencieux :
      - un chemin RELATIF depend du repertoire courant, donc du hasard du
        lanceur : refuse ;
      - un chemin INEXISTANT ferait naitre un coffre VIDE ailleurs, et un
        coffre vide se lit exactement comme « ce secret n'existe pas ».

    ⚠️ LECTURE SEULE, par construction : `_save` reste sur `VAULT_PATH`. Lire
    un mauvais coffre donne un mauvais jeton, donc un login refuse et aucune
    fuite ; y ECRIRE deplacerait des secrets vers un emplacement dicte par
    l'environnement. Les deux directions ne se valent pas.
    """
    if not override:
        return defaut, "DEFAUT"
    candidat = Path(override)
    if not candidat.is_absolute():
        return defaut, "REFUSE_RELATIF"
    if not existe(candidat):
        return defaut, "REFUSE_ABSENT"
    return candidat, "OVERRIDE"


def chemin_coffre():
    """Le chemin de LECTURE effectif, override compris."""
    chemin, _motif = resoudre_chemin_coffre(
        VAULT_PATH, os.environ.get(_ENV_CHEMIN_COFFRE, "").strip(),
        lambda p: p.exists())
    return chemin


def _load() -> dict:
    """Charge le store JSON. Dict vide si absent ou illisible."""
    source = chemin_coffre()
    if not source.exists():
        return {}
    try:
        return json.loads(source.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _ecrire_fichier_coffre(chemin: Path, data: str) -> None:
    """Ecriture atomique (tmp + replace)."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.parent / (chemin.name + ".tmp")
    tmp.write_text(data, encoding="utf-8")
    tmp.replace(chemin)


def _ecrire_fichier_coffre_sans_mkdir(chemin: Path, data: str) -> None:
    """Ecriture atomique (tmp + replace) sans jamais creer le dossier parent (ACL owner)."""
    tmp = chemin.parent / (chemin.name + ".tmp")
    tmp.write_text(data, encoding="utf-8")
    tmp.replace(chemin)


def _lire_store_dpapi_etat(chemin: Path) -> tuple[dict, str]:
    """(store, etat) d'un fichier JSON DPAPI (`TROUVE`, `ABSENT`, `ACCES_REFUSE`, `ILLISIBLE`)."""
    try:
        texte = chemin.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, "ABSENT"
    except PermissionError:
        return {}, "ACCES_REFUSE"
    except OSError:
        return {}, "ILLISIBLE"
    try:
        store = json.loads(texte)
    except ValueError:
        return {}, "ILLISIBLE"
    if not isinstance(store, dict):
        return {}, "ILLISIBLE"
    return store, "TROUVE"


def _dechiffrer_entree_dpapi(enc: Optional[str]) -> Optional[str]:
    if not enc:
        return None
    try:
        return _unprotect(base64.b64decode(enc)).decode("utf-8")
    except Exception:
        return None


def _save(store: dict) -> bool:
    """Ecrit le store de maniere atomique. False (et dit) si l'ecriture vise le vrai coffre sous pytest (SEC-COF-021)."""
    if ecriture_coffre_reel_refusee(VAULT_PATH):
        print("[machine_vault] ecriture REFUSEE : vrai coffre sous pytest (SEC-COF-021)")
        return False
    _ecrire_fichier_coffre(VAULT_PATH, json.dumps(store, indent=1, sort_keys=True))
    return True


def available() -> bool:
    """True si un backend coffre est utilisable sur cet OS."""
    # Windows : DPAPI. macOS / Linux : trousseau, ou a defaut le fichier 0600 de l'utilisateur (2026-10-14).
    return True


def vault_get(key: str) -> Optional[str]:
    """Lit + dechiffre une cle. None si absente ou illisible."""
    val, source = _vault_get_brut_avec_source(key)
    _journaliser_si_reserve(key, val, source=source)
    return val


# Recensement direct IMPOSSIBLE dans ce process (forge_secrets inimportable) : compte et
# derniere cause, lisibles. Un `except: pass` rendait cette limite invisible (gate
# recidive « chemin d'erreur muet », 2026-09-28) ; la lecture du coffre, elle, reste
# toujours servie.
_RECENSEMENT_INDISPONIBLE: dict = {"n": 0, "derniere": None}


def _journaliser_si_reserve(key: str, val: Optional[str], source: str = "coffre_direct") -> None:
    """Etape 0 du correctif du coffre (owner 2026-09-28) : recense les lecteurs
    DIRECTS d'un nom reserve, ceux qui ne passent pas par `get_secret`, ainsi que
    le repli transitoire sur le coffre machine commun (`coffre_commun_transition`).

    La liste des noms et le journal vivent dans `forge_secrets` (une seule
    copie). Ne leve jamais, ne change jamais ce que `vault_get` rend. Si
    `forge_secrets` est inimportable dans ce process, ces lectures ne sont PAS
    recensees : c'est une limite dite, pas une absence de lecteur.
    """
    issue = "TROUVE" if val else "ABSENT_OU_ILLISIBLE"
    try:
        if source == "coffre_direct":
            from nokido_agent.app.forge_secrets import journaliser_lecture_directe
            journaliser_lecture_directe(key, issue)
            return
        from nokido_agent.app import forge_secrets as _fs
        if key not in _fs.NOMS_RESERVES:
            return
        mod = "INCONNU"
        f = sys._getframe(1)
        for _ in range(12):
            if f is None:
                break
            nom = os.path.basename(f.f_code.co_filename)
            if nom in ("forge_machine_vault.py", "forge_secrets.py"):
                f = f.f_back
                continue
            mod = nom
            break
        if _fs._CARTE_ORGANES_DEMANDEURS is None:
            _fs._CARTE_ORGANES_DEMANDEURS = _fs._charger_carte_organes()
        organe = _fs._CARTE_ORGANES_DEMANDEURS.get(mod) or "INCONNU"
        _fs._journaliser_reserve(key, issue, source, mod, organe)
    except Exception as exc:  # noqa: BLE001 -- l'observation ne casse jamais la lecture
        _RECENSEMENT_INDISPONIBLE["n"] += 1
        _RECENSEMENT_INDISPONIBLE["derniere"] = repr(exc)[:200]


def _vault_get_brut_avec_source(key: str) -> tuple[Optional[str], str]:
    """(valeur, source_recensement) sans journaliser. None si absente ou illisible."""
    if _IS_WIN:
        if _est_nom_reserve(key):
            store_rm, etat_rm = _lire_store_dpapi_etat(RESERVE_MACHINE_PATH)
            if etat_rm == "TROUVE" and key in store_rm:
                return _dechiffrer_entree_dpapi(store_rm.get(key)), "coffre_direct"
            val_commun = _dechiffrer_entree_dpapi(_load().get(key))
            if val_commun is not None:
                return val_commun, "coffre_commun_transition"
            return None, "coffre_direct"
        return _dechiffrer_entree_dpapi(_load().get(key)), "coffre_direct"
    # macOS / Linux : fichier machine (installation systeme root, owner 2026-10-09) s'il existe, sinon keyring
    try:
        enc = json.loads(_coffre_machine_posix().read_text(encoding="utf-8")).get(key)
        if enc:
            return base64.b64decode(enc).decode("utf-8"), "coffre_direct"
    except FileNotFoundError:
        pass  # muet-ok : pas d'installation systeme -- keyring, comme avant le 2026-10-09
    except (OSError, ValueError) as e:
        print(f"[machine_vault] coffre machine POSIX ILLISIBLE ({type(e).__name__}) -- repli keyring")
    # Le fichier utilisateur AVANT le trousseau : il n'existe que si le trousseau a refuse une ecriture, et une
    # ecriture reussie au trousseau en retire la cle -- un trousseau perime ne masque donc jamais la valeur neuve.
    enc = _lire_coffre_utilisateur()[0].get(key)
    if enc:
        try:
            return base64.b64decode(enc).decode("utf-8"), "coffre_direct"
        except ValueError:
            print(f"[machine_vault] coffre utilisateur : {key} INDECODABLE -- repli keyring")
    return _keyring_get(key), "coffre_direct"


def _vault_get_brut(key: str) -> Optional[str]:
    """Lecture sans recensement. None si absente ou illisible."""
    return _vault_get_brut_avec_source(key)[0]


def vault_set(key: str, value: str) -> bool:
    """Chiffre + stocke. True ssi verifie par relecture.

    Un nom reserve (`forge_secrets.NOMS_RESERVES`) sur Windows s'ecrit dans
    `RESERVE_MACHINE_PATH`, jamais dans `machine_vault.dat` (etape 2b).
    Une copie RESERVEE du meme nom est mise a jour D'ABORD, ou rien n'est ecrit
    (`_garde_copie_reservee`). Limite dite : si ce coffre-ci echoue APRES, la copie
    reservee porte deja la nouvelle valeur -- l'echec est rendu, pas masque.
    """
    reserve = _IS_WIN and _est_nom_reserve(key)
    cible_sec = RESERVE_MACHINE_PATH if reserve else VAULT_PATH
    if ecriture_coffre_reel_refusee(cible_sec):
        # AVANT la copie reservee : `_garde_copie_reservee` ecrit au coffre reserve reel (SEC-COF-021).
        print(f"[machine_vault] set {key} REFUSE : vrai coffre sous pytest (SEC-COF-021)")
        return False
    if _IS_WIN:
        garde = _garde_copie_reservee(key, value)
        if garde:
            print(f"[machine_vault] set {key} REFUSE : {garde}")
            return False
        if reserve:
            if not RESERVE_MACHINE_PATH.parent.is_dir():
                print(
                    f"[machine_vault] set {key} REFUSE : dossier coffre reserve machine absent "
                    f"({RESERVE_MACHINE_PATH.parent})"
                )
                return False
            ferme, motif = _dossier_windows_ferme(RESERVE_MACHINE_PATH.parent)
            if not ferme:
                print(f"[machine_vault] set {key} REFUSE : dossier coffre reserve machine non sur ({motif})")
                return False
            store_rm, etat_rm = _lire_store_dpapi_etat(RESERVE_MACHINE_PATH)
            if etat_rm not in ("TROUVE", "ABSENT"):
                print(f"[machine_vault] set {key} REFUSE : coffre reserve machine {etat_rm}")
                return False
            try:
                store_rm[key] = base64.b64encode(_protect(value.encode("utf-8"))).decode("ascii")
                _ecrire_fichier_coffre_sans_mkdir(
                    RESERVE_MACHINE_PATH, json.dumps(store_rm, indent=1, sort_keys=True)
                )
                store_relue, etat_relue = _lire_store_dpapi_etat(RESERVE_MACHINE_PATH)
                return etat_relue == "TROUVE" and _dechiffrer_entree_dpapi(store_relue.get(key)) == value
            except Exception as e:  # noqa: BLE001
                print(f"[machine_vault] set {key} REFUSE : ecriture coffre reserve machine ({type(e).__name__})")
                return False
        try:
            store = _load()
            store[key] = base64.b64encode(_protect(value.encode("utf-8"))).decode("ascii")
            if not _save(store):
                return False
            return vault_get(key) == value
        except Exception as e:  # noqa: BLE001
            print(f"[machine_vault] set {key} echec: {e}")
            return False
    # macOS / Linux : sous root (installation systeme, owner 2026-10-09), fichier 0640 root:nokido-sbx a l'image du
    # coffre machine Windows ; ailleurs keyring, comme avant.
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        garde = _garde_copie_reservee(key, value)
        if garde:
            print(f"[machine_vault] set {key} REFUSE : {garde}")
            return False
        if _est_nom_reserve(key):
            # Audit Cloudflare 18/12 (F-ea13b87582) : le coffre machine POSIX est 0640 groupe des bacs, en base64
            # clair ; un nom RESERVE (cles JWT/admin/HMAC) y devenait lisible par tout compte de bac. Il va au coffre
            # reserve (reserve_set, 0600 root), comme sous Windows ou il va a RESERVE_MACHINE_PATH.
            print(f"[machine_vault] set {key} REFUSE : nom reserve -- reserve_set (0600 root), jamais le coffre "
                  "machine lisible par le groupe des bacs")
            return False
        chemin = _coffre_machine_posix()
        try:
            store = json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else {}
            store[key] = base64.b64encode(value.encode("utf-8")).decode("ascii")
            chemin.parent.mkdir(parents=True, exist_ok=True)
            _ecrire_posix(chemin, json.dumps(store, indent=1, sort_keys=True), 0o640, GROUPE_BACS_POSIX)
            return _vault_get_brut(key) == value
        except (OSError, ValueError) as e:
            print(f"[machine_vault] set {key} echec: {type(e).__name__}")
            return False
    if _keyring_set(key, value):
        _retirer_du_coffre_utilisateur(key)  # une copie de repli ne survit pas a la valeur du trousseau
        return True
    return _repli_coffre_utilisateur(key, value)


def _lire_coffre_machine_posix() -> dict:
    """Store du coffre machine POSIX (`coffre_machine.json`). Vide si absent ou illisible."""
    chemin = _coffre_machine_posix()
    try:
        store = json.loads(chemin.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        print(f"[machine_vault] coffre machine POSIX ILLISIBLE ({type(e).__name__})")
        return {}
    if not isinstance(store, dict):
        print("[machine_vault] coffre machine POSIX ILLISIBLE (pas un objet JSON)")
        return {}
    return store


def _retirer_du_coffre_machine_posix(key: str) -> bool:
    """Retire `key` du coffre machine POSIX s'il y est present et que le process a le droit d'ecrire (root)."""
    chemin = _coffre_machine_posix()
    try:
        store = json.loads(chemin.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except (OSError, ValueError) as e:
        print(f"[machine_vault] coffre machine POSIX ILLISIBLE ({type(e).__name__}) -- retrait {key} impossible")
        return False
    if not isinstance(store, dict) or key not in store:
        return False
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        print(f"[machine_vault] coffre machine POSIX : retrait de {key} REFUSE (root requis)")
        return False
    del store[key]
    try:
        _ecrire_posix(chemin, json.dumps(store, indent=1, sort_keys=True), 0o640, GROUPE_BACS_POSIX)
        return True
    except OSError as e:
        print(f"[machine_vault] coffre machine POSIX : retrait de {key} ECHOUE ({type(e).__name__})")
        return False


def vault_delete(key: str) -> bool:
    """Retire une cle. True si elle existait ET qu'aucune copie RESERVEE ne la sert encore.

    Audit Cloudflare 18/12 (F-87e06a4fc1) : `get_secret` lit le coffre reserve (RESERVE_PATH) AVANT les autres ;
    une suppression qui l'oubliait rendait True alors que l'ancienne valeur restait servie a SYSTEM/root -- une
    revocation annoncee et non faite. La copie reservee est retiree (seul SYSTEM le peut) ou l'echec est RENDU.
    """
    try:
        _noms_r, _etat_r = reserve_list()
        copie_reservee = _etat_r == RESERVE_TROUVE and key in _noms_r
    except Exception:  # noqa: BLE001
        copie_reservee = False
    supprime_ailleurs = _vault_delete_hors_reserve(key)
    if copie_reservee and not reserve_delete(key):
        print(f"[machine_vault] del {key} INCOMPLET : la copie RESERVEE subsiste et reste servie -- "
              "revoquer sous SYSTEM (seul compte qui scelle ce coffre)")
        return False
    return supprime_ailleurs or copie_reservee


def reserve_delete(key: str) -> bool:
    """Retire une cle du coffre reserve. Memes gardes que `reserve_set` : seul SYSTEM le scelle. True ssi relue absente."""
    if ecriture_coffre_reel_refusee(RESERVE_PATH):
        print(f"[coffre_reserve] del {key} REFUSE : vrai coffre sous pytest (SEC-COF-021)")
        return False
    if not _IS_WIN and not _dossier_posix_ferme(RESERVE_PATH.parent):
        print(f"[coffre_reserve] del refuse : {RESERVE_PATH.parent} absent ou ouvert")
        return False
    sid = _sid_courant()
    if sid != RESERVE_COMPTE_SID:
        print(f"[coffre_reserve] del refuse : compte {sid or 'ILLISIBLE'} -- seul SYSTEM scelle ce coffre")
        return False
    store, etat = _lire_store_reserve()
    if etat != RESERVE_TROUVE or key not in store:
        return etat in (RESERVE_TROUVE, RESERVE_COFFRE_ABSENT)
    del store[key]
    try:
        texte = json.dumps(store, indent=1, sort_keys=True)
        if _IS_WIN:
            tmp = RESERVE_PATH.parent / (RESERVE_PATH.name + ".tmp")
            tmp.write_text(texte, encoding="utf-8")
            tmp.replace(RESERVE_PATH)
        else:
            _ecrire_posix(RESERVE_PATH, texte, 0o600)
    except Exception as e:  # noqa: BLE001
        print(f"[coffre_reserve] del {key} echec : {type(e).__name__}")
        return False
    return reserve_lire(key)[0] is None


def _vault_delete_hors_reserve(key: str) -> bool:
    """Retire une cle des coffres autres que le reserve. True si elle existait."""
    if _IS_WIN:
        supprime = False
        if _est_nom_reserve(key):
            store_rm, etat_rm = _lire_store_dpapi_etat(RESERVE_MACHINE_PATH)
            if etat_rm == "TROUVE" and key in store_rm:
                if ecriture_coffre_reel_refusee(RESERVE_MACHINE_PATH):
                    print(f"[machine_vault] del {key} REFUSE : vrai coffre sous pytest (SEC-COF-021)")
                    return False
                del store_rm[key]
                try:
                    _ecrire_fichier_coffre_sans_mkdir(
                        RESERVE_MACHINE_PATH, json.dumps(store_rm, indent=1, sort_keys=True)
                    )
                    supprime = True
                except OSError as e:
                    print(f"[machine_vault] del {key} echec coffre reserve machine ({type(e).__name__})")
                    return False
        store = _load()
        if key in store:
            del store[key]
            if _save(store):
                supprime = True
        return supprime
    du_machine = _retirer_du_coffre_machine_posix(key)
    du_trousseau = _keyring_delete(key)
    du_utilisateur = _retirer_du_coffre_utilisateur(key)
    return du_machine or du_utilisateur or du_trousseau


def vault_list() -> list[str]:
    """Noms des cles presentes (jamais les valeurs).
    Note: sur macOS/Linux le trousseau ne s'enumere pas de facon portable —
    hors Windows on rend le store DPAPI (vide), le coffre machine POSIX et le coffre fichier utilisateur."""
    if _IS_WIN:
        cles = set(_load().keys())
        store_rm, etat_rm = _lire_store_dpapi_etat(RESERVE_MACHINE_PATH)
        if etat_rm == "TROUVE":
            cles.update(store_rm.keys())
        return sorted(cles)
    return sorted(set(_load()) | set(_lire_coffre_machine_posix()) | set(_lire_coffre_utilisateur()[0]))


# --- Coffre RESERVE (etape 2a du correctif du coffre, go owner 2026-09-28) -----------
#
# MESURE du 2026-09-28 : `LaForgeSbxOffline` lisait dans CE coffre le jeton maitre, le
# secret de signature JWT et le jeton admin -- portee MACHINE, donc dechiffrables par
# tout compte local qui lit le fichier. Le coffre reserve pose DEUX verrous independants :
#   1. son dossier porte une ACL SYSTEM + Administrateurs, posee par l'OWNER. Ce module
#      ne le cree JAMAIS : cree ici, il heriterait l'ACL de ProgramData, qui laisse lire
#      les Utilisateurs ;
#   2. ses blobs sont scelles en portee UTILISATEUR sous SYSTEM : seul SYSTEM les
#      dechiffre, meme si l'ACL venait a s'ouvrir.
# Il ne sert que les noms reserves (`forge_secrets.NOMS_RESERVES`). En 2a, `get_secret`
# le lit D'ABORD, avec repli sur le coffre machine : on observe quelle source sert
# avant de fermer quoi que ce soit (la fermeture est l'etape 2b, go owner a part).
RESERVE_DIR = Path(r"C:\ProgramData\NokidoCoffre")
RESERVE_PATH = RESERVE_DIR / "coffre_reserve.dat"
# Le seul compte qui scelle : un blob scelle sous un autre compte serait INDECHIFFRABLE
# pour le hub, qui retomberait en silence sur le coffre machine.
RESERVE_COMPTE_SID = "S-1-5-18"

# --- Coffres hors Windows (decision owner du 2026-10-09, « Fichier root 0600 ») ---------------------
# Pas de DPAPI : la protection est celle du systeme de fichiers. Coffre RESERVE : dossier 0700 et fichier 0600 a
# root, le seul compte qui le lit (le superviseur root, equivalent de SYSTEM). Coffre MACHINE (noms non reserves :
# FORGE_TOKEN_<AGENT>, codes d'appariement), a l'image du coffre machine Windows lisible des comptes de service :
# fichier 0640 root:nokido-sbx quand le process est root, keyring sinon (poste de developpement, comme avant).
# Les valeurs y sont en base64 de leur texte : un ENCODAGE, pas un chiffrement -- dit ici pour qu'on ne s'y trompe pas.
if not _IS_WIN:
    RESERVE_DIR = Path("/Library/Application Support/Nokido/coffre" if sys.platform == "darwin"
                       else "/var/lib/nokido/coffre")
    RESERVE_PATH = RESERVE_DIR / "coffre_reserve.json"
GROUPE_BACS_POSIX = "nokido-sbx"


def _coffre_machine_posix() -> Path:
    return RESERVE_DIR.parent / "coffre_machine.json"


_SIDS_PROPRIETAIRES_RESERVE = ("S-1-5-18", "S-1-5-32-544")  # SYSTEM, BUILTIN\Administrateurs


def _dossier_windows_ferme(d: Path) -> tuple[bool, str]:
    """Audit Cloudflare 18/12 (F-33e81c0799) : un dossier du coffre reserve sous Windows doit appartenir a SYSTEM ou
    aux Administrateurs et ne pas etre un lien ni une jonction. Sans ce controle, un utilisateur standard pouvait
    creer C:\\ProgramData\\<dossier> AVANT le provisionnement (ProgramData accorde CreateSubdirectory) et recevoir
    les blobs reserves. Proprietaire illisible = (False, motif) : fail-closed. Mesure 18/12 : NokidoReserveMachine
    appartient a BUILTIN\\Administrateurs."""
    try:
        if os.path.islink(d) or (hasattr(d, "is_junction") and d.is_junction()):
            return False, "lien ou jonction"
        import win32security
        sd = win32security.GetFileSecurity(str(d), win32security.OWNER_SECURITY_INFORMATION)
        sid = win32security.ConvertSidToStringSid(sd.GetSecurityDescriptorOwner())
    except Exception as e:  # noqa: BLE001
        return False, f"proprietaire ILLISIBLE ({type(e).__name__})"
    if sid not in _SIDS_PROPRIETAIRES_RESERVE:
        return False, f"proprietaire {sid} (attendu : SYSTEM ou Administrateurs)"
    return True, sid


def _dossier_posix_ferme(d: Path) -> bool:
    """Dossier du coffre reserve hors Windows : a root, aucun droit pour le groupe ni pour les autres."""
    try:
        st = d.stat()
    except OSError:
        return False
    return st.st_uid == 0 and (st.st_mode & 0o077) == 0


def _ecrire_posix(chemin: Path, texte: str, mode: int, groupe: Optional[str] = None) -> None:
    """Ecriture atomique ; le mode est pose A LA CREATION, jamais un instant lisible par d'autres."""
    tmp = chemin.parent / (chemin.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(texte)
    os.chmod(tmp, mode)
    if groupe:
        try:
            import grp
            os.chown(tmp, 0, grp.getgrnam(groupe).gr_gid)
        except (ImportError, AttributeError, KeyError, OSError):
            pass  # muet-ok : sans le groupe des bacs, le fichier reste a root seul -- plus ferme, jamais plus ouvert
    tmp.replace(chemin)


# --- Coffre fichier de l'UTILISATEUR hors Windows (mesure du 2026-10-14) ------------------------------------------
# Parcours paquet sur les runners Ubuntu et macOS : `keyring` n'a pas de trousseau utilisable hors session graphique
# (Linux sans Secret Service, Keychain verrouille), `_keyring_set` avalait l'exception, le semis du jeton EDITOR
# rendait « NON ECRIT -- refuse ou sans effet » et toute la CLI tombait en ring 3. Repli : un fichier 0600 de
# l'utilisateur, dans un dossier 0700, ecrit seulement quand le trousseau refuse, et DIT. Meme posture que le coffre
# machine root (decision owner du 2026-10-09) : la protection est le mode du fichier, pas un chiffrement.
_REPLI_DIT: set = set()


def _coffre_utilisateur_posix() -> Path:
    # Nom historique : sert aussi sous Windows depuis le 08/12 (DPAPI portee utilisateur, voir utilisateur_set).
    if _IS_WIN:
        base = os.environ.get("LOCALAPPDATA", "")
        racine = Path(base) if base and os.path.isabs(base) else Path.home() / "AppData" / "Local"
        return racine / "Nokido" / "coffre_utilisateur.json"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Nokido" / "coffre_utilisateur.json"
    xdg = os.environ.get("XDG_DATA_HOME", "")
    base = Path(xdg) if xdg and os.path.isabs(xdg) else Path.home() / ".local" / "share"
    return base / "nokido" / "coffre_utilisateur.json"


def _lire_coffre_utilisateur() -> tuple:
    """(cles, lisible) du coffre fichier utilisateur ; absent = lisible et vide (aucun repli n'a encore servi)."""
    chemin = _coffre_utilisateur_posix()
    try:
        store = json.loads(chemin.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}, True
    except (OSError, ValueError) as e:
        print(f"[machine_vault] coffre utilisateur ILLISIBLE ({type(e).__name__}) : {chemin}")
        return {}, False
    if not isinstance(store, dict):
        print(f"[machine_vault] coffre utilisateur ILLISIBLE (pas un objet JSON) : {chemin}")
        return {}, False
    return store, True


def _ecrire_coffre_utilisateur(store: dict) -> None:
    chemin = _coffre_utilisateur_posix()
    chemin.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    _ecrire_posix(chemin, json.dumps(store, indent=1, sort_keys=True), 0o600)


def utilisateur_lire(key: str) -> Optional[str]:
    """Valeur du coffre UTILISATEUR (fichier du compte courant), ou None si le nom n'y est pas.

    Sous Windows chaque valeur est chiffree DPAPI portee UTILISATEUR : illisible des autres comptes et du bac (pas de
    profil). Un fichier illisible ou une valeur indechiffrable LEVE (UNKNOWN != NO : `_sonder` le dit ILLISIBLE).
    Remede « secrets reserves lisibles par le bac » (owner 08/12, « 1 et 2 ») ; NR test_coffre_utilisateur_windows_nr.
    """
    store, lisible = _lire_coffre_utilisateur()
    if not lisible:
        raise OSError("coffre utilisateur illisible")
    enc = store.get(key)
    if not enc:
        return None
    brut = base64.b64decode(enc)
    if _IS_WIN:
        brut = _unprotect(brut)
    return brut.decode("utf-8")


def utilisateur_set(key: str, value: str) -> bool:
    """Pose `key` dans le coffre UTILISATEUR (DPAPI portee utilisateur sous Windows). True ssi verifie par relecture."""
    store, lisible = _lire_coffre_utilisateur()
    if not lisible:
        print(f"[machine_vault] set {key} REFUSE : coffre utilisateur illisible -- jamais ecrase")
        return False
    brut = value.encode("utf-8")
    if _IS_WIN:
        brut = _protect(brut, portee_machine=False)
    store[key] = base64.b64encode(brut).decode("ascii")
    try:
        _ecrire_coffre_utilisateur(store)
        return utilisateur_lire(key) == value
    except OSError as e:
        print(f"[machine_vault] set {key} echec sur le coffre utilisateur ({type(e).__name__})")
        return False


def _repli_coffre_utilisateur(key: str, value: str) -> bool:
    """Trousseau indisponible : la cle va au fichier 0600 de l'utilisateur. True ssi verifie par relecture."""
    raison = _KEYRING_ECHEC.get("raison") or "inconnue"
    chemin = _coffre_utilisateur_posix()
    store, lisible = _lire_coffre_utilisateur()
    if not lisible:
        print(f"[machine_vault] set {key} REFUSE : trousseau indisponible ({raison}) et coffre utilisateur "
              f"illisible -- jamais ecrase : {chemin}")
        return False
    enc = base64.b64encode(value.encode("utf-8")).decode("ascii")
    store[key] = enc
    try:
        _ecrire_coffre_utilisateur(store)
    except OSError as e:
        print(f"[machine_vault] set {key} echec : trousseau ({raison}) puis coffre utilisateur ({type(e).__name__})")
        return False
    if str(chemin) not in _REPLI_DIT:
        _REPLI_DIT.add(str(chemin))
        print(f"[machine_vault] trousseau indisponible ({raison}) -- repli sur le coffre utilisateur 0600 : {chemin}")
    return _lire_coffre_utilisateur()[0].get(key) == enc


def _retirer_du_coffre_utilisateur(key: str) -> bool:
    """Retire `key` du fichier utilisateur s'il l'a. True si elle y etait. Jamais de reecriture d'un fichier illisible."""
    store, lisible = _lire_coffre_utilisateur()
    if not lisible or key not in store:
        return False
    del store[key]
    try:
        _ecrire_coffre_utilisateur(store)
    except OSError as e:
        print(f"[machine_vault] coffre utilisateur : retrait de {key} ECHOUE ({type(e).__name__})")
        return False
    return True


def _encoder_reserve(value: str) -> str:
    brut = value.encode("utf-8")
    return base64.b64encode(_protect(brut, portee_machine=False) if _IS_WIN else brut).decode("ascii")


def _decoder_reserve(enc: str) -> str:
    brut = base64.b64decode(enc)
    return (_unprotect(brut) if _IS_WIN else brut).decode("utf-8")

# Etats d'une lecture. ILLISIBLE n'est jamais ABSENT : un compte a qui l'ACL refuse le
# fichier ne sait PAS si la cle y est.
RESERVE_TROUVE = "TROUVE"
RESERVE_CLE_ABSENTE = "CLE_ABSENTE"
RESERVE_COFFRE_ABSENT = "COFFRE_ABSENT"
RESERVE_ACCES_REFUSE = "ACCES_REFUSE"
RESERVE_ILLISIBLE = "ILLISIBLE"
RESERVE_INDECHIFFRABLE = "INDECHIFFRABLE"
RESERVE_HORS_WINDOWS = "HORS_WINDOWS"
RESERVE_ETATS_ILLISIBLES = frozenset({
    RESERVE_ACCES_REFUSE, RESERVE_ILLISIBLE, RESERVE_INDECHIFFRABLE,
})


def _sid_courant() -> Optional[str]:
    """SID du compte du jeton de CE process (`S-1-5-18` = SYSTEM). None si illisible.

    Instances `WinDLL` PROPRES : poser des `argtypes` sur `ctypes.windll` les
    imposerait a tout le process, `_protect` compris.
    """
    if not _IS_WIN:
        # Hors Windows (owner 2026-10-09) : root est l'equivalent de SYSTEM -- rendu sous son identifiant pour que la
        # regle « seul ce compte scelle le coffre reserve » reste UNE ; tout autre compte se dit par son uid.
        euid = os.geteuid() if hasattr(os, "geteuid") else None
        return None if euid is None else (RESERVE_COMPTE_SID if euid == 0 else "uid:%d" % euid)
    try:
        advapi32 = ctypes.WinDLL("advapi32")
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        advapi32.OpenProcessToken.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        advapi32.GetTokenInformation.argtypes = [
            wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD)]
        advapi32.ConvertSidToStringSidW.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
        jeton = wintypes.HANDLE()
        if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), 0x0008,  # TOKEN_QUERY
                                         ctypes.byref(jeton)):
            return None
        try:
            taille = wintypes.DWORD(0)
            advapi32.GetTokenInformation(jeton, 1, None, 0, ctypes.byref(taille))  # TokenUser
            tampon = ctypes.create_string_buffer(taille.value)
            if not advapi32.GetTokenInformation(jeton, 1, ctypes.cast(tampon, ctypes.c_void_p),
                                                taille, ctypes.byref(taille)):
                return None
            # TOKEN_USER commence par SID_AND_ATTRIBUTES, dont le premier champ est le PSID.
            psid = ctypes.cast(tampon, ctypes.POINTER(ctypes.c_void_p))[0]
            texte = wintypes.LPWSTR()
            if not advapi32.ConvertSidToStringSidW(psid, ctypes.byref(texte)):
                return None
            try:
                return texte.value
            finally:
                kernel32.LocalFree(ctypes.cast(texte, ctypes.c_void_p))
        finally:
            kernel32.CloseHandle(jeton)
    except Exception:  # noqa: BLE001 -- ILLISIBLE se dit (None) ; jamais un « pas SYSTEM » invente
        return None


def _lire_store_reserve() -> tuple[dict, str]:
    """(store, etat) du coffre reserve. Ne leve jamais."""
    try:
        texte = RESERVE_PATH.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, RESERVE_COFFRE_ABSENT
    except PermissionError:
        return {}, RESERVE_ACCES_REFUSE
    except OSError:
        return {}, RESERVE_ILLISIBLE
    try:
        store = json.loads(texte)
    except ValueError:
        return {}, RESERVE_ILLISIBLE
    if not isinstance(store, dict):
        return {}, RESERVE_ILLISIBLE
    return store, RESERVE_TROUVE


def reserve_lire(key: str) -> tuple[Optional[str], str]:
    """(valeur, etat) d'une cle du coffre reserve. Ne leve jamais.

    Ne journalise pas : le guichet `forge_secrets.get_secret` note la source qui a servi.
    """
    store, etat = _lire_store_reserve()
    if etat != RESERVE_TROUVE:
        return None, etat
    enc = store.get(key)
    if not enc:
        return None, RESERVE_CLE_ABSENTE
    try:
        return _decoder_reserve(enc), RESERVE_TROUVE
    except Exception:  # noqa: BLE001 -- scelle pour un AUTRE compte, ou altere : illisible, pas absent
        return None, RESERVE_INDECHIFFRABLE


def reserve_list() -> tuple[list[str], str]:
    """(noms, etat) du coffre reserve -- jamais les valeurs."""
    store, etat = _lire_store_reserve()
    return sorted(store.keys()), etat


def reserve_set(key: str, value: str) -> bool:
    """Scelle `value` en portee UTILISATEUR dans le coffre reserve. True ssi verifie
    par relecture.

    Refuse -- False, et le dit -- hors SYSTEM, si le dossier manque (il se cree par
    l'owner, avec son ACL), ou si le coffre existant est illisible (l'ecraser perdrait
    ce qu'il contient).
    """
    if not _IS_WIN and not _dossier_posix_ferme(RESERVE_PATH.parent):
        print(f"[coffre_reserve] refuse : {RESERVE_PATH.parent} absent ou ouvert (attendu : a root, mode 0700)")
        return False
    sid = _sid_courant()
    if sid != RESERVE_COMPTE_SID:
        print(f"[coffre_reserve] refuse : compte {sid or 'ILLISIBLE'} -- seul SYSTEM scelle ce coffre")
        return False
    if not RESERVE_PATH.parent.is_dir():
        print(f"[coffre_reserve] refuse : {RESERVE_PATH.parent} absent -- il se cree par l'owner, avec son ACL")
        return False
    if _IS_WIN:
        ferme, motif = _dossier_windows_ferme(RESERVE_PATH.parent)
        if not ferme:
            # Observation d'abord : proprietaire de NokidoCoffre non mesure sous SYSTEM (illisible sous owner le 18/12).
            print(f"[coffre_reserve] AVERTISSEMENT : dossier {RESERVE_PATH.parent} non verifie ({motif}) -- "
                  "a rendre bloquant une fois le proprietaire mesure sous SYSTEM")
    store, etat = _lire_store_reserve()
    if etat not in (RESERVE_TROUVE, RESERVE_COFFRE_ABSENT):
        print(f"[coffre_reserve] refuse : coffre existant {etat}")
        return False
    try:
        store[key] = _encoder_reserve(value)
        texte = json.dumps(store, indent=1, sort_keys=True)
        if _IS_WIN:
            tmp = RESERVE_PATH.parent / (RESERVE_PATH.name + ".tmp")
            tmp.write_text(texte, encoding="utf-8")
            tmp.replace(RESERVE_PATH)
        else:
            _ecrire_posix(RESERVE_PATH, texte, 0o600)
    except Exception as e:  # noqa: BLE001
        print(f"[coffre_reserve] set {key} echec : {type(e).__name__}")
        return False
    return reserve_lire(key) == (value, RESERVE_TROUVE)


def _noms_reserves() -> Optional[frozenset[str]]:
    """Retourne `NOMS_RESERVES` depuis `forge_secrets` (unique source), ou None si inimportable."""
    try:
        from nokido_agent.app.forge_secrets import NOMS_RESERVES
        return NOMS_RESERVES
    except ImportError:
        # 04/12 (NR test_coffre_nom_reserve_hors_racine_nr) : lance en script hors de la racine du depot, le paquet-pont
        # `nokido_agent` n'etait pas au sys.path et TOUTE cle passait pour reservee. On retrouve la racine, une fois.
        import sys as _sys
        _racine = str(Path(__file__).resolve().parent.parent)
        if _racine not in _sys.path:
            _sys.path.insert(0, _racine)
        try:
            from nokido_agent.app.forge_secrets import NOMS_RESERVES
            return NOMS_RESERVES
        except Exception:  # noqa: BLE001 - import reellement casse
            return None
    except Exception:  # noqa: BLE001
        return None


def _est_nom_reserve(key: str) -> bool:
    """La liste vit dans `forge_secrets` (une seule copie). Inimportable = INCONNU,
    traite comme reserve : une ecriture de secret ne se decide pas sur une ignorance."""
    noms = _noms_reserves()
    return True if noms is None else (key in noms)


def _garde_copie_reservee(key: str, value: str) -> Optional[str]:
    """Motif de REFUS d'une ecriture au coffre machine, ou None.

    `get_secret` lit la copie RESERVEE avant ce coffre : l'ecrire ici seul la
    laisserait perimee, et le corps aurait deux verites -- SYSTEM l'ancienne valeur,
    les autres comptes la nouvelle (une rotation du jeton maitre casserait
    l'authentification en silence). Tant qu'une copie reservee existe, l'ecriture la
    met a jour d'abord, ou n'a pas lieu.
    """
    noms, etat = reserve_list()
    if etat in (RESERVE_COFFRE_ABSENT, RESERVE_HORS_WINDOWS):
        return None
    if etat == RESERVE_TROUVE:
        if key not in noms:
            return None
        if reserve_set(key, value):
            return None
        return "copie RESERVEE non mise a jour (seul SYSTEM la scelle) -- rien n'est ecrit"
    if _est_nom_reserve(key):
        return (f"coffre reserve {etat} pour ce compte : une copie reservee resterait "
                "peut-etre perimee -- ecrire sous SYSTEM")
    return None


def migrer_reserves(appliquer: bool = False) -> int:
    """Migre les noms reserves encore presents dans `VAULT_PATH` vers `RESERVE_MACHINE_PATH`.

    Sans `--appliquer` : liste les noms reserves presents dans `VAULT_PATH` (noms seuls, jamais de valeur).
    Avec `--appliquer` : copie vers `RESERVE_MACHINE_PATH`, verifie CHAQUE cle par relecture dechiffree,
    puis retire du coffre commun. Un echec de verification n'en retire aucun.
    """
    noms = _noms_reserves()
    if noms is None:
        print("[machine_vault] migrer-reserves REFUSE : NOMS_RESERVES indisponible")
        return 1
    store_commun, etat_commun = _lire_store_dpapi_etat(VAULT_PATH)
    if etat_commun == "ABSENT":
        print("[machine_vault] migrer-reserves : 0 nom(s) reserve(s) dans machine_vault.dat : []")
        return 0
    if etat_commun != "TROUVE":
        print(f"[machine_vault] migrer-reserves REFUSE : coffre commun {etat_commun}")
        return 1
    cles = sorted(k for k in store_commun if k in noms)
    if not appliquer:
        print(
            f"[machine_vault] migrer-reserves (a blanc) : {len(cles)} nom(s) reserve(s) "
            f"dans machine_vault.dat : {cles}"
        )
        return 0
    if not cles:
        print("[machine_vault] migrer-reserves : 0 nom(s) reserve(s) a migrer")
        return 0
    if ecriture_coffre_reel_refusee(RESERVE_MACHINE_PATH) or ecriture_coffre_reel_refusee(VAULT_PATH):
        print("[machine_vault] migrer-reserves REFUSE : vrai coffre sous pytest (SEC-COF-021)")
        return 1
    if not RESERVE_MACHINE_PATH.parent.is_dir():
        print(
            f"[machine_vault] migrer-reserves REFUSE : dossier coffre reserve machine absent "
            f"({RESERVE_MACHINE_PATH.parent})"
        )
        return 1
    store_rm, etat_rm = _lire_store_dpapi_etat(RESERVE_MACHINE_PATH)
    if etat_rm not in ("TROUVE", "ABSENT"):
        print(f"[machine_vault] migrer-reserves REFUSE : coffre reserve machine {etat_rm}")
        return 1
    valeurs: dict[str, str] = {}
    for k in cles:
        val = _dechiffrer_entree_dpapi(store_commun.get(k))
        if val is None:
            print(f"[machine_vault] migrer-reserves REFUSE : dechiffrement impossible pour {k}")
            return 1
        valeurs[k] = val
    nouveau_rm = dict(store_rm)
    for k in cles:
        if k in nouveau_rm:
            existant = _dechiffrer_entree_dpapi(nouveau_rm.get(k))
            if existant is None:
                print(f"[machine_vault] migrer-reserves REFUSE : entree deja presente illisible pour {k}")
                return 1
            if existant != valeurs[k]:
                print(f"[machine_vault] migrer-reserves REFUSE : conflit de valeur deja presente pour {k}")
                return 1
        else:
            try:
                nouveau_rm[k] = base64.b64encode(_protect(valeurs[k].encode("utf-8"))).decode("ascii")
            except Exception as e:  # noqa: BLE001
                print(
                    f"[machine_vault] migrer-reserves REFUSE : chiffrement impossible pour {k} "
                    f"({type(e).__name__})"
                )
                return 1
    try:
        _ecrire_fichier_coffre_sans_mkdir(
            RESERVE_MACHINE_PATH, json.dumps(nouveau_rm, indent=1, sort_keys=True)
        )
    except Exception as e:  # noqa: BLE001
        print(f"[machine_vault] migrer-reserves REFUSE : ecriture coffre reserve machine ({type(e).__name__})")
        return 1
    store_verif, etat_verif = _lire_store_dpapi_etat(RESERVE_MACHINE_PATH)
    if etat_verif != "TROUVE":
        print(f"[machine_vault] migrer-reserves ECHEC verification relecture ({etat_verif}) -- aucun retrait")
        return 1
    for k in cles:
        if _dechiffrer_entree_dpapi(store_verif.get(k)) != valeurs[k]:
            print(
                f"[machine_vault] migrer-reserves ECHEC verification relecture pour {k} "
                f"-- aucun retrait du coffre commun"
            )
            return 1
    for k in cles:
        store_commun.pop(k, None)
    if not _save(store_commun):
        print("[machine_vault] migrer-reserves ECHEC retrait du coffre commun")
        return 1
    print(
        f"[machine_vault] migrer-reserves : {len(cles)} nom(s) migre(s) et retire(s) "
        f"du coffre commun : {cles}"
    )
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    """CLI du coffre machine DPAPI.

    Entrypoint console `nokido-vault` (pyproject [project.scripts]). Le corps
    vivait dans le garde `__main__` : la cible declaree n'existait donc pas, et
    la commande installee par pip mourait en AttributeError (mesure 2026-08-27).
    """
    import argparse
    import getpass

    ap = argparse.ArgumentParser(description="Nokido coffre machine DPAPI")
    ap.add_argument("cmd", choices=["test", "list", "get", "set", "del", "migrer-reserves"])
    ap.add_argument("--key", "-k", help="Nom de la cle")
    ap.add_argument(
        "--appliquer",
        action="store_true",
        help="Pour migrer-reserves : copie, verifie puis retire du coffre commun",
    )
    a = ap.parse_args(argv)

    if not available():
        sys.exit("Aucun backend coffre disponible. Sur Linux/macOS, installe `keyring`: pip install keyring")

    if a.cmd == "test":
        ok = vault_set("__selftest__", "hello-machine-vault")
        rt = ok and vault_get("__selftest__") == "hello-machine-vault"
        vault_delete("__selftest__")
        print(f"roundtrip DPAPI machine-scope : {'OK' if rt else 'FAIL'}")
        sys.exit(0 if rt else 1)
    elif a.cmd == "list":
        keys = vault_list()
        print(f"{len(keys)} cle(s) : {keys}")
    elif a.cmd == "get" and a.key:
        v = vault_get(a.key)
        print(f"{a.key} = {'***' + v[-4:] if v else 'ABSENT'}")
    elif a.cmd == "set" and a.key:
        ok = vault_set(a.key, getpass.getpass(f"Valeur pour {a.key}: "))
        print("OK" if ok else "ECHEC")
    elif a.cmd == "del" and a.key:
        print("supprimee" if vault_delete(a.key) else "absente")
    elif a.cmd == "migrer-reserves":
        return migrer_reserves(appliquer=a.appliquer)
    else:
        sys.exit("usage: cmd [--key CLE]  (get/set/del exigent --key)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
