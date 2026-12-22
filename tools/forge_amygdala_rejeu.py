#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""forge_amygdala_rejeu.py — REJEU HISTORIQUE (LECTURE SEULE) des seuils de l'amygdale.

Calibrage par rejeu des seuils (plancher voie basse 0.4, voie haute 0.6,
fenetre d'habituation 600 s).

CONTRAT DE LECTURE :
  * base ouverte en `file:...?mode=ro` + `PRAGMA query_only=1` ; un seul fichier
    (`--db`), aucun reseau.
  * `publish()` et `appraise_and_publish()` sont remplaces par une fonction qui
    LEVE : la salience est mesuree SANS publier.
  * modulation d'humeur/cortisol neutralisee.
  * ordre de rejeu : `ORDER BY ts ASC, id ASC`.
  * cle d'habituation reimplementee localement, meme regle que
    `forge_critical_events._cle_habituation` (commit 7c9ceaf87).
  * facteur d'habituation = `forge_amygdala._habituer(cle, maintenant=ts)`, fenetre
    forcee par combo, `_HABITUATION` remis a zero a chaque combo.
  * critere d'alerte = celui de `publish()` sans publier :
    `salience >= plancher AND tag != "neutral"`.

Usage :
    python tools/forge_amygdala_rejeu.py --db <critical_events.db> --sortie <rapport.md>
"""
from __future__ import annotations

__FORGE_COLOR__ = "immunitaire/amygdale-rejeu-seuils"

import argparse
import hashlib
import json
import sqlite3
import statistics
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
for _p in (str(RACINE / "app"), str(RACINE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

PLANCHERS_DEFAUT = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8)
FENETRES_DEFAUT = (300, 600, 1800)
ILLISIBLE = "ILLISIBLE"


def ouvrir_ro(db: Path) -> sqlite3.Connection:
    """Connexion READ-ONLY : uri mode=ro + query_only (toute ecriture leve)."""
    uri = "file:" + str(Path(db).resolve()).replace("\\", "/") + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only=1")
    return con


def incident_ouvert(con: sqlite3.Connection, kind: str, avant_id: int) -> bool:
    """Rejeu local de forge_critical_events._incident_ouvert sur connexion RO."""
    try:
        borne = int(avant_id or 0) or 2 ** 62
        r = con.execute(
            "SELECT 1 FROM forge_critical_events"
            " WHERE kind=? AND processed_at IS NULL AND id<? LIMIT 1",
            (kind, borne),
        ).fetchone()
        return r is not None
    except Exception:  # noqa: BLE001
        return True                        # le doute ne range jamais du cote calme


def cle_habituation_locale(con, kind, severity, row_id, sans_hab) -> str | None:
    """Rejeu local de forge_critical_events._cle_habituation (commit 7c9ceaf87)."""
    if str(severity or "").strip().upper() in sans_hab:
        return None
    if incident_ouvert(con, kind, row_id):
        return None
    return "%s|%s" % (kind, str(severity or "").strip().lower())


def percentile(valeurs, q: float):
    """Percentile par rang (method=inclusive). None si donnee absente."""
    if not valeurs:
        return None
    s = sorted(valeurs)
    if len(s) == 1:
        return float(s[0])
    return statistics.quantiles(s, n=100, method="inclusive")[int(round(q * 100)) - 1]


def fmt(v, nd=3):
    if v is None:
        return ILLISIBLE
    if isinstance(v, float):
        return ("%%.%df" % nd) % v
    return str(v)


def pct(part, total):
    return 0.0 if not total else 100.0 * part / total


def rejouer(evenements, planchers, fenetres, AM):
    """Boucle plancher x fenetre. `evenements` = liste ordonnee (ts ASC)."""
    lignes = []
    for pl in planchers:
        for fen in fenetres:
            AM.HABITUATION_FENETRE_S = fen
            AM._HABITUATION.clear()
            alertes = bruts = habitues = absorbes = 0
            h_al = h_tot = c_al = c_tot = 0
            for ev in evenements:
                facteur = 1.0
                if ev["cle"]:
                    facteur = AM._habituer(ev["cle"], maintenant=ev["ts"])
                    if facteur < 1.0:
                        habitues += 1
                sal = round(ev["sal"] * facteur, 3)
                alerte = sal >= pl and ev["tag"] != "neutral"
                brut = ev["sal"] >= pl and ev["tag"] != "neutral"
                bruts += brut
                alertes += alerte
                absorbes += brut and not alerte
                if ev["sev"] == "high":
                    h_tot += 1
                    h_al += alerte
                elif ev["sev"] == "critical":
                    c_tot += 1
                    c_al += alerte
            lignes.append({
                "plancher": pl, "fenetre": fen, "alertes": alertes,
                "alertes_bruts": bruts, "habitues": habitues, "absorbes": absorbes,
                "high_alertes": h_al, "high_total": h_tot,
                "crit_alertes": c_al, "crit_total": c_tot,
            })
    return lignes


def distribution_salience(verdicts):
    """Salience BRUTE par severite."""
    par = {}
    for v in verdicts:
        par.setdefault(v["sev"], []).append(v["sal"])
    return {
        sev: {"n": len(vals), "mediane": statistics.median(vals),
              "p90": percentile(vals, 0.90), "min": min(vals), "max": max(vals)}
        for sev, vals in sorted(par.items())
    }


def stats_intervalles(lignes, cle_fn):
    """Intervalles entre repetitions d'un meme genre (et d'une meme cle)."""

    def calcule(groupes):
        gaps = []
        multi = 0
        for ts in groupes.values():
            if len(ts) >= 2:
                multi += 1
                ts.sort()
                gaps += [b - a for a, b in zip(ts, ts[1:])]
        if not gaps:
            return {"groupes_multi": multi, "n_ecarts": 0}
        return {"groupes_multi": multi, "n_ecarts": len(gaps),
                "mediane_s": statistics.median(gaps), "p90_s": percentile(gaps, 0.90),
                "min_s": min(gaps), "max_s": max(gaps)}

    par_genre, par_cle = {}, {}
    for r in lignes:
        par_genre.setdefault(r["kind"], []).append(r["ts"])
        par_cle.setdefault(cle_fn(r), []).append(r["ts"])
    return {"genre": calcule(par_genre), "cle": calcule(par_cle)}


def table_grille(res, ouverts, n_total):
    entetes = ["plancher", "fenetre (s)", "alertes", "% evt", "alertes sans habituation",
               "repetitions habituees", "alertes supprimees", "high alertes",
               "high non alertes", "critical non alertes", "incidents ouverts"]
    out = ["| " + " | ".join(entetes) + " |", "|" + "|".join(["---:"] * len(entetes)) + "|"]
    for r in res:
        out.append("| %s | %s | %s | %.1f | %s | %s | %s | %s | %s | %s | %s |" % (
            r["plancher"], r["fenetre"], r["alertes"], pct(r["alertes"], n_total),
            r["alertes_bruts"], r["habitues"], r["absorbes"], r["high_alertes"],
            (str(r["high_total"] - r["high_alertes"]) if r["high_total"] else ILLISIBLE),
            (str(r["crit_total"] - r["crit_alertes"]) if r["crit_total"] else ILLISIBLE),
            ouverts))
    return "\n".join(out)


def construire_rapport(ctx):
    inter = (ctx["intervalles"].get("genre") or {}).get("mediane_s")
    md = ["# Rejeu historique des seuils de l'amygdale", "",
          "Mesures de `tools/forge_amygdala_rejeu.py` (lecture seule, aucune publication). "
          "Donnees absentes : `%s`." % ILLISIBLE, "",
          "## 1. Cadre", "",
          "* Source : `%s` (mode=ro + query_only)." % ctx["db"],
          "* Empreinte (sha256[:16] de `id|ts|kind|severity`) : **%s**." % ctx["empreinte"],
          "* Evenements rejoues : **%d**, incidents ouverts : %d." % (ctx["n"], ctx["ouverts"]),
          "* Gravites : %s." % ", ".join("%s=%d" % kv for kv in sorted(ctx["sev_counts"].items())),
          "* Modulation humeur/cortisol : neutralisee.", "",
          "## 2. Resultats par combo", "",
          table_grille(ctx["grille"], ctx["ouverts"], ctx["n"]), "",
          "## 3. Intervalles", "",
          "* Mediane des intervalles entre repetitions d'un meme genre : %s s." % fmt(inter, 1),
          ""]
    return "\n".join(md)


def principale() -> int:
    ap = argparse.ArgumentParser(description="Rejeu historique des seuils de l'amygdale (lecture seule).")
    ap.add_argument("--db", required=True)
    ap.add_argument("--sortie", required=True, help="rapport markdown ('-' = stdout)")
    ap.add_argument("--planchers", default=",".join(str(p) for p in PLANCHERS_DEFAUT))
    ap.add_argument("--fenetres", default=",".join(str(f) for f in FENETRES_DEFAUT))
    ap.add_argument("--format", choices=("md", "json"), default="md")
    args = ap.parse_args()

    planchers = [float(x) for x in args.planchers.split(",") if x.strip()]
    fenetres = [int(x) for x in args.fenetres.split(",") if x.strip()]
    db = Path(args.db)
    if not db.is_file():
        print(json.dumps({"erreur": "db absente", "db": str(db)}))
        return 2

    con = ouvrir_ro(db)
    import nokido_agent.app.forge_amygdala as AM
    from nokido_agent.app import forge_critical_events as CE

    def _interdit(*_a, **_k):
        raise RuntimeError("PUBLICATION INTERDITE pendant le rejeu")

    AM.publish = _interdit
    AM.appraise_and_publish = _interdit
    AM._mood_factor = lambda: (1.0, "mood=neutre(rejeu)")
    AM._cortisol_boost = lambda: (1.0, "")
    sans_hab = set(CE._SEVERITES_SANS_HABITUATION)

    rows = con.execute(
        "SELECT id, ts, kind, severity, payload, processed_at"
        " FROM forge_critical_events ORDER BY ts ASC, id ASC").fetchall()
    ouverts = con.execute(
        "SELECT COUNT(*) FROM forge_critical_events WHERE processed_at IS NULL").fetchone()[0]

    h = hashlib.sha256()
    pre, verdicts, sev_counts = [], [], {}
    for r in rows:
        kind, sev, rid = r["kind"], r["severity"], r["id"]
        h.update(("%s|%s|%s|%s\n" % (rid, r["ts"], kind, sev)).encode("utf-8"))
        sev_counts[sev] = sev_counts.get(sev, 0) + 1
        try:
            payload = json.loads(r["payload"])
        except Exception:  # noqa: BLE001
            payload = r["payload"]
        texte = "%s %s %s" % (kind, sev, json.dumps(payload, default=str)[:600])
        cle = cle_habituation_locale(con, kind, sev, rid, sans_hab)
        pre.append({"kind": kind, "ts": r["ts"], "cle": cle})
        v = AM.appraise(texte)
        verdicts.append({"ts": r["ts"], "sev": sev, "cle": cle, "sal": v.salience, "tag": v.tag})
    con.close()

    ctx = {"db": str(db), "empreinte": h.hexdigest()[:16], "n": len(rows), "ouverts": ouverts,
           "sev_counts": sev_counts,
           "grille": rejouer(verdicts, planchers, fenetres, AM),
           "dist": distribution_salience(verdicts) if verdicts else {},
           "intervalles": stats_intervalles(pre, lambda r: r["cle"] or r["kind"])}

    if args.format == "json":
        print(json.dumps(ctx, ensure_ascii=False, default=str))
        return 0
    md = construire_rapport(ctx)
    if args.sortie == "-":
        sys.stdout.write(md + "\n")
        return 0
    sortie = Path(args.sortie)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(md + "\n", encoding="utf-8")
    print(json.dumps({"sortie": str(sortie), "evenements": len(rows),
                      "publication": "INTERDITE"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(principale())
