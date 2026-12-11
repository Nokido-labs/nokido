#!/usr/bin/env python
"""
migrate_secrets_to_wcm.py — Migration LaForge.env -> Windows Credential Manager
================================================================================
Cree le 2026-04-25 dans le cadre du durcissement secrets.

UTILISATION
-----------
    # Mode dry-run : montre ce qui serait fait, sans rien ecrire
    python tools/migrate_secrets_to_wcm.py --dry-run

    # Mode reel : pousse les nouveaux secrets dans WCM
    python tools/migrate_secrets_to_wcm.py

    # Mode "blanchir" : remplace les valeurs dans LaForge.env par des placeholders
    # (a faire SEULEMENT apres avoir verifie que tout marche en runtime)
    python tools/migrate_secrets_to_wcm.py --sanitize-env

POLITIQUE
---------
- Migre uniquement les secrets de KNOWN_SECRETS (forge_secrets.py)
- Si un secret existe deja dans WCM avec une valeur differente :
  par defaut SKIP (n'ecrase pas), --force pour ecraser
- Le fichier LaForge.env n'est jamais touche par defaut (--sanitize-env requis)
- Genere un rapport JSON dans sandbox/migration_report.json

Author-Agent: CLAUDE
Author-Channel: stdio
Author-Model: claude-opus-4.7
Author-Session: 2026-04-25-security-hardening
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

# Locate root + import forge_secrets
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from nokido_agent.app import forge_secrets


def parse_env_file(path: Path) -> dict:
    """Parse un .env, retourne {KEY: VALUE} en strippant guillemets et commentaires."""
    out = {}
    if not path.exists():
        return out
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        # Split sur premier =
        if "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip()
        # Retirer commentaires de fin de ligne (# apres la valeur)
        # Mais attention aux # dans des urls ou tokens — on ne split que si le # est precede d'un espace
        if " #" in val:
            val = val.split(" #")[0].rstrip()
        # Retirer guillemets externes
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        if key:
            out[key] = val
    return out


def is_placeholder(value: str) -> bool:
    """Detecte les valeurs qui ne sont pas de vrais secrets (commentees, vides, exemples)."""
    if not value:
        return True
    v = value.strip()
    # Patterns d'exemples
    if v.startswith(("AIza...", "sk-or-v1-...", "ghp_...", "hf_...", "tvly-...",
                     "<", "your_", "PLACEHOLDER", "xxx", "TODO", "EXEMPLE", "CHANGEME")):
        return True
    # Trop court (< 8 chars = pas un vrai token)
    if len(v) < 8:
        return True
    return False


def _keyring_reel():
    """Le keyring que lit get_secret (forge_secrets._wcm : keyring.get_password(SERVICE, ...)), ou None s'il manque.
    L'outil appelait un accesseur de forge_secrets retire depuis : AttributeError sur le vrai chemin (paye le 08/12)."""
    try:
        import keyring
    except ImportError:
        return None
    return keyring


ETATS_OK = frozenset({"MIGRE", "MIGRE_COFFRE_UTILISATEUR", "DEJA_PRESENT", "A_MIGRER"})

# 09/12 : noms reserves copies par compte (remede « secrets reserves lisibles par le bac ») ; la copie sous l'owner
# passe par une commande tray < 80 caracteres, ou 5 noms en clair ne tiennent pas. Noms seulement, jamais de valeur.
_RESERVES_TRUSTED = ("LAFORGE_SUPERVISOR_TOKEN", "MCP_DEV_SECRET", "LAFORGE_ADMIN_TOKEN", "LAFORGE_JWT_SECRET")
PREREGLAGES = {"trusted": _RESERVES_TRUSTED, "owner": _RESERVES_TRUSTED + ("FORGE_MCP_TOKEN",)}


def noms_demandes(liste: str, prereglage: str) -> list:
    """Noms a copier : la liste explicite (virgules) prime ; sinon le prereglage nomme (KeyError si inconnu)."""
    noms = [n.strip() for n in (liste or "").split(",") if n.strip()]
    return noms or (list(PREREGLAGES[prereglage]) if prereglage else [])


def bilan(res: dict) -> tuple:
    """(tout_ok, nb_ok, nb_total) sur les etats par nom. Le repli coffre utilisateur EST un succes (08/12)."""
    nb = sum(e in ETATS_OK for e in res.values())
    return nb == len(res), nb, len(res)


def _code_windows(e) -> str:
    """Code d'erreur Windows seul (jamais le message brut, qui pourrait porter une donnee) : ' err=N' ou ''.
    Mesure 08/12 : sous LaForgeTrusted, trousseau ET DPAPI portee utilisateur refusent ; le code dit pourquoi."""
    import re
    code = getattr(e, "winerror", None)
    if code is None and getattr(e, "args", None) and isinstance(e.args[0], int):
        code = e.args[0]
    if code is None:
        m = re.search(r"\(err (-?\d+)\)", str(e))
        code = m.group(1) if m else None
    return "" if code is None else " err=%s" % code


def migrer_depuis_coffre_machine(noms, dry_run: bool = False, force: bool = False, lire=None, kr=None,
                                 ecrire=print) -> dict:
    """Copie chaque nom du COFFRE MACHINE (DPAPI LocalMachine) vers le WCM du compte COURANT, puis relit pour verifier.

    Remede « secrets reserves lisibles par le bac » (owner 08/12, « Copies WCM, puis fermer ») : chaque lecteur
    legitime hors SYSTEM recoit SA copie, illisible des autres comptes, avant que le nom sorte de
    RESERVES_EN_TRANSITION. Aucune valeur n'est affichee, ni entiere ni prefixe : seulement un etat par nom.
    Etats : MIGRE, DEJA_PRESENT, DIFFERENT_NON_ECRASE, A_MIGRER (dry-run), ABSENT_DU_COFFRE, ECHEC_ECRITURE,
    ECHEC_VERIFICATION. NR test_migrer_coffre_machine_vers_wcm_nr.
    """
    if lire is None:
        from nokido_agent.app import forge_machine_vault
        lire = forge_machine_vault.vault_get
    import types
    from nokido_agent.app import forge_machine_vault as _mv
    # Coffre UTILISATEUR DPAPI du compte, que lit get_secret (forge_secrets._wcm) apres keyring. Choix owner « 1 et 2 ».
    coffre_u = types.SimpleNamespace(get_password=lambda _s, k: _mv.utilisateur_lire(k),
                                     set_password=lambda _s, k, v: _mv.utilisateur_set(k, v))
    kr = kr or _keyring_reel()
    if kr is None:
        kr = coffre_u   # keyring absent (mesure 08/12, laforge_py314)
        ecrire("  (keyring absent : coffre utilisateur DPAPI du compte)")
    res = {}
    for nom in noms:
        valeur = lire(nom)
        if not valeur:
            etat = "ABSENT_DU_COFFRE"
        else:
            existant = kr.get_password(forge_secrets.SERVICE, nom)
            if existant == valeur:
                etat = "DEJA_PRESENT"
            elif existant and not force:
                etat = "DIFFERENT_NON_ECRASE"
            elif dry_run:
                etat = "A_MIGRER"
            else:
                try:
                    kr.set_password(forge_secrets.SERVICE, nom, valeur)
                    etat = "MIGRE" if kr.get_password(forge_secrets.SERVICE, nom) == valeur else "ECHEC_VERIFICATION"
                except Exception as e:  # noqa: BLE001 - dit par nom, sans valeur
                    # Mesure 08/12 : sous LaForgeTrusted (compte de service) le trousseau leve `pywintypes.error`.
                    # Repli : le coffre utilisateur du meme compte, lu par get_secret juste apres keyring.
                    etat = "ECHEC_ECRITURE (%s%s)" % (type(e).__name__, _code_windows(e))
                    if kr is not coffre_u:
                        try:
                            ok = coffre_u.set_password(forge_secrets.SERVICE, nom, valeur)
                            if ok and coffre_u.get_password(forge_secrets.SERVICE, nom) == valeur:
                                etat = "MIGRE_COFFRE_UTILISATEUR"
                        except Exception as e2:  # noqa: BLE001 - dit par nom, sans valeur
                            etat += " puis coffre utilisateur (%s%s)" % (type(e2).__name__, _code_windows(e2))
        res[nom] = etat
        ecrire("  [%s] %s" % (nom, etat))
    return res


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Ne rien ecrire, juste analyser")
    parser.add_argument("--force", action="store_true", help="Ecrase WCM meme si valeur differente")
    parser.add_argument("--sanitize-env", action="store_true",
                        help="Remplace les valeurs dans LaForge.env par des placeholders apres migration")
    parser.add_argument("--env-file", default="LaForge.env",
                        help="Chemin du .env (defaut: LaForge.env a la racine)")
    parser.add_argument("--depuis-coffre-machine", default="", metavar="NOM1,NOM2",
                        help="Copie ces noms du coffre machine vers le WCM du compte courant (aucune valeur affichee)")
    parser.add_argument("--prereglage", default="", choices=["", *PREREGLAGES],
                        help="Noms reserves du compte (trusted|owner) pour --depuis-coffre-machine, sans les ecrire")
    args = parser.parse_args()

    if args.depuis_coffre_machine or args.prereglage:
        noms = noms_demandes(args.depuis_coffre_machine, args.prereglage)
        print("=== Coffre machine -> WCM du compte courant (%s) ===" % ("DRY-RUN" if args.dry_run else "LIVE"))
        res = migrer_depuis_coffre_machine(noms, dry_run=args.dry_run, force=args.force)
        ok, nb_ok, nb = bilan(res)
        print("BILAN %s %d/%d" % ("OK" if ok else "ECHEC", nb_ok, nb))
        sys.exit(0 if ok else 1)

    env_path = ROOT / args.env_file
    if not env_path.exists():
        print(f"FAIL: {env_path} introuvable", file=sys.stderr)
        sys.exit(1)

    print(f"=== Migration LaForge.env -> WCM ===")
    print(f"Source: {env_path}")
    print(f"Mode  : {'DRY-RUN' if args.dry_run else 'LIVE'}{' + sanitize' if args.sanitize_env else ''}")
    print()

    env_vars = parse_env_file(env_path)
    print(f"Variables trouvees dans .env : {len(env_vars)}\n")

    report = {
        "timestamp": datetime.now().isoformat(),
        "mode": "dry-run" if args.dry_run else "live",
        "env_file": str(env_path),
        "actions": []
    }

    kr = _keyring_reel()
    if kr is None:
        print("FAIL: keyring non installe. pip install keyring", file=sys.stderr)
        sys.exit(1)

    counts = {"migrated": 0, "skipped_same": 0, "skipped_diff": 0, "skipped_unknown": 0,
              "skipped_placeholder": 0, "errors": 0}

    for key, value in env_vars.items():
        # Filtrage 1 : nom connu
        if key not in forge_secrets.KNOWN_SECRETS:
            counts["skipped_unknown"] += 1
            continue

        # Filtrage 2 : valeur reelle ?
        if is_placeholder(value):
            counts["skipped_placeholder"] += 1
            report["actions"].append({"key": key, "action": "skip_placeholder"})
            continue

        # Test : deja dans WCM ?
        try:
            existing = kr.get_password(forge_secrets.SERVICE, key)
        except Exception as e:
            print(f"  [{key}] ERROR get_password: {e}")
            counts["errors"] += 1
            continue

        if existing is not None:
            if existing == value:
                print(f"  [{key}] SKIP (deja dans WCM, meme valeur)")
                counts["skipped_same"] += 1
                report["actions"].append({"key": key, "action": "skip_same"})
                continue
            else:
                if not args.force:
                    print(f"  [{key}] SKIP (deja dans WCM, valeur differente — utilise --force pour ecraser)")
                    counts["skipped_diff"] += 1
                    report["actions"].append({"key": key, "action": "skip_diff"})
                    continue
                # Force => on ecrase

        # Migration
        if args.dry_run:
            print(f"  [{key}] WOULD MIGRATE (length={len(value)})")
            report["actions"].append({"key": key, "action": "would_migrate"})
            counts["migrated"] += 1
        else:
            try:
                kr.set_password(forge_secrets.SERVICE, key, value)
                print(f"  [{key}] MIGRATED to WCM")
                report["actions"].append({"key": key, "action": "migrated"})
                counts["migrated"] += 1
            except Exception as e:
                print(f"  [{key}] ERROR set_password: {e}")
                counts["errors"] += 1
                report["actions"].append({"key": key, "action": "error", "error": str(e)})

    print()
    print("=== RECAP ===")
    for k, v in counts.items():
        print(f"  {k:25} {v}")
    
    report["counts"] = counts

    # Sanitize env file
    if args.sanitize_env and not args.dry_run:
        print()
        print("=== SANITIZATION LaForge.env ===")
        # Regex pour matcher KEY=VALUE et remplacer par KEY=__SECRET_IN_WCM__
        new_lines = []
        sanitized_keys = []
        for raw in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                new_lines.append(line)
                continue
            if "=" in stripped:
                key, _, _ = stripped.partition("=")
                key = key.strip()
                if key in forge_secrets.KNOWN_SECRETS and key in env_vars:
                    val = env_vars[key]
                    if not is_placeholder(val):
                        # Verif que c'est bien dans WCM avant de blanchir
                        try:
                            wcm_val = kr.get_password(forge_secrets.SERVICE, key)
                            if wcm_val == val or args.force:
                                line = f"{key}=__IN_WCM__  # migrated to Windows Credential Manager"
                                sanitized_keys.append(key)
                        except Exception:
                            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/migrate_secrets_to_wcm.py', 211, exc_info=True)
            new_lines.append(line)

        # Backup
        backup_path = env_path.with_suffix(env_path.suffix + f".bak.{int(datetime.now().timestamp())}")
        backup_path.write_text(env_path.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"Backup cree : {backup_path}")

        # Ecriture
        env_path.write_text("\n".join(new_lines), encoding="utf-8")
        print(f"Sanitized : {len(sanitized_keys)} cles blanchies dans {env_path}")
        for k in sanitized_keys:
            print(f"  - {k}")
        report["sanitized_keys"] = sanitized_keys
        report["backup"] = str(backup_path)

    # Rapport JSON
    report_path = ROOT / "sandbox" / "migration_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print()
    print(f"Rapport ecrit : {report_path}")


if __name__ == "__main__":
    main()
