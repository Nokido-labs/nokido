"""NR -- configuration persistante Crawl4AI montee en lecture seule (owner 2026-11-30, choix « moins de crawls
simultanes »).

Propose par AGY-GCP (tache job_dd140941_1796050442, sandbox/workspace/nr_proposes/), relu et repris par Claude.
Constats (30/11, Gordon + source amont unclecode/crawl4ai:0.9.4) : VM Docker 1,915 Gio ; config integree a l'image =
40 pages simultanees (`crawler.pool.max_pages`), 4 workers (`limits.queue.workers`), seuil memoire 95 % ; sous charge
1,16 Gio et 168 % CPU. Toute modification interne au conteneur serait perdue : surcharge versionnee HORS SECRETS
(`config/crawl4ai_config.yml`) montee en lecture seule sur `/app/config.yml:ro`. Les cles du plan initial
(`max_pages_per_worker`, `max_workers`) n'existent pas en 0.9.4 : elles auraient ete ignorees en silence.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml


def _trouver_racine() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "tools" / "forge_crawl4ai_jeton.py").exists():
            return parent
    return Path(__file__).resolve().parents[2]


ROOT = _trouver_racine()
CONFIG_PATH = ROOT / "config" / "crawl4ai_config.yml"
COMPOSE_PATH = ROOT / "docker-compose.crawl4ai.yml"


def _charger_config() -> dict:
    assert CONFIG_PATH.exists(), f"Surcharge persistante absente : {CONFIG_PATH}"
    data = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict), "config/crawl4ai_config.yml doit etre un mapping YAML"
    return data


def _compose_sans_commentaires() -> str:
    if not COMPOSE_PATH.exists():
        # Fichier LOCAL (ignore par git) : absent d'un clone ou de la CI.
        pytest.skip("docker-compose.crawl4ai.yml absent (fichier local ignore par git)")
    lignes = COMPOSE_PATH.read_text(encoding="utf-8").splitlines()
    return "\n".join(l for l in lignes if not l.lstrip().startswith("#"))


def test_config_persistante_structure_complete():
    cfg = _charger_config()
    attendues = {"app", "llm", "redis", "limits", "rate_limiting", "security", "crawler", "logging",
                 "observability", "webhooks"}
    manquantes = attendues - set(cfg.keys())
    assert not manquantes, f"Sections manquantes dans {CONFIG_PATH.name} : {sorted(manquantes)}"


def test_config_persistante_borne_la_concurrence_sur_les_vraies_cles_094():
    cfg = _charger_config()
    crawler = cfg["crawler"]
    pool = crawler["pool"]
    queue = cfg["limits"]["queue"]

    max_pages = pool.get("max_pages")
    assert isinstance(max_pages, int) and not isinstance(max_pages, bool) and 1 <= max_pages <= 4, (
        f"crawler.pool.max_pages doit borner GLOBAL_SEM entre 1 et 4 (lu: {max_pages!r})"
    )
    workers = queue.get("workers")
    assert isinstance(workers, int) and not isinstance(workers, bool) and 1 <= workers <= 2, (
        f"limits.queue.workers doit etre dans [1, 2] (lu: {workers!r})"
    )
    seuil_mem = crawler.get("memory_threshold_percent")
    assert (
        isinstance(seuil_mem, (int, float)) and not isinstance(seuil_mem, bool) and 70.0 <= float(seuil_mem) <= 85.0
    ), f"crawler.memory_threshold_percent doit etre dans [70, 85] pour la VM 1,9 Gio (lu: {seuil_mem!r})"

    assert isinstance(pool.get("idle_ttl_sec"), int) and pool["idle_ttl_sec"] > 0
    assert isinstance(pool.get("max_pages_before_recycle"), int) and pool["max_pages_before_recycle"] > 0
    for cle_fantome in ("max_pages_per_worker", "max_workers"):
        assert cle_fantome not in pool, f"Cle inexistante en Crawl4AI 0.9.4 : crawler.pool.{cle_fantome}"


def test_config_persistante_sans_aucun_secret():
    brut = CONFIG_PATH.read_text(encoding="utf-8")
    cfg = _charger_config()
    assert cfg["security"].get("api_token", "") == "", "security.api_token doit rester vide (coffre/env seulement)"
    assert cfg["redis"].get("password", "") == "", "redis.password doit rester vide (ephemere via entrypoint.sh)"
    assert not cfg["llm"].get("api_key"), "llm.api_key ne doit jamais etre pose dans le fichier versionne"
    for interdit in ("demo-token", "FORGE_", "Bearer "):
        assert interdit not in brut, f"Chaine interdite detectee dans {CONFIG_PATH.name} : {interdit!r}"


def test_compose_monte_la_surcharge_en_lecture_seule():
    src = _compose_sans_commentaires()
    assert "volumes:" in src, "docker-compose.crawl4ai.yml doit declarer une section volumes:"
    doc = yaml.safe_load(src)
    volumes = doc["services"]["crawl4ai"].get("volumes") or []
    montages = [v for v in volumes if isinstance(v, str)
                and "config/crawl4ai_config.yml" in v.replace("\\", "/") and ":/app/config.yml:ro" in v]
    assert montages, ("Le service crawl4ai doit monter ./config/crawl4ai_config.yml:/app/config.yml:ro "
                      f"(volumes lus: {volumes!r})")


def test_compose_conserve_le_healthcheck_du_19_11():
    src = _compose_sans_commentaires()
    assert "healthcheck:" in src
    assert "11235/health" in src
    assert "free -m" not in src and "free " not in src


def test_compose_conserve_les_gardes_securite_et_image_epinglee():
    src = _compose_sans_commentaires()
    assert "image: unclecode/crawl4ai:0.9.4" in src
    assert "CRAWL4AI_API_TOKEN=${CRAWL4AI_API_TOKEN}" in src
    assert "demo-token" not in src
    assert "FORGE_" not in src
    assert '"127.0.0.1:11235:11235"' in src
    assert 'restart: "no"' in src
