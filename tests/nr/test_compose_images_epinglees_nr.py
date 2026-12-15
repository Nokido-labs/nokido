"""NR — Compose : images tirees d'un registre epinglees par digest, ports locaux en loopback (revue Copilot 12/12,
constats #2 et #3, prouves sur le code). Un service avec `build:` est construit localement : son image n'est pas tiree.
"""
from pathlib import Path

import pytest
import yaml

RACINE = Path(__file__).resolve().parents[2]
COMPOSES = ["docker-compose.yml", "docker/nokido/docker-compose.yml"]
#: Images CONSTRUITES sur la machine (jamais tirees d'un registre), reutilisees par des services sans `build:`.
#: Liste blanche nommee : une image absente d'ici et sans digest fait rougir le test.
IMAGES_LOCALES = {
    "nokido": "construite par docker/nokido/Dockerfile (services hub/full)",
    "netcfg-agent-mcp": "construite depuis le depot netcfg-agent local",
    "laforge-ml": "construite localement (worker ML)",
}


def _services(rel):
    return (yaml.safe_load((RACINE / rel).read_text(encoding="utf-8")) or {}).get("services") or {}


def _depot(image):
    """Nom du depot sans tag ni digest ; le tag commence au PREMIER `:` du dernier segment
    (`nokido:${BUILD_VARIANT:-hub}` -> `nokido`), un port de registre reste dans la tete."""
    tete, _, fin = str(image).split("@")[0].rpartition("/")
    return (tete + "/" if tete else "") + fin.split(":", 1)[0]


@pytest.mark.parametrize("rel", COMPOSES)
def test_images_tirees_epinglees_par_digest(rel):
    nues = {s: v["image"] for s, v in _services(rel).items()
            if v.get("image") and not v.get("build") and _depot(v["image"]) not in IMAGES_LOCALES
            and "@sha256:" not in str(v["image"])}
    assert not nues, "%s : image tiree sans digest (tag flottant) : %s" % (rel, nues)


@pytest.mark.parametrize("rel", COMPOSES)
def test_ports_publies_en_loopback(rel):
    ouverts = {s: p for s, v in _services(rel).items() for p in (v.get("ports") or [])
               if not str(p).startswith(("127.0.0.1:", "[::1]:"))}
    assert not ouverts, "%s : port publie sur toutes les interfaces : %s" % (rel, ouverts)
