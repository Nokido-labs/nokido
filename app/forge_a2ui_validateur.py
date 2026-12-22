"""app/forge_a2ui_validateur.py — Validateur A2UI v1.0 (schemas et catalogue).

Validation purement structurelle (JSON Schema Draft 2020-12 / draft declare)
et controle de catalogue par liste blanche, fail-closed, 100 % locale depuis
vendor/a2ui/v1_0/ sans reseau ni execution HTML/JS.
"""
from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

__FORGE_COLOR__ = "interface/ui : validateur A2UI v1.0"

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_VENDOR_DIR = ROOT / "vendor" / "a2ui" / "v1_0"

_DIRECTIONS_AUTORISEES = frozenset({"agent_to_renderer", "renderer_to_agent"})
_CLES_AGENT_VERS_RENDERER = frozenset(
    {
        "createSurface",
        "updateComponents",
        "updateDataModel",
        "deleteSurface",
        "callRendererFunction",
        "agentFunctionResponse",
    }
)
_CLES_RENDERER_VERS_AGENT = frozenset(
    {"action", "callAgentFunction", "rendererFunctionResponse", "error"}
)

_UAX31_PATTERN = r"^[\p{XID_Start}_][\p{XID_Continue}]*$"
_RE_URI_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*$")
_RE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_CACHE_SCHEMAS: dict[tuple[str, tuple[tuple[str, int, int], ...]], dict[str, dict[str, Any]]] = {}


def _erreur(chemin: str, motif: str) -> dict[str, str]:
    return {"chemin": chemin, "motif": motif}


def _echecs(erreurs: list[dict[str, str]]) -> dict[str, Any]:
    return {"ok": False, "erreurs": erreurs}


def _succes() -> dict[str, Any]:
    return {"ok": True, "erreurs": []}


def _formater_chemin(path_iter: Any) -> str:
    parts = list(path_iter)
    if not parts:
        return "$"
    out = "$"
    for part in parts:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}"
    return out


def _echapper_json_pointer(segment: str) -> str:
    return segment.replace("~", "~0").replace("/", "~1")


def _resoudre_json_dir(schema_dir: Path | str | None) -> Path:
    base = Path(schema_dir) if schema_dir is not None else DEFAULT_VENDOR_DIR
    if (base / "json").is_dir():
        return base / "json"
    return base


def _charger_schemas_locaux(json_dir: Path) -> dict[str, dict[str, Any]]:
    """Charge en memoire les schemas JSON locaux depuis `json_dir` (avec cache)."""
    if not json_dir.is_dir():
        raise FileNotFoundError(f"Repertoire de schemas introuvable: {json_dir}")

    fichiers = sorted(p for p in json_dir.iterdir() if p.is_file() and p.suffix == ".json")
    if not fichiers:
        raise FileNotFoundError(f"Aucun schema JSON trouve dans: {json_dir}")

    signature = tuple((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in fichiers)
    cle = (str(json_dir.resolve()), signature)
    if cle in _CACHE_SCHEMAS:
        return _CACHE_SCHEMAS[cle]

    schemas: dict[str, dict[str, Any]] = {}
    for p in fichiers:
        contenu = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(contenu, dict):
            raise ValueError(f"Schema non objet JSON: {p.name}")
        schemas[p.name] = contenu

    _CACHE_SCHEMAS[cle] = schemas
    return schemas


def _creer_format_checker():
    from jsonschema import FormatChecker

    checker = FormatChecker()

    @checker.checks("date-time")
    def _check_datetime(val: Any) -> bool:
        if not isinstance(val, str):
            return True
        if "T" not in val and "t" not in val and " " not in val:
            return False
        s = val.strip()
        if s.endswith(("Z", "z")):
            s = s[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            return False
        return dt.tzinfo is not None

    @checker.checks("uri")
    def _check_uri(val: Any) -> bool:
        if not isinstance(val, str):
            return True
        if not val or any(ch.isspace() for ch in val):
            return False
        parsed = urlsplit(val)
        return bool(_RE_URI_SCHEME.match(parsed.scheme)) and bool(parsed.netloc or parsed.path)

    @checker.checks("email")
    def _check_email(val: Any) -> bool:
        if not isinstance(val, str):
            return True
        return bool(_RE_EMAIL.match(val))

    return checker


def _match_pattern_uax31(pattern: str, key: str) -> bool:
    if pattern == _UAX31_PATTERN:
        return key.isidentifier()
    try:
        import regex as _regex_mod  # type: ignore

        return _regex_mod.search(pattern, key) is not None
    except ImportError:
        return re.search(pattern, key) is not None


def _validateur_classe_pour_schema(schema: dict[str, Any]):
    """Retourne la classe de validateur jsonschema correspondant au $schema declare."""
    import jsonschema
    from jsonschema.exceptions import ValidationError

    meta_uri = schema.get("$schema")
    if not isinstance(meta_uri, str) or not meta_uri:
        raise ValueError("Champ '$schema' absent ou invalide (fail-closed)")

    norm = meta_uri.rstrip("#")
    mapping = {
        "https://json-schema.org/draft/2020-12/schema": jsonschema.Draft202012Validator,
        "https://json-schema.org/draft/2019-09/schema": jsonschema.Draft201909Validator,
        "http://json-schema.org/draft-07/schema": jsonschema.Draft7Validator,
        "https://json-schema.org/draft-07/schema": jsonschema.Draft7Validator,
        "http://json-schema.org/draft-06/schema": jsonschema.Draft6Validator,
        "https://json-schema.org/draft-06/schema": jsonschema.Draft6Validator,
        "http://json-schema.org/draft-04/schema": jsonschema.Draft4Validator,
        "https://json-schema.org/draft-04/schema": jsonschema.Draft4Validator,
    }
    base_cls = mapping.get(norm)
    if base_cls is None:
        raise ValueError(f"Draft JSON Schema non supporte: {meta_uri!r}")

    def _pattern_properties(validator, pat_props, instance, _schema):
        if not validator.is_type(instance, "object"):
            return
        for pattern, subschema in pat_props.items():
            for k, v in instance.items():
                try:
                    matched = _match_pattern_uax31(pattern, k)
                except re.error as exc:
                    yield ValidationError(f"Expression reguliere invalide ({pattern}): {exc}")
                    return
                if matched:
                    yield from validator.descend(
                        v,
                        subschema,
                        path=k,
                        schema_path=pattern,
                    )

    def _additional_properties(validator, a_p, instance, s):
        if not validator.is_type(instance, "object"):
            return
        extras = set(instance.keys()) - set(s.get("properties", {}).keys())
        for pattern in s.get("patternProperties", {}):
            try:
                extras = {k for k in extras if not _match_pattern_uax31(pattern, k)}
            except re.error as exc:
                yield ValidationError(f"Expression reguliere invalide ({pattern}): {exc}")
                return
        if validator.is_type(a_p, "object"):
            for extra in extras:
                yield from validator.descend(instance[extra], a_p, path=extra)
        elif not a_p and extras:
            error = "Additional properties are not allowed (%s %s unexpected)"
            joined = ", ".join(repr(e) for e in sorted(extras))
            yield ValidationError(error % (joined, "was" if len(extras) == 1 else "were"))

    return jsonschema.validators.extend(
        base_cls,
        validators={
            "patternProperties": _pattern_properties,
            "additionalProperties": _additional_properties,
        },
    )


def _charger_catalogue_base(json_dir: Path) -> dict[str, Any] | None:
    """Charge le catalogue de base v1 vendu sous `vendor/a2ui/v1_0/catalogs/basic/v1/catalog.json`."""
    cat_path = json_dir.parent / "catalogs" / "basic" / "v1" / "catalog.json"
    if not cat_path.is_file():
        return None
    return json.loads(cat_path.read_text(encoding="utf-8"))


def _composer_schemas_avec_catalogue(
    schemas: dict[str, dict[str, Any]],
    catalogue: dict[str, Any],
    catalog_uri: str,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Compose en memoire `agent_to_renderer.json` et `common_types.json` avec le catalogue."""
    composed = dict(schemas)
    cat_copy = deepcopy(catalogue)
    cat_copy["$id"] = catalog_uri

    if "agent_to_renderer.json" in composed:
        atr = deepcopy(composed["agent_to_renderer.json"])
        defs = atr.get("$defs")
        if isinstance(defs, dict) and "Component" in defs:
            orig_component = defs["Component"]
            defs["Component"] = {
                "allOf": [orig_component, {"$ref": f"{catalog_uri}#/$defs/anyComponent"}],
                "unevaluatedProperties": False,
            }
        composed["agent_to_renderer.json"] = atr

    if "common_types.json" in composed:
        ct = deepcopy(composed["common_types.json"])
        defs = ct.get("$defs")
        if isinstance(defs, dict) and "FunctionCall" in defs:
            orig_fc = defs["FunctionCall"]
            defs["FunctionCall"] = {
                "allOf": [
                    orig_fc,
                    {
                        "oneOf": [
                            {"$ref": "#/$defs/IndexSystemFunction"},
                            {"$ref": f"{catalog_uri}#/$defs/anyFunction"},
                        ]
                    },
                ]
            }
        composed["common_types.json"] = ct

    return composed, cat_copy


def _construire_registre_local(
    schemas: dict[str, dict[str, Any]],
    catalogue: dict[str, Any] | None = None,
    catalog_uri: str | None = None,
):
    """Construit un registre/store local sans aucun acces reseau."""
    from jsonschema import Draft202012Validator
    from referencing import Registry
    from referencing.jsonschema import DRAFT202012

    resources: list[tuple[str, Any]] = [
        ("https://json-schema.org/draft/2020-12/schema", DRAFT202012.create_resource(Draft202012Validator.META_SCHEMA)),
        ("https://json-schema.org/draft/2020-12/schema#", DRAFT202012.create_resource(Draft202012Validator.META_SCHEMA)),
    ]

    for nom, doc in schemas.items():
        res = DRAFT202012.create_resource(doc)
        doc_id = doc.get("$id")
        if isinstance(doc_id, str) and doc_id:
            resources.append((doc_id, res))
        resources.append((f"https://a2ui.org/specification/v1_0/{nom}", res))
        resources.append((f"https://a2ui.org/specification/v1_0/json/{nom}", res))
        resources.append((nom, res))

    if catalogue is not None and catalog_uri:
        cat_res = DRAFT202012.create_resource(catalogue)
        resources.append((catalog_uri, cat_res))
        base_prefix = catalog_uri.rsplit("/", 1)[0] if "/" in catalog_uri else ""
        if base_prefix and "common_types.json" in schemas:
            resources.append(
                (f"{base_prefix}/common_types.json", DRAFT202012.create_resource(schemas["common_types.json"]))
            )

    return Registry().with_resources(resources)


def _executer_validation_schema(
    schema: dict[str, Any],
    objet: Any,
    schemas: dict[str, dict[str, Any]],
    catalogue: dict[str, Any] | None = None,
    catalog_uri: str | None = None,
) -> list[dict[str, str]]:
    """Valide `objet` contre `schema` avec resolution 100 % locale et fail-closed."""
    validator_cls = _validateur_classe_pour_schema(schema)
    validator_cls.check_schema(schema)
    registry = _construire_registre_local(schemas, catalogue=catalogue, catalog_uri=catalog_uri)
    format_checker = _creer_format_checker()
    validator = validator_cls(schema, registry=registry, format_checker=format_checker)
    erreurs: list[dict[str, str]] = []
    for err in sorted(validator.iter_errors(objet), key=lambda e: list(e.absolute_path)):
        erreurs.append(_erreur(_formater_chemin(err.absolute_path), err.message))
    return erreurs


def valider_schema(
    nom_schema: str,
    objet: Any,
    *,
    schema_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Valide `objet` contre un schema nomme vendu sous `vendor/a2ui/v1_0/json/`."""
    try:
        json_dir = _resoudre_json_dir(schema_dir)
        schemas = _charger_schemas_locaux(json_dir)
        if nom_schema not in schemas:
            return _echecs([_erreur("$", f"Schema introuvable: {nom_schema}")])
        basic_cat = _charger_catalogue_base(json_dir)
        cat_composed: dict[str, Any] | None = None
        catalog_uri: str | None = None
        if basic_cat is not None:
            catalog_uri = (
                basic_cat.get("$id")
                or basic_cat.get("catalogId")
                or "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"
            )
            schemas, cat_composed = _composer_schemas_avec_catalogue(schemas, basic_cat, catalog_uri)
        schema = schemas[nom_schema]
        erreurs = _executer_validation_schema(
            schema,
            objet,
            schemas,
            catalogue=cat_composed,
            catalog_uri=catalog_uri,
        )
        return _echecs(erreurs) if erreurs else _succes()
    except Exception as exc:  # fail-closed sur toute erreur schema / $ref / lecture
        return _echecs([_erreur("$", f"Validation impossible (fail-closed): {type(exc).__name__}: {exc}")])


def valider_message(
    direction: str,
    objet: Any,
    *,
    schema_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Valide un message A2UI v1.0 selon sa direction (`agent_to_renderer` | `renderer_to_agent`)."""
    if direction not in _DIRECTIONS_AUTORISEES:
        return _echecs([_erreur("$", f"Direction invalide: {direction!r}")])
    if not isinstance(objet, dict):
        return _echecs([_erreur("$", "Le message A2UI doit etre un objet JSON (dict)")])
    return valider_schema(f"{direction}.json", objet, schema_dir=schema_dir)


def _charger_catalogue(catalogue: dict[str, Any] | Path | str) -> dict[str, Any]:
    if isinstance(catalogue, dict):
        return catalogue
    if isinstance(catalogue, (str, Path)):
        p = Path(catalogue)
        if not p.is_file():
            raise FileNotFoundError(f"Catalogue introuvable: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Le catalogue doit etre un objet JSON (dict)")
        return data
    raise TypeError(f"Type de catalogue non supporte: {type(catalogue).__name__}")


def _actions_autorisees(catalogue: dict[str, Any]) -> set[str]:
    actions = catalogue.get("actions")
    if isinstance(actions, dict):
        return {str(k) for k in actions.keys()}
    if isinstance(actions, (list, tuple, set, frozenset)):
        return {str(x) for x in actions}
    return set()


def _collecter_appels_fonctions(noeud: Any, chemin: str = "$") -> list[tuple[str, dict[str, Any]]]:
    """Collecte les objets FunctionCall (`@call` present) dans les structures UI."""
    appels: list[tuple[str, dict[str, Any]]] = []
    if isinstance(noeud, dict):
        if "@call" in noeud:
            appels.append((chemin, noeud))
        for k, v in noeud.items():
            # Ne pas inspecter les donnees applicatives brutes de dataModel
            if k in ("dataModel", "value") and chemin.endswith(("createSurface", "updateDataModel")):
                continue
            appels.extend(_collecter_appels_fonctions(v, f"{chemin}.{k}"))
    elif isinstance(noeud, list):
        for idx, item in enumerate(noeud):
            appels.extend(_collecter_appels_fonctions(item, f"{chemin}[{idx}]"))
    return appels


def _valider_composants_catalogue(
    composants: list[Any],
    base_chemin: str,
    catalogue: dict[str, Any],
    catalog_uri: str,
    schemas: dict[str, dict[str, Any]],
) -> list[dict[str, str]]:
    erreurs: list[dict[str, str]] = []
    comp_defs = catalogue.get("components")
    if not isinstance(comp_defs, dict):
        comp_defs = {}
    actions_ok = _actions_autorisees(catalogue)

    for idx, comp in enumerate(composants):
        c_path = f"{base_chemin}[{idx}]"
        if not isinstance(comp, dict):
            erreurs.append(_erreur(c_path, "Composant doit etre un objet"))
            continue
        comp_name = comp.get("component")
        if not isinstance(comp_name, str) or not comp_name:
            erreurs.append(_erreur(f"{c_path}.component", "Nom de composant manquant"))
            continue
        if comp_name not in comp_defs:
            erreurs.append(_erreur(f"{c_path}.component", f"Composant absent du catalogue (refuse): {comp_name!r}"))
            continue

        comp_ptr = _echapper_json_pointer(comp_name)
        wrapper = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "allOf": [
                {"$ref": "https://a2ui.org/specification/v1_0/agent_to_renderer.json#/$defs/Component"},
                {"$ref": f"{catalog_uri}#/components/{comp_ptr}"},
            ],
            "unevaluatedProperties": False,
        }
        for err in _executer_validation_schema(wrapper, comp, schemas, catalogue=catalogue, catalog_uri=catalog_uri):
            sous = err["chemin"].lstrip("$")
            erreurs.append(_erreur(f"{c_path}{sous}", err["motif"]))

        action = comp.get("action")
        if isinstance(action, dict) and isinstance(action.get("event"), dict):
            ev_name = action["event"].get("name")
            if ev_name not in actions_ok:
                erreurs.append(
                    _erreur(
                        f"{c_path}.action.event.name",
                        f"Action absente du catalogue (refusee): {ev_name!r}",
                    )
                )
    return erreurs


def _valider_fonctions_catalogue(
    objet: dict[str, Any],
    catalogue: dict[str, Any],
    catalog_uri: str,
    schemas: dict[str, dict[str, Any]],
) -> list[dict[str, str]]:
    erreurs: list[dict[str, str]] = []
    fn_defs = catalogue.get("functions")
    if not isinstance(fn_defs, dict):
        fn_defs = {}

    for f_path, fc in _collecter_appels_fonctions(objet):
        fn_name = fc.get("@call")
        if not isinstance(fn_name, str) or not fn_name:
            erreurs.append(_erreur(f"{f_path}.@call", "Nom de fonction invalide"))
            continue
        if fn_name == "@index":
            continue
        if fn_name.startswith("@"):
            erreurs.append(_erreur(f"{f_path}.@call", f"Fonction systeme inconnue (refusee): {fn_name!r}"))
            continue
        if fn_name not in fn_defs:
            erreurs.append(_erreur(f"{f_path}.@call", f"Fonction absente du catalogue (refusee): {fn_name!r}"))
            continue

        fn_ptr = _echapper_json_pointer(fn_name)
        wrapper = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "allOf": [
                {"$ref": "https://a2ui.org/specification/v1_0/common_types.json#/$defs/FunctionCommon"},
                {"$ref": f"{catalog_uri}#/functions/{fn_ptr}"},
            ],
            "unevaluatedProperties": False,
        }
        for err in _executer_validation_schema(wrapper, fc, schemas, catalogue=catalogue, catalog_uri=catalog_uri):
            sous = err["chemin"].lstrip("$")
            erreurs.append(_erreur(f"{f_path}{sous}", err["motif"]))
    return erreurs


def valider_contre_catalogue(
    objet: Any,
    catalogue: dict[str, Any] | Path | str,
    *,
    schema_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Valide un objet/message A2UI contre un catalogue par liste blanche (fail-closed)."""
    try:
        cat = _charger_catalogue(catalogue)
        json_dir = _resoudre_json_dir(schema_dir)
        schemas = _charger_schemas_locaux(json_dir)
        catalog_uri = cat.get("$id") or cat.get("catalogId") or "https://a2ui.org/specification/v1_0/catalog.json"
        if not isinstance(catalog_uri, str) or not catalog_uri:
            return _echecs([_erreur("$", "Catalogue sans identifiant valide")])

        schemas, cat_composed = _composer_schemas_avec_catalogue(schemas, cat, catalog_uri)

        if not isinstance(objet, dict):
            return _echecs([_erreur("$", "L'objet a valider doit etre un dict JSON")])

        erreurs: list[dict[str, str]] = []
        if any(k in objet for k in _CLES_AGENT_VERS_RENDERER):
            msg_res = _executer_validation_schema(
                schemas["agent_to_renderer.json"],
                objet,
                schemas,
                catalogue=cat_composed,
                catalog_uri=catalog_uri,
            )
            erreurs.extend(msg_res)
            if isinstance(objet.get("createSurface"), dict) and isinstance(objet["createSurface"].get("components"), list):
                erreurs.extend(
                    _valider_composants_catalogue(
                        objet["createSurface"]["components"],
                        "$.createSurface.components",
                        cat,
                        catalog_uri,
                        schemas,
                    )
                )
            if isinstance(objet.get("updateComponents"), dict) and isinstance(
                objet["updateComponents"].get("components"), list
            ):
                erreurs.extend(
                    _valider_composants_catalogue(
                        objet["updateComponents"]["components"],
                        "$.updateComponents.components",
                        cat,
                        catalog_uri,
                        schemas,
                    )
                )
        elif any(k in objet for k in _CLES_RENDERER_VERS_AGENT):
            msg_res = _executer_validation_schema(
                schemas["renderer_to_agent.json"],
                objet,
                schemas,
                catalogue=cat_composed,
                catalog_uri=catalog_uri,
            )
            erreurs.extend(msg_res)
            if isinstance(objet.get("action"), dict):
                act_name = objet["action"].get("name")
                if act_name not in _actions_autorisees(cat):
                    erreurs.append(
                        _erreur("$.action.name", f"Action absente du catalogue (refusee): {act_name!r}")
                    )
        elif "component" in objet and "version" not in objet:
            erreurs.extend(_valider_composants_catalogue([objet], "$", cat, catalog_uri, schemas))
        else:
            return _echecs([_erreur("$", "Structure de message A2UI non reconnue (fail-closed)")])

        erreurs.extend(_valider_fonctions_catalogue(objet, cat, catalog_uri, schemas))
        return _echecs(erreurs) if erreurs else _succes()
    except Exception as exc:
        return _echecs([_erreur("$", f"Validation catalogue impossible (fail-closed): {type(exc).__name__}: {exc}")])
