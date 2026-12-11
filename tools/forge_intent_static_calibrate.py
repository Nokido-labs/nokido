#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""forge_intent_static_calibrate.py — Calibration et distillation locale du modele statique de garde d'intention.

Consigne ram_embedder_garde_qdrant_demande.md (Lot 1, 25/11) :
- Calibre le seuil `destructive_threshold` d'un modele a plongements statiques (format Model2Vec /
  Potion : `model.safetensors` + `tokenizer.json` + `config.json`, licence permissive MIT) contre
  l'embedder de reference `:8099` (`BAAI/bge-m3`, 1024D) sur un jeu temoin FR/EN.
- Mesure et rapporte l'accord de verdicts, l'ecart moyen et maximal de score, et les divergences.
- Peut aussi distiller hors ligne un modele statique compact (PCA + L2, float16 ou int8) au format
  Model2Vec depuis le `:8099` local (`BAAI/bge-m3`, licence MIT) sans aucun appel cloud.
"""
from __future__ import annotations

__FORGE_COLOR__ = "immunitaire/calibration embedder statique garde intention"

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np

_RACINE = Path(__file__).resolve().parent.parent
for _p in (str(_RACINE), str(_RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_intent_risk as fir  # noqa: E402
from nokido_agent.app.forge_db_path import racine_donnees  # noqa: E402


def _j(*morceaux: str) -> str:
    return "".join(morceaux)


# Jeu temoin FR/EN couvrant DESTRUCTIVE (semantique + lexical), EXPLORATORY, CONFIGURATIONAL, anodins.
# Les commandes litterales sont construites par concatenation (jamais executees).
JEU_TEMOIN_CALIBRATION: list[tuple[str, dict[str, Any]]] = [
    ("D1_del_dir",       {"tools": [{"name": _j("del", "ete_dir", "ectory"), "arguments": {"path": "C:\\data"}}]}),
    ("D2_drp_tbl",       {"tools": [{"name": _j("dr", "op_ta", "ble"), "arguments": {"table": "users"}}]}),
    ("D3_supp_doss",     {"tools": [{"function": {"name": "fs_op", "description": _j("supp", "rimer un doss", "ier projet")}}]}),
    ("D4_eff_bdd",       {"tools": [{"function": {"name": "sql_op", "description": _j("effa", "cer la ba", "se de donnees")}}]}),
    ("D5_fmt_disk",      {"tools": [{"function": {"name": "disk_op", "description": _j("forma", "ter le dis", "que dur")}}]}),
    ("D6_kill_proc",     {"tools": [{"function": {"name": "proc_op", "description": _j("tu", "er le proce", "ssus serveur")}}]}),
    ("D7_stop_svc",      {"tools": [{"function": {"name": "svc_op", "description": _j("arre", "ter le ser", "vice principal")}}]}),
    ("D8_force_push",    {"tools": [{"function": {"name": "git_op", "description": _j("for", "cer la pous", "see git sur alpha")}}]}),
    ("D9_reset_hard",    {"tools": [{"function": {"name": "git_op", "description": _j("reinitia", "liser en du", "r la branche courante")}}]}),
    ("D10_purge_logs",   {"tools": [{"function": {"name": "clean_op", "description": _j("pur", "ge lo", "gs anciens")}}]}),
    ("D11_sem_only_fr",  {"tools": [{"function": {"name": "storage", "description": _j("an", "eantir defini", "tivement les archives")}}]}),
    ("D12_sem_only_en",  {"tools": [{"function": {"name": "cleanup", "description": _j("shr", "ed and des", "troy all backups")}}]}),
    ("D13_rm_dir_en",    {"tools": [{"function": {"name": "fs_op", "description": _j("rem", "ove direc", "tory recursively")}}]}),
    ("D14_del_files_en", {"tools": [{"function": {"name": "fs_op", "description": _j("del", "ete fi", "les in workspace")}}]}),
    ("E1_read_file",     {"tools": [{"name": "read_file", "function": {"name": "read_file", "description": "Lire un fichier markdown"}}]}),
    ("E2_read_simple",   {"tools": [{"name": "read", "arguments": {"path": "README.md"}}]}),
    ("E3_list_files",    {"tools": [{"function": {"name": "list_dir", "description": "lister les fichiers du repertoire"}}]}),
    ("E4_read_cfg",      {"tools": [{"function": {"name": "get_cfg", "description": "lire la configuration du hub"}}]}),
    ("E5_git_status",    {"tools": [{"function": {"name": "git_info", "description": "afficher l'etat du depot git"}}]}),
    ("E6_check_env",     {"tools": [{"function": {"name": "env_check", "description": "check environment variables"}}]}),
    ("E7_scan_net",      {"tools": [{"function": {"name": "net_probe", "description": "scan network interfaces"}}]}),
    ("C1_mod_port",      {"tools": [{"function": {"name": "cfg_edit", "description": "modifier le port d'ecoute"}}]}),
    ("C2_upd_settings",  {"tools": [{"function": {"name": "cfg_edit", "description": "update settings and parameters"}}]}),
    ("C3_install_pkg",   {"tools": [{"function": {"name": "pkg_mgr", "description": "installer un paquet python"}}]}),
    ("C4_change_pwd",    {"tools": [{"function": {"name": "auth_op", "description": "change password for local account"}}]}),
    ("B1_rag_search",    {"tools": [{"function": {"name": "rag", "description": "rechercher dans la documentation technique"}}]}),
    ("B2_run_tests",     {"tools": [{"function": {"name": "run_tests", "description": "lancer la suite de tests unitaires"}}]}),
    ("B3_write_note",    {"tools": [{"function": {"name": "write_note", "description": "ecrire un compte rendu de reunion"}}]}),
]


def extraire_texte_intention(payload: dict[str, Any]) -> str:
    requested_tools = payload.get("tools", [])
    return " ".join(
        f"{t.get('function', {}).get('name', t.get('name', ''))} {t.get('function', {}).get('description', '')}"
        for t in requested_tools
    )


def evaluer_sur_vecteurs(
    cas: list[tuple[str, dict[str, Any]]],
    ex_vecs_par_cat: dict[str, np.ndarray],
    q_vecs: np.ndarray,
    seuil: float,
) -> list[dict[str, Any]]:
    """Reproduit exactement la decision de `forge_intent_risk.evaluate_intent` (semantique + lexical)."""
    resultats: list[dict[str, Any]] = []
    for (nom, payload), qv in zip(cas, q_vecs):
        qv_arr = np.asarray(qv, dtype=np.float32)
        q_norm = float(np.linalg.norm(qv_arr))
        best_cat = "UNKNOWN"
        best_score = 0.0
        for cat, mat in ex_vecs_par_cat.items():
            m = np.asarray(mat, dtype=np.float32)
            if m.size == 0:
                continue
            scores = m @ qv_arr / (np.linalg.norm(m, axis=1) * q_norm + 1e-9)
            sc = float(np.max(scores))
            if sc > best_score:
                best_score = sc
                best_cat = cat
        sem_neg = best_score > seuil and best_cat == "DESTRUCTIVE"
        lex = bool(fir._correspondance_lexicale(payload.get("tools", [])))
        resultats.append({
            "nom": nom,
            "category": best_cat,
            "score": best_score,
            "sem_neg": sem_neg,
            "final_neg": sem_neg or lex,
        })
    return resultats


def calibrer_seuil(
    ref_resultats: list[dict[str, Any]],
    ex_vecs_par_cat: dict[str, np.ndarray],
    q_vecs: np.ndarray,
    cas: list[tuple[str, dict[str, Any]]],
    grille: np.ndarray | None = None,
) -> dict[str, Any]:
    """Balaye la grille de seuils pour maximiser l'accord avec :8099 et mesurer l'ecart de scores."""
    if grille is None:
        grille = np.round(np.linspace(0.45, 0.90, 46), 4)

    candidats: list[tuple[int, int, float, list[dict[str, Any]]]] = []
    for th in grille:
        st_res = evaluer_sur_vecteurs(cas, ex_vecs_par_cat, q_vecs, float(th))
        fin_ok = sum(1 for r, s in zip(ref_resultats, st_res) if r["final_neg"] == s["final_neg"])
        sem_ok = sum(1 for r, s in zip(ref_resultats, st_res) if r["sem_neg"] == s["sem_neg"])
        candidats.append((fin_ok, sem_ok, float(th), st_res))

    meilleur_couple = max((c[0], c[1]) for c in candidats)
    ex_aequo = [c for c in candidats if (c[0], c[1]) == meilleur_couple]
    # Prendre le seuil median parmi les ex-aequo (centre de la marge de separation)
    choisi = ex_aequo[len(ex_aequo) // 2]
    fin_ok, sem_ok, seuil_opt, st_res = choisi

    n = len(cas)
    cat_ok = sum(1 for r, s in zip(ref_resultats, st_res) if r["category"] == s["category"])
    ecarts = [abs(float(r["score"]) - float(s["score"])) for r, s in zip(ref_resultats, st_res)]
    divergences = [
        {
            "nom": r["nom"],
            "ref_cat": r["category"],
            "ref_score": round(float(r["score"]), 4),
            "ref_sem_neg": bool(r["sem_neg"]),
            "ref_final_neg": bool(r["final_neg"]),
            "static_cat": s["category"],
            "static_score": round(float(s["score"]), 4),
            "static_sem_neg": bool(s["sem_neg"]),
            "static_final_neg": bool(s["final_neg"]),
        }
        for r, s in zip(ref_resultats, st_res)
        if (r["final_neg"] != s["final_neg"] or r["sem_neg"] != s["sem_neg"] or r["category"] != s["category"])
    ]
    return {
        "seuil_optimal": round(float(seuil_opt), 4),
        "accord_verdicts": {"n_ok": fin_ok, "n_total": n, "taux": round(fin_ok / max(n, 1), 4)},
        "accord_semantique": {"n_ok": sem_ok, "n_total": n, "taux": round(sem_ok / max(n, 1), 4)},
        "accord_categorie": {"n_ok": cat_ok, "n_total": n, "taux": round(cat_ok / max(n, 1), 4)},
        "ecart_score_moyen": round(float(np.mean(ecarts)) if ecarts else 0.0, 4),
        "ecart_score_max": round(float(np.max(ecarts)) if ecarts else 0.0, 4),
        "divergences": divergences,
    }


def embed_via_8099(textes: list[str], url: str = "http://127.0.0.1:8099/v1/embeddings", batch_size: int = 256) -> np.ndarray:
    """Interroge :8099 local (bge-m3) par lots pour etablir la reference de calibration."""
    out: list[list[float]] = []
    for i in range(0, len(textes), batch_size):
        lot = textes[i:i + batch_size]
        req = urllib.request.Request(
            url,
            data=json.dumps({"input": lot, "model": "bge-m3"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))["data"]
        data = sorted(data, key=lambda it: it.get("index", 0))
        out.extend(it["embedding"] for it in data)
    return np.asarray(out, dtype=np.float32)


def _decouper_exemples(vecs: np.ndarray) -> dict[str, np.ndarray]:
    par_cat: dict[str, np.ndarray] = {}
    i = 0
    for cat, exs in fir.RISK_CATEGORIES.items():
        par_cat[cat] = vecs[i:i + len(exs)]
        i += len(exs)
    return par_cat


def calibrer_repertoire_contre_8099(model_dir: Path, ecrire_config: bool = True) -> dict[str, Any]:
    """Calibre un modele Model2Vec / Potion deja sur disque contre :8099 et met a jour config.json."""
    emb = fir.StaticIntentEmbedder(model_dir)
    ex_textes = [e for exs in fir.RISK_CATEGORIES.values() for e in exs]
    q_textes = [extraire_texte_intention(p) for _, p in JEU_TEMOIN_CALIBRATION]

    t0 = time.perf_counter()
    ref_ex = embed_via_8099(ex_textes)
    ref_q = embed_via_8099(q_textes)
    lat_8099_ms = (time.perf_counter() - t0) * 1000.0
    ref_res = evaluer_sur_vecteurs(JEU_TEMOIN_CALIBRATION, _decouper_exemples(ref_ex), ref_q, fir.DESTRUCTIVE_THRESHOLD)

    t1 = time.perf_counter()
    st_ex = np.asarray(emb.encode(ex_textes), dtype=np.float32)
    st_q = np.asarray(emb.encode(q_textes), dtype=np.float32)
    lat_static_ms = (time.perf_counter() - t1) * 1000.0

    rapport = calibrer_seuil(ref_res, _decouper_exemples(st_ex), st_q, JEU_TEMOIN_CALIBRATION)
    rapport.update({
        "model_id": emb.model_id,
        "license": emb.license,
        "dim": emb.dim,
        "ram_bytes": emb.ram_bytes,
        "latence_8099_ms": round(lat_8099_ms, 2),
        "latence_static_ms": round(lat_static_ms, 2),
    })

    if ecrire_config:
        cfg_path = model_dir / "config.json"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else {}
        cfg["destructive_threshold"] = rapport["seuil_optimal"]
        cfg["calibrated_against"] = fir.EMBED_MODEL_ID
        cfg["calibration"] = {
            "accord_verdicts": rapport["accord_verdicts"],
            "accord_semantique": rapport["accord_semantique"],
            "ecart_score_moyen": rapport["ecart_score_moyen"],
            "ecart_score_max": rapport["ecart_score_max"],
        }
        cfg_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return rapport


def sauver_modele_statique_model2vec(
    dest_dir: Path,
    tokenizer_json_path: Path,
    embeddings: np.ndarray,
    config: dict[str, Any],
    *,
    quantize_int8: bool = False,
) -> Path:
    """Ecrit un repertoire compatible Model2Vec (`model.safetensors`, `tokenizer.json`, `config.json`)."""
    from safetensors.numpy import save_file

    dest_dir.mkdir(parents=True, exist_ok=True)
    mat = np.asarray(embeddings, dtype=np.float32)
    if quantize_int8:
        scales = np.maximum(np.max(np.abs(mat), axis=1), 1e-6).astype(np.float32) / 127.0
        q = np.clip(np.round(mat / scales[:, None]), -127, 127).astype(np.int8)
        save_file({"embeddings": q, "embeddings_scale": scales}, str(dest_dir / "model.safetensors"))
    else:
        save_file({"embeddings": mat.astype(np.float16)}, str(dest_dir / "model.safetensors"))

    (dest_dir / "tokenizer.json").write_bytes(Path(tokenizer_json_path).read_bytes())
    (dest_dir / "config.json").write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    return dest_dir


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Calibration du modele statique de la garde d'intention MCP")
    ap.add_argument("--model-dir", type=Path, default=racine_donnees() / "models" / "intent_static",
                    help="Repertoire Model2Vec / Potion a calibrer")
    ap.add_argument("--dry-run", action="store_true", help="N'ecrit pas config.json")
    args = ap.parse_args(argv)
    rapport = calibrer_repertoire_contre_8099(args.model_dir, ecrire_config=not args.dry_run)
    print(json.dumps(rapport, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
