"""NR 19/12 (static_analysis_often / static_analysis_fixed, decision owner) : CodeQL tourne sur le depot PUBLIC.

Mesure du 19/12 : public `code-scanning/alerts` -> 404 « no analysis found » ; prive -> 403 sans GitHub Advanced
Security. Le workflow doit donc partir dans le dist et se declencher sur les branches publiques.
"""
import sys
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))

import forge_dist_publish as fdp  # noqa: E402


def test_codeql_embarque_dans_le_dist():
    assert ".github/workflows/codeql.yml" in fdp.WORKFLOWS_DIST


def test_codeql_se_declenche_sur_les_branches_publiques_et_chaque_semaine():
    doc = yaml.safe_load((RACINE / ".github/workflows/codeql.yml").read_text(encoding="utf-8"))
    on = doc.get(True, doc.get("on"))
    assert {"main", "next"} <= set(on["push"]["branches"])
    assert "main" in on["pull_request"]["branches"]
    assert on.get("schedule"), "analyse hebdomadaire attendue"
    etapes = [s.get("uses", "") for s in doc["jobs"]["analyse"]["steps"]]
    assert any("codeql-action/analyze@" in u and len(u.split("@")[1]) == 40 for u in etapes), "action epinglee par SHA"


def test_codeql_saute_sur_un_depot_prive_et_seulement_la():
    # Decision owner 22/12 : sans Advanced Security, chaque push prive sortait rouge. Le public doit rester analyse :
    # la condition porte sur la visibilite du depot, pas sur une branche ni sur un nom.
    doc = yaml.safe_load((RACINE / ".github/workflows/codeql.yml").read_text(encoding="utf-8"))
    assert doc["jobs"]["analyse"]["if"] == "${{ !github.event.repository.private }}"
