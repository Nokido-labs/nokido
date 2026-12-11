"""Instance llama.cpp CPU de BANC (bge-m3, meme GGUF que :8099, -ngl 0 --device none), port 8199.

Pourquoi un outil versionne : mesure 17/11 (job_cb893a56a1a1) -- le compte des jobs recoit
« PermissionError: [WinError 5] Acces refuse » en lancant llama-server.exe du profil owner.
`trusted_script` (compte LaForgeTrusted) n'execute que des scripts suivis par git : cet outil
demarre l'instance DETACHEE, note son pid, et l'arrete sur demande. Hygiene : ce qu'on reveille
on le rend (--stop). Aucun service declare : instance ephemere de mesure, jamais de production.

Usage : forge_llama_cpu_banc.py --start [--threads 4] | --stop | --statut
"""
__FORGE_COLOR__ = "Memoire/banc embedder CPU"

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
def _racine_donnees():
    """DONNEES par forge_db_path.racine_donnees() (cliquet racine_donnees) ; repli : racine du code, comme avant."""
    try:
        from nokido_agent.app.forge_db_path import racine_donnees
    except ImportError:
        try:
            from forge_db_path import racine_donnees
        except ImportError:
            return ROOT
    return racine_donnees()


DONNEES = _racine_donnees()
GGUF = DONNEES / "data" / "llm_models" / "bge-m3-Q8_0.gguf"
LLAMA = Path(r"%USERPROFILE%\llama-vulkan\llama-server.exe")
PORT = 8199
ETAT = DONNEES / "sandbox" / "llama_cpu_banc.json"


def _sante() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/health" % PORT, timeout=2) as r:
            return json.loads(r.read()).get("status") == "ok"
    except Exception:  # noqa: BLE001
        return False


def start(threads: int) -> int:
    if _sante():
        print("deja en service sur :%d" % PORT)
        return 0
    argv = [str(LLAMA), "-m", str(GGUF), "--embedding", "--pooling", "cls", "-ngl", "0", "--device", "none",
            "--host", "127.0.0.1", "--port", str(PORT), "-c", "4096", "-b", "4096", "--ubatch-size", "4096",
            "--parallel", "1", "-t", str(threads)]
    log = open(DONNEES / "sandbox" / "llama_cpu_banc.log", "w", encoding="utf-8", errors="replace")
    p = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT,
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)
                         | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    ETAT.write_text(json.dumps({"pid": p.pid, "threads": threads, "ts": time.time()}), encoding="utf-8")
    for _ in range(45):
        if _sante():
            print("en service : pid %d, %d threads, :%d" % (p.pid, threads, PORT))
            return 0
        if p.poll() is not None:
            print("sorti rc=%s (voir sandbox/llama_cpu_banc.log)" % p.returncode)
            return 2
        time.sleep(1)
    print("pas de /health en 45 s (pid %d toujours vivant : chargement lent ?)" % p.pid)
    return 3


def stop() -> int:
    if not ETAT.exists():
        print("aucune instance notee")
        return 0
    pid = json.loads(ETAT.read_text(encoding="utf-8")).get("pid")
    r = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True,
                       errors="replace")
    print("taskkill pid %s rc=%d %s" % (pid, r.returncode, (r.stdout or r.stderr).strip()[:160]))
    ETAT.unlink()
    print("port :%d %s" % (PORT, "ENCORE OUVERT" if _sante() else "ferme"))
    return 0


def mesure(threads: int, par_classe: int, banc_dir: Path) -> int:
    """Demarre, mesure, ARRETE dans le meme appel.

    Mesure 17/11 : trusted_script termine tout l'arbre de processus en sortant (le llama-server
    detache, pid 4308, est mort avec lui) -- une instance ne peut pas lui survivre. La mesure tient
    donc dans l'appel : sous-echantillon du banc fige (C:/tmp/banc256), cos contre les vecteurs
    Vulkan de reference (vec_A.json), debit en jetons/s.
    """
    import math

    ech = json.loads((banc_dir / "echantillon.json").read_text(encoding="utf-8"))
    vec_a = json.loads((banc_dir / "vec_A.json").read_text(encoding="utf-8"))
    choix = []
    for k in range(4):
        idx = [i for i, x in enumerate(ech) if x["classe"] == k and vec_a[i] is not None][:par_classe]
        choix += idx
    if start(threads) != 0:
        return 2
    try:
        res = []
        for i in choix:
            corps = json.dumps({"input": [ech[i]["texte"]]}).encode()
            req = urllib.request.Request("http://127.0.0.1:%d/v1/embeddings" % PORT, data=corps,
                                         headers={"Content-Type": "application/json"})
            t0 = time.monotonic()
            with urllib.request.urlopen(req, timeout=40) as r:
                d = json.loads(r.read())
            dt = time.monotonic() - t0
            v, ref = d["data"][0]["embedding"], vec_a[i]
            c = sum(x * y for x, y in zip(v, ref)) / (math.sqrt(sum(x * x for x in v))
                                                     * math.sqrt(sum(y * y for y in ref)))
            jet = (d.get("usage") or {}).get("prompt_tokens")
            res.append({"classe": ech[i]["classe"], "jetons": jet, "s": round(dt, 2), "cos_vs_A": round(c, 6)})
            print(json.dumps(res[-1]), flush=True)
        tot_s = sum(r["s"] for r in res)
        tot_j = sum(r["jetons"] or 0 for r in res)
        print("RESUME threads=%d n=%d chunks/s=%.3f jetons/s=%.1f cos_min=%.6f sous_0999=%d" % (
            threads, len(res), len(res) / tot_s if tot_s else 0, tot_j / tot_s if tot_s else 0,
            min(r["cos_vs_A"] for r in res), sum(1 for r in res if r["cos_vs_A"] < 0.999)), flush=True)
        return 0
    finally:
        stop()


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--start", action="store_true")
    g.add_argument("--stop", action="store_true")
    g.add_argument("--statut", action="store_true")
    g.add_argument("--mesure", action="store_true", help="demarre, mesure le sous-echantillon, arrete")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--par-classe", type=int, default=2)
    ap.add_argument("--banc", default=r"C:\tmp\banc256")
    a = ap.parse_args()
    if a.mesure:
        return mesure(a.threads, a.par_classe, Path(a.banc))
    if a.start:
        return start(a.threads)
    if a.stop:
        return stop()
    print(json.dumps({"sante": _sante(), "etat": json.loads(ETAT.read_text()) if ETAT.exists() else None}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
