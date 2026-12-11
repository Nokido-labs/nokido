import sys, json, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))


def main() -> None:
    """10/12 (rejeu --reference 82efb5e6d) : le corps tournait a l'IMPORT (IndexError sur h[-1] sans historique)."""
    from nokido_agent.app.forge_resource_manager import read_vitals_history
    h = read_vitals_history(0.0, 10**9)
    print("n", len(h), "span_h", (h[-1]["ts"]-h[0]["ts"])/3600 if h else 0)
    c = collections.Counter()
    for r in h:
        for k, v in r.items():
            if v is not None:
                c[k] += 1
    print(json.dumps(c.most_common(), ensure_ascii=False))
    print(json.dumps(h[-1], ensure_ascii=False)[:1500] if h else "aucun historique de vitales")


if __name__ == "__main__":
    main()
