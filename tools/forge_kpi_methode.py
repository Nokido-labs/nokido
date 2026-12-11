"""tools/forge_kpi_methode.py - KPI des methodes de dev, mesures et jamais devines.

POURQUOI (decision owner 16/10 : « c'est la mesure qui devra decider de l'adoption des meilleures methodes de dev
selon les cibles » ; SSoT roadmap_p1_methode_dev_par_couches_20261016, piste 6 First Pass Yield). Sans instrument,
« TDD ameliore la qualite » reste une opinion. Deux mesures, chacune avec son denominateur :

* CI de reference au premier passage : verdict de chaque journal `ci_complete_<sha>.txt` (forge_ci_reference),
  regroupe en LOTS (passages consecutifs jusqu'au premier VERT inclus) ; FPY = lots verts du premier coup / lots clos.
* RED cites : part des commits fix/feat dont le corps cite le RED observe (« RED observe ») -- la trace que le test
  a ete vu rouge avant le code (methode TDD imposee par l'owner le 16/10).

Liste BLANCHE (constitution) : n'est VERT que ce qui est PROUVE vert sur tous ses champs. Un journal sans ligne de
preuve, ou une preuve a laquelle il manque un champ, est ILLISIBLE -- ni vert ni rouge, et compte a part.
Limite DITE : un journal par sha ; une relance du meme sha ecrase la precedente, les passages sont SOUS-comptes.

Usage : LAFORGE_PYTHON tools/forge_kpi_methode.py [--journaux C:/tmp/corrections] [--depuis 2026-10-01] [--sortie f]
"""
from __future__ import annotations

__FORGE_COLOR__ = "qualite/mesure-des-methodes : premier passage de la CI de reference, RED cites"

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOURNAUX_DEFAUT = r"C:/tmp/corrections"
SORTIE_DEFAUT = ROOT / "sandbox" / "workspace" / "kpi_methode.json"

_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_LISTING = re.compile(r"^\s*\d+\s*\|")          # code recopie dans le journal : jamais un verdict
_PREUVE = re.compile(r"^\s*\[preuve\] sha=\S+")
_ZEROS = ("echecs", "erreurs", "timeouts", "blocs_sans_preuve", "declares_absents")
# Etats effectivement emis par tools/ci_local.py:6440 (verdict_suite).
_ETATS_CONNUS = {"SUITE_COMPLETE", "SUITE_INCOMPLETE"}
# Parenthese GLOUTONNE : le vrai journal porte « (1 non mesure(s), tous supplees) », parentheses imbriquees ; `[^)]*`
# s'arretait a `mesure(s)` et rendait ROUGE un journal sain (verif job_4bf4d031cf2c, NR test_kpi_methode_nr).
_GATE_OK = re.compile(r"^\s*Tous les gates bloquants passent(?:\s*\(.*\))?\s*$")
_HORODATAGE = re.compile(r"\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?)")
# `fix!:` / `feat!:` (rupture) est un correctif, comme `fix(a)!:` (audit S6). `Fix:` / `fixup!` restent exclus.
_CORRECTIF = re.compile(r"^(fix|feat)(\(|!?:)")
# Formes REELLES du RED vu avant le code (14/11 : « RED observe » seul -> 64/1885, l'instrument mesurait le
# vocabulaire) : « vu(s) rouge(s) », « RED <sha du test rouge> ». « CI rouge » / « alerte rouge » ne comptent pas.
# Sha : 7-40 hex AVEC au moins un chiffre (un vrai sha l'a quasi toujours ; « defaced », « facade » non) : choix
# retenu plutot que d'imposer `RED <sha>` pour ne pas casser le vocabulaire reel deja mesure.
_RED = re.compile(r"\bred\s+observ|\bvus?\s+rouges?\b|\bred\s+(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b", re.IGNORECASE)
# Negation dans les 3 mots qui precedent l'attestation (meme ligne) : « pas de RED observé », « non vu rouge ».
_NEGATION = re.compile(r"\b(?:pas|aucune?|sans|non|no|not|jamais|never|without)\b(?:[ \t'’:-]+\w+){0,2}[ \t:-]*$",
                       re.IGNORECASE)


def _red_atteste(corps: str) -> bool:
    for m in _RED.finditer(corps):
        debut_ligne = corps.rfind("\n", 0, m.start()) + 1
        if not _NEGATION.search(corps[debut_ligne:m.start()]):
            return True
    return False


def _parse_compteur(val: str) -> int | None:
    nettoye = re.sub(r"[,;]+$", "", val)
    return int(nettoye) if re.fullmatch(r"\d+", nettoye) else None


def _extraire_preuve(ligne: str) -> tuple[str | None, dict[str, int] | None, str | None]:
    champs = dict(re.findall(r"(\w+)=(\S+)", ligne))
    if "etat" not in champs or any(k not in champs for k in _ZEROS):
        return None, None, "champ de preuve manquant"
    if champs["etat"] not in _ETATS_CONNUS:
        return None, None, f"etat inconnu: {champs['etat']}"
    compteurs: dict[str, int] = {}
    for k in _ZEROS:
        v = _parse_compteur(champs[k])
        if v is None:
            return None, None, f"compteur non numerique: {k}={champs[k]}"
        compteurs[k] = v
    return champs["etat"], compteurs, None


def verdict_journal_detail(texte: str) -> tuple[str, str | None]:
    """(VERT | ROUGE | ILLISIBLE, raison_si_illisible) d'un journal de CI de reference."""
    if not isinstance(texte, str):
        return "ILLISIBLE", "texte absent"
    lignes = [_ANSI.sub("", ligne) for ligne in texte.splitlines()]
    lignes = [ligne for ligne in lignes if not _LISTING.match(ligne)]
    idx = [i for i, ligne in enumerate(lignes) if _PREUVE.match(ligne)]
    if not idx:
        return "ILLISIBLE", "aucune ligne [preuve]"
    preuves = [_extraire_preuve(lignes[i]) for i in idx]
    for _, _, err in preuves:
        if err is not None:
            return "ILLISIBLE", err
    if len({(etat, tuple(sorted(c.items()))) for etat, c, _ in preuves if c is not None}) > 1:
        return "ILLISIBLE", "lignes [preuve] contradictoires"
    etat, compteurs, _ = preuves[-1]
    assert compteurs is not None
    sain = etat == "SUITE_COMPLETE" and all(compteurs[k] == 0 for k in _ZEROS)
    apres = lignes[idx[-1] + 1:]
    if any(_GATE_OK.match(ligne) for ligne in apres):
        return ("VERT" if sain else "ROUGE"), None
    if any("Tous les gates bloquants passent" in ligne for ligne in apres):
        return "ROUGE", None
    if sain:
        return "ILLISIBLE", "phrase de gate absente apres preuve saine"
    return "ROUGE", None


def verdict_journal(texte: str) -> str:
    """VERT / ROUGE / ILLISIBLE d'un journal de CI de reference."""
    return verdict_journal_detail(texte)[0]


def lots_premier_passage(verdicts: list) -> dict:
    """Lots = passages consecutifs jusqu'au premier VERT inclus ; un ILLISIBLE ouvre/prolonge un lot douteux."""
    lots_clos = verts1 = illisibles = 0
    courant = 0
    douteux = False
    for v in verdicts:
        if v == "ILLISIBLE":
            illisibles += 1
            courant += 1
            douteux = True
            continue
        courant += 1
        if v == "VERT":
            lots_clos += 1
            verts1 += int(courant == 1 and not douteux)
            courant = 0
            douteux = False
    return {"lots_clos": lots_clos, "verts_premier_passage": verts1, "lot_ouvert": 1 if courant else 0,
            "illisibles": illisibles}


def red_cite(sujet: str, corps: str) -> dict:
    """Regle UNIQUE (instrument KPI et garde du post-commit) : correctif = sujet fix/feat ; red_cite = corps qui
    atteste un RED vu avant le code."""
    correctif = bool(_CORRECTIF.match(sujet or ""))
    return {"correctif": correctif, "red_cite": correctif and _red_atteste(corps or "")}


def part_red_cite(commits: list) -> dict:
    """commits = [(sujet, corps)] ; correctif = sujet fix/feat ; red_cite = corps qui cite le RED observe."""
    verdicts = [red_cite(s, b) for s, b in commits]
    return {"correctifs": sum(1 for v in verdicts if v["correctif"]),
            "red_cite": sum(1 for v in verdicts if v["red_cite"])}


def _commits(depuis: str) -> list:
    r = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(ROOT), "log", "--since=%s" % depuis,
                        "--format=%s%x1f%b%x1e", "alpha"], capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        raise RuntimeError("git log illisible (rc=%s) : %s" % (r.returncode, (r.stderr or "")[:200]))
    out = []
    for bloc in r.stdout.split("\x1e"):
        if "\x1f" in bloc:
            sujet, corps = bloc.split("\x1f", 1)
            out.append((sujet.strip(), corps.strip()))
    return out


def _horodatage_journal(texte: str) -> str:
    m = _HORODATAGE.search(texte)
    return m.group(1).replace(" ", "T") if m else ""


def _parse_args(argv: list | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="KPI des methodes de dev")
    parser.add_argument("--journaux", default=JOURNAUX_DEFAUT)
    parser.add_argument("--depuis", default="2026-10-01")
    parser.add_argument("--sortie", default=str(SORTIE_DEFAUT))
    return parser.parse_args(argv)


def main(argv: list | None = None) -> int:
    ns = _parse_args(list(sys.argv[1:] if argv is None else argv))
    dossier = Path(ns.journaux)
    depuis = ns.depuis
    sortie = Path(ns.sortie)
    passages = []
    if not dossier.exists() or not dossier.is_dir():
        ci = {"passages": 0, "verts": 0, "rouges": 0, "lots_clos": 0, "verts_premier_passage": 0,
              "lot_ouvert": 0, "illisibles": 0, "illisible": f"dossier absent: {dossier}"}
    else:
        bruts = []
        for p in dossier.glob("ci_complete_*.txt"):
            try:
                texte = p.read_text(encoding="utf-8", errors="replace")
                v, raison = verdict_journal_detail(texte)
                date_j = _horodatage_journal(texte)
            except OSError:
                v, raison, date_j = "ILLISIBLE", "lecture impossible", ""
            bruts.append((date_j, p.name, v, raison))
        bruts.sort(key=lambda x: (x[0], x[1]))
        for date_j, nom, v, raison in bruts:
            entree = {"journal": nom, "verdict": v, "date": date_j}
            if raison:
                entree["raison"] = raison
            passages.append(entree)
        verdicts = [x["verdict"] for x in passages]
        ci = {"passages": len(passages), "verts": verdicts.count("VERT"), "rouges": verdicts.count("ROUGE"),
              **lots_premier_passage(verdicts)}
    try:
        red = {**part_red_cite(_commits(depuis)), "depuis": depuis}
    except RuntimeError as exc:
        red = {"illisible": str(exc)}
    rapport = {"genere": datetime.now(timezone.utc).isoformat(timespec="seconds"), "journaux": str(dossier),
               "ci": ci, "red": red, "detail": passages,
               "limite": "un journal par sha : une relance du meme sha ecrase la precedente (passages sous-comptes)"}
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
    fpy = ("%d/%d" % (ci["verts_premier_passage"], ci["lots_clos"])) if ci["lots_clos"] else "aucun lot clos"
    ci_str = ("ILLISIBLE (%s)" % ci["illisible"]) if "illisible" in ci else (
        "%d passages (%d verts, %d rouges, %d illisibles) ; lots verts au 1er passage %s"
        % (ci["passages"], ci["verts"], ci["rouges"], ci["illisibles"], fpy)
    )
    print("BILAN kpi_methode : CI de reference %s ; correctifs citant leur RED %s ; rapport %s"
          % (ci_str,
             ("%d/%d depuis %s" % (red["red_cite"], red["correctifs"], depuis)) if "correctifs" in red
             else "ILLISIBLE", sortie), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
