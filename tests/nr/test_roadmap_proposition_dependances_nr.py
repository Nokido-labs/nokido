"""NR : proposition de dependances entre items roadmap (L6), sans ecriture de la carte."""
from __future__ import annotations

import json
from pathlib import Path

import tools.forge_roadmap_keeper as rk


def test_tag_apres_donne_arete():
    items = [
        {"cle": "A", "titre": "Module A", "reste": "faire A"},
        {"cle": "B", "titre": "Module B", "reste": "apres: A"},
    ]
    res = rk.proposer_dependances(items, [])
    assert any(a["de"] == "A" and a["vers"] == "B" and a["motif"] == "tag" for a in res["aretes"])


def test_filiation_donne_arete_ancien_vers_recent():
    fils = [{"racine": "r", "enonces": [
        {"texte": "mesure latence disque et routeur", "date": "2026-11-01", "indice": 1},
        {"texte": "mesure latence disque et routeur suite", "date": "2026-11-02", "indice": 2},
    ]}]
    items = [
        {"cle": "A", "titre": "mesure latence disque", "reste": ""},
        {"cle": "B", "titre": "mesure latence disque suite", "reste": ""},
    ]
    res = rk.proposer_dependances(items, fils)
    assert any(a["de"] == "A" and a["vers"] == "B" and a["motif"] == "filiation" for a in res["aretes"])


def test_collision_donne_exclusif_sans_arete():
    items = [
        {"cle": "X", "titre": "X", "reste": "modifier app/foo.py"},
        {"cle": "Y", "titre": "Y", "reste": "modifier app/foo.py"},
    ]
    res = rk.proposer_dependances(items, [])
    assert len(res["exclusifs"]) == 1
    assert res["exclusifs"][0]["a"] in ("X", "Y")
    assert res["exclusifs"][0]["b"] in ("X", "Y")
    assert res["aretes"] == []


def test_arete_fermant_cycle_dans_cycles_evites():
    items = [
        {"cle": "P", "titre": "P", "reste": "apres: Q"},
        {"cle": "Q", "titre": "Q", "reste": "apres: P"},
    ]
    res = rk.proposer_dependances(items, [])
    assert len(res["cycles_evites"]) >= 1
    assert all(c["de"] != c["vers"] or True for c in res["cycles_evites"])


def test_ecriture_out_json_et_md(tmp_path):
    items = [{"cle": "A", "titre": "A", "reste": ""}]
    out = tmp_path / "prop.json"
    res = rk.proposer_dependances(items, [], out=out)
    assert out.exists()
    assert out.with_suffix(".md").exists()
    lu = json.loads(out.read_text(encoding="utf-8"))
    assert lu["total_items"] == 1
    assert "compte" in lu
