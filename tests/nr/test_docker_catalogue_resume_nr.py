"""NR 16/11 (choix owner « vue résumée dans le broker ») : inventaire COMPACT du catalogue MCP Docker.

`docker mcp catalog show mcp/docker-mcp-catalog` rend chaque serveur outil par outil (YAML) : la sortie du broker
etait coupee apres 2 serveurs, l'inventaire etait illisible. Capacite NEUVE : le RED est l'absence de l'option
(dit, pas deguise). Teste par le point d'entree reel (main), run_docker double (aucun docker reel).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_docker_agent as fda  # noqa: E402

_YAML = """ref: mcp/docker-mcp-catalog:latest
title: Docker MCP Catalog
servers:
- type: image
  snapshot:
    server:
      name: SQLite
      title: SQLite (Archived)
      tools:
      - name: read_query
        annotations:
          readOnlyHint: true
      - name: write_query
      metadata:
        category: database
- type: image
  snapshot:
    server:
      name: airtable-mcp-server
      title: Airtable
      secrets:
      - name: airtable-mcp-server.api_key
        env: AIRTABLE_API_KEY
      tools:
      - name: delete_records
        annotations:
          readOnlyHint: false
          destructiveHint: true
      - name: list_bases
        annotations:
          readOnlyHint: true
      metadata:
        category: productivity
"""


def test_catalogue_long_jamais_tronque(monkeypatch, capsys, tmp_path):
    """Mesure reelle 16/11 (job_75b9a8cf809e -> job_790c87b505a7) : inventaire = 2 serveurs, car run_docker coupe
    stdout a 8000 caracteres et le YAML tronque ne garde que les premiers. Chemin reel : subprocess double, pas
    run_docker ; un catalogue de 60 serveurs (> 8000 car.) doit sortir ENTIER."""
    from types import SimpleNamespace
    bloc = "\n".join(
        "- type: image\n  snapshot:\n    server:\n      name: serveur-%02d\n      title: Serveur %02d\n"
        "      description: %s\n      tools:\n      - name: lire\n      metadata:\n        category: test" % (
            i, i, "x" * 120) for i in range(60))
    yaml_long = "ref: mcp/docker-mcp-catalog:latest\nservers:\n" + bloc + "\n"
    assert len(yaml_long) > 8000
    monkeypatch.setattr(fda.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(returncode=0, stdout=yaml_long, stderr=""))
    monkeypatch.setattr(fda, "AUDIT", tmp_path / "audit.jsonl")
    monkeypatch.setattr(sys, "argv", ["forge_docker_agent.py", "--catalogue-resume", "mcp/docker-mcp-catalog"])
    assert fda.main() == 0
    r = json.loads(capsys.readouterr().out)
    assert r["n"] == 60, r["n"]


def test_resume_une_ligne_par_serveur(monkeypatch, capsys):
    appels = []

    def faux_run(argv, timeout=120, **_k):
        appels.append(list(argv))
        return {"ok": True, "decision": "ALLOW", "reason": "test", "rc": 0, "stdout": _YAML}

    monkeypatch.setattr(fda, "run_docker", faux_run)
    monkeypatch.setattr(sys, "argv", ["forge_docker_agent.py", "--catalogue-resume", "mcp/docker-mcp-catalog"])
    assert fda.main() == 0
    r = json.loads(capsys.readouterr().out)
    assert appels and appels[0][:4] == ["mcp", "catalog", "show", "mcp/docker-mcp-catalog"]
    assert r["n"] == 2
    par_nom = {s["nom"]: s for s in r["serveurs"]}
    assert par_nom["SQLite"]["archive"] is True and par_nom["SQLite"]["n_outils"] == 2
    assert par_nom["SQLite"]["categorie"] == "database"
    air = par_nom["airtable-mcp-server"]
    assert air["secrets"] == ["AIRTABLE_API_KEY"]
    assert air["destructeurs"] == ["delete_records"]
    assert air["archive"] is False
