"""NR : décomposition sous-GOAP des items roadmap ouverts P0/P1 (L7), sans écriture BB/RAG ni LLM réel."""
from __future__ import annotations

import json
import logging

import tools.forge_roadmap_keeper as rk


def _plan_json_valide(goal: str = "objectif", methode: str = "get_file_skeleton") -> str:
    return json.dumps(
        {
            "goal": goal,
            "plan_id": f"goap_{abs(hash(goal)) % 100000:05d}",
            "parallel": False,
            "subgoals": [
                {
                    "name": "inspection",
                    "actions": [
                        {
                            "jsonrpc": "2.0",
                            "method": methode,
                            "params": {"file_path": "tools/forge_roadmap_keeper.py"},
                            "id": "a1",
                        }
                    ],
                },
                {
                    "name": "verification",
                    "actions": [
                        {
                            "jsonrpc": "2.0",
                            "method": "blackboard_read_zone",
                            "params": {"zone_name": "architecture_rules"},
                            "id": "a2",
                        }
                    ],
                },
            ],
        },
        ensure_ascii=False,
    )


def _desactiver_persistance(monkeypatch):
    """Empêche tout accès à RAG/embeddings.db pendant les tests."""
    enregistre = []

    def fake_persist(plan, db_path=None):
        enregistre.append((plan, db_path))
        return True

    monkeypatch.setattr(rk, "persist_plan", fake_persist)
    for mod_name in ("nokido_agent.app.forge_goap", "app.forge_goap"):
        mod = __import__("sys").modules.get(mod_name)
        if mod is not None:
            monkeypatch.setattr(mod, "persist_plan", fake_persist)
    return enregistre


def test_decomposer_items_deux_items_sous_buts_et_ordre_p0_avant_p1(tmp_path, monkeypatch):
    persistes = _desactiver_persistance(monkeypatch)
    appels = []

    def fake_llm(prompt, system):
        appels.append(prompt)
        return _plan_json_valide(goal=prompt.splitlines()[0])

    items = [
        {
            "cle": "item_p2_ignore",
            "etat": "OUVERT",
            "priorite": "P2",
            "titre": "Confort secondaire",
            "reste": "",
        },
        {
            "cle": "item_clos_ignore",
            "etat": "CLOS",
            "priorite": "P0",
            "titre": "Deja livre",
            "reste": "",
        },
        {
            "cle": "item_p1_second",
            "etat": "OUVERT",
            "priorite": "P1",
            "titre": "Instrumentation du routeur",
            "reste": "apres: item_p0_premier, palier: M",
            "preuve": "abc1234",
        },
        {
            "cle": "item_p0_premier",
            "etat": "OUVERT",
            "priorite": "P0",
            "titre": "Garantir la fraicheur des verrouillages",
            "reste": "echeance: 2026-12-01",
            "preuve": "def5678",
        },
    ]

    out_dir = tmp_path / "roadmap_essai"
    res = rk.decomposer_items(items, out=out_dir, llm_call_fn=fake_llm, limite=20)

    assert persistes == []
    assert len(appels) == 2
    assert res["total_eligibles"] == 2
    assert res["traites"] == 2
    assert res["restants"] == 0
    assert [it["cle"] for it in res["items"]] == ["item_p0_premier", "item_p1_second"]

    for it in res["items"]:
        assert it["etat"] == "DECOMPOSE"
        assert it["plan_id"]
        assert it["plan"]["plan_id"] == it["plan_id"]
        assert len(it["plan"]["subgoals"]) == 2
        assert it["plan"]["subgoals"][0]["actions"]

    # Le contexte passé au planificateur inclut cle, contraintes et preuve.
    assert "item_p0_premier" in appels[0]
    assert "2026-12-01" in appels[0]
    assert "def5678" in appels[0]

    sortie = out_dir / "sous_goap.json"
    assert sortie.exists()
    lu = json.loads(sortie.read_text(encoding="utf-8"))
    assert [it["cle"] for it in lu["items"]] == ["item_p0_premier", "item_p1_second"]


def test_llm_qui_leve_ou_plan_vide_donne_illisible_avec_motif(tmp_path, monkeypatch):
    _desactiver_persistance(monkeypatch)

    def llm_en_panne(prompt, system):
        raise RuntimeError("serveur local injoignable")

    items_panne = [
        {"cle": "p0_panne_llm", "etat": "OUVERT", "priorite": "P0", "titre": "Stabiliser bus", "reste": ""}
    ]
    res_panne = rk.decomposer_items(items_panne, out=tmp_path / "panne_test", llm_call_fn=llm_en_panne)
    assert len(res_panne["items"]) == 1
    ent_panne = res_panne["items"][0]
    assert ent_panne["etat"] == "ILLISIBLE"
    assert "serveur local injoignable" in ent_panne["motif"]
    assert ent_panne["plan"] is None

    def llm_vide(prompt, system):
        return json.dumps({"goal": "x", "plan_id": "goap_vide", "subgoals": []})

    items_vide = [
        {"cle": "p0_plan_vide", "etat": "OUVERT", "priorite": "P0", "titre": "Verifier quota", "reste": ""}
    ]
    res_vide = rk.decomposer_items(items_vide, out=tmp_path / "vide_essai", llm_call_fn=llm_vide)
    ent_vide = res_vide["items"][0]
    assert ent_vide["etat"] == "ILLISIBLE"
    assert ent_vide["motif"]
    assert ent_vide["plan"] is None


def test_limite_un_traite_un_et_dit_reste_un(tmp_path, monkeypatch, caplog):
    _desactiver_persistance(monkeypatch)

    items = [
        {"cle": "p0_un", "etat": "OUVERT", "priorite": "P0", "titre": "Premier chantier", "reste": ""},
        {"cle": "p1_deux", "etat": "OUVERT", "priorite": "P1", "titre": "Second chantier", "reste": ""},
    ]

    with caplog.at_level(logging.INFO):
        res = rk.decomposer_items(
            items,
            out=tmp_path / "limite_test",
            llm_call_fn=lambda p, s: _plan_json_valide(goal=p[:40]),
            limite=1,
        )

    assert res["total_eligibles"] == 2
    assert res["traites"] == 1
    assert res["restants"] == 1
    assert len(res["items"]) == 1
    assert res["items"][0]["cle"] == "p0_un"
    assert "reste 1" in res["message"]
    assert "reste 1" in caplog.text


def test_persist_plan_appele_hors_mode_essai_seulement(tmp_path, monkeypatch):
    persistes = _desactiver_persistance(monkeypatch)
    items_essai = [
        {"cle": "p0_persist_essai", "etat": "OUVERT", "priorite": "P0", "titre": "Verification persistance essai", "reste": ""}
    ]
    items_prod = [
        {"cle": "p0_persist_prod", "etat": "OUVERT", "priorite": "P0", "titre": "Verification persistance prod", "reste": ""}
    ]

    rk.decomposer_items(
        items_essai,
        out=tmp_path / "sortie_test",
        llm_call_fn=lambda p, s: _plan_json_valide(goal="test"),
    )
    assert persistes == []

    res_prod = rk.decomposer_items(
        items_prod,
        out=tmp_path / "roadmap_v2",
        llm_call_fn=lambda p, s: _plan_json_valide(goal="prod"),
    )
    assert len(persistes) == 1
    assert res_prod["items"][0]["plan_id"] == persistes[0][0].plan_id
    assert res_prod["items"][0]["persiste"] is True


def test_defaut_utilise_modele_local_du_routeur(tmp_path, monkeypatch):
    _desactiver_persistance(monkeypatch)
    appels_routeur = []

    try:
        from nokido_agent.app import forge_llm_router as router_mod
    except ImportError:
        from app import forge_llm_router as router_mod

    def fake_call_cascade(self, prompt, **kwargs):
        appels_routeur.append(kwargs)
        return {"ok": True, "text": _plan_json_valide(goal="local_only"), "provider": "ollama_local"}

    monkeypatch.setattr(router_mod.LLMRouter, "call_cascade", fake_call_cascade)
    for alias in ("nokido_agent.app.forge_llm_router", "app.forge_llm_router"):
        m = __import__("sys").modules.get(alias)
        if m is not None and m is not router_mod:
            monkeypatch.setattr(m.LLMRouter, "call_cascade", fake_call_cascade)

    items = [
        {"cle": "p0_local_router", "etat": "OUVERT", "priorite": "P0", "titre": "Routage local strict", "reste": ""}
    ]
    res = rk.decomposer_items(items, out=tmp_path / "local_essai", llm_call_fn=None)

    assert len(appels_routeur) == 1
    assert appels_routeur[0].get("force_local") is True
    assert res["items"][0]["etat"] == "DECOMPOSE"
