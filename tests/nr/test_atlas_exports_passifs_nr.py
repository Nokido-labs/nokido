"""NR 07/12 -- Atlas vivant, lot 5 : vues n8n et Node-RED PASSIVES de l'atlas des communications.

La v1 (scripts/export_n8n_nod.py) exportait des noeuds OPERATIONNELS (httpRequest, executeCommand,
executeWorkflow). Contrat (mission owner) : l'organe de l'atlas rend ses propres vues, comme to_mermaid/to_html --
n8n : noOp (desactives) + stickyNote + manualTrigger seulement, workflow `active: false`, aucun credential, aucun
executeWorkflow ; agregat par organe (jamais de fusion de niveaux) ; > 90 noeuds -> maitre + sous-workflows par
organe ; inconnus CONSERVES (compte par resolution identique a l'IR) ; preuve d'exemple par lien.
Node-RED : `comment` seulement, et « NON VALIDE » ecrit (aucune instance joignable). valider_passif() dit les
violations ; un export de la v1 (httpRequest) est refuse.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_signal_atlas as SA  # noqa: E402

PASSIFS = {"n8n-nodes-base.noOp", "n8n-nodes-base.stickyNote", "n8n-nodes-base.manualTrigger"}


def _ir(n_modules=3):
    nodes = [{"id": "mod:app/m%d.py" % i, "kind": "module", "label": "app/m%d.py" % i,
              "organe": "SNC/hub" if i % 2 else "Digestif/Sens"} for i in range(n_modules)]
    nodes += [{"id": "mcp:run", "kind": "mcp_tool", "label": "run"},
              {"id": "svc:127.0.0.1:{}", "kind": "http", "label": "127.0.0.1:{}"}]
    edges = [
        {"id": "e0", "src": "mod:app/m0.py", "dst": "mcp:run", "kind": "appel", "protocol": "mcp",
         "niveau": "STATIC_AST", "resolution": "RESOLVED", "preuve": {"fichier": "app/m0.py", "ligne": 3}},
        {"id": "e1", "src": "mod:app/m0.py", "dst": "mcp:run", "kind": "appel", "protocol": "mcp",
         "niveau": "OBSERVED", "resolution": "RESOLVED", "preuve": {"source_trace": "actes_agents", "call_count": 9}},
        {"id": "e2", "src": "mod:app/m1.py", "dst": "svc:127.0.0.1:{}", "kind": "appel", "protocol": "http",
         "niveau": "STATIC_AST", "resolution": "DYNAMIC", "preuve": {"fichier": "app/m1.py", "ligne": 7}},
        {"id": "e3", "src": "mod:app/m2.py", "dst": "mod:app/m1.py", "kind": "import", "protocol": "python_import",
         "niveau": "STATIC_AST", "resolution": "AMBIGUOUS", "preuve": {"fichier": "app/m2.py", "ligne": 1}},
    ]
    return {"schema": "nokido.atlas.communications/1", "genere_utc": "2026-12-07T22:00:00Z",
            "nodes": nodes, "edges": edges, "findings": [], "sources": {}, "stats": {}}


def _texte(x):
    return json.dumps(x, ensure_ascii=False)


def test_n8n_passif_types_inactif_sans_credentials():
    wfs = SA.to_n8n(_ir())
    assert set(wfs) == {"nokido_calls.n8n.json"}
    wf = wfs["nokido_calls.n8n.json"]
    assert wf["active"] is False
    assert {n["type"] for n in wf["nodes"]} <= PASSIFS
    assert all(n.get("disabled") is True for n in wf["nodes"] if n["type"] == "n8n-nodes-base.noOp")
    assert "credentials" not in _texte(wf) and "executeWorkflow" not in _texte(wf)


def test_n8n_agrege_par_organe_sans_fusion_de_niveaux():
    wf = SA.to_n8n(_ir())["nokido_calls.n8n.json"]
    noms = {n["name"] for n in wf["nodes"]}
    assert {"organe SNC/hub", "organe Digestif/Sens", "mcp_tool"} <= noms
    notes = _texte(wf)
    assert "STATIC_AST" in notes and "OBSERVED" in notes            # deux niveaux, deux lignes
    assert "app/m0.py:3" in notes                                   # preuve d'exemple
    assert wf["connections"]["organe Digestif/Sens"]["main"][0][0]["node"] == "mcp_tool"


def test_inconnus_conserves_compte_par_resolution():
    ir = _ir()
    wf = SA.to_n8n(ir)["nokido_calls.n8n.json"]
    assert wf["meta"]["nokido"]["par_resolution"] == {"AMBIGUOUS": 1, "DYNAMIC": 1, "RESOLVED": 2}
    assert SA.valider_passif(SA.to_n8n(ir), ir) == []


def test_plus_de_90_noeuds_maitre_et_sous_workflows():
    ir = _ir(n_modules=200)
    for i in range(200):
        ir["nodes"][i]["organe"] = "organe%03d" % i                # 200 organes relies -> > 90 groupes
        ir["edges"].append({"id": "x%d" % i, "src": "mod:app/m%d.py" % i, "dst": "mod:app/m0.py", "kind": "import",
                            "protocol": "python_import", "niveau": "STATIC_AST", "resolution": "RESOLVED",
                            "preuve": {"fichier": "app/m%d.py" % i, "ligne": 1}})
    wfs = SA.to_n8n(ir)
    maitre = wfs["nokido_calls.n8n.json"]
    assert {n["type"] for n in maitre["nodes"]} <= {"n8n-nodes-base.stickyNote", "n8n-nodes-base.manualTrigger"}
    sous = [k for k in wfs if k.startswith("n8n/")]
    assert sous and all(len(wfs[k]["nodes"]) <= 91 for k in sous)
    assert SA.valider_passif(wfs, ir) == []


def test_nodered_commentaires_et_non_valide_ecrit():
    flux = SA.to_nodered(_ir())
    assert {n["type"] for n in flux} <= {"tab", "comment"}
    assert "NON VALIDE" in flux[0]["info"] and "joignable" in flux[0]["info"]


def test_validateur_refuse_l_export_operationnel_de_la_v1():
    ir = _ir()
    wfs = SA.to_n8n(ir)
    wfs["nokido_calls.n8n.json"]["nodes"].append(
        {"name": "x", "type": "n8n-nodes-base.httpRequest", "parameters": {"url": "http://127.0.0.1:8766"}})
    wfs["nokido_calls.n8n.json"]["active"] = True
    violations = " ".join(SA.valider_passif(wfs, ir))
    assert "httpRequest" in violations and "active" in violations


def test_validateur_refuse_une_perte_d_inconnus_et_un_secret():
    ir = _ir()
    wfs = SA.to_n8n(ir)
    wfs["nokido_calls.n8n.json"]["meta"]["nokido"]["par_resolution"].pop("DYNAMIC")
    wfs["nokido_calls.n8n.json"]["nodes"][0]["notes"] = "Authorization: Bearer abcdefghijklmnopqrstuvwxyz0123"
    violations = " ".join(SA.valider_passif(wfs, ir))
    assert "DYNAMIC" in violations and "secret" in violations
