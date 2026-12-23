"""app/forge_audit_acl_coffre.py -- SEC-COF-012 : audit des ACL du coffre au demarrage du hub.

Compare la DACL effective des cibles coffre (fichiers secrets, dossier ProgramData,
pipe) a une empreinte attendue locale ``data/acl_coffre_attendu.json`` (non versionnee : identifiants de la machine).
L'empreinte attendue n'est ecrite QUE par la commande explicite ``--figer``, jamais
au demarrage.

Trois etats distincts par cible :
- ``CONFORME`` : empreinte identique a l'attendu.
- ``DIVERGENT`` : ACE ajoutee(s) et/ou retiree(s) nommees.
- ``ILLISIBLE`` : lecteur en echec, sortie vide ou attendu absent (jamais CONFORME).
"""

from __future__ import annotations

__FORGE_COLOR__ = "immunitaire/audit_acl_coffre"

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
# data/ (ignore par git, a cote du coffre) et JAMAIS config/ : la reference porte les chemins absolus et les comptes
# des ACE (machine, utilisateur) -- versionnee, elle partirait au push (revue 17/12).
CHEMIN_ATTENDU_DEFAUT = ROOT / "data" / "acl_coffre_attendu.json"
CHEMIN_COFFRE_PROGRAMDATA = Path("C:/ProgramData/NokidoCoffre/coffre_reserve.dat")
# Pas de cible « pipe » : le courtier du coffre (SEC-COF-018) n'est pas livre, aucun pipe nomme n'existe (17/12,
# recherche dans le depot) ; et icacls ne lit pas l'ACL d'un pipe nomme. A ajouter avec le courtier, par son lecteur.

ETAT_CONFORME = "CONFORME"
ETAT_DIVERGENT = "DIVERGENT"
ETAT_ILLISIBLE = "ILLISIBLE"


def cibles_coffre_defaut() -> Tuple[str, ...]:
    """Retourne les cibles coffre a auditer (secrets refuses au bac + coffre reserve ProgramData)."""
    from tools.forge_sandbox_setup import SECRETS_REFUSES_EXEC

    cibles: List[str] = [str(ROOT / rel) for rel in SECRETS_REFUSES_EXEC]
    cibles.append(str(CHEMIN_COFFRE_PROGRAMDATA))
    return tuple(cibles)


def _normaliser_ace(entree: Any) -> str:
    """Normalise une entree ACE (chaine icacls ou tuple/dict) en forme canonique."""
    if isinstance(entree, dict):
        sid = str(entree.get("sid") or entree.get("principal") or "").strip().lower()
        typ = str(entree.get("type") or "allow").strip().lower()
        droits = str(entree.get("droits") or "").strip().upper()
        heritage = str(entree.get("heritage") or "").strip().upper()
        return f"{sid}|{typ}|{droits}|{heritage}"
    if isinstance(entree, (tuple, list)):
        return "|".join(str(x).strip() for x in entree)
    texte = str(entree).strip()
    if not texte:
        return ""
    # Normaliser les espaces multiples pour une comparaison stable
    return " ".join(texte.split())


def extraire_aces(sortie: Any) -> List[str]:
    """Extrait et trie les ACE canoniques depuis une sortie icacls ou une liste."""
    if sortie is None:
        return []
    if isinstance(sortie, str):
        lignes = sortie.splitlines()
    elif isinstance(sortie, Iterable):
        lignes = list(sortie)
    else:
        return []

    aces: List[str] = []
    for brut in lignes:
        norm = _normaliser_ace(brut)
        if not norm:
            continue
        bas = norm.lower()
        # Ignorer les lignes de bilan icacls
        if bas.startswith("successfully processed") or bas.startswith("fichiers correctement"):
            continue
        aces.append(norm)
    return sorted(aces)


def empreinte_acl(entrees: Any) -> str:
    """Calcule le sha256 d'une forme canonique triee des ACE.

    L'ordre d'icacls ne modifie jamais l'empreinte.
    """
    aces = extraire_aces(entrees)
    canonique = "\n".join(aces)
    return hashlib.sha256(canonique.encode("utf-8")).hexdigest()


def _lecteur_icacls_defaut(cible: str) -> str:
    """Lecteur par defaut reutilisant ``tools.forge_sandbox_setup.icacls``."""
    from tools.forge_sandbox_setup import icacls

    return icacls(cible, timeout=30)


def charger_attendu(chemin: Path = CHEMIN_ATTENDU_DEFAUT) -> Optional[Dict[str, Any]]:
    """Charge le fichier JSON d'empreintes attendues, ou None s'il est absent/illisible."""
    if not chemin.exists():
        return None
    try:
        data = json.loads(chemin.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 -- illisible n'est pas absent : forme distincte, motif nomme
        return {"_illisible": "%s: %s" % (type(exc).__name__, exc)}
    return data if isinstance(data, dict) else {"_illisible": "racine JSON non objet"}


def auditer_acl_coffre(
    lire: Optional[Callable[[str], Any]] = None,
    attendu: Optional[Dict[str, Any]] = None,
    cibles: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Audite les ACL de chaque cible coffre par rapport a l'empreinte attendue.

    Retourne un dict contenant ``etat_global`` (CONFORME | DIVERGENT | ILLISIBLE)
    et ``cibles`` (dict cible -> detail).
    """
    lecteur = lire if lire is not None else _lecteur_icacls_defaut
    if attendu is None:
        attendu = charger_attendu()

    liste_cibles = list(cibles) if cibles is not None else list(cibles_coffre_defaut())
    resultats: Dict[str, Dict[str, Any]] = {}
    etat_global = ETAT_CONFORME

    if not isinstance(attendu, dict) or not isinstance(attendu.get("cibles"), dict):
        motif = ("attendu_illisible: %s" % attendu["_illisible"]) if isinstance(attendu, dict) and \
            attendu.get("_illisible") else "attendu_absent"
        for c in liste_cibles:
            resultats[c] = {
                "etat": ETAT_ILLISIBLE,
                "motif": motif,
            }
        return {
            "etat_global": ETAT_ILLISIBLE,
            "motif": motif,
            "cibles": resultats,
        }

    attendus_cibles: Dict[str, Any] = attendu["cibles"]

    for cible in liste_cibles:
        if cible not in attendus_cibles:
            resultats[cible] = {
                "etat": ETAT_ILLISIBLE,
                "motif": "cible_absente_de_l_attendu",
            }
            if etat_global == ETAT_CONFORME:
                etat_global = ETAT_ILLISIBLE
            continue

        try:
            brut = lecteur(cible)
        except Exception as exc:
            resultats[cible] = {
                "etat": ETAT_ILLISIBLE,
                "motif": f"erreur_lecture: {type(exc).__name__}: {exc}",
            }
            if etat_global == ETAT_CONFORME:
                etat_global = ETAT_ILLISIBLE
            continue

        aces_actuelles = extraire_aces(brut)
        if not aces_actuelles:
            resultats[cible] = {
                "etat": ETAT_ILLISIBLE,
                "motif": "sortie_vide_ou_illisible",
            }
            if etat_global == ETAT_CONFORME:
                etat_global = ETAT_ILLISIBLE
            continue

        empreinte_actuelle = empreinte_acl(aces_actuelles)
        ref = attendus_cibles[cible]
        empreinte_ref = ref.get("empreinte") if isinstance(ref, dict) else str(ref)
        aces_ref = sorted(ref.get("aces", [])) if isinstance(ref, dict) else []

        if empreinte_actuelle == empreinte_ref:
            resultats[cible] = {
                "etat": ETAT_CONFORME,
                "empreinte": empreinte_actuelle,
            }
        else:
            set_act = set(aces_actuelles)
            set_ref = set(aces_ref)
            ajoutees = sorted(set_act - set_ref)
            retirees = sorted(set_ref - set_act)
            resultats[cible] = {
                "etat": ETAT_DIVERGENT,
                "empreinte_actuelle": empreinte_actuelle,
                "empreinte_attendue": empreinte_ref,
                "ajoutees": ajoutees,
                "retirees": retirees,
            }
            etat_global = ETAT_DIVERGENT

    return {
        "etat_global": etat_global,
        "cibles": resultats,
    }


def controler_au_demarrage(
    logger=None,
    lire: Optional[Callable[[str], Any]] = None,
    attendu: Optional[Dict[str, Any]] = None,
    cibles: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Point d'appel non bloquant au demarrage du hub. N'ecrit jamais l'attendu."""
    rapport = auditer_acl_coffre(lire=lire, attendu=attendu, cibles=cibles)
    etat = rapport.get("etat_global", ETAT_ILLISIBLE)
    if logger is not None:
        try:
            if etat == ETAT_DIVERGENT:
                logger.critical("[audit_acl_coffre] DIVERGENCE ACL coffre detectee: %s", rapport)
            elif etat == ETAT_ILLISIBLE:
                logger.warning("[audit_acl_coffre] ACL coffre ILLISIBLE: %s", rapport.get("motif", ""))
            else:
                logger.info("[audit_acl_coffre] ACL coffre CONFORME (%d cibles)", len(rapport.get("cibles", {})))
        except Exception:  # noqa: BLE001  # muet-ok : le journal lui-meme en echec, rien a dire de plus ; boot jamais bloque
            pass
    return rapport


def figer_attendu(
    chemin: Path = CHEMIN_ATTENDU_DEFAUT,
    lire: Optional[Callable[[str], Any]] = None,
    cibles: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Ecrit le fichier JSON d'empreintes attendues (commande explicite --figer uniquement)."""
    lecteur = lire if lire is not None else _lecteur_icacls_defaut
    liste_cibles = list(cibles) if cibles is not None else list(cibles_coffre_defaut())
    cibles_data: Dict[str, Dict[str, Any]] = {}

    illisibles: List[str] = []
    for cible in liste_cibles:
        try:
            aces = extraire_aces(lecteur(cible))
        except Exception as exc:  # noqa: BLE001 -- dit, puis refus global ci-dessous
            aces, motif = [], "%s: %s" % (type(exc).__name__, exc)
        else:
            motif = "sortie vide"
        if not aces:
            # Figer l'empreinte d'une liste VIDE ferait d'une cible illisible une reference « conforme ».
            illisibles.append("%s (%s)" % (cible, motif))
            continue
        cibles_data[cible] = {
            "empreinte": empreinte_acl(aces),
            "aces": aces,
        }

    if illisibles:
        raise RuntimeError("figer refuse, cible(s) illisible(s) : " + " ; ".join(illisibles))
    payload = {
        "version": 1,
        "cibles": cibles_data,
    }
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Audit des ACL du coffre (SEC-COF-012).")
    parser.add_argument("--figer", action="store_true", help="Fige les empreintes actuelles dans config/.")
    parser.add_argument("--fichier", type=Path, default=CHEMIN_ATTENDU_DEFAUT, help="Chemin du JSON attendu.")
    args = parser.parse_args(argv)

    if args.figer:
        payload = figer_attendu(chemin=args.fichier)
        print(f"Empreintes figees ({len(payload['cibles'])} cibles) -> {args.fichier}")
        return 0

    rapport = auditer_acl_coffre(attendu=charger_attendu(args.fichier))
    print(json.dumps(rapport, indent=2, ensure_ascii=False))
    return 0 if rapport["etat_global"] == ETAT_CONFORME else 1


if __name__ == "__main__":
    sys.exit(main())
