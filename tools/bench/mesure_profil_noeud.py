"""Mesure du profil noeud Nokido (disque avant/apres + RSS hub/services, mediane de 3)."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None


def parse_packs(packs_raw: str) -> list[str]:
    """Parse et valide la liste CSV des paquets (--packs packA,packB)."""
    packs = [p.strip() for p in packs_raw.split(",") if p.strip()]
    if not packs:
        raise ValueError("Le parametre --packs doit contenir au moins un paquet (ex: --packs packA,packB)")
    return packs


def trouver_port_libre(port_depart: int = 8810, max_essais: int = 50) -> int:
    """Trouve un port TCP libre sur localhost."""
    for port in range(port_depart, port_depart + max_essais):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError(f"Aucun port libre trouve entre {port_depart} et {port_depart + max_essais}")


def env_isole(tmpdir: Path, port: int) -> dict[str, str]:
    """Environnement isole avec base RAG jetable sous tmpdir."""
    stub = tmpdir / "rag_jetable.db"
    sqlite3.connect(stub).close()
    env = os.environ.copy()
    env.update(
        {
            "LAFORGE_HUB_PORT": str(port),
            "LAFORGE_HUB_HOST": "127.0.0.1",
            "PYTHONUNBUFFERED": "1",
            "LAFORGE_DB": str(stub),
            "NOKIDO_DATA_DIR": str(tmpdir / "donnees"),
            "LAFORGE_RAG_PREWARM": "0",
            "LAFORGE_SAMPLER_AUTOSTART": "0",
        }
    )
    return env


def mesurer_rss_processus(pid: int) -> float:
    """Retourne le RSS total (processus + enfants) en Mo."""
    if psutil is None:
        return 0.0
    try:
        p = psutil.Process(pid)
        rss_bytes = p.memory_info().rss
        for child in p.children(recursive=True):
            try:
                rss_bytes += child.memory_info().rss
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                # Enfant illisible : le total est un MINIMUM, pas une mesure complete (UNKNOWN != 0).
                __import__("logging").getLogger(__name__).debug("RSS enfant %s illisible", child.pid, exc_info=True)
        return rss_bytes / (1024 * 1024)
    except Exception as e:
        raise RuntimeError(f"Erreur lecture RSS processus {pid}: {e}") from e


def mesurer_iteration(
    numero: int,
    depot_root: Path,
    packs: list[str],
    port: int,
    repos_s: int = 60,
    entree: str = "source",
) -> dict:
    """Execute une repetition du protocole de mesure noeud."""
    with tempfile.TemporaryDirectory(prefix=f"nokido_noeud_iter_{numero}_") as tmp_str:
        tmpdir = Path(tmp_str)
        venv_dir = tmpdir / "venv"
        packs_dir = tmpdir / "packs"
        packs_dir.mkdir(parents=True, exist_ok=True)

        try:
            disk_before = shutil.disk_usage(tmpdir).used
        except Exception as e:
            raise RuntimeError(f"Erreur lecture disque avant installation: {e}") from e

        t0 = time.perf_counter()
        subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True, capture_output=True)
        py_exe = venv_dir / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        subprocess.run(
            [str(py_exe), "-m", "pip", "install", "--quiet", f"{depot_root}[hub,rag]"],
            check=True,
            capture_output=True,
            text=True,
            errors="replace",
        )
        # Marqueur d'installation du paquet general + paquets choisis dans le dossier isole
        for pack in ["general", *packs]:
            (packs_dir / f"{pack}.installed").write_text(pack, encoding="utf-8")
        duree_install = time.perf_counter() - t0

        try:
            disk_after = shutil.disk_usage(tmpdir).used
        except Exception as e:
            raise RuntimeError(f"Erreur lecture disque apres installation: {e}") from e
        disk_delta_bytes = max(0, disk_after - disk_before)

        env = env_isole(tmpdir, port)
        if entree == "roue":
            exe = py_exe.parent / ("nokido-hub.exe" if sys.platform == "win32" else "nokido-hub")
            commande, dossier = [str(exe)], str(tmpdir)
        else:
            commande, dossier = [str(py_exe), str(depot_root / "tools" / "nokido_hub.py")], str(depot_root)

        t_start = time.perf_counter()
        proc = subprocess.Popen(
            commande,
            cwd=dossier,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            url_health = f"http://127.0.0.1:{port}/health"
            t_boot = None
            for _ in range(60):
                if proc.poll() is not None:
                    _, err = proc.communicate()
                    raise RuntimeError(f"Hub crashe (rc={proc.returncode}): {err.decode(errors='replace')}")
                try:
                    with urllib.request.urlopen(url_health, timeout=1.0) as resp:
                        if resp.status == 200:
                            t_boot = time.perf_counter() - t_start
                            break
                except Exception:
                    time.sleep(0.5)

            if t_boot is None:
                raise TimeoutError(f"Hub injoignable sur {url_health} apres 30 s")

            time.sleep(repos_s)
            rss_mo = mesurer_rss_processus(proc.pid)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

        return {
            "iteration": numero,
            "duree_install_s": round(duree_install, 3),
            "disk_before_bytes": disk_before,
            "disk_after_bytes": disk_after,
            "disk_delta_bytes": disk_delta_bytes,
            "boot_s": round(t_boot, 3),
            "rss_repos_mo": round(rss_mo, 2),
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Mesure du profil noeud Nokido (paquets + RSS + disque)")
    parser.add_argument("--packs", required=True, help="Liste CSV des paquets a installer (ex: packA,packB)")
    parser.add_argument("--repetitions", type=int, default=3, help="Nombre de repetitions (defaut: 3)")
    parser.add_argument("--repos", type=int, default=60, help="Attente au repos en secondes (defaut: 60)")
    parser.add_argument("--port", type=int, default=None, help="Port cible libre (defaut: auto)")
    parser.add_argument("--entree", choices=("source", "roue"), default="source")
    parser.add_argument("--dry-run", action="store_true", help="Valide les arguments sans installer ni lancer")
    args = parser.parse_args()

    packs = parse_packs(args.packs)
    depot_root = Path(__file__).resolve().parent.parent.parent

    if args.dry_run:
        results = {
            "dry_run": True,
            "packs_installes": ["general", *packs],
            "repetitions": args.repetitions,
            "disk_before_bytes": 0,
            "disk_after_bytes": 0,
            "medians": {"duree_install_s": 0.0, "disk_delta_bytes": 0, "boot_s": 0.0, "rss_repos_mo": 0.0},
            "iterations": [],
        }
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return 0

    try:
        port = args.port or trouver_port_libre()
        iterations = [
            mesurer_iteration(i, depot_root, packs, port, repos_s=args.repos, entree=args.entree)
            for i in range(1, args.repetitions + 1)
        ]
    except Exception as e:
        print(json.dumps({"error": str(e), "code": "ERR_MESURE_NOEUD"}, indent=2, ensure_ascii=False))
        return 1

    results = {
        "dry_run": False,
        "packs_installes": ["general", *packs],
        "disk_before_bytes": iterations[0]["disk_before_bytes"],
        "disk_after_bytes": iterations[-1]["disk_after_bytes"],
        "medians": {
            "duree_install_s": round(statistics.median(r["duree_install_s"] for r in iterations), 3),
            "disk_delta_bytes": int(statistics.median(r["disk_delta_bytes"] for r in iterations)),
            "boot_s": round(statistics.median(r["boot_s"] for r in iterations), 3),
            "rss_repos_mo": round(statistics.median(r["rss_repos_mo"] for r in iterations), 2),
        },
        "iterations": iterations,
    }
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
