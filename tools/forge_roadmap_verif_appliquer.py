"""Applique au tableau noir un rapport de verification de roadmap (lu dans un commit d'executeur).

Verse dans le depot le 2026-10-18 (owner : « les ecritures C:/tmp, tmp ou D: ne sont pas optimum, et surement source
d'oubli de travaux ») : l'outil de la campagne du 17/10 vivait en C:/tmp/appliquer_verif_lot.py, date en dur, verdict
PERIME inconnu. Une CLOTURE exige une preuve verifiable sur alpha (sha ancetre ou fichier present) : un executeur peu
fiable ne peut donc rien clore a tort (GLM « FAIT non prouves », NEMOTRON livraison fausse, 17/10).

    LAFORGE_PYTHON tools/forge_roadmap_verif_appliquer.py <sha> <lot> [--date AAAA-MM-JJ] [--fichier-date AAAAMMJJ]
                                                         [--apply] [--exclure k1,k2]
Sans --apply : plan affiche, rien n'est ecrit.
"""
from __future__ import annotations

# Role : application des verifications d'executeurs au tableau noir, cloture sur preuve (organe du keeper, census).
__FORGE_COLOR__ = "SN vegetatif (autonome)/roadmap"

import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLOSABLES = {"FAIT": "CLOS", "PERIME": "CLOS PERIME"}


def prefixe(verdict: str, preuves_ok: list, reste: str, date: str, src: str) -> str:
    """Decision PURE : le prefixe a poser devant l'item. Clore exige au moins une preuve verifiee."""
    reste = re.sub(r"\s+", " ", str(reste or "")).strip()[:400]
    if verdict in CLOSABLES:
        if not preuves_ok:
            return "[VERIF_A_FAIRE %s : %s dit %s mais aucune preuve verifiable sur alpha] " % (date, src, verdict)
        return "[%s %s : %s, preuves %s%s] " % (CLOSABLES[verdict], date, src, "; ".join(map(str, preuves_ok))[:300],
                                                (" ; hygiene restante : " + reste) if reste else "")
    if verdict == "OWNER":  # `[OWNER ...]` n'est lu par aucun decompte (SANS_MARQUEUR, vecu 13/11) : decision a prendre
        return "[DECISION OWNER %s : %s ; reste = %s] " % (date, src, reste or "?")
    if verdict in ("PARTIEL", "OUVERT", "ILLISIBLE"):
        return "[%s %s : %s ; reste = %s] " % (verdict, date, src, reste or "?")
    return "[VERIF_A_FAIRE %s : verdict inconnu %r] " % (date, verdict)


def _git(*a):
    return subprocess.run(["git", "-c", "safe.directory=*", "-C", str(ROOT), *a], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def _jetons_sha(p) -> list:
    """Jetons hexadecimaux de 7 a 40 caracteres : sha court ou COMPLET (revue du 13/11 : la borne 12 refusait le
    sha de 40 caracteres que rendent git rev-parse et git log). Pure."""
    return re.findall(r"\b[0-9a-f]{7,40}\b", str(p))


def sha_prouve(p) -> bool:
    """Au moins un jeton de `p` est un commit ancetre d'alpha. Un chemin de fichier n'est PAS un sha."""
    return any(_git("merge-base", "--is-ancestor", s, "alpha").returncode == 0 for s in _jetons_sha(p))


def fichier_test_prouve(p) -> bool:
    """`p` designe un fichier de test `tests/...py` present sur alpha. Un sha n'est PAS un test."""
    m = re.search(r"(tests/[\w./-]+\.py)", str(p).replace("\\", "/"))
    return bool(m and _git("cat-file", "-e", "alpha:" + m.group(1)).returncode == 0)


def preuve_ok(p, cles_tableau_noir=()) -> bool:
    """Preuve verifiable : sha ancetre d'alpha, fichier present sur alpha, ou CLE EXISTANTE du tableau noir (un
    remplacement PERIME pointe souvent vers l'item qui le remplace -- lot 1 du 18/10)."""
    p = str(p)
    if any(c and c in p for c in cles_tableau_noir):
        return True
    for s in _jetons_sha(p):
        if _git("merge-base", "--is-ancestor", s, "alpha").returncode == 0:
            return True
    m = re.match(r"\s*([\w./-]+\.(?:py|ts|toml|json|yml|yaml|md|ps1|bat|txt|jsonl))", p)
    return bool(m and _git("cat-file", "-e", "alpha:" + m.group(1)).returncode == 0)


# Zones ou une cle de roadmap peut vivre, lues sans filtre de categorie : `decompte_roadmap` les compte ainsi, et un
# filtre ou une borne basse feraient passer une cle reelle pour absente.
ZONES = ("architecture_rules", "roadmap", "active_bugs")


def lire_zones(bb) -> dict:
    """{zone: {cle: ligne}} pour chaque zone de ZONES."""
    return {z: {r["key"]: r for r in bb.read_zone(z, limit=5000)} for z in ZONES}


def nouvelle_valeur(valeur: str, pre: str) -> str:
    """Valeur ecrite : le prefixe devant le texte. JSON a champ `etat` : `etat` recoit le MOT du marqueur, le seul que
    lit le SSoT, et le prefixe (preuve, date) va dans `verification` ; le JSON reste valide."""
    try:
        obj = json.loads(valeur)
    except (json.JSONDecodeError, TypeError):
        return pre + valeur
    if isinstance(obj, dict) and "etat" in obj:
        mot = re.match(r"\[\s*([A-Za-z_]+(?: OWNER\b)?)", pre)
        if not mot:
            return pre + valeur
        # `[DECISION OWNER` -> DECISION_OWNER : `DECISION` seul est hors des etats de l'arbre (SANS_MARQUEUR, 13/11)
        obj["etat"] = mot.group(1).replace(" ", "_")
        obj["verification"] = pre.strip()
        return json.dumps(obj, ensure_ascii=False)
    return pre + valeur


# Vocabulaire du tri delegue du 13/11 (mandat owner de cloture) -> vocabulaire de cet outil.
ALIAS_VERDICT = {"CLOS_PROUVE": "FAIT", "SANS_OBJET": "PERIME", "RESTE_REEL": "PARTIEL"}


def normaliser(d: dict, verifier_sha=None, verifier_test=None) -> dict:
    """Ramene un item de rapport au format {key, verdict, preuves, reste}, alias du tri du 13/11 compris
    (cle, CLOS_PROUVE / SANS_OBJET / RESTE_REEL, preuve_sha, preuve_test, reste_exact, recommande).

    Regle PLUS STRICTE pour une cloture annoncee par alias, preuves TYPEES (revue du 13/11 : un verificateur
    unique, sha OU fichier, laissait deux chemins clore un item) : CLOS_PROUVE exige un sha ancetre d'alpha dans
    preuve_sha ET un fichier tests/...py present dans preuve_test. Une seule des deux -> PARTIEL, avec la raison.
    Aucune -> PARTIEL marque `sans_preuve` : etat_conserve GARDE alors un item OUVERT (rien n'est prouve fait).
    VERIF_A_FAIRE, essaye d'abord, est lu SANS_MARQUEUR par le decompte (forge_ssot_maintainer.etat_roadmap_fin) :
    l'item quittait quand meme les ouverts (contradicteur de la revue du 13/11, job_4f9453204fba).
    """
    verifier_sha = verifier_sha or sha_prouve
    verifier_test = verifier_test or fichier_test_prouve
    brut = str(d.get("verdict") or "").strip().upper()
    sortie = {"key": d.get("key") or d.get("cle"), "verdict": ALIAS_VERDICT.get(brut, d.get("verdict")),
              "preuves": list(d.get("preuves") or []), "reste": d.get("reste") or d.get("reste_exact") or ""}
    for champ in ("preuve_sha", "preuve_test", "pointeur", "remplace_par"):
        if d.get(champ):
            sortie["preuves"].append(str(d[champ]))
    if d.get("premier_geste") and sortie["verdict"] in ("PARTIEL", "OUVERT"):
        sortie["reste"] = ("%s ; premier geste : %s" % (sortie["reste"], d["premier_geste"])).strip(" ;")
    if d.get("recommande") and sortie["verdict"] in ("OWNER", "PARTIEL"):
        sortie["reste"] = ("option recommandee retenue (mandat owner 2026-11-13) : %s ; %s"
                           % (d["recommande"], sortie["reste"])).strip(" ;")
        if sortie["verdict"] == "OWNER":  # decision prise par mandat, travail non prouve : etat conserve
            sortie["verdict"], sortie["mandat_owner"] = "PARTIEL", True
    if brut == "CLOS_PROUVE":
        ok_sha = bool(d.get("preuve_sha")) and verifier_sha(d["preuve_sha"])
        ok_test = bool(d.get("preuve_test")) and verifier_test(d["preuve_test"])
        if not (ok_sha and ok_test):
            sortie["verdict"] = "PARTIEL"
            if not (ok_sha or ok_test):
                sortie["sans_preuve"] = True
                motif = "aucune preuve verifiee"
            else:
                motif = "sha prouve, aucun test present" if ok_sha else "test present, aucun sha prouve"
            sortie["reste"] = ("cloture annoncee sans double preuve (%s) ; %s" % (motif, sortie["reste"])).strip(" ;")
    return sortie


def _etat_courant(valeur_actuelle) -> str:
    """Mot d'etat en tete de la valeur (texte `[MOT ...` ou JSON `etat`), en majuscules ; '' si illisible."""
    texte = str(valeur_actuelle or "").lstrip()
    try:
        obj = json.loads(texte)
    except (json.JSONDecodeError, TypeError):
        obj = None
    if isinstance(obj, dict):
        return str(obj.get("etat") or "").strip().upper()
    m = re.match(r"\[\s*([A-Za-z_]+)", texte)
    return m.group(1).upper() if m else ""


def etat_conserve(valeur_actuelle: str, verdict, brut, sans_preuve: bool = False, mandat: bool = False) -> str:
    """Un RESTE_REEL du tri dit « il reste ceci », pas « quelque chose est fait » : un item encore [OUVERT]
    reste OUVERT au lieu d'etre reetiquete PARTIEL (le decompte des ouverts ne doit pas fondre sans travail)."""
    # Meme regle pour une cloture annoncee SANS AUCUNE preuve verifiee (`sans_preuve`) : rien n'est prouve fait.
    # Mandat owner (OWNER + option recommandee) : decision prise, rien de prouve fait -> PARTIEL reste PARTIEL,
    # tout autre etat devient OUVERT (le marqueur `[OWNER ...]` sortait SANS_MARQUEUR, 4 items le 13/11).
    if mandat:
        return "PARTIEL" if _etat_courant(valeur_actuelle) == "PARTIEL" else "OUVERT"
    brut_u = str(brut or "").strip().upper()
    if not (brut_u == "RESTE_REEL" or (brut_u == "CLOS_PROUVE" and sans_preuve)):
        return verdict
    texte = str(valeur_actuelle or "").lstrip()
    if texte.upper().startswith("[OUVERT"):
        return "OUVERT"
    try:  # item structure (roadmap_item) : l'etat vit dans le champ `etat`
        obj = json.loads(texte)
    except (json.JSONDecodeError, TypeError):
        return verdict
    if isinstance(obj, dict) and str(obj.get("etat") or "").strip().upper() == "OUVERT":
        return "OUVERT"
    return verdict


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    sha, lot = argv[0], argv[1]
    date = argv[argv.index("--date") + 1] if "--date" in argv else time.strftime("%Y-%m-%d")
    fdate = argv[argv.index("--fichier-date") + 1] if "--fichier-date" in argv else date.replace("-", "")
    exclus = set(argv[argv.index("--exclure") + 1].split(",")) if "--exclure" in argv else set()
    chemin = "docs/rapports/roadmap_verif_lot%s_%s.json" % (lot, fdate)
    if "--chemin" in argv:  # rapport livre ailleurs dans le commit (tri du 13/11 : docs/roadmap_tri/<lot>.json)
        chemin = argv[argv.index("--chemin") + 1]
    brut = _git("show", "%s:%s" % (sha, chemin)).stdout
    if not (brut or "").strip():
        print("RAPPORT ABSENT %s au commit %s (lot pas encore livre ?) -- rien applique" % (chemin, sha))
        return 2
    sys.path[:0] = [str(ROOT / "app"), str(ROOT)]
    import forge_swarm_blackboard as bb  # noqa: PLC0415

    try:
        data = json.loads(brut)
    except json.JSONDecodeError:
        data = json.loads(re.sub(r'\\(?![\\/"bfnrtu])', r"\\\\", brut))  # antislashs non echappes (vecu 17/10)
    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list)), [])
    zones = lire_zones(bb)
    cles = set().union(*(set(rows) for rows in zones.values()))
    src = "verif %s (lot %s)" % (sha, lot)
    plan = []
    for d in data:
        if not isinstance(d, dict):
            continue
        brut = d.get("verdict")
        d = normaliser(d)
        k, v = d.get("key"), d.get("verdict")
        if k in exclus:
            print("SAUTE", k, "(exclu)")
            continue
        trouvees = [z for z in ZONES if k in zones[z]]
        if not trouvees:
            print("SAUTE", k, "(absent du tableau noir ; zones cherchees : %s)" % ", ".join(ZONES))
            continue
        if len(trouvees) > 1:
            print("SAUTE", k, "(present dans plusieurs zones : %s ; ecriture non devinee)" % ", ".join(trouvees))
            continue
        zone = trouvees[0]
        v = etat_conserve(zones[zone][k].get("value"), v, brut, sans_preuve=bool(d.get("sans_preuve")),
                          mandat=bool(d.get("mandat_owner")))
        ok = [p for p in (d.get("preuves") or []) if preuve_ok(p, cles - {k})]
        plan.append((k, prefixe(v, ok, d.get("reste"), date, src), zone))
        print("%-9s preuves_ok %d/%d %s (%s)" % (v, len(ok), len(d.get("preuves") or []), k, zone))
    if "--apply" in argv:
        attendus = {}
        for k, pre, zone in plan:
            r = zones[zone][k]
            nouvelle = nouvelle_valeur(str(r["value"]), pre)
            attendus[(zone, k)] = nouvelle
            bb.apply_fact_sync(zone, nouvelle, category=r.get("category") or "roadmap",
                               trust=r.get("trust") or 0.5, key=k, source="CLAUDE", ring=0)
        relus = lire_zones(bb)
        relus_ok = sum(1 for (z, k), n in attendus.items() if k in relus[z] and str(relus[z][k]["value"]) == n)
        print("APPLY relus", relus_ok, "/", len(plan))
    print("BILAN clos=%d a_verifier=%d autres=%d" % (
        sum(1 for _, p, _z in plan if p.startswith("[CLOS")),
        sum(1 for _, p, _z in plan if p.startswith("[VERIF_A_FAIRE")),
        sum(1 for _, p, _z in plan if not p.startswith(("[CLOS", "[VERIF_A_FAIRE")))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
