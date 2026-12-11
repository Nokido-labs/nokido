"""NR 03/12 (decision owner « Retirer 8080 des deps ») : le worker de veille ne depend PAS de searxng au demarrage.

Mesure 03/12 14:09-14:14 : deps=[8766, 8080], Docker eteint -> searxng :8080 ferme -> superviseur « waiting for deps »
en boucle -> worker mort depuis 13:01 (pouls 5052 s), restart owner « NON ATTEINTE apres 90 s », digestion nocturne
(81e2f6f3d) impossible. Seules les etapes de RECHERCHE ont besoin de :8080, et les chaines le gerent deja au niveau
du noeud (watch_jobs bloque_par_dependance). Une dependance d'etape ne doit pas bloquer tout l'organe."""
from __future__ import annotations

import tomllib
from pathlib import Path

TOML = Path(__file__).resolve().parents[2] / "proxy_deno" / "core" / "services.toml"


def _service(nom):
    for s in tomllib.loads(TOML.read_text(encoding="utf-8")).get("service", []):
        if s.get("name") == nom:
            return s
    raise AssertionError("service %s absent de services.toml" % nom)


def test_le_worker_de_veille_ne_depend_pas_de_searxng():
    deps = _service("NokidoWatchAgent").get("deps", [])
    assert 8080 not in deps, deps
    assert 8766 in deps, deps  # le hub reste requis


def test_le_worker_garde_l_url_searxng_pour_ses_etapes_de_recherche():
    assert "8080" in _service("NokidoWatchAgent").get("env", {}).get("LAFORGE_SEARXNG_URL", "")
