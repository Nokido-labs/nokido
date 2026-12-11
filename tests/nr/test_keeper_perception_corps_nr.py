"""NR : perception du corps dans le PUCT (observation seule). Les doublures patchent l'OBJET module que le code lit
(`keeper._organe`), pas une copie importee sous un autre chemin."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "app", _ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_roadmap_keeper as keeper


def _item(cle: str, priorite: str = "P1", classe_lit: bool = False, ressources: list[str] | None = None) -> dict:
    # `classe_item` lit le champ `reste` (et non `texte`) : M:ecrit si le reste demande du code.
    reste = f"audit lecture {cle}" if classe_lit else f"coder le GREEN de {cle}"
    it = {"cle": cle, "etat": "PARTIEL", "priorite": priorite, "reste": reste, "prerequis": []}
    if ressources:
        it["ressources"] = ressources
    return it


def _boom_factory(nom):
    def _boom(*a, **kw):
        raise RuntimeError(f"panne_{nom}")
    return _boom


def _doublures(monkeypatch, ko=None, quotas=None, baux=None, ram=8.0, pression=0.1, zones=("go_owner",), go=None):
    qt, rm, endo = (keeper._organe(n) for n in ("forge_quota_tracker", "forge_resource_manager", "forge_endocrine"))
    boom = _boom_factory(ko)
    monkeypatch.setattr(qt, "get_all_quotas",
                        boom if ko == "quotas" else (lambda fetch_live=False: {"providers": quotas or {"groq": {"remaining": 100}}}))
    monkeypatch.setattr(rm, "_lire_baux", boom if ko == "ressources_occupees" else (lambda: baux or []))
    monkeypatch.setattr(rm, "_ram_libre_gb", boom if ko == "ram_libre_gb" else (lambda: ram))
    monkeypatch.setattr(endo, "read_full",
                        boom if ko == "pression_ram" else (lambda h: SimpleNamespace(level=pression, expired=False)))
    monkeypatch.setattr(keeper, "_bb_zones", boom if ko == "go_owner" else (lambda: set(zones)))
    monkeypatch.setattr(keeper, "_bb_read_zone", lambda zone, **kw: go or [])


def test_organe_une_seule_identite():
    assert keeper._organe("forge_resource_manager") is keeper._organe("forge_resource_manager")


def test_percevoir_corps_sources_lisibles(monkeypatch):
    _doublures(monkeypatch, baux=[{"ressource": "CI", "etat": "ACTIF"}, {"ressource": "X", "etat": "LIBERE"}],
               ram=12.5, pression=0.2, go=[{"cle": "go_1"}])
    corps = keeper._percevoir_corps()
    assert corps["quotas"] == {"groq": {"remaining": 100}}
    assert corps["ressources_occupees"] == ["CI"]
    assert corps["ram_libre_gb"] == 12.5
    assert corps["pression_ram"] == 0.2
    assert corps["go_owner"] == [{"cle": "go_1"}]
    assert corps["perception_raisons"] == {}


@pytest.mark.parametrize("source_ko", ["quotas", "ressources_occupees", "ram_libre_gb", "pression_ram", "go_owner"])
def test_percevoir_corps_source_illisible_donne_unknown_et_raison(monkeypatch, source_ko):
    _doublures(monkeypatch, ko=source_ko)
    corps = keeper._percevoir_corps()
    assert corps[source_ko] == "UNKNOWN"
    assert f"panne_{source_ko}" in corps["perception_raisons"][source_ko]
    plan = keeper.plan_puct([_item("ecrit_1")], ["claude"], [],
                            contexte={**corps, "maintenant": "2026-11-20", "en_cours": {}})
    assert plan["perception_raisons"][source_ko] == corps["perception_raisons"][source_ko]
    if source_ko == "ram_libre_gb":
        plan =keeper.plan_puct([_item("ecrit_1"), _item("lit_1", classe_lit=True)], ["claude", "gemini"], [],
                                contexte={**corps, "maintenant": "2026-11-20", "en_cours": {}})
        assert plan["ecriture_lourde_bloquee"] is True
        assert all(a["cle"] != "ecrit_1" for a in plan["attributions"])


def test_percevoir_corps_zone_go_owner_absente_donne_unknown(monkeypatch):
    _doublures(monkeypatch, zones=("roadmap",), go=[{"cle": "invente"}])
    corps = keeper._percevoir_corps()
    assert corps["go_owner"] == "UNKNOWN"
    assert "zone go_owner absente" in corps["perception_raisons"]["go_owner"]


def test_percevoir_corps_hormone_absente_ou_perimee_donne_unknown(monkeypatch):
    _doublures(monkeypatch)
    endo = keeper._organe("forge_endocrine")
    monkeypatch.setattr(endo, "read_full", lambda h: None)
    assert keeper._percevoir_corps()["pression_ram"] == "UNKNOWN"
    monkeypatch.setattr(endo, "read_full", lambda h: SimpleNamespace(level=0.0, expired=True))
    assert keeper._percevoir_corps()["pression_ram"] == "UNKNOWN"


def test_plan_puct_pression_gene_bloque_ecriture_lourde():
    ctx = {"maintenant": "2026-11-20", "go_owner": [], "ressources_occupees": [], "quotas": {"groq": {"remaining": 50}},
           "ram_libre_gb": 4.0, "pression_ram": 0.65, "perception_raisons": {}, "en_cours": {}}
    plan = keeper.plan_puct([_item("ecrit_lourd"), _item("audit_leger", classe_lit=True)], ["claude", "gemini"], [],
                            contexte=ctx)
    assert plan["ecriture_lourde_bloquee"] is True
    assert all(a["cle"] != "ecrit_lourd" for a in plan["attributions"])
    assert any(a["cle"] == "audit_leger" for a in plan["attributions"])


def test_plan_puct_ressource_exclusive_occupee_exclut_item():
    ctx = {"maintenant": "2026-11-20", "go_owner": [], "ressources_occupees": ["CI"],
           "quotas": {"groq": {"remaining": 50}}, "ram_libre_gb": 16.0, "pression_ram": 0.1,
           "perception_raisons": {}, "en_cours": {}}
    plan = keeper.plan_puct([_item("tache_ci", ressources=["CI"]), _item("tache_libre")], ["claude", "gemini"], [],
                            contexte=ctx)
    assert all(a["cle"] != "tache_ci" for a in plan["attributions"])
    assert "tache_ci" in plan["bloques"]


def test_plan_cli_observation_aucune_ecriture_tasks_db(monkeypatch, tmp_path):
    import sqlite3

    arbre_path = tmp_path / "arbre.json"
    arbre_path.write_text(json.dumps({"items": [_item("obs_1")]}), encoding="utf-8")
    journal_path = tmp_path / "plan.jsonl"
    monkeypatch.setenv("NOKIDO_PLAN_ARBRE", str(arbre_path))
    monkeypatch.setenv("NOKIDO_PLAN_JOURNAL", str(journal_path))
    monkeypatch.setattr(keeper, "_visites_taches", lambda: ([], None))
    monkeypatch.setattr(keeper, "_occupes", lambda: (set(), None))
    monkeypatch.setattr(keeper, "_en_cours", lambda: ({}, None))
    monkeypatch.setattr(keeper, "_percevoir_corps", lambda: {
        "quotas": {"groq": {"remaining": 10}}, "ressources_occupees": [], "ram_libre_gb": 10.0,
        "pression_ram": 0.2, "go_owner": [], "perception_raisons": {}})

    def _interdit_connect(*a, **kw):
        raise AssertionError("tasks.db ne doit jamais etre ecrit ni ouvert en ecriture")

    monkeypatch.setattr(sqlite3, "connect", _interdit_connect)
    plan = keeper._plan_cli(["claude"])
    assert plan["mode"] == "OBSERVATION"
    assert journal_path.exists()
