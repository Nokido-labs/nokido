"""Tests NR N5 : campagne UI clic par effet (fonctions pures, sans navigateur)."""
from __future__ import annotations

from tools.forge_ui_campaign import (
    ECRITURES_SURES,
    PREPARATIONS,
    est_bouton_exclu,
    est_ecriture_sure,
    juger_clic,
    preparations_pour_route,
)


def test_post_hors_liste_blanche_intercepte():
    assert est_ecriture_sure("POST", "/api/tasks/delete") is False
    assert est_ecriture_sure("DELETE", "/api/memory/42") is False
    assert est_ecriture_sure("POST", "/graph/api/export/gexf") is False


def test_post_liste_blanche_passe():
    assert est_ecriture_sure("POST", "/graph/api/load/generator") is True
    assert est_ecriture_sure("POST", "/graph/api/analyse/centrality") is True
    assert est_ecriture_sure("POST", "/graph/api/gnn/embed") is True
    assert est_ecriture_sure("GET", "/api/anything") is True
    assert "/graph/api/rag/" not in ECRITURES_SURES
    assert "/graph/api/count/" not in ECRITURES_SURES


def test_clic_401_est_rouge_meme_si_dom_change():
    verdict, _effet = juger_clic(
        changed=True,
        req_emises=[{"method": "POST", "path": "/graph/api/load/generator", "status": 401, "interceptee": False}],
        console_errors=[],
        api_errors=[],
    )
    assert verdict == "rouge"


def test_clic_intercepte_est_vert_ecriture_prouvee():
    verdict, effet = juger_clic(
        changed=False,
        req_emises=[{"method": "POST", "path": "/api/providers/save", "status": 200, "interceptee": True}],
        console_errors=[],
        api_errors=[],
    )
    assert verdict == "vert"
    assert "écriture prouvée" in effet


def test_clic_sans_effet_est_troisieme_etat():
    verdict, _effet = juger_clic(
        changed=False,
        req_emises=[],
        console_errors=[],
        api_errors=[],
    )
    assert verdict == "sans_effet"


def test_generer_et_destructifs_ne_sont_plus_exclus_du_clic():
    exclu, _ = est_bouton_exclu("destructive", "Générer")
    assert exclu is False
    exclu_unk, _ = est_bouton_exclu("unknown", "Action quelconque")
    assert exclu_unk is False
    exclu_hp, _ = est_bouton_exclu("hors_perimetre", "Scan ADB")
    assert exclu_hp is True
    exclu_ks, _ = est_bouton_exclu("destructive", "KILL SWITCH")
    assert exclu_ks is True


def test_preparation_route_graph():
    steps = preparations_pour_route("/graph/")
    assert steps == PREPARATIONS["/graph/"]
    assert any(s.get("text") == "Générer" for s in steps)
    assert preparations_pour_route("/route_sans_prep") == []
