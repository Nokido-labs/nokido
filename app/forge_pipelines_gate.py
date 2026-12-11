#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""forge_pipelines_gate.py — Registre, gardes de contournement et anergie des pipelines officiels.

Un seul coeur partage entre TOUTES les surfaces (owner 23/11, inventaire mesure :
`feedback_gouvernance_biomimetique_gates_respectes_2026-11-23`) :
  - `config/pipelines_officiels.json` : registre declaratif unique (nom, point d'entree,
    signatures de contournement, fenetre d'usage attendue, seuil d'echecs consecutifs).
  - `verifier_contournement_pipeline(...)` : appele par `tools/hook_capability_gate.py`
    (Claude Code PreToolUse), `tools/forge_tool_gate.py` (cross-CLI Claude/Gemini/Codex)
    et `app/forge_hub_gate.py` (hub fail-closed pour toutes les surfaces MCP).
    Meme registre, meme message, refus UNE fois par session/surface avec pointeur vers
    le pipeline officiel (modele `hook_recon_first`).
  - `enregistrer_invocation(...)`, `evaluer_vitalite_pipelines(...)`,
    `ligne_anergie_pipelines(...)` : vitalite des pipelines officiels. Sans invocation
    reelle dans sa fenetre -> ANERGIQUE ; en echec a chaque invocation -> CASSE.
    Restitue en UNE ligne au demarrage de chaque surface (`claude_session_start`,
    `forge_introspect`, `forge_memoire_active`, `ci_local`).

Porte depuis la reference tache/antigravity/3a4bb3de63bd (b9f478492) sur alpha du 08/12, plus :
  - registre ABSENT/ILLISIBLE annonce en une ligne (UNKNOWN n'est pas NO) ;
  - sous pytest sans `NOKIDO_PIPELINES_GATE_ETAT`, l'etat « deja refuse » reste en memoire
    (les NR existants des hooks n'ecrivent pas dans la racine de donnees reelle).

Zero balayage de %NOKIDO_DATA%\embeddings.db, zero import de RAGEngine, donnees via `forge_db_path.racine_donnees()`.
"""
from __future__ import annotations

__FORGE_COLOR__ = "immunitaire/guard : registre, gardes et anergie des pipelines officiels"

import json
import logging
import os
import re
import time
from datetime import date
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_ROOT_CODE = Path(__file__).resolve().parent.parent
CONFIG_PIPELINES_DEFAUT = _ROOT_CODE / "config" / "pipelines_officiels.json"
TTL_REFUS_UNIQUE_S = 1800.0  # 30 min par session/surface

_CACHE_REGISTRE: dict[str, Any] = {"chemin": None, "mtime": None, "data": None}
# Etat « deja refuse » en memoire quand on tourne sous pytest sans chemin isole.
_VUS_MEMOIRE_TEST: dict[str, float] = {}


def _racine_donnees() -> Path:
    try:
        from nokido_agent.app.forge_db_path import racine_donnees
        return Path(racine_donnees())
    except Exception:  # noqa: BLE001
        try:
            from app.forge_db_path import racine_donnees
            return Path(racine_donnees())
        except Exception:  # noqa: BLE001
            explicite = os.environ.get("NOKIDO_DATA_DIR") or os.environ.get("LAFORGE_DATA_DIR")
            return Path(explicite) if explicite else _ROOT_CODE


def chemin_registre(chemin: Path | str | None = None) -> Path:
    if chemin is not None:
        return Path(chemin)
    env = os.environ.get("NOKIDO_PIPELINES_REGISTRE")
    return Path(env) if env else CONFIG_PIPELINES_DEFAUT


def chemin_vitalite_pipelines(vitalite_path: Path | str | None = None) -> Path:
    if vitalite_path is not None:
        return Path(vitalite_path)
    env = os.environ.get("NOKIDO_PIPELINES_VITALITE")
    if env:
        return Path(env)
    return _racine_donnees() / "sandbox" / "workspace" / "vitalite_pipelines.json"


def chemin_etat_vus(etat_path: Path | str | None = None) -> Path:
    if etat_path is not None:
        return Path(etat_path)
    env = os.environ.get("NOKIDO_PIPELINES_GATE_ETAT")
    if env:
        return Path(env)
    return _racine_donnees() / "sandbox" / "workspace" / "pipelines_gate_vus.json"


def _sous_pytest_non_isole(env_var: str) -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST")) and not os.environ.get(env_var)


# ---------------------------------------------------------------------------
# 1. Registre declaratif
# ---------------------------------------------------------------------------

def charger_registre(chemin: Path | str | None = None) -> dict[str, Any]:
    """Charge le registre declaratif en trois etats (LU / ABSENT / ILLISIBLE)."""
    p = chemin_registre(chemin)
    if not p.exists():
        return {"etat": "ABSENT", "chemin": str(p), "pipelines": [], "erreur": "fichier absent"}
    try:
        mtime = p.stat().st_mtime
        if (_CACHE_REGISTRE["chemin"] == str(p)
                and _CACHE_REGISTRE["mtime"] == mtime
                and _CACHE_REGISTRE["data"] is not None):
            return _CACHE_REGISTRE["data"]
        brut = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(brut, dict) or not isinstance(brut.get("pipelines"), list):
            return {"etat": "ILLISIBLE", "chemin": str(p), "pipelines": [], "erreur": "structure JSON invalide"}
        data = {
            "etat": "LU",
            "chemin": str(p),
            "version": brut.get("version", 1),
            "source_inventaire": brut.get("source_inventaire", ""),
            "pipelines": brut["pipelines"],
        }
        _CACHE_REGISTRE.update({"chemin": str(p), "mtime": mtime, "data": data})
        return data
    except (OSError, json.JSONDecodeError) as exc:
        return {"etat": "ILLISIBLE", "chemin": str(p), "pipelines": [], "erreur": f"{type(exc).__name__}: {exc}"}


def valider_registre(registre: dict[str, Any] | None = None) -> list[str]:
    """Verifie la coherence structurelle et la compilation regex du registre. Retourne la liste d'erreurs."""
    reg = registre if registre is not None else charger_registre()
    erreurs: list[str] = []
    if reg.get("etat") != "LU":
        return [f"registre non lu ({reg.get('etat')}: {reg.get('erreur')})"]
    vus_ids: set[str] = set()
    requis = ("id", "nom", "point_entree", "fenetre_usage_jours", "signatures_contournement", "message_refus")
    for idx, pipe in enumerate(reg.get("pipelines") or []):
        if not isinstance(pipe, dict):
            erreurs.append(f"entree #{idx} non-dict")
            continue
        for champ in requis:
            if not pipe.get(champ):
                erreurs.append(f"pipeline #{idx} ({pipe.get('id', '?')}): champ requis '{champ}' absent/vide")
        pid = str(pipe.get("id") or "")
        if pid in vus_ids:
            erreurs.append(f"pipeline id duplique: {pid}")
        vus_ids.add(pid)
        try:
            if int(pipe.get("fenetre_usage_jours", 0)) <= 0:
                erreurs.append(f"{pid}: fenetre_usage_jours doit etre > 0")
        except (TypeError, ValueError):
            erreurs.append(f"{pid}: fenetre_usage_jours invalide")
        for s_idx, sig in enumerate(pipe.get("signatures_contournement") or []):
            rx = sig.get("regex") if isinstance(sig, dict) else None
            if not rx:
                erreurs.append(f"{pid}.signature[{s_idx}]: regex absente")
                continue
            try:
                re.compile(rx)
            except re.error as exc:
                erreurs.append(f"{pid}.signature[{s_idx}] regex invalide: {exc}")
            sauf = sig.get("sauf_si")
            if sauf:
                try:
                    re.compile(sauf)
                except re.error as exc:
                    erreurs.append(f"{pid}.signature[{s_idx}] sauf_si invalide: {exc}")
    return erreurs


def lister_pipelines(registre: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    reg = registre if registre is not None else charger_registre()
    return list(reg.get("pipelines") or [])


# ---------------------------------------------------------------------------
# 2. Detection de contournement et garde « refuse une fois avec pointeur »
# ---------------------------------------------------------------------------

def _normaliser_court(tool_name: str) -> str:
    return str(tool_name or "").rsplit("__", 1)[-1].lower().strip()


def extraire_texte_appel(tool_name: str, tool_args: dict[str, Any] | None) -> tuple[str, str, str, str]:
    """Retourne `(court, cible_path, texte_commande, texte_complet)`."""
    court = _normaliser_court(tool_name)
    entree = tool_args if isinstance(tool_args, dict) else {}

    path_parts = [
        str(entree.get(k) or "")
        for k in ("path", "file_path", "filepath", "Path", "script")
        if entree.get(k)
    ]
    cible_path = " ".join(path_parts).strip()

    cmd_parts: list[str] = []
    for k in ("command", "code", "script", "path", "sql", "query"):
        v = entree.get(k)
        if isinstance(v, str) and v.strip():
            cmd_parts.append(v)
    sa = entree.get("script_args")
    if isinstance(sa, str) and sa.strip():
        cmd_parts.append(sa)
    elif isinstance(sa, list):
        cmd_parts.append(" ".join(str(x) for x in sa))
    cmds = entree.get("commands")
    if isinstance(cmds, list):
        cmd_parts.extend(str(c) for c in cmds if c)
    texte_commande = "\n".join(cmd_parts)

    extra_parts = list(cmd_parts)
    for k in ("file_path", "filepath", "Path", "content", "Content", "blocks", "Replacement",
              "title", "description", "prompt", "brief", "goal", "texte"):
        v = entree.get(k)
        if isinstance(v, str) and v.strip():
            extra_parts.append(v[:8000])
        elif isinstance(v, list):
            extra_parts.append(json.dumps(v, ensure_ascii=False, default=str)[:4000])
    texte_complet = "\n".join(extra_parts)
    return court, cible_path, texte_commande, texte_complet


def formater_message_refus(pipeline: dict[str, Any], signature: dict[str, Any], *, surface: str = "") -> str:
    """Formate le message unique partage par toutes les surfaces (hook Claude, tool_gate, hub)."""
    pid = str(pipeline.get("id") or "?")
    point_entree = str(pipeline.get("point_entree") or "?")
    corps = str(pipeline.get("message_refus") or "").strip()
    desc = str(signature.get("description") or "").strip()
    surf = f" (surface={surface})" if surface and surface != "INCONNU" else ""
    lignes = [
        f"[pipeline-incontournable] STOP{surf} — contournement du pipeline officiel « {pid} » ({desc}).",
        f"  -> pipeline officiel : {point_entree}",
    ]
    if corps:
        lignes.append(f"  {corps}")
    lignes.append(
        "  Refuse UNE fois pour cette session avec le pointeur officiel ; "
        "passer par l'organe officiel (ne pas contourner)."
    )
    return "\n".join(lignes)


def detecter_contournement(
    tool_name: str,
    tool_args: dict[str, Any] | None,
    *,
    registre: dict[str, Any] | None = None,
    surface: str = "",
) -> dict[str, Any] | None:
    """Fonction PURE : detecte si un appel contourne un pipeline officiel du registre.

    Retourne `None` si l'appel passe par la voie officielle ou ne correspond a aucune signature.
    Registre ABSENT/ILLISIBLE -> `None` (la garde ne brique pas les surfaces) ; l'etat est DIT
    au demarrage par `ligne_anergie_pipelines`.
    """
    reg = registre if registre is not None else charger_registre()
    if reg.get("etat") != "LU":
        return None
    court, cible_path, texte_commande, texte_complet = extraire_texte_appel(tool_name, tool_args)
    if not texte_complet.strip():
        return None
    low_complet = texte_complet.lower()
    low_path = cible_path.replace("\\", "/").lower()

    for pipe in reg.get("pipelines") or []:
        outils = [str(o).lower() for o in (pipe.get("outils") or [])]
        if outils and court not in outils:
            continue
        exceptions = [str(e).lower() for e in (pipe.get("exceptions_officielles") or []) if e]
        if any(exc in low_complet or exc in low_path for exc in exceptions):
            continue
        for sig in pipe.get("signatures_contournement") or []:
            cible = str(sig.get("cible") or "all").lower()
            if cible == "path":
                texte = cible_path
            elif cible == "commande":
                texte = texte_commande
            else:
                texte = texte_complet
            if not texte.strip():
                continue
            sauf = sig.get("sauf_si")
            if sauf and re.search(sauf, texte, re.I):
                continue
            rx = sig.get("regex")
            if not rx:
                continue
            if re.search(rx, texte, re.I):
                return {
                    "pipeline_id": pipe["id"],
                    "nom": pipe.get("nom", pipe["id"]),
                    "point_entree": pipe.get("point_entree", ""),
                    "refus_mode": pipe.get("refus_mode", "une_fois"),
                    "signature_id": sig.get("id", ""),
                    "signature_desc": sig.get("description", ""),
                    "message": formater_message_refus(pipe, sig, surface=surface),
                }
    return None


def _charger_vus(chemin: Path) -> dict[str, float]:
    try:
        if not chemin.exists():
            return {}
        brut = json.loads(chemin.read_text(encoding="utf-8"))
        return brut if isinstance(brut, dict) else {}
    except Exception:  # noqa: BLE001 - etat corrompu -> ne pas empecher le refus
        return {}


def _sauver_vus(chemin: Path, vus: dict[str, float]) -> None:
    try:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(json.dumps(vus, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001 - un garde ne meurt jamais sur son journal
        logger.warning("_sauver_vus echec (%s): %s", type(exc).__name__, exc)


def _deja_signale_puis_inscrire(vus: dict[str, float], cle: str, now: float, ttl_s: float) -> bool:
    """True si `cle` a deja ete refusee dans le TTL ; sinon purge les expirees et inscrit `cle`."""
    ts = vus.get(cle)
    if isinstance(ts, (int, float)) and (now - float(ts)) < ttl_s:
        return True
    for k in [k for k, v in list(vus.items()) if not isinstance(v, (int, float)) or (now - float(v)) >= ttl_s]:
        vus.pop(k, None)
    vus[cle] = now
    return False


def verifier_contournement_pipeline(
    tool_name: str,
    tool_args: dict[str, Any] | None,
    *,
    agent: str = "INCONNU",
    session: str | None = None,
    registre: dict[str, Any] | None = None,
    vus: dict[str, float] | None = None,
    etat_path: Path | str | None = None,
    maintenant: float | None = None,
    ttl_s: float = TTL_REFUS_UNIQUE_S,
) -> tuple[bool, str]:
    """Verifie un appel d'outil contre le registre des pipelines officiels.

    Retourne `(True, detail)` si autorise, `(False, message_avec_pointeur)` si refuse.
    Mode par defaut (`refus_mode == "une_fois"`) : refuse UNE fois par (session/surface, pipeline)
    avec le pointeur vers le pipeline officiel (comme `hook_recon_first`).
    """
    surface = str(agent or "").strip() or "INCONNU"
    hit = detecter_contournement(tool_name, tool_args, registre=registre, surface=surface)
    if hit is None:
        return True, "pipelines ok"

    now = float(time.time() if maintenant is None else maintenant)
    cle = f"{(session or surface or 'defaut').strip()}:{hit['pipeline_id']}"
    refus_mode = str(hit.get("refus_mode") or "une_fois")

    if refus_mode != "toujours":
        deja_signale = f"contournement deja signale une fois ({hit['pipeline_id']})"
        if vus is not None:
            if _deja_signale_puis_inscrire(vus, cle, now, ttl_s):
                return True, deja_signale
        elif etat_path is None and _sous_pytest_non_isole("NOKIDO_PIPELINES_GATE_ETAT"):
            if _deja_signale_puis_inscrire(_VUS_MEMOIRE_TEST, cle, now, ttl_s):
                return True, deja_signale
        else:
            p = chemin_etat_vus(etat_path)
            etat = {k: float(v) for k, v in _charger_vus(p).items() if isinstance(v, (int, float))}
            if _deja_signale_puis_inscrire(etat, cle, now, ttl_s):
                return True, deja_signale
            _sauver_vus(p, etat)

    return False, hit["message"]


# ---------------------------------------------------------------------------
# 3. Vitalite, ANERGIE et etat CASSE des pipelines officiels
# ---------------------------------------------------------------------------

def charger_vitalite(vitalite_path: Path | str | None = None) -> tuple[str, dict[str, Any], str]:
    """Charge le journal de vitalite des pipelines en trois etats : (LU|ABSENT|ILLISIBLE, data, detail)."""
    p = chemin_vitalite_pipelines(vitalite_path)
    if not p.exists():
        return "ABSENT", {"version": 1, "observe_le": "", "pipelines": {}}, str(p)
    try:
        brut = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(brut, dict) or not isinstance(brut.get("pipelines", {}), dict):
            return "ILLISIBLE", {}, f"{p.name} (structure invalide)"
        return "LU", brut, str(p)
    except (OSError, json.JSONDecodeError) as exc:
        return "ILLISIBLE", {}, f"{p.name} ({type(exc).__name__})"


def enregistrer_invocation(
    pipeline_id: str,
    ok: bool,
    *,
    erreur: str = "",
    jour: str | None = None,
    vitalite_path: Path | str | None = None,
) -> dict[str, Any]:
    """Consigne une invocation reelle d'un pipeline officiel (best-effort, jamais bloquant)."""
    p = chemin_vitalite_pipelines(vitalite_path)
    today = jour or date.today().isoformat()
    etat, data, _ = charger_vitalite(p)
    if etat == "ILLISIBLE":
        # On ne detruit pas un fichier corrompu sans le dire
        return {"ok": False, "etat": "ILLISIBLE", "chemin": str(p)}
    pipes = data.setdefault("pipelines", {})
    fiche = pipes.setdefault(str(pipeline_id), {})
    fiche.setdefault("invocations_ok", 0)
    fiche.setdefault("invocations_echec", 0)
    fiche.setdefault("echecs_consecutifs", 0)
    fiche["dernier_appel"] = today
    fiche["dernier_etat"] = "OK" if ok else "FAIL"
    if ok:
        fiche["dernier_succes"] = today
        fiche["invocations_ok"] = int(fiche.get("invocations_ok") or 0) + 1
        fiche["echecs_consecutifs"] = 0
        fiche["derniere_erreur"] = ""
    else:
        fiche["invocations_echec"] = int(fiche.get("invocations_echec") or 0) + 1
        fiche["echecs_consecutifs"] = int(fiche.get("echecs_consecutifs") or 0) + 1
        fiche["derniere_erreur"] = str(erreur or "")[:160]
    data["version"] = 1
    data["observe_le"] = today
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return {"ok": True, "pipeline_id": pipeline_id, "fiche": dict(fiche), "chemin": str(p)}
    except OSError as exc:
        return {"ok": False, "erreur": f"{type(exc).__name__}: {exc}", "chemin": str(p)}


def enregistrer_invocation_si_reel(pipeline_id: str, ok: bool, *, erreur: str = "") -> None:
    """Consigne en runtime reel ; sous pytest, n'ecrit que si NOKIDO_PIPELINES_VITALITE est isole."""
    if _sous_pytest_non_isole("NOKIDO_PIPELINES_VITALITE"):
        return
    try:
        enregistrer_invocation(pipeline_id, ok, erreur=erreur)
    except Exception as exc:  # noqa: BLE001 - ne jamais casser le pipeline appelant
        logger.warning("enregistrer_invocation_si_reel echec (%s): %s", type(exc).__name__, exc)


def evaluer_vitalite_pipelines(
    *,
    registre: dict[str, Any] | None = None,
    vitalite: dict[str, Any] | None = None,
    vitalite_path: Path | str | None = None,
    jour: str | None = None,
) -> dict[str, Any]:
    """Evalue chaque pipeline officiel : ACTIF, ANERGIQUE ou CASSE.

    Regles :
      - CASSE : echecs_consecutifs >= seuil_echecs_consecutifs OU (invocations_echec >= 1 et 0 succes)
        (ex. `--impacte` qui echoue a chaque invocation du 10 au 23/11).
      - ANERGIQUE : aucun succes reel dans la fenetre (`fenetre_usage_jours`), ou jamais invoque.
      - ACTIF : succes reel dans la fenetre et non casse.
      - Registre ABSENT/ILLISIBLE : `source="registre"`, aucun item (rien n'est evaluable).
      - Vitalite ILLISIBLE : `source="vitalite"`, abstention honnete (pas de faux ANERGIQUE).
      - Vitalite ABSENTE (premier deploiement) : evaluee comme vide -> tous ANERGIQUE (jamais).
    """
    reg = registre if registre is not None else charger_registre()
    if reg.get("etat") != "LU":
        return {"etat": reg.get("etat", "ILLISIBLE"), "source": "registre",
                "detail": reg.get("erreur", ""), "chemin": reg.get("chemin", ""), "items": []}

    if vitalite is not None:
        etat_vit = "LU"
        vit_data = vitalite
        detail_vit = "injecte"
    else:
        etat_vit, vit_data, detail_vit = charger_vitalite(vitalite_path)
        if etat_vit == "ILLISIBLE":
            return {"etat": "ILLISIBLE", "source": "vitalite", "detail": detail_vit, "items": []}

    today = date.fromisoformat(str(jour or date.today().isoformat())[:10])
    pipes_vit = vit_data.get("pipelines") if isinstance(vit_data, dict) else {}
    if not isinstance(pipes_vit, dict):
        pipes_vit = {}

    items: list[dict[str, Any]] = []
    for p in reg.get("pipelines") or []:
        pid = str(p.get("id") or "?")
        fenetre_j = int(p.get("fenetre_usage_jours") or 14)
        seuil_casse = int(p.get("seuil_echecs_consecutifs") or 3)
        fiche = pipes_vit.get(pid) if isinstance(pipes_vit.get(pid), dict) else {}

        dernier_succes = str(fiche.get("dernier_succes") or "").strip()
        ok_n = int(fiche.get("invocations_ok") or 0)
        echec_n = int(fiche.get("invocations_echec") or 0)
        echecs_consec = int(fiche.get("echecs_consecutifs") or 0)
        derniere_err = str(fiche.get("derniere_erreur") or "")

        ecart_j: int | None
        if dernier_succes:
            try:
                ecart_j = (today - date.fromisoformat(dernier_succes[:10])).days
            except ValueError:
                ecart_j = -1
        else:
            ecart_j = -1

        est_casse = (echecs_consec >= seuil_casse) or (echec_n >= 1 and ok_n == 0 and not dernier_succes)
        if est_casse:
            statut = "CASSE"
        elif ecart_j is None or ecart_j < 0 or ecart_j > fenetre_j:
            statut = "ANERGIQUE"
        else:
            statut = "ACTIF"

        items.append({
            "id": pid,
            "nom": str(p.get("nom") or pid),
            "point_entree": str(p.get("point_entree") or ""),
            "statut": statut,
            "ecart_j": ecart_j,
            "fenetre_j": fenetre_j,
            "invocations_ok": ok_n,
            "invocations_echec": echec_n,
            "echecs_consecutifs": echecs_consec,
            "derniere_erreur": derniere_err,
        })
    return {"etat": etat_vit, "source": "vitalite", "detail": detail_vit, "jour": today.isoformat(), "items": items}


def ligne_anergie_pipelines(
    *,
    registre: dict[str, Any] | None = None,
    vitalite: dict[str, Any] | None = None,
    vitalite_path: Path | str | None = None,
    jour: str | None = None,
) -> str:
    """Rend UNE ligne au demarrage si des pipelines sont CASSE ou ANERGIQUE, chaine vide si tous ACTIF.

    Registre ABSENT/ILLISIBLE ou vitalite ILLISIBLE : la ligne le DIT (une source muette ne prouve rien).
    """
    ev = evaluer_vitalite_pipelines(
        registre=registre,
        vitalite=vitalite,
        vitalite_path=vitalite_path,
        jour=jour,
    )
    if ev.get("source") == "registre":
        return (f"[pipelines] registre {ev.get('etat')} ({ev.get('chemin') or '?'}) : "
                "gardes de contournement et anergie INERTES")
    if ev.get("etat") == "ILLISIBLE":
        return f"[pipelines] vitalite ILLISIBLE ({ev.get('detail') or '?'}) : anergie non evaluee"

    bouts: list[str] = []
    # CASSE en tete (prioritaire), puis ANERGIQUE
    for it in ev.get("items") or []:
        if it["statut"] == "CASSE":
            n = it["echecs_consecutifs"] or it["invocations_echec"]
            bouts.append(f"{it['id']} : CASSÉ ({n} échec(s) consécutif(s))")
    for it in ev.get("items") or []:
        if it["statut"] == "ANERGIQUE":
            age = "jamais" if (it["ecart_j"] is None or it["ecart_j"] < 0) else f"{it['ecart_j']} j > {it['fenetre_j']} j"
            bouts.append(f"{it['id']} : ANERGIQUE ({age})")
    if not bouts:
        return ""
    return "[pipelines] " + " | ".join(bouts)
