"""Federation pure des cartographies du corps Nokido.

Jointure en lecture seule des cartes existantes (census, signal_atlas,
proprioception, ast_index, history). AUCUN magasin, aucun appel aux
producteurs : chaque adaptateur prend la sortie deja produite en memoire
et normalise ses cles vers le stem canonique ``forge_xxx``.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

__FORGE_COLOR__ = "Observabilite/Trace"

_STEM_RE = re.compile(r"^forge_[a-z0-9_]+$")


def cle_module(x: Any) -> str | None:
    """Normalise un chemin relatif, nom de fichier ou stem vers ``forge_xxx``.

    Retourne ``None`` si non normalisable (jamais une devinette).
    """
    if not isinstance(x, str):
        return None
    s = x.strip()
    if not s:
        return None
    name = s.replace("\\", "/").rsplit("/", 1)[-1]
    if name.endswith(".py"):
        stem = name[:-3]
    elif "." in name:
        return None
    else:
        stem = name
    if not _STEM_RE.match(stem):
        return None
    return stem


def _iso_from_ts(ts: Any) -> str | None:
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds")
    return None


def depuis_census(organ_map: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Adaptateur pur pour ``tools/forge_module_census.py`` (organ_map_full.json)."""
    joint: dict[str, dict[str, Any]] = {}
    non_joint: list[dict[str, Any]] = []
    date = organ_map.get("generated_at") if isinstance(organ_map.get("generated_at"), str) else None
    mo = organ_map.get("module_organ") or {}
    for raw_mod, organ in mo.items():
        cle = cle_module(raw_mod)
        if cle is None:
            non_joint.append({"source": "census", "raw": raw_mod, "valeur": organ})
            continue
        joint[cle] = {
            "source": "census",
            "date": date,
            "affirmations": {"organe": organ},
        }
    return joint, non_joint


def depuis_signal_atlas(atlas: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Adaptateur pur pour ``app/forge_signal_atlas.py`` (``atlas()``)."""
    joint: dict[str, dict[str, Any]] = {}
    non_joint: list[dict[str, Any]] = []
    date = atlas.get("generated_at") if isinstance(atlas.get("generated_at"), str) else None
    agg: dict[str, dict[str, set[str]]] = {}

    for sig in atlas.get("signaux") or []:
        sig_name = sig.get("signal", "")
        for qui in (sig.get("emetteurs") or {}).keys():
            cle = cle_module(qui)
            if cle is None:
                non_joint.append({"source": "signal_atlas", "raw": qui, "role": "emet", "signal": sig_name})
                continue
            agg.setdefault(cle, {"emet": set(), "consomme": set()})["emet"].add(sig_name)
        for qui in (sig.get("consommateurs") or {}).keys():
            cle = cle_module(qui)
            if cle is None:
                non_joint.append({"source": "signal_atlas", "raw": qui, "role": "consomme", "signal": sig_name})
                continue
            agg.setdefault(cle, {"emet": set(), "consomme": set()})["consomme"].add(sig_name)

    for cle, roles in agg.items():
        emet = sorted(roles["emet"])
        consomme = sorted(roles["consomme"])
        joint[cle] = {
            "source": "signal_atlas",
            "date": date,
            "affirmations": {
                "emet": emet,
                "consomme": consomme,
                "n_signaux": len(emet) + len(consomme),
            },
        }
    return joint, non_joint


def depuis_proprioception(atlas: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Adaptateur pur pour ``app/forge_proprioception.py`` (``build_atlas()``)."""
    joint: dict[str, dict[str, Any]] = {}
    non_joint: list[dict[str, Any]] = []
    seen_raw: dict[str, str] = {}
    collided: set[str] = set()
    date = atlas.get("generated_at") if isinstance(atlas.get("generated_at"), str) else None
    for organ, organ_data in (atlas.get("atlas") or {}).items():
        for entry in organ_data.get("modules") or []:
            raw_name = entry.get("name")
            cle = cle_module(raw_name)
            if cle is None:
                non_joint.append({"source": "proprioception", "raw": raw_name, "organe": organ})
                continue
            raw_str = str(raw_name)
            if cle in collided:
                non_joint.append({"source": "proprioception", "cle": cle, "raw": raw_str, "motif": "collision_stem"})
                continue
            if cle in seen_raw and seen_raw[cle] != raw_str:
                collided.add(cle)
                joint.pop(cle, None)
                non_joint.append({"source": "proprioception", "cle": cle, "raw": seen_raw[cle], "motif": "collision_stem"})
                non_joint.append({"source": "proprioception", "cle": cle, "raw": raw_str, "motif": "collision_stem"})
                continue
            seen_raw[cle] = raw_str
            joint[cle] = {
                "source": "proprioception",
                "date": date,
                "affirmations": {
                    "organe": organ,
                    "fichier_app_present": entry.get("alive"),
                    "regulation": entry.get("regulation"),
                },
            }
    return joint, non_joint


def depuis_ast_index(index: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Adaptateur pur pour ``app/forge_ast_index.py`` (``_build_index()``)."""
    joint: dict[str, dict[str, Any]] = {}
    non_joint: list[dict[str, Any]] = []
    seen_raw: dict[str, str] = {}
    collided: set[str] = set()
    date = _iso_from_ts(index.get("built_ts"))
    if date is None and isinstance(index.get("generated_at"), str):
        date = index.get("generated_at")

    imports_from = index.get("imports_from") or {}
    imported_by = index.get("imported_by") or {}
    calls = index.get("calls") or {}

    imp_by_cle: dict[str, list[str]] = {}
    for raw_k, callers in imported_by.items():
        c = cle_module(raw_k)
        if c is not None:
            imp_by_cle.setdefault(c, []).extend(list(callers or []))

    all_keys = set(imports_from.keys()) | set(calls.keys())

    for raw_path in sorted(all_keys):
        cle = cle_module(raw_path)
        if cle is None:
            non_joint.append({"source": "ast_index", "raw": raw_path})
            continue
        if cle in collided:
            non_joint.append({"source": "ast_index", "cle": cle, "raw": raw_path, "motif": "collision_stem"})
            continue
        if cle in seen_raw and seen_raw[cle] != raw_path:
            collided.add(cle)
            joint.pop(cle, None)
            non_joint.append({"source": "ast_index", "cle": cle, "raw": seen_raw[cle], "motif": "collision_stem"})
            non_joint.append({"source": "ast_index", "cle": cle, "raw": raw_path, "motif": "collision_stem"})
            continue
        seen_raw[cle] = raw_path
        imps = list(imports_from.get(raw_path) or [])
        cls = list(calls.get(raw_path) or [])
        imp_by = imp_by_cle.get(cle, [])
        joint[cle] = {
            "source": "ast_index",
            "date": date,
            "affirmations": {
                "imports_from": imps,
                "calls": cls,
                "n_imports": len(imps),
                "imported_by": imp_by,
                "n_importe_par": len(imp_by),
            },
        }

    for cle, imp_by in sorted(imp_by_cle.items()):
        if cle not in joint and cle not in collided:
            joint[cle] = {
                "source": "ast_index",
                "date": date,
                "affirmations": {
                    "imports_from": [],
                    "calls": [],
                    "n_imports": 0,
                    "imported_by": imp_by,
                    "n_importe_par": len(imp_by),
                },
            }
    return joint, non_joint


def depuis_history(census: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Adaptateur pur pour ``tools/forge_history_census.py`` (``censer()``)."""
    joint: dict[str, dict[str, Any]] = {}
    non_joint: list[dict[str, Any]] = []
    seen_raw: dict[str, str] = {}
    collided: set[str] = set()
    date = census.get("dernier") if isinstance(census.get("dernier"), str) else None

    def _register(raw_path: Any, extra: dict[str, Any]) -> dict[str, Any] | None:
        cle = cle_module(raw_path)
        if cle is None:
            non_joint.append({"source": "history", "raw": raw_path, **extra})
            return None
        raw_str = str(raw_path)
        if cle in collided:
            non_joint.append({"source": "history", "cle": cle, "raw": raw_str, "motif": "collision_stem"})
            return None
        if cle in seen_raw and seen_raw[cle] != raw_str:
            collided.add(cle)
            joint.pop(cle, None)
            non_joint.append({"source": "history", "cle": cle, "raw": seen_raw[cle], "motif": "collision_stem"})
            non_joint.append({"source": "history", "cle": cle, "raw": raw_str, "motif": "collision_stem"})
            return None
        seen_raw[cle] = raw_str
        if cle not in joint:
            joint[cle] = {
                "source": "history",
                "date": date,
                "affirmations": {},
            }
        return joint[cle]["affirmations"]

    for raw_path in census.get("hors_suivi") or []:
        aff = _register(raw_path, {"etat": "hors_suivi"})
        if aff is not None:
            aff["etat"] = "hors_suivi"

    for raw_path in (census.get("morts_locaux") or {}).keys():
        aff = _register(raw_path, {"etat": "mort"})
        if aff is not None:
            aff["etat"] = "mort"

    for raw_path, count in census.get("top_churn") or []:
        aff = _register(raw_path, {"churn": count})
        if aff is not None:
            aff["churn"] = count

    return joint, non_joint


def federer(*adaptes: dict[str, dict[str, Any]] | tuple[dict[str, dict[str, Any]], Any]) -> dict[str, dict[str, dict[str, Any]]]:
    """Fusionne les cartes adaptees en ``{cle_module: {source: {date, affirmations}}}``."""
    federe: dict[str, dict[str, dict[str, Any]]] = {}
    for item in adaptes:
        joint = item[0] if isinstance(item, tuple) else item
        for cle, fiche in (joint or {}).items():
            src = fiche["source"]
            federe.setdefault(cle, {})[src] = {
                "date": fiche.get("date"),
                "affirmations": fiche.get("affirmations", {}),
            }
    return federe


def _constat(
    regle: str,
    module: str,
    source_a: str,
    aff_a: Any,
    source_b: str,
    aff_b: Any,
    sources_mod: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    return {
        "regle": regle,
        "module": module,
        "source_a": source_a,
        "affirmation_a": aff_a,
        "source_b": source_b,
        "affirmation_b": aff_b,
        "dates": {
            source_a: sources_mod[source_a].get("date"),
            source_b: sources_mod[source_b].get("date"),
        },
    }


def contradictions(federe: dict[str, dict[str, dict[str, Any]]]) -> list[dict[str, Any]]:
    """Detecte les contradictions entre paires de sources presentes pour un module.

    Une source absente pour un module ne fait JAMAIS une contradiction (UNKNOWN != NO).
    """
    constats: list[dict[str, Any]] = []
    for mod, srcs in sorted(federe.items()):
        census = srcs.get("census", {}).get("affirmations")
        proprio = srcs.get("proprioception", {}).get("affirmations")
        ast_idx = srcs.get("ast_index", {}).get("affirmations")
        history = srcs.get("history", {}).get("affirmations")
        sig_atlas = srcs.get("signal_atlas", {}).get("affirmations")

        # 1. census vs proprioception : classe dans un organe mais ZONE_MORTE
        if census is not None and proprio is not None:
            if proprio.get("regulation") == "ZONE_MORTE":
                constats.append(
                    _constat(
                        "census_vs_proprioception_zone_morte",
                        mod,
                        "census",
                        {"organe": census.get("organe")},
                        "proprioception",
                        {"fichier_app_present": proprio.get("fichier_app_present"), "regulation": proprio.get("regulation")},
                        srcs,
                    )
                )

            # 2. census vs proprioception : organe different
            org_c = census.get("organe")
            org_p = proprio.get("organe")
            if org_c and org_p and org_c != org_p:
                constats.append(
                    _constat(
                        "census_vs_proprioception_organe",
                        mod,
                        "census",
                        {"organe": org_c},
                        "proprioception",
                        {"organe": org_p},
                        srcs,
                    )
                )

        # 3. proprioception vs ast_index : ZONE_MORTE mais importe par d'autres modules
        if proprio is not None and ast_idx is not None:
            if proprio.get("regulation") == "ZONE_MORTE" and (ast_idx.get("n_importe_par") or 0) > 0:
                constats.append(
                    _constat(
                        "proprioception_vs_ast_index_zone_morte_avec_imports",
                        mod,
                        "proprioception",
                        {"regulation": proprio.get("regulation")},
                        "ast_index",
                        {"n_importe_par": ast_idx.get("n_importe_par")},
                        srcs,
                    )
                )

        # 4. proprioception vs history : fichier_app_present=True mais mort dans history
        if proprio is not None and history is not None:
            if proprio.get("fichier_app_present") is True and history.get("etat") == "mort":
                constats.append(
                    _constat(
                        "proprioception_vs_history_mort_mais_vivant",
                        mod,
                        "proprioception",
                        {"fichier_app_present": True},
                        "history",
                        {"etat": "mort"},
                        srcs,
                    )
                )

        # 5. signal_atlas vs proprioception : signaux actifs mais ZONE_MORTE
        if sig_atlas is not None and proprio is not None:
            if (sig_atlas.get("n_signaux") or 0) > 0 and proprio.get("regulation") == "ZONE_MORTE":
                constats.append(
                    _constat(
                        "signal_atlas_vs_proprioception_zone_morte",
                        mod,
                        "signal_atlas",
                        {"n_signaux": sig_atlas.get("n_signaux")},
                        "proprioception",
                        {"regulation": proprio.get("regulation")},
                        srcs,
                    )
                )

    return constats
