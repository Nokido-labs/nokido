"""Garde des fichiers d'identifiants du profil owner : aucun ne doit etre lisible par un autre compte local.

Intent: MEM-EGRESS-004 (mesure 18/12, job_35e0304538b1) : le profil heritait de C:\\Users les droits Utilisateurs /
Tout le monde (lecture) et Utilisateurs authentifies (modification) ; les comptes de bac lisaient 7 fichiers
d'identifiants. L'owner a coupe l'heritage sur ces fichiers (fermer_identifiants_profil_18.ps1). Un CLI qui reecrit
son fichier par renommage (Claude Code : .claude.json, .credentials.json) le fait renaitre avec l'heritage : ce garde
le detecte. Il lit la DACL (lecture seule, jamais le contenu) et se lance sous le compte OWNER (un compte de bac ne lit
plus ces DACL : ILLISIBLE, jamais « ferme »).

Pourquoi un module neuf : introspect 18/12 sans sonde ACL de fichiers du profil ; forge_machine_vault._dossier_windows_ferme
juge le PROPRIETAIRE d'un dossier de coffre, pas les ACE de lecture de fichiers tiers.

Usage : forge_identifiants_profil_garde.py [--detail]   (rc 0 = tout ferme, 1 = ouvert, 2 = illisible)
"""
from __future__ import annotations

__FORGE_COLOR__ = "immunitaire/garde"

import os
import sys
from pathlib import Path

FICHIERS = (".git-credentials", ".claude/.credentials.json", ".claude.json", ".gitconfig", ".docker/config.json",
            ".kaggle/kaggle.json", ".copilot/config.json", ".codex/auth.json", ".ssh/id_rsa", ".ssh/id_ed25519")
# Groupes larges : jamais un droit de lecture sur un fichier d'identifiants.
SIDS_LARGES = {"S-1-1-0": "Tout le monde", "S-1-5-11": "Utilisateurs authentifies", "S-1-5-32-545": "Utilisateurs",
               "S-1-5-32-546": "Invites"}
PREFIXES_BAC = ("laforge", "codexsandbox", "nokidosbx")
_LECTURE = 0x0001 | 0x80000000 | 0x10000000  # FILE_READ_DATA | GENERIC_READ | GENERIC_ALL


def _aces(chemin: str) -> list[tuple]:
    """[(sid, nom de compte, masque[, 'D'])] : ACE ALLOW, et ACE DENY marquees 'D'. Leve si la DACL est illisible."""
    import win32security  # type: ignore
    sd = win32security.GetFileSecurity(chemin, win32security.DACL_SECURITY_INFORMATION)
    dacl = sd.GetSecurityDescriptorDacl()
    if dacl is None:  # DACL nulle = acces total a tous
        return [("S-1-1-0", "DACL NULLE", 0xFFFFFFFF)]
    res = []
    for i in range(dacl.GetAceCount()):
        (type_ace, _flags), masque, sid = dacl.GetAce(i)
        if type_ace not in (win32security.ACCESS_ALLOWED_ACE_TYPE, win32security.ACCESS_DENIED_ACE_TYPE):
            continue
        try:
            nom = win32security.LookupAccountSid(None, sid)[0]
        except Exception:  # noqa: BLE001 - SID sans nom (AppContainer...) : jugé par son SID seul
            nom = ""
        ace = (win32security.ConvertSidToStringSid(sid), nom, masque)
        res.append(ace + ("D",) if type_ace == win32security.ACCESS_DENIED_ACE_TYPE else ace)
    return res


def verdict_fichier(chemin: str, lecteur=_aces) -> tuple[str, str]:
    """('FERME'|'OUVERT'|'ILLISIBLE', motif)."""
    try:
        aces = lecteur(chemin)
    except Exception as exc:  # noqa: BLE001 - DACL illisible : UNKNOWN, jamais « ferme »
        return "ILLISIBLE", type(exc).__name__
    # 18/12 : un DENY de lecture sur le MEME SID annule son ALLOW (vecu : .codex/auth.json, DENY(R) CodexSandboxUsers
    # pose par l'owner, garde qui criait encore OUVERT). Un DENY sur un groupe dont le SID est membre n'est pas deduit.
    refuses = {a[0] for a in aces if len(a) > 3 and a[3] == "D" and a[2] & (0x0001 | 0x80000000)}
    ouverts = [f"{a[1] or a[0]}" for a in aces if len(a) == 3 and a[2] & _LECTURE and a[0] not in refuses and (
        a[0] in SIDS_LARGES or a[1].lower().startswith(PREFIXES_BAC))]
    return ("OUVERT", "lecture pour " + ", ".join(ouverts)) if ouverts else ("FERME", "")


def verifier(home: str | None = None, lecteur=_aces) -> dict:
    home = Path(home or os.environ.get("USERPROFILE") or Path.home())
    res = {}
    for rel in FICHIERS:
        p = home / rel
        if p.exists():
            res[rel] = verdict_fichier(str(p), lecteur)
    return res


def main(argv: list[str]) -> int:
    res = verifier()
    ouverts = {k: v for k, v in res.items() if v[0] == "OUVERT"}
    illisibles = {k: v for k, v in res.items() if v[0] == "ILLISIBLE"}
    if ouverts:
        print("[identifiants] OUVERT : " + " ; ".join(f"{k} ({v[1]})" for k, v in ouverts.items())
              + " -- refermer : C:/tmp/fermer_identifiants_profil_18.ps1 (MEM-EGRESS-004)")
    elif illisibles:
        print("[identifiants] ILLISIBLE : " + ", ".join(illisibles) + " (DACL non lue : lancer sous le compte owner)")
    else:
        print(f"[identifiants] {len(res)} fichier(s) fermes")
    if "--detail" in argv:
        for k, v in res.items():
            print(f"  {k}: {v[0]} {v[1]}")
    return 1 if ouverts else (2 if illisibles else 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
