"""forge_nr_instables.py -- rejoue N fois des NR cibles et NOMME ceux dont le verdict change.

Pourquoi (veille lot_C_01b, 24/09). Les tests instables etaient traites au cas par cas
(22/09) : un rouge relance puis vert etait lu « c'etait l'infra », un vert isole etait lu
« c'est corrige ». Les deux lectures sont des verdicts sur UNE sonde. Ce detecteur rejoue
la meme liste N fois (3 par defaut) et compare test par test les rapports JUnit ECRITS
PAR PYTEST -- jamais le `rc`, jamais le flux console.

Quatre etats par test : STABLE_VERT, STABLE_ROUGE, INSTABLE, NON_CONCLUANT. Une passe n'est
exploitable que si pytest a rendu 0 ou 1 (2 a 5 = interruption, erreur interne, usage, rien
collecte) ET si son JUnit porte exactement les tests collectes. Sinon elle est ecartee et sa
cause est DITE. Un test absent d'une passe n'est jamais accuse d'instabilite (rejeu 8, 11/12).

Ce n'est pas une seconde CI : aucun gate, aucune capture de sha. Il sert AVANT de
croire un rouge ou un vert isole.

    LAFORGE_PYTHON tools/forge_nr_instables.py [--passes 3] tests/nr/a.py tests/nr/b.py
Sortie : rc 0 = rien d'instable et tout lu ; 1 = au moins un INSTABLE ; 2 = passe ecartee ou test NON_CONCLUANT.
"""
from __future__ import annotations

__FORGE_COLOR__ = "qualite/detection-tests-instables"

import argparse
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def issues_junit(chemin: Path) -> dict[str, str] | None:
    """{id de test: passed|failed|error|skipped} ; None si le rapport est illisible."""
    try:
        racine = ET.parse(chemin).getroot()
    except (OSError, ET.ParseError):
        return None
    issues = {}
    for tc in racine.iter("testcase"):
        tid = "%s::%s" % (tc.get("classname", ""), tc.get("name", ""))
        etat = "passed"
        for enfant, nom in (("failure", "failed"), ("error", "error"), ("skipped", "skipped")):
            if tc.find(enfant) is not None:
                etat = nom
                break
        issues[tid] = etat
    return issues


def comparer(passes: list[dict[str, str] | None]) -> dict:
    """Verdict par test sur les passes EXPLOITABLES ; les autres (None) sont comptees, pas ignorees."""
    lisibles = [p for p in passes if p is not None]
    verdicts = {}
    for tid in sorted({t for p in lisibles for t in p}):
        vus = [p.get(tid, "absent") for p in lisibles]
        distincts = set(vus)
        if "absent" in distincts or len(lisibles) < 2:
            # Absent = aucun resultat, pas une alternance ; une seule passe ne prouve aucune stabilite.
            verdicts[tid] = "NON_CONCLUANT " + "/".join(vus)
        elif len(distincts) > 1:
            verdicts[tid] = "INSTABLE " + "/".join(vus)
        elif distincts <= {"failed", "error"}:
            verdicts[tid] = "STABLE_ROUGE"
        else:
            verdicts[tid] = "STABLE_" + ("VERT" if distincts <= {"passed"} else vus[0].upper())
    return {
        "passes": len(passes),
        "passes_illisibles": len(passes) - len(lisibles),
        "instables": {t: v for t, v in verdicts.items() if v.startswith("INSTABLE")},
        "non_concluants": {t: v for t, v in verdicts.items() if v.startswith("NON_CONCLUANT")},
        "stables_rouges": sorted(t for t, v in verdicts.items() if v == "STABLE_ROUGE"),
        "tests": len(verdicts),
    }


# 2026-10-14 (sonde passive de la CI turbo) : ce pytest imbrique etait le seul sous-processus du perimetre sans delai.
# Une passe pendue bloquait l'outil sans fin ; 15 min par passe couvrent largement une liste de NR.
DELAI_PASSE_S = 900


def cause_inexploitable(rc, issues, attendus) -> str:
    """Pourquoi une passe ne sert pas a juger la stabilite ; "" si elle est exploitable."""
    if rc not in (0, 1):
        return "rc=%s (ni 0 ni 1 : pytest n'a pas termine normalement)" % rc
    if issues is None:
        return "JUnit absent ou illisible"
    if not attendus:
        return "perimetre attendu INCONNU (collecte sans resultat)"
    manquants, en_trop = sorted(attendus - set(issues)), sorted(set(issues) - attendus)
    if manquants or en_trop:
        return "perimetre different : %d manquant(s) %s, %d en trop %s" % (
            len(manquants), manquants[:5], len(en_trop), en_trop[:5])
    return ""


def rejouer(tests: list[str], passes: int) -> dict:
    dossier = Path(tempfile.mkdtemp(prefix="nr_instables_"))
    bruts = []
    for i in range(1, passes + 1):
        junit = dossier / ("passe_%d.xml" % i)
        # basetemp PROPRE a la passe et au compte : un basetemp partage entre comptes
        # meurt en PermissionError avant le premier test (mesure ci_local 2026-09-03).
        cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
               "--basetemp", str(dossier / ("tmp_%d" % i)), "--junitxml", str(junit), *tests]
        rc, sortie = None, ""
        try:
            p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, errors="replace",
                               timeout=DELAI_PASSE_S)
            rc, sortie = p.returncode, "%s\n%s" % (p.stdout or "", p.stderr or "")
        except subprocess.TimeoutExpired:
            # Une passe qui ne finit pas n'est ni verte ni rouge : sans JUnit, elle est comptee ILLISIBLE
            # ci-dessous -- et on dit POURQUOI, plutot qu'un processus pendu qui bloque toutes les passes.
            print("[instables] passe %d/%d : DELAI DEPASSE (%d s) -- comptee ILLISIBLE" % (i, passes, DELAI_PASSE_S),
                  flush=True)
        bruts.append((rc, issues_junit(junit), sortie))
    attendus = None
    if any(rc in (0, 1) and issues is not None for rc, issues, _s in bruts):
        if str(ROOT / "tools") not in sys.path:
            sys.path.insert(0, str(ROOT / "tools"))
        from ci_local import _collecter_attendus   # meme collecte que les blocs de la CI, jamais une seconde
        attendus = _collecter_attendus(ROOT, tests, ["-o", "addopts=", *tests], {}, timeout=DELAI_PASSE_S)
    rapports = []
    for i, (rc, issues, sortie) in enumerate(bruts, 1):
        cause = cause_inexploitable(rc, issues, attendus)
        rapports.append(None if cause else issues)
        if not cause:
            print("[instables] passe %d/%d : %d tests lus, perimetre exact" % (i, passes, len(issues)), flush=True)
            continue
        print("[instables] passe %d/%d ECARTEE : %s" % (i, passes, cause), flush=True)
        for ligne in [x for x in sortie.splitlines() if x.strip()][-15:]:
            print("    | %s" % ligne[:300], flush=True)
    r = comparer(rapports)
    r["dossier"] = str(dossier)
    return r


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Rejoue N fois des NR et nomme les instables")
    ap.add_argument("--passes", type=int, default=3)
    ap.add_argument("tests", nargs="+")
    a = ap.parse_args(argv)
    r = rejouer(a.tests, max(2, a.passes))
    for tid, v in r["instables"].items():
        print("  INSTABLE  %s  (%s)" % (tid, v.split(" ", 1)[1]))
    for tid, v in r["non_concluants"].items():
        print("  NON_CONCLUANT  %s  (%s)" % (tid, v.split(" ", 1)[1]))
    for tid in r["stables_rouges"]:
        print("  ROUGE x%d %s" % (r["passes"] - r["passes_illisibles"], tid))
    print("BILAN instables : %d test(s), %d INSTABLE(S), %d rouge(s) stable(s), %d NON_CONCLUANT(S), "
          "%d passe(s) ECARTEE(S) sur %d"
          % (r["tests"], len(r["instables"]), len(r["stables_rouges"]), len(r["non_concluants"]),
             r["passes_illisibles"], r["passes"]), flush=True)
    if r["passes_illisibles"] or r["non_concluants"]:
        return 2
    return 1 if r["instables"] else 0


if __name__ == "__main__":
    sys.exit(main())
