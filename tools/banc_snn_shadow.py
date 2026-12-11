"""Banc SNN shadow : le SNN est un PREDICTEUR, jamais un regulateur (decision 2026-09-02).

Serie : vitals_history (+ retro-join si disponible), split TEMPOREL 60/40.
Parametres de A/B/D-tuned choisis sur le TRAIN seul ; mesures sur le TEST seul.
Lecture seule. Lancement : exec dans le sandbox python (aucun service touche).
"""
import sys, json, itertools, bisect
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
from nokido_agent.app.forge_resource_manager import read_vitals_history

REFR = 60.0
GAP_EP = 300.0


def episodes(rows, thr):
    eps, deb, fin = [], None, None
    for r in rows:
        if r["ram_pct"] > thr:
            if deb is None:
                deb = fin = r["ts"]
            elif r["ts"] - fin > GAP_EP:
                eps.append((deb, fin)); deb = fin = r["ts"]
            else:
                fin = r["ts"]
    if deb is not None:
        eps.append((deb, fin))
    return eps


def refract(ts_list):
    out, last = [], -1e18
    for t in ts_list:
        if t - last >= REFR:
            out.append(t); last = t
    return out


def evaluer(alarms, eps, t0, t1, H):
    eps = [e for e in eps if t0 <= e[0] <= t1]
    al = [a for a in alarms if t0 <= a <= t1]
    vus, leads = 0, []
    for on, _ in eps:
        w = [a for a in al if on - H <= a < on]
        if w:
            vus += 1; leads.append(on - min(w))
    onsets = sorted(e[0] for e in eps)
    allon = sorted(e[0] for e in eps)
    fp = 0
    for a in al:
        if any(e[0] <= a <= e[1] + GAP_EP for e in eps):
            continue
        i = bisect.bisect_right(allon, a)
        if i < len(allon) and allon[i] - a <= H:
            continue
        fp += 1
    j = max((t1 - t0) / 86400.0, 1e-9)
    return {"episodes": len(eps), "vus": vus,
            "avance_moy_s": round(sum(leads) / len(leads), 1) if leads else None,
            "alarmes": len(al), "fp": fp, "fp_par_jour": round(fp / j, 2)}


def run_A(rows, t):
    return refract([r["ts"] for r in rows if r["ram_pct"] >= t])


def feats(rows):
    ts = [r["ts"] for r in rows]
    sl = []
    for i, r in enumerate(rows):
        j = bisect.bisect_left(ts, r["ts"] - 300.0)
        dt = r["ts"] - ts[j]
        sl.append(60.0 * (r["ram_pct"] - rows[j]["ram_pct"]) / dt if dt > 0 else 0.0)
    return sl


def run_B(rows, sl, t1, s, f):
    out = []
    for r, p in zip(rows, sl):
        if r["ram_pct"] >= t1 and p >= s:
            fr = r.get("ram_free_gb")
            if f is None or (fr is not None and fr < f):
                out.append(r["ts"])
    return refract(out)


def run_D(rows, gain, ref, beta=0.95, thr=1.0):
    mem, out = 0.0, []
    for r in rows:
        x = max(0.0, r["ram_pct"] / 100.0 - ref) * gain
        reset = thr if mem > thr else 0.0
        mem = beta * mem + x - reset
        if mem > thr:
            out.append(r["ts"])
    return refract(out)


def choisir(cands, eps, t0, t1, H):
    res = [(p, evaluer(a, eps, t0, t1, H)) for p, a in cands]
    ok = [x for x in res if x[1]["episodes"] > 0]
    if not ok:
        return None, None
    mx = max(x[1]["vus"] / x[1]["episodes"] for x in ok)
    pool = [x for x in ok if x[1]["vus"] / x[1]["episodes"] >= 0.9 * mx]
    pool.sort(key=lambda x: (x[1]["fp_par_jour"], -(x[1]["avance_moy_s"] or 0)))
    return pool[0]


def main():
    h = [r for r in read_vitals_history(0.0, 10 ** 9) if r.get("ram_pct") is not None and r.get("ts")]
    h.sort(key=lambda r: r["ts"])
    tcut = h[int(len(h) * 0.6)]["ts"]
    tr = [r for r in h if r["ts"] <= tcut]
    te = [r for r in h if r["ts"] > tcut]
    sl_tr, sl_te = feats(tr), feats(te)
    out = {"n": len(h), "n_train": len(tr), "n_test": len(te),
           "jours_train": round((tr[-1]["ts"] - tr[0]["ts"]) / 86400, 2),
           "jours_test": round((te[-1]["ts"] - te[0]["ts"]) / 86400, 2),
           "pas_median_s": sorted(b["ts"] - a["ts"] for a, b in zip(h, h[1:]))[len(h) // 2],
           "ram_max_pct": max(r["ram_pct"] for r in h)}
    for nom, thr, H in (("Q1_>85%_30s", 85.0, 30.0), ("Q2_>95%_120s", 95.0, 120.0)):
        eps = episodes(h, thr)
        a0, a1, b0, b1 = tr[0]["ts"], tr[-1]["ts"], te[0]["ts"], te[-1]["ts"]
        q = {"episodes_train": len([e for e in eps if a0 <= e[0] <= a1]),
             "episodes_test": len([e for e in eps if b0 <= e[0] <= b1])}
        # A
        gridA = [(t, run_A(tr, t)) for t in range(60, 100, 1)]
        pA, _ = choisir(gridA, eps, a0, a1, H) or (None, None)
        # B
        gridB = [((t1, s, f), run_B(tr, sl_tr, t1, s, f))
                 for t1 in range(60, 98, 2) for s in (-99, 0.0, 0.5, 1.0, 2.0) for f in (None, 3.0, 2.0)]
        pB, _ = choisir(gridB, eps, a0, a1, H) or (None, None)
        # D tuned
        gridD = [((g, r), run_D(tr, g, r)) for g in (8, 16, 32, 64, 128) for r in (0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90)]
        pD, _ = choisir(gridD, eps, a0, a1, H) or (None, None)
        if q["episodes_train"] == 0:
            q["verdict"] = "ILLISIBLE : aucun episode dans le train"
        res = {}
        if pA is not None: res["A"] = {"param": pA, "train": evaluer(run_A(tr, pA), eps, a0, a1, H), "test": evaluer(run_A(te, pA), eps, b0, b1, H)}
        if pB is not None: res["B"] = {"param": pB, "train": evaluer(run_B(tr, sl_tr, *pB), eps, a0, a1, H), "test": evaluer(run_B(te, sl_te, *pB), eps, b0, b1, H)}
        res["D_prod_gain32_fige"] = {"param": (32, 0.85), "test": evaluer(run_D(te, 32, 0.85), eps, b0, b1, H)}
        if pD is not None: res["D_tune"] = {"param": pD, "train": evaluer(run_D(tr, *pD), eps, a0, a1, H), "test": evaluer(run_D(te, *pD), eps, b0, b1, H)}
        q["res"] = res
        out[nom] = q
    print(json.dumps(out, ensure_ascii=False, indent=1))


# 10/12 (rejeu --reference 82efb5e6d) : sans garde, IMPORTER ce module lancait le banc (IndexError sans donnees).
if __name__ == "__main__":
    main()
