"""Mesure du plancher RAM avec autoregulation active (action hub liberer_ram)."""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None


def mesurer_ram_organisme_mo() -> float:
    """Releve la RAM privee (RSS) cumulee des processus Python/Nokido visibles."""
    if psutil is None:
        return 0.0
    total_bytes = 0
    try:
        for proc in psutil.process_iter(["name", "cmdline"]):
            try:
                nom = (proc.info.get("name") or "").lower()
                cmd = " ".join(proc.info.get("cmdline") or []).lower()
                if "nokido" in cmd or "forge_" in cmd or ("python" in nom and "laforge" in cmd):
                    total_bytes += proc.memory_info().rss
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                # Processus illisible : le total est un MINIMUM, pas une mesure complete (UNKNOWN != 0).
                __import__("logging").getLogger(__name__).debug("RSS processus illisible", exc_info=True)
                continue
    except Exception as e:
        raise RuntimeError(f"Erreur lecture RAM organisme: {e}") from e
    return round(total_bytes / (1024 * 1024), 2)


def appeler_liberer_ram(hub_url: str, needed_ram_gb: float) -> dict:
    """Appelle l'action `liberer_ram` du hub sans tuer ni redemarrer de service."""
    payload = json.dumps(
        {
            "action": "liberer_ram",
            "needed_ram_gb": needed_ram_gb,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{hub_url.rstrip('/')}/api/hub",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Mesure du plancher RAM autoregulee Nokido")
    parser.add_argument(
        "--hub-url",
        default=f"http://127.0.0.1:{os.environ.get('LAFORGE_HUB_PORT', '8766')}",
        help="URL du hub Nokido",
    )
    parser.add_argument("--needed-ram-gb", type=float, default=4.0, help="Besoin RAM cible en Go (0 < x <= 12)")
    parser.add_argument("--stabilisation", type=float, default=5.0, help="Attente de stabilisation en secondes")
    parser.add_argument("--dry-run", action="store_true", help="Mesure sans appeler liberer_ram (n'endort rien)")
    args = parser.parse_args()

    try:
        ram_avant = mesurer_ram_organisme_mo()
    except Exception as e:
        print(json.dumps({"error": str(e), "code": "ERR_MESURE_RAM"}, indent=2, ensure_ascii=False))
        return 1

    if args.dry_run:
        resultat = {
            "dry_run": True,
            "ram_avant_mo": ram_avant,
            "ram_apres_mo": ram_avant,
            "plancher_atteint_mo": ram_avant,
            "organes_endormis": [],
        }
        print(json.dumps(resultat, indent=2, ensure_ascii=False))
        return 0

    try:
        reponse_hub = appeler_liberer_ram(args.hub_url, args.needed_ram_gb)
        time.sleep(args.stabilisation)
        ram_apres = mesurer_ram_organisme_mo()
    except Exception as e:
        print(json.dumps({"error": str(e), "code": "ERR_LIBERER_RAM"}, indent=2, ensure_ascii=False))
        return 1

    organes = reponse_hub.get("action") or []
    if not isinstance(organes, list):
        organes = [str(organes)]

    resultat = {
        "dry_run": False,
        "ram_avant_mo": ram_avant,
        "ram_apres_mo": ram_apres,
        "plancher_atteint_mo": min(ram_avant, ram_apres),
        "organes_endormis": organes,
    }
    print(json.dumps(resultat, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
