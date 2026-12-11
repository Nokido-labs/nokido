# -*- coding: utf-8 -*-
"""forge_m2m_schema.py — schemas JSON des messages M2M, DERIVES du catalogue que lit le validateur.

Aucune seconde definition : champs requis, intents et types viennent de config/m2m_intents.json via
`forge_m2m_protocol._load_catalog`. Le schema contraint la FORME ; `forge_m2m_protocol.check` reste le juge
(la limite de mots des champs de prose, par exemple, n'est pas exprimee ici).

API Messages : `output_config.format` (`requete_messages`). CLI `claude -p` : `--json-schema` (`args_cli`),
mode print seulement ; la valeur est un objet JSON en ligne (claude_code_docs:code.claude.com/docs/en/errors.md et
cli-reference.md). Ce module n'appelle rien.

Garde : tests/nr/test_m2m_sorties_structurees_nr.py
"""
from __future__ import annotations

__FORGE_COLOR__ = "snc/message_frame : schemas de sortie structuree M2M"

import json
from typing import Any, Dict, List

from nokido_agent.app import forge_m2m_protocol as _proto

_SCALAIRES = {"str": "string", "float": "number", "int": "integer", "bool": "boolean"}


def _objet(proprietes: Dict[str, Any]) -> Dict[str, Any]:
    """Objet FERME : l'API exige `additionalProperties: false`."""
    return {"type": "object", "properties": proprietes, "required": list(proprietes),
            "additionalProperties": False}


def _type_declare(decl: str) -> Dict[str, Any]:
    """Traduit une declaration de `payload_schema` ("str(...)", "list[str]", "dict(a, b)")."""
    if decl.startswith("list["):
        return {"type": "array", "items": _type_declare(decl[5:decl.rindex("]")])}
    if decl.startswith("dict("):
        noms = decl[5:decl.rindex(")")].split(",")
        return _objet({n.strip(): {"type": "string"} for n in noms})
    return {"type": _SCALAIRES.get(decl.split("(")[0].split()[0], "string")}


def schema_canal(canal: str) -> Dict[str, Any]:
    """Schema JSON du message d'un canal. ValueError si le canal n'a pas de champs requis declares."""
    cat = _proto._load_catalog()
    requis: List[str] = ((cat.get("schema_rules") or {}).get("required_fields_by_channel") or {}).get(canal) or []
    intents = cat.get("intents") or {}
    if not requis or not intents:
        raise ValueError("canal M2M sans schema derivable : %r" % canal)
    types: Dict[str, str] = {}
    for meta in intents.values():
        for champ, decl in (meta.get("payload_schema") or {}).items():
            types.setdefault(champ, str(decl))
    proprietes = {c: _type_declare(types.get(c, "str")) for c in requis}
    proprietes["intent"] = {"type": "string", "enum": sorted(intents)}
    return _objet(proprietes)


def requete_messages(canal: str, model: str, messages: list, max_tokens: int = 1024,
                     **options: Any) -> Dict[str, Any]:
    """Corps d'une requete /v1/messages dont le message final suit le schema du canal."""
    config = dict(options.pop("output_config", None) or {})
    config["format"] = {"type": "json_schema", "schema": schema_canal(canal)}
    return {**options, "model": model, "max_tokens": max_tokens, "messages": messages,
            "output_config": config}


def args_cli(canal: str) -> List[str]:
    """Equivalent `claude -p` : arguments a ajouter a la commande."""
    return ["--json-schema", json.dumps(schema_canal(canal), separators=(",", ":"))]
