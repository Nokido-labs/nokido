# -*- coding: utf-8 -*-
"""NR 17/12 : la regle « script maison de veille hors depot » ne refuse plus l'outillage de surveillance de jobs.

Vecu 17/12 : `C:/tmp/laforge_jobs/red_watch_commande.py` (rejeu pytest du veilleur de jobs, aucune ingestion) refuse
deux fois par [pipeline-incontournable] veille_url_create_job : le motif `watch` seul attrapait job_watch. Le motif vise
l'agent de veille (`watch_agent`), pas toute surveillance."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _regles():
    doc = json.loads((ROOT / "config" / "pipelines_officiels.json").read_text(encoding="utf-8"))
    pipe = next(p for p in doc["pipelines"] if p["id"] == "veille_url_create_job")
    sigs = pipe["signatures_contournement"]
    assert sigs, "aucune signature de contournement lue : le NR ne prouverait rien"
    return [re.compile(m["regex"], re.IGNORECASE) for m in sigs if m.get("regex")]


def _refuse(texte: str) -> bool:
    return any(r.search(texte.lower()) for r in _regles())


def test_script_de_surveillance_de_job_admis():
    """Outillage job_watch hors depot : jamais une veille."""
    assert not _refuse("C:/tmp/laforge_jobs/red_watch_commande.py")
    assert not _refuse("C:/tmp/laforge_jobs/pytest_watch_commande.py")


def test_script_maison_de_veille_toujours_refuse():
    """Les vrais contournements restent refuses : veille, ingestion, crawl, agent de veille."""
    assert _refuse("C:/tmp/veille_rapide.py")
    assert _refuse("C:/tmp/x/ingest_urls.py")
    assert _refuse("C:/tmp/crawl_doc.py")
    assert _refuse("C:/tmp/x/watch_agent_run.py")
