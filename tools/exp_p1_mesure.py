"""Experience P1 (fiche colonies v3) : mesure 3 bras du controleur de relance sur la boucle d'evolution du defi.

Bras (drapeau NOKIDO_RELANCE lu a chaque iteration par tools/forge_takehome_evolution.py) :
  A_reference = "0"       : axes en tourniquet (comportement d'avant P1) ;
  B_collant   = "collant" : rester sur l'axe, pivoter a DIRECTION_SEUIL_STAGNE essais sans amelioration ;
  C_controleur= "1"       : B + notes reflechir/consolider de decider_relance.
Gain du controleur = C contre B ; effet de la politique d'axe = B contre A.

Isolation (pas de worktree : le juge n'ecrit que dans ses dossiers temporaires et dans le registre qu'on lui passe) :
chaque run recoit sa COPIE de l'etat (registre des preuves, archive MAP-Elites, SSoT du debat), un dossier
d'evolution vierge et un Context Ledger neutralise ; l'etat vivant du defi n'est jamais ecrit. Les runs partent
tous du meme meilleur prouve. Ordre : par graine, bras permutes (random.Random(graine)) pour repartir dans le temps
la disponibilite des fournisseurs gratuits. Pas de comparateur multi-bras existant pour ce domaine
(introspect + forge_retrieval_sweep 05/12 ; tools/bancs/banc_tenns_arms_egales.py vise un autre banc).

Regle de decision (ecrite AVANT la mesure, owner 05/12) -- metrique principale = meilleur score final du juge officiel
(cycles, plus bas = mieux), a budget d'iterations egal :
  - un run illisible -> ILLISIBLE (aucune conclusion) ;
  - aucun run d'aucun bras n'ameliore -> NON_CONCLUANT (signal trop rare a ce budget ; jamais lu comme un rejet) ;
  - C retenu contre B seulement si mediane(C) < mediane(B) strictement ET aucune garde degradee :
    taux de PANNE de C <= celui de B + 10 points, et part d'iterations sans fournisseur de C <= celle de B + 10 points ;
  - sinon REJET. Meme regle pour B contre A (politique d'axe), rapportee a part.
Metrique secondaire : iterations jusqu'a la 1re amelioration. Processus (jamais decisionnel) : changements d'axe,
notes de relance, verdicts.

Usage : exp_p1_mesure.py --dry-run | exp_p1_mesure.py --iterations 12 --graines 1 2 3
Mode interne : exp_p1_mesure.py --un-run <dossier> --bras <B> --graine <g> --iterations <n>
"""
from __future__ import annotations

__FORGE_COLOR__ = "qualite/banc de mesure de l'experience P1 (controleur de relance du defi), regle ecrite avant"

import argparse
import json
import os
import random
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAS = {"A_reference": "0", "B_collant": "collant", "C_controleur": "1"}
GARDE_POINTS = 0.10


def plan(graines: list[int], bras: list[str]) -> list[dict]:
    out = []
    for g in graines:
        ordre = list(bras)
        random.Random(g).shuffle(ordre)
        out += [{"bras": b, "graine": g, "NOKIDO_RELANCE": BRAS[b]} for b in ordre]
    return out


def un_run(dossier: Path, bras: str, graine: int, iterations: int) -> int:
    """Execute UN run dans le processus courant, l'etat redirige vers `dossier` (appele en sous-processus)."""
    sys.path.insert(0, str(ROOT))
    os.environ["NOKIDO_RELANCE"] = BRAS[bras]
    random.seed(graine)
    import tools.forge_takehome_evolution as E
    dossier.mkdir(parents=True, exist_ok=True)
    for src, nom in ((E.REGISTRE, "registre_preuves.jsonl"), (E.SSOT_DEBAT, "debat_takehome_ssot.json")):
        if Path(src).is_file():
            shutil.copy2(src, dossier / nom)
    if Path(E.ARCHIVE_MAP_ELITES).is_file():
        (dossier / "map_elites").mkdir(exist_ok=True)
        shutil.copy2(E.ARCHIVE_MAP_ELITES, dossier / "map_elites" / "archive.json")
    E.REGISTRE = dossier / "registre_preuves.jsonl"
    E.SSOT_DEBAT = dossier / "debat_takehome_ssot.json"
    E.MAP_ELITES_DIR = dossier / "map_elites"
    E.ARCHIVE_MAP_ELITES = E.MAP_ELITES_DIR / "archive.json"
    E.EVO = dossier / "evolution"
    E.JOURNAL = E.EVO / "journal.jsonl"
    E.JOURNAL_MODELE_MONDE = dossier / "modele_monde_observations.jsonl"
    E._ledger = lambda: type("LedgerNeutre", (), {"observer_evidence": staticmethod(lambda *a, **k: {"neutre": True})})
    depart = (E.meilleur_prouve(E.REGISTRE) or {}).get("cycles")
    (dossier / "depart.json").write_text(json.dumps({"bras": bras, "graine": graine, "meilleur_depart": depart}),
                                         encoding="utf-8")
    return E.main(["--iterations", str(iterations)])


def lire_run(dossier: Path) -> dict:
    """Metriques d'un run depuis SON journal ; un journal absent ou illisible = ILLISIBLE, jamais zero."""
    try:
        depart = json.loads((dossier / "depart.json").read_text(encoding="utf-8")).get("meilleur_depart")
    except Exception:  # noqa: BLE001 - run mort avant de partir : dit
        return {"statut": "ILLISIBLE", "raison": "depart.json absent"}
    try:
        lignes = [json.loads(x) for x in (dossier / "evolution" / "journal.jsonl").read_text(
            encoding="utf-8").splitlines() if x.strip()]
    except Exception as e:  # noqa: BLE001 - journal absent : ILLISIBLE, jamais zero amelioration
        return {"statut": "ILLISIBLE", "raison": "journal: %s" % type(e).__name__, "meilleur_depart": depart}
    meilleur, premiere, verdicts, sans_fournisseur, changements, notes = depart, None, {}, 0, 0, 0
    axe_prec = None
    for k, r in enumerate(lignes):
        v = r.get("verdict")
        verdicts[v] = verdicts.get(v, 0) + 1
        if not r.get("fournisseur"):
            sans_fournisseur += 1
        if axe_prec is not None and r.get("axe") != axe_prec:
            changements += 1
        axe_prec = r.get("axe")
        if r.get("consigne_relance") or r.get("relance"):
            notes += 1
        c = (r.get("banc") or {}).get("cycles")
        if v == "AMELIORE" and isinstance(c, int) and (meilleur is None or c < meilleur):
            meilleur = c
            premiere = k + 1 if premiere is None else premiere
    n = len(lignes)
    return {"statut": "LU", "iterations": n, "meilleur_depart": depart, "meilleur_final": meilleur,
            "ameliore": meilleur is not None and depart is not None and meilleur < depart,
            "iter_1re_amelioration": premiere, "verdicts": verdicts,
            "taux_panne": (verdicts.get("PANNE", 0) / n) if n else None,
            "part_sans_fournisseur": (sans_fournisseur / n) if n else None, "changements_axe": changements,
            "notes_relance": notes}


def _taux(rs: list[dict], cle: str) -> float:
    xs = [r[cle] for r in rs if r.get(cle) is not None]
    return sum(xs) / len(xs) if xs else 0.0


def _comparer(var: list[dict], ref: list[dict]) -> dict:
    mv = [r["meilleur_final"] for r in var if isinstance(r.get("meilleur_final"), int)]
    mr = [r["meilleur_final"] for r in ref if isinstance(r.get("meilleur_final"), int)]
    if not mv or not mr or len(mv) < len(var) or len(mr) < len(ref):
        return {"decision": "ILLISIBLE", "raison": "run(s) sans score final lisible"}
    med_v, med_r = statistics.median(mv), statistics.median(mr)
    gardes = {"panne": _taux(var, "taux_panne") <= _taux(ref, "taux_panne") + GARDE_POINTS,
              "sans_fournisseur": _taux(var, "part_sans_fournisseur") <= _taux(ref, "part_sans_fournisseur")
              + GARDE_POINTS}
    ok = med_v < med_r and all(gardes.values())
    return {"decision": "RETENU" if ok else "REJET", "mediane_variante": med_v, "mediane_reference": med_r,
            "gardes": gardes}


def decider(runs: list[dict]) -> dict:
    if not runs or any(r.get("statut") != "LU" for r in runs):
        return {"decision": "ILLISIBLE", "raison": "run(s) illisible(s) : aucune conclusion"}
    if not any(r.get("ameliore") for r in runs):
        return {"decision": "NON_CONCLUANT", "raison": "aucun run n'ameliore le meilleur a ce budget"}
    par = {b: [r for r in runs if r["bras"] == b] for b in BRAS}
    return {"controleur_C_contre_B": _comparer(par["C_controleur"], par["B_collant"]),
            "politique_axe_B_contre_A": _comparer(par["B_collant"], par["A_reference"])}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--iterations", type=int, default=12)
    ap.add_argument("--graines", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--bras", default=",".join(BRAS))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--sortie", type=Path, default=None)
    ap.add_argument("--un-run", type=Path, default=None)
    ap.add_argument("--graine", type=int, default=0)
    a = ap.parse_args(argv)
    if a.un_run:
        return un_run(a.un_run, a.bras, a.graine, a.iterations)
    bras = [b for b in a.bras.split(",") if b in BRAS]
    p = plan(a.graines, bras)
    budget = {"runs": len(p), "iterations_par_run": a.iterations, "generations_max": len(p) * a.iterations,
              "jugements_max": len(p) * a.iterations}
    if a.dry_run:
        print(json.dumps({"dry_run": True, "budget": budget, "plan": p}, ensure_ascii=False, indent=1))
        return 0
    racine_exp = ROOT / "sandbox" / "workspace" / "defi_anthropic" / "exp_p1" / time.strftime("%Y%m%d_%H%M%S")
    racine_exp.mkdir(parents=True, exist_ok=True)
    runs = []
    for k, it in enumerate(p):
        d = racine_exp / ("%02d_%s_g%d" % (k, it["bras"], it["graine"]))
        t0 = time.time()
        with open(racine_exp / (d.name + ".log"), "w", encoding="utf-8", errors="replace") as log:
            rc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--un-run", str(d), "--bras",
                                 it["bras"], "--graine", str(it["graine"]), "--iterations", str(a.iterations)],
                                stdout=log, stderr=subprocess.STDOUT, check=False).returncode
        m = {**it, "rc": rc, "duree_s": round(time.time() - t0, 1), **lire_run(d)}
        runs.append(m)
        print("RUN %d/%d %s g%d rc=%s meilleur %s -> %s (%s s)" % (k + 1, len(p), it["bras"], it["graine"], rc,
              m.get("meilleur_depart"), m.get("meilleur_final"), m["duree_s"]), flush=True)
    rapport = {"budget": budget, "runs": runs, "decision": decider(runs), "dossier": str(racine_exp)}
    sortie = a.sortie or (racine_exp / "rapport.json")
    sortie.write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
    print("DECISION", json.dumps(rapport["decision"], ensure_ascii=False), "| rapport", sortie, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
