# -*- coding: utf-8 -*-
"""Suite pure PORTABLE -- la meme liste que la CI de reference, jouee sur un runner GitHub heberge.

Chantier P1 du 2026-10-14 (GO owner) : la suite pure de `tools/ci_local.py` saturait le disque du poste owner
(deux references coupees par delai d'E/S le 14/10). Les runners heberges du depot PUBLIC sont gratuits ; ce
lanceur y rejoue la MEME liste, lue dans `ci_local.py` par AST (jamais importee : ci_local suppose le poste).

Ce que ce lanceur NE certifie pas : les gates d'organisme vivant (campagne UI, services, comptes bac a sable,
V:) restent sur le poste. Les tests qui supposent le poste se declarent dans `config/suite_pure_poste_requis.txt`
(`chemin  # raison`) : ils sont ECARTES ET NOMMES, jamais tus. Une suite incomplete n'est jamais verte.

    python tools/forge_suite_pure_portable.py --sortie _suite_pure [--observation]
"""
from __future__ import annotations

__FORGE_COLOR__ = "infra/ci : suite pure portable sur runner heberge (second observateur de la reference)"

import argparse
import ast
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI_LOCAL = ROOT / "tools" / "ci_local.py"
POSTE_REQUIS = ROOT / "config" / "suite_pure_poste_requis.txt"
# Ecrit par forge_dist_publish dans le dist PUBLIC seulement (`chemin  # raison`) : un test de PURE_TESTS retire par
# la politique de publication (module prive, blocked_paths) est DIT, avec sa raison ; seul un absent SANS raison
# rend la suite incomplete (run public 49577664939 : absents=29 -> SUITE_INCOMPLETE par construction).
RETRAITS_PUBLICATION = ROOT / "tests" / "nr" / "_retraits_publication.txt"
# Decision owner 23/12 : un test que la publication rend injouable (donnee anonymisee, fichier prive) est ecarte par son
# NOM (`fichier::test  # raison`), dans la copie publique SEULEMENT ; il reste joue par la CI privee.
ECARTS_PUBLICS = ROOT / "config" / "suite_pure_ecarts_publics.txt"
TAILLE_LOT = 100


def classer_absents(absents: list, retraits: dict) -> tuple[dict, list]:
    """({test: raison} des absents DITS par la publication, [absents sans raison]). Un retrait declare mais dont
    le fichier est present ne masque rien : il tourne."""
    dits = {t: retraits[t] for t in absents if t in retraits}
    return dits, [t for t in absents if t not in retraits]


def lire_listes(source: Path = CI_LOCAL) -> tuple[list, list]:
    """(PURE_TESTS, chemins des BLOCS_ISOLES) lus par AST -- une seule source de verite, jamais recopiee."""
    arbre = ast.parse(source.read_text(encoding="utf-8"))
    pure, isoles = None, []
    for n in arbre.body:
        if not (isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)):
            continue
        if n.targets[0].id == "PURE_TESTS":
            try:
                pure = ast.literal_eval(n.value)      # liste litterale (plus de 1 100 chemins)
            except ValueError:
                pure = None                           # non litterale : ILLISIBLE, refuse plus bas
        elif n.targets[0].id == "BLOCS_ISOLES":
            # Tuples (chemin, _MOTIF_*) : le motif est un NOM, pas un litteral -- on ne lit que le chemin.
            isoles = [e.elts[0].value for e in n.value.elts
                      if isinstance(e, ast.Tuple) and e.elts and isinstance(e.elts[0], ast.Constant)]
    if not isinstance(pure, list):
        raise SystemExit("PURE_TESTS ILLISIBLE dans %s : pas de liste, pas de verdict" % source)
    return pure, isoles


def lire_poste_requis(chemin: Path = POSTE_REQUIS) -> dict:
    """{test: raison} -- un ecart sans raison est refuse (on ne cache pas un test rouge sous « poste »)."""
    out = {}
    if not chemin.exists():
        return out
    for i, ligne in enumerate(chemin.read_text(encoding="utf-8").splitlines(), 1):
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#"):
            continue
        test, _, raison = ligne.partition("#")
        if not raison.strip():
            raise SystemExit("%s:%d : ecart SANS raison (%s)" % (chemin.name, i, test.strip()))
        out[test.strip()] = raison.strip()
    return out


def ecarts_publics() -> dict:
    """{fichier::test: raison} dans la copie publique (reconnue a `_retraits_publication.txt`), {} ailleurs. Refuse un
    fichier entier, un test disparu, et un nom PREFIXE d'un autre : `--deselect` filtre par prefixe, il le cacherait."""
    if not RETRAITS_PUBLICATION.exists():
        return {}
    ecarts = lire_poste_requis(ECARTS_PUBLICS)
    for e in ecarts:
        fichier, _, nom = e.partition("::")
        nom = nom.split("::")[-1]
        if not nom:
            raise SystemExit("%s : ecart a nommer fichier::test (%s)" % (ECARTS_PUBLICS.name, e))
        if not (ROOT / fichier).exists():
            continue                        # fichier retire par la publication : deja DIT par ses retraits
        noms = {n.name for n in ast.walk(ast.parse((ROOT / fichier).read_text(encoding="utf-8-sig")))
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        if nom not in noms:
            raise SystemExit("%s : ecart perime, test absent (%s)" % (ECARTS_PUBLICS.name, e))
        caches = sorted(x for x in noms if x.startswith(nom) and x != nom)
        if caches:
            raise SystemExit("%s : %s cacherait aussi %s" % (ECARTS_PUBLICS.name, e, ", ".join(caches)))
    return ecarts


def lancer(tests: list, junit: Path, base: Path, timeout_s: int) -> int:
    liste = junit.with_suffix(".args.txt")
    ecartes = ["--deselect=%s" % e for e in ecarts_publics() if e.partition("::")[0] in tests]
    liste.write_text("\n".join(tests + ecartes) + "\n", encoding="utf-8")     # fichier @ : pas de WinError 206
    cmd = [sys.executable, "-m", "pytest", "@%s" % liste, "-q", "--tb=short", "-p", "no:cacheprovider",
           "--basetemp=%s" % base, "--junitxml=%s" % junit, "--capture=no", "--timeout=%d" % timeout_s]
    # La CI de reference coupe le chargement auto : l'extension qui porte `--timeout` se nomme alors, comme dans ci_local
    # (rc=4 sinon, 3 echecs le 24/12). Chargement auto actif : ne pas la nommer, elle serait enregistree deux fois.
    if os.environ.get("PYTEST_DISABLE_PLUGIN_AUTOLOAD"):
        cmd += ["-p", "pytest_timeout"]
    # CI-PROOF-BASETEMP, comme ci_local : sans cette declaration, le garde de ci_local juge le tmp_path des tests hors du
    # temporaire et refuse d'ecrire la preuve (16 echecs vus seulement sur le runner public, 23/12).
    return subprocess.call(cmd, cwd=ROOT, env=dict(os.environ, NOKIDO_PYTEST_BASETEMP=str(base)))


def lire_junit(junit: Path) -> dict | None:
    import xml.etree.ElementTree as ET
    try:
        racine = ET.parse(junit).getroot()
    except (OSError, ET.ParseError):
        return None
    suites = [racine] if racine.tag == "testsuite" else list(racine.iter("testsuite"))
    tot = {k: 0 for k in ("tests", "failures", "errors", "skipped")}
    for s in suites:
        for k in tot:
            tot[k] += int(s.get(k, 0) or 0)
    return tot


def jouer_principal(tests: list, sortie: Path, timeout_s: int, taille: int = TAILLE_LOT) -> dict:
    """{bloc: {rc, junit}} du bloc principal, joue par lots. Un Timeout (methode thread) tue pytest avant son JUnit : en
    un seul bloc il cachait tous les tests suivants (run public 51357118044). Un lot mort est rejoue fichier par fichier
    pour NOMMER le coupable et executer les autres ; il reste sans preuve, donc rouge, meme si chacun passe seul."""
    def jouer(nom: str, lot: list, cle: str) -> dict:
        junit = sortie / ("pytest_%s_junit.xml" % nom)
        junit.unlink(missing_ok=True)       # un JUnit d'un passage precedent ne prouve rien
        return {cle: {"rc": lancer(lot, junit, sortie / ("bt_%s" % nom), timeout_s), "junit": lire_junit(junit)}}

    blocs: dict = {}
    lots = [tests[i:i + taille] for i in range(0, len(tests), taille)]
    for n, lot in enumerate(lots, 1):
        cle = "principal %d/%d" % (n, len(lots))
        blocs.update(jouer("pur_%d" % n, lot, cle))
        if blocs[cle]["junit"] is None:
            print("[preuve-portable] LOT MORT %s : %d fichiers rejoues un par un" % (cle, len(lot)), flush=True)
            for k, t in enumerate(lot, 1):
                blocs.update(jouer("pur_%d_%d" % (n, k), [t], t))
    return blocs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sortie", required=True)
    ap.add_argument("--timeout", type=int, default=30, help="meme borne que la reference")
    ap.add_argument("--observation", action="store_true", help="rc=0 quoi qu'il arrive (calibrage du bruit)")
    a = ap.parse_args(argv)
    sortie = Path(a.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    pure, isoles = lire_listes()
    ecartes = lire_poste_requis()
    publics = ecarts_publics()
    presents = [t for t in pure if (ROOT / t).exists()]
    absents = [t for t in pure if not (ROOT / t).exists()]       # retires du depot public : DITS
    retires_dits, absents_non_dits = classer_absents(absents, lire_poste_requis(RETRAITS_PUBLICATION))
    principal = [t for t in presents if t not in isoles and t not in ecartes]
    blocs = [t for t in presents if t in isoles and t not in ecartes]
    rapport = {"declares": len(pure), "absents_du_depot": absents, "retires_publication": retires_dits,
               "absents_non_dits": absents_non_dits, "ecartes_poste": ecartes, "ecarts_publics": publics,
               "principal": len(principal), "isoles": len(blocs), "blocs": {}}
    t0 = time.time()
    rapport["blocs"].update(jouer_principal(principal, sortie, a.timeout))
    for i, t in enumerate(blocs, 1):
        j = sortie / ("pytest_isole_%d_junit.xml" % i)
        rapport["blocs"][t] = {"rc": lancer([t], j, sortie / ("bt%d" % i), a.timeout), "junit": lire_junit(j)}
    sans_preuve = [k for k, v in rapport["blocs"].items() if v["junit"] is None]
    tot = {k: sum((v["junit"] or {}).get(k, 0) for v in rapport["blocs"].values())
           for k in ("tests", "failures", "errors", "skipped")}
    etat = "SUITE_COMPLETE" if not sans_preuve and not absents_non_dits else "SUITE_INCOMPLETE"
    rapport.update(totaux=tot, blocs_sans_preuve=sans_preuve, etat=etat, duree_s=round(time.time() - t0, 1))
    (sortie / "rapport_suite_pure.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1),
                                                    encoding="utf-8")
    print("[preuve-portable] executes=%d skipped=%d echecs=%d erreurs=%d blocs_sans_preuve=%d absents=%d "
          "(dont retires_publication=%d) ecartes_poste=%d ecarts_publics=%d etat=%s" % (
              tot["tests"] - tot["skipped"], tot["skipped"], tot["failures"], tot["errors"], len(sans_preuve),
              len(absents), len(retires_dits), len(ecartes), len(publics), etat))
    for t in absents_non_dits:
        print("[preuve-portable] ABSENT SANS RAISON : %s" % t)
    for k, v in rapport["blocs"].items():
        if v["junit"] is None or v["junit"]["failures"] or v["junit"]["errors"]:
            print("[preuve-portable] ROUGE %s : %s" % (k, v["junit"] or "SANS PREUVE (pytest tue)"))
    vert = etat == "SUITE_COMPLETE" and not tot["failures"] and not tot["errors"]
    return 0 if (vert or a.observation) else 1


if __name__ == "__main__":
    sys.exit(main())
