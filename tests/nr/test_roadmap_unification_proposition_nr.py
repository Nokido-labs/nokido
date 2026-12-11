"""NR : proposition d'unification des sources roadmap sans écriture au tableau noir."""
from __future__ import annotations

import json
from pathlib import Path

import app.forge_swarm_blackboard as bb
import tools.forge_roadmap_keeper as rk


def test_proposer_unification_classe_doublon_nouveau_conflit_absent_sans_ecriture_bb(tmp_path, monkeypatch):
    doc1 = tmp_path / "doc1.md"
    doc1.write_text(
        "# A faire\n"
        "- [ ] Refaire le routeur cognitif souverain\n"
        "- [ ] Ajouter un capteur de latence disque\n",
        encoding="utf-8",
    )
    doc2 = tmp_path / "doc2.md"
    doc2.write_text(
        "## Suite\n"
        "- [x] Migrer la base des taches vers WAL\n",
        encoding="utf-8",
    )
    absent = tmp_path / "inexistant.md"

    faits_bb = [
        {
            "key": "routeur_cognitif_souverain",
            "value": json.dumps({"etat": "OUVERT", "titre": "Refaire le routeur cognitif souverain"}),
        },
        {
            "key": "migrer_base_taches_wal",
            "value": json.dumps({"etat": "OUVERT", "titre": "Migrer la base des taches vers WAL"}),
        },
    ]

    ecritures = []

    def fake_read_zone(zone, **kw):
        assert zone == "architecture_rules"
        return faits_bb

    def espion_ecriture(*args, **kwargs):
        ecritures.append((args, kwargs))
        raise AssertionError("Aucune ecriture au tableau noir autorisee")

    # `nokido_agent.app.forge_swarm_blackboard` et `app.forge_swarm_blackboard` designent le MEME fichier
    # mais deux objets module distincts : le keeper importe le premier d'abord. Doubler un seul alias
    # laissait le code lire le vrai tableau noir (doublons 0 au lieu de 1, 23/11).
    modules_bb = [bb]
    try:
        import nokido_agent.app.forge_swarm_blackboard as bb_alias
        if bb_alias is not bb:
            modules_bb.append(bb_alias)
    except ImportError:
        pass
    for mod in modules_bb:
        monkeypatch.setattr(mod, "read_zone", fake_read_zone)
        monkeypatch.setattr(mod, "_conn",
                            lambda: type("FakeConn", (), {"read_zone": staticmethod(fake_read_zone)})())
        for nom_ecriture in ("propose_fact", "write_fact", "set_fact", "update_fact"):
            if hasattr(mod, nom_ecriture):
                monkeypatch.setattr(mod, nom_ecriture, espion_ecriture)

    out_json = tmp_path / "proposition_items.json"
    res = rk.proposer_unification([doc1, doc2, absent], out=out_json)

    assert ecritures == []
    assert res["doublons"] == 1
    assert res["nouveaux"] == 1
    assert len(res["conflits"]) == 1
    assert res["conflits"][0]["statut"] == "conflit_etat"
    assert res["conflits"][0]["cle"] == "migrer_base_taches_wal"

    doublon = [it for it in res["items"] if it.get("statut") == "doublon"]
    nouveau = [it for it in res["items"] if it.get("statut") == "nouveau"]
    assert len(doublon) == 1
    assert doublon[0]["doublon_de"] == "routeur_cognitif_souverain"
    assert len(nouveau) == 1
    assert "capteur" in nouveau[0]["titre"].lower()

    assert str(absent) in res["sources"]
    assert res["sources"][str(absent)]["erreur"] == "fichier_absent"
    assert out_json.exists()
    assert out_json.with_suffix(".md").exists()
