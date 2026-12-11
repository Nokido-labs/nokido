"""NR 25/11 : la dependance :8080 (SearXNG, conteneur searxng-laforge du Docker VMM) doit poser docker.wanted.
Elle posait llama.wanted (reliquat de llama-server sur :8080) : le keeper Docker n'etait jamais reveille,
NokidoWatchAgent attendait :8080 indefiniment et 5 veilles owner sont restees gelees (logs/supervisor/laforge-master.log
« intention llama.wanted posee (dep :8080 fermee) »)."""
import re
from pathlib import Path

TS = Path(__file__).resolve().parents[2] / "proxy_deno" / "core" / "supervisor_intention.ts"


def _dep_intent() -> dict:
    bloc = re.search(r"DEP_INTENT[^{]*\{(.*?)\};", TS.read_text(encoding="utf-8"), re.S).group(1)
    return {int(p): f for p, f in re.findall(r"(\d+)\s*:\s*\"([^\"]+)\"", bloc)}


def test_8080_reveille_docker():
    assert _dep_intent().get(8080) == "docker.wanted"


def test_piliers_inchanges():
    d = _dep_intent()
    assert d.get(8099) == "embed.wanted" and d.get(8100) == "rerank.wanted" and d.get(8091) == "llama.wanted"
