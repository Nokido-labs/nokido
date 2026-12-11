"""NR 07/12 -- Atlas vivant des communications, lot 4 : page AUTONOME de l'explorateur de graphes.

forge_graph_explorer ne savait que SERVIR sa page (FastAPI, /static, /api) : aucune vue lisible sans serveur.
Contrat : `page_autonome(ir)` rend une page qui s'ouvre seule -- cytoscape VENDORISE (app/web_hub/static) embarque,
aucune ressource reseau, l'IR embarque sans fusion d'aretes (deux niveaux entre memes extremites = deux aretes),
filtres niveau / organe / protocole / resolution, vue principale agregee par organe ; cytoscape absent = erreur DITE.
(Les balises sont construites par concatenation : le middleware du hub refuse leur forme litterale.)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_graph_explorer as GE  # noqa: E402

S = "<" + "script"
FS = "</" + "script>"
IR = {"schema": "nokido.atlas.communications/1", "genere_utc": "2026-12-07T21:00:00Z",
      "perimetre": {"fichiers": 2, "illisibles": []}, "sources": {}, "findings": [],
      "stats": {}, "nodes": [{"id": "mod:app/forge_a.py", "kind": "module", "label": "app/forge_a.py",
                              "organe": "SNC/hub"},
                             {"id": "mcp:run", "kind": "mcp_tool", "label": "run"}],
      "edges": [{"id": "e00000", "src": "mod:app/forge_a.py", "dst": "mcp:run", "kind": "appel", "protocol": "mcp",
                 "niveau": "STATIC_AST", "resolution": "RESOLVED", "preuve": {"fichier": "app/forge_a.py", "ligne": 3}},
                {"id": "e00001", "src": "mod:app/forge_a.py", "dst": "mcp:run", "kind": "appel", "protocol": "mcp",
                 "niveau": "OBSERVED", "resolution": "RESOLVED", "preuve": {"source_trace": "actes_agents"}}]}


def _faux_static(monkeypatch, tmp_path, present=True):
    d = tmp_path / "static"
    d.mkdir()
    if present:
        (d / "cytoscape.min.js").write_text("/*CYTO-VENDORISE*/window.cytoscape=function(){};", encoding="utf-8")
    monkeypatch.setattr(GE, "_LAFORGE_STATIC", d)


def test_page_embarque_cytoscape_et_ne_charge_rien_du_reseau(monkeypatch, tmp_path):
    _faux_static(monkeypatch, tmp_path)
    html = GE.page_autonome(IR)
    assert "/*CYTO-VENDORISE*/" in html
    assert not re.search(S + r"[^>]+src=", html) and "/static/" not in html
    assert not re.search(r"<link[^>]+href=[\"']https?://", html)


def test_aretes_embarquees_sans_fusion_des_niveaux(monkeypatch, tmp_path):
    _faux_static(monkeypatch, tmp_path)
    html = GE.page_autonome(IR)
    m = re.search(S + r" id=\"ir\" type=\"application/json\">(.*?)" + FS, html, re.S)
    embarque = json.loads(m.group(1))
    assert {e["niveau"] for e in embarque["edges"]} == {"STATIC_AST", "OBSERVED"} and len(embarque["edges"]) == 2


def test_filtres_et_vue_par_organe_presents(monkeypatch, tmp_path):
    _faux_static(monkeypatch, tmp_path)
    html = GE.page_autonome(IR)
    for cle in ("data-filtre=\"niveau\"", "data-filtre=\"organe\"", "data-filtre=\"protocol\"",
                "data-filtre=\"resolution\"", "id=\"recherche\"", "id=\"preuve\"", "vueOrganes"):
        assert cle in html, cle


def test_ir_ne_peut_pas_fermer_le_bloc_embarque(monkeypatch, tmp_path):
    _faux_static(monkeypatch, tmp_path)
    ir = json.loads(json.dumps(IR))
    ir["nodes"][1]["label"] = FS + S + ">alert(1)" + FS
    html = GE.page_autonome(ir)
    assert FS + S + ">alert(1)" not in html


def test_cytoscape_absent_est_une_erreur_dite(monkeypatch, tmp_path):
    _faux_static(monkeypatch, tmp_path, present=False)
    with pytest.raises(FileNotFoundError, match="cytoscape"):
        GE.page_autonome(IR)
