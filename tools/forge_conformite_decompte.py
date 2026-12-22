"""Compteur UNIQUE des matrices de conformite : une base, un denominateur, une source de verite pour le pilotage.

Intent: remplacer les decomptes divergents (163 du plan, 227 du releve, 120 de la remesure CI/CD du 16/12) par un seul
instrument versionne, relancable par tout agent, qui dit pour chaque exigence son statut ET la ligne qui le porte.
Une ligne d'exigence sans statut reconnu n'est JAMAIS ecartee en silence : elle compte, en ILLISIBLE (UNKNOWN != NO).
Une matrice absente est ILLISIBLE, jamais « 0 exigence ».

Pourquoi un module neuf : aucun compteur versionne n'existait (introspect 17/12 ; seul un script jetable sous C:/tmp
produisait le releve de 227). tools/forge_authz_matrice.py porte la matrice d'autorisation RBAC, pas les matrices de
conformite ; tools/forge_readme_conformite.py rend le README, il ne compte pas.

Usage : forge_conformite_decompte.py [--json SORTIE] [--ids]
"""
from __future__ import annotations

__FORGE_COLOR__ = "immunitaire/conformite"

import argparse
import hashlib
import json
import subprocess
import re
import sys
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
MATRICES = (
    "docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md",
    "docs/gouvernance/MATRICE_CONTEXTE_DELEGATION_2026-12-16.md",
    "docs/gouvernance/MATRICE_CONFORMITE_MEMBRANE_2026-12-13.md",
    "docs/gouvernance/MATRICE_CONFORMITE_IDENTITE_2026-12-13.md",
    "docs/securite/SPEC_COFFRE_PRINCIPAUX_COURTIER_2026-12-17.md",
    # 19/12 (releve externe confirme, job_7eab06f2a154) : la matrice du bus etait hors perimetre, et son vocabulaire
    # (SATISFAITE / PARTIELLE / ABSENTE) n'etait pas reconnu. La maturite physiologique reste HORS : elle ne mesure pas
    # une conformite.
    "docs/gouvernance/MATRICE_BUS_CORPS_2026-12-16.md",
)
ALIAS = {"NON": "FAIL", "OUI": "PASS", "PARTIAL": "PARTIEL", "INCONNU": "UNKNOWN", "MANQUANTE": "FAIL",
         "PARTIELLE": "PARTIEL", "ABSENTE": "FAIL", "INCONNUE": "UNKNOWN"}
STATUTS = ("PASS", "PARTIEL", "PARTIAL", "FAIL", "UNKNOWN", "NOT_APPLICABLE", "MANQUANTE", "INCONNU", "NON", "OUI",
           "PARTIELLE", "ABSENTE", "INCONNUE")
ID = re.compile(r"^[A-Z][A-Z0-9]+(-[A-Z0-9.]+)+$")  # le point : OSPS-AC-01.01 (17/12)
# Referentiels externes (17/12, decision owner) : 79 exigences du badge OpenSSF (delivery_mitm...) et d'OSPS
# Baseline etaient ecartees EN SILENCE. Une telle ligne compte si elle porte un niveau normatif (col. 2-3).
ID_REFERENTIEL = re.compile(r"^[a-z][a-z0-9_]+$")
NIVEAU = re.compile(r"\b(MUST|SHOULD|MAY|SHALL|REQUIRED|RECOMMENDED)\b")
ETAT_REFERENTIEL = {"Met": "PASS", "Unmet": "FAIL", "Unknown": "UNKNOWN", "N/A": "NOT_APPLICABLE"}


def _est_referentiel(cellules: list[str]) -> bool:
    """Ligne d'un referentiel externe : ID en minuscules ou a point, ET niveau normatif dans les colonnes 2-3."""
    if len(cellules) < 3 or not (ID_REFERENTIEL.match(cellules[0]) or "." in cellules[0]):
        return False
    return bool(NIVEAU.search(" ".join(cellules[1:3])))


def _lire_statut(cellules: list[str], referentiel: bool = False) -> tuple[str, str] | None:
    """(statut normalise, statut ORIGINAL tel qu'ecrit) : la derniere cellule qui en porte un (les colonnes de preuve
    suivent souvent). Ligne de referentiel externe : son vocabulaire (Met/Unmet/Unknown/N/A) est lu aussi."""
    for x in reversed(cellules[1:]):
        if referentiel:
            mr = re.match(r"[*`]*(Met|Unmet|Unknown|N/A)(?![A-Za-z])", x)
            if mr:
                return ETAT_REFERENTIEL[mr.group(1)], mr.group(1)
        mn = re.match(r"[*`]*(NON SATISFAITE?)", x)
        if mn:
            return "FAIL", mn.group(1)
        ms = re.match(r"[*`]*(SATISFAITE?)", x)
        if ms:
            return "PASS", ms.group(1)
        mt = re.match(r"[*`]*([A-Z_]+)\b", x)
        t = mt.group(1) if mt else ""
        if t in STATUTS:
            return ALIAS.get(t, t), t
    return None


def _statut_de_ligne(cellules: list[str], referentiel: bool = False) -> str | None:
    """Statut normalise porte par la ligne (voir `_lire_statut`)."""
    lu = _lire_statut(cellules, referentiel)
    return lu[0] if lu else None


def _niveau_de_ligne(cellules: list[str]) -> str:
    """Niveau normatif (MUST/SHOULD/MAY...) des colonnes 2-4, '' s'il n'est pas ecrit : un MAY ne pese pas un MUST."""
    m = NIVEAU.search(" ".join(cellules[1:4]))
    return m.group(1) if m else ""


def decompter_matrice(chemin: Path) -> dict:
    """Statut de chaque identifiant d'exigence d'une matrice ; la derniere occurrence d'un identifiant l'emporte."""
    chemin = Path(chemin)
    if not chemin.is_file():
        return {"matrice": str(chemin), "etat": "ILLISIBLE", "raison": "fichier absent", "total": None,
                "compte": {}, "statuts": {}}
    statuts: dict[str, dict] = {}
    brut = chemin.read_bytes()
    for n, ligne in enumerate(brut.decode("utf-8", errors="replace").splitlines(), 1):
        if not ligne.startswith("| "):
            continue
        c = [x.strip() for x in ligne.strip().strip("|").split("|")]
        ref = bool(c) and _est_referentiel(c)
        if not c or not (ID.match(c[0]) or ref):
            continue
        lu = _lire_statut(c, referentiel=ref)
        if lu:
            statuts[c[0]] = {"statut": lu[0], "statut_original": lu[1], "niveau": _niveau_de_ligne(c), "ligne": n}
        elif c[0] not in statuts:
            # rappel sans statut (tableau recapitulatif) : ILLISIBLE seulement si AUCUNE ligne ne porte de statut
            statuts[c[0]] = {"statut": "ILLISIBLE", "ligne": n}
    compte = Counter(v["statut"] for v in statuts.values())
    return {"matrice": str(chemin), "etat": "LU", "total": len(statuts), "compte": dict(compte), "statuts": statuts,
            "sha256": hashlib.sha256(brut.replace(b"\r\n", b"\n")).hexdigest()}


def _sha_depot(racine: Path) -> str:
    """SHA du depot mesure (base identifiable) ; ILLISIBLE si git ne repond pas, jamais une valeur inventee."""
    try:
        r = subprocess.run(["git", "-c", "safe.directory=*", "rev-parse", "HEAD"], cwd=str(racine),
                           capture_output=True, text=True, errors="replace", timeout=20)
        return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else "ILLISIBLE"
    except (OSError, subprocess.SubprocessError):
        return "ILLISIBLE"


def decompter(racine: Path = RACINE, matrices=MATRICES) -> dict:
    """Decompte global. Une matrice ILLISIBLE rend le total INCONNU (None) : seul un minimum est donne."""
    res = [decompter_matrice(Path(racine) / m) for m in matrices]
    total = Counter()
    par_niveau: dict[str, Counter] = {}
    for r in res:
        total.update(r["compte"])
        for v in r["statuts"].values():
            par_niveau.setdefault(v.get("niveau") or "NON_ECRIT", Counter())[v["statut"]] += 1
    n = sum(total.values())
    illisibles = [r["matrice"] for r in res if r["etat"] == "ILLISIBLE"]
    return {"sha_depot": _sha_depot(Path(racine)), "matrices": res, "total": None if illisibles else n,
            "total_minimum": n, "lisibles": n - total.get("ILLISIBLE", 0), "compte": dict(total),
            "pass_pct": round(100 * total["PASS"] / n, 1) if n and not illisibles else None,
            "par_niveau": {k: dict(c) for k, c in sorted(par_niveau.items())},
            "illisibles": illisibles}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", help="ecrire le decompte complet (statut + ligne par exigence) dans ce fichier")
    ap.add_argument("--ids", action="store_true", help="lister chaque exigence non PASS avec sa ligne")
    a = ap.parse_args(argv)
    d = decompter()
    for r in d["matrices"]:
        nom = Path(r["matrice"]).name
        if r["etat"] != "LU":
            print("%-52s ILLISIBLE (%s)" % (nom, r["raison"]))
            continue
        print("%-52s %3d exigences | PASS %3d | %s" % (nom, r["total"], r["compte"].get("PASS", 0),
                                                      dict(sorted(r["compte"].items()))))
        if a.ids:
            for i, v in sorted(r["statuts"].items()):
                if v["statut"] != "PASS":
                    print("    %-28s %-14s l.%d" % (i, v["statut"], v["ligne"]))
    print("SHA %s" % d["sha_depot"][:12])
    print("TOTAL %s exigences (minimum %d, lisibles %d) | PASS %s = %s %% | %s" % (
        d["total"] if d["total"] is not None else "INCONNU", d["total_minimum"], d["lisibles"],
        d["compte"].get("PASS", 0), d["pass_pct"], dict(sorted(d["compte"].items()))))
    for niv, c in d["par_niveau"].items():
        tot = sum(c.values())
        print("  niveau %-12s %3d exigences | PASS %3d (%.1f %%) | N/A %d" % (
            niv, tot, c.get("PASS", 0), 100 * c.get("PASS", 0) / tot if tot else 0, c.get("NOT_APPLICABLE", 0)))
    if d["illisibles"]:
        print("ILLISIBLES :", d["illisibles"])
    if a.json:
        Path(a.json).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if d["illisibles"] else 0


if __name__ == "__main__":
    sys.exit(main())
