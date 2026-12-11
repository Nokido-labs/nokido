# -*- coding: utf-8 -*-
"""NR : messages M2M produits par schema (sorties structurees API). Aucun appel reseau.

Consigne : consigne_m2m_sorties_structurees_20261208.md
"""
from __future__ import annotations

import json

import pytest

from nokido_agent.app import forge_m2m_protocol as proto
from nokido_agent.app import forge_m2m_schema as schema


def _catalogue() -> dict:
    return json.loads(proto._CATALOG.read_text(encoding="utf-8"))


_CANAUX = sorted(_catalogue()["schema_rules"]["required_fields_by_channel"])


def _objets(noeud):
    if isinstance(noeud, dict):
        if noeud.get("type") == "object":
            yield noeud
        for v in noeud.values():
            yield from _objets(v)


# (a) schema derive = champs requis du validateur
@pytest.mark.parametrize("canal", _CANAUX)
def test_schema_derive_des_champs_requis(canal):
    cat = _catalogue()
    s = schema.schema_canal(canal)
    attendus = cat["schema_rules"]["required_fields_by_channel"][canal]
    assert s["required"] == attendus
    assert sorted(s["properties"]) == sorted(attendus)
    assert s["properties"]["intent"]["enum"] == sorted(cat["intents"])
    # exigence de l'API : tout objet est ferme
    assert all(o["additionalProperties"] is False for o in _objets(s))


@pytest.mark.parametrize("canal", _CANAUX)
def test_requis_du_schema_sont_ceux_que_le_validateur_exige(canal):
    requis = schema.schema_canal(canal)["required"]
    message = {c: "x" for c in requis}
    message["intent"] = "OK_DONE"
    assert proto.validate(canal, message)["code"] == "M2M_OK"
    for champ in requis:
        ampute = {k: v for k, v in message.items() if k != champ}
        assert proto.validate(canal, ampute)["code"] == "M2M_ERR_MISSING_FIELD", champ


def test_modification_du_validateur_se_repercute(tmp_path, monkeypatch):
    cat = _catalogue()
    cat["schema_rules"]["required_fields_by_channel"]["notify"].append("champ_neuf")
    cat["intents"]["INTENT_NEUF"] = {"category": "collab", "payload_schema": {"champ_neuf": "list[str]"}}
    copie = tmp_path / "m2m_intents.json"
    copie.write_text(json.dumps(cat), encoding="utf-8")
    monkeypatch.setattr(proto, "_CATALOG", copie)
    monkeypatch.setattr(proto, "_cache", {"mtime": -1.0, "data": None})

    s = schema.schema_canal("notify")

    assert "champ_neuf" in s["required"]
    assert s["properties"]["champ_neuf"] == {"type": "array", "items": {"type": "string"}}
    assert "INTENT_NEUF" in s["properties"]["intent"]["enum"]


def test_canal_inconnu_refuse():
    with pytest.raises(ValueError):
        schema.schema_canal("canal_inexistant")


# (b) la requete construite porte output_config.format
def test_requete_porte_output_config_format():
    messages = [{"role": "user", "content": "rends le resultat"}]
    r = schema.requete_messages("task_result", "modele-test", messages, max_tokens=256)
    assert r["output_config"]["format"] == {"type": "json_schema", "schema": schema.schema_canal("task_result")}
    assert (r["model"], r["max_tokens"], r["messages"]) == ("modele-test", 256, messages)


def test_requete_conserve_les_autres_reglages_output_config():
    r = schema.requete_messages("notify", "modele-test", [], output_config={"effort": "low"})
    assert r["output_config"]["effort"] == "low"
    assert r["output_config"]["format"]["type"] == "json_schema"


def test_arguments_cli_portent_le_meme_schema():
    drapeau, valeur = schema.args_cli("task_result")
    assert drapeau == "--json-schema"
    assert json.loads(valeur) == schema.schema_canal("task_result")


# (c) le validateur reste le juge
@pytest.mark.parametrize("sortie", [
    {"intent": "OK_DONE", "pointer_ref": "x"},  # status_code manquant
    {"intent": "PAS_AU_DICTIONNAIRE", "status_code": "OK", "pointer_ref": "x"},
    # champs requis presents + champ hors schema en prose : la limite de mots n'est pas dans le schema
    {"intent": "OK_DONE", "status_code": "OK", "pointer_ref": "x", "note": "mot " * 30},
    "voici en prose le compte rendu " * 10,
])
def test_sortie_non_conforme_toujours_refusee(sortie, monkeypatch):
    monkeypatch.setenv("LAFORGE_M2M_MODE", "error")
    monkeypatch.setenv("NOKIDO_BUS_TACHES", "0")
    autorise, verdict = proto.check("task_result", sortie)
    assert autorise is False, verdict
