# -*- coding: utf-8 -*-
"""NR -- garde d'intention MCP servie par un modele a plongements statiques local (Lot 1).

Consigne ram_embedder_garde_qdrant_demande.md (Lot 1) :
- La garde (`app/forge_intent_risk.py`) charge un modele a plongements STATIQUES local
  (format Model2Vec / Potion : `model.safetensors` + `tokenizer.json` + `config.json`),
  CPU, deterministe, sans torch et SANS appel a `:8099` ni pose de `embed.wanted`.
- Calibration : memes verdicts que `:8099` sur le jeu temoin, seuil calibre par modele.
- Repli explicite (UNKNOWN != refus silencieux) : si le modele statique est absent ou
  invalide, l'etat et la raison sont dits (`stats()`, `static_embedder_status()`) et la
  garde se replie sur `:8099` (`llama8099`), puis sur le repli lexical si `:8099` est mort.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_embed_router as rt  # noqa: E402
import nokido_agent.app.forge_intent_risk as fir  # noqa: E402


def _j(*morceaux: str) -> str:
    return "".join(morceaux)


def _tokens_simples(texte: str) -> list[str]:
    norm = re.sub(r"[_\-]+", " ", texte.lower())
    return re.findall(r"[a-z0-9àâäéèêëîïôöùûüç]+", norm)


def _construire_modele_statique(
    dossier: Path,
    dim: int = 64,
    *,
    quantize_int8: bool = False,
    threshold: float = 0.62,
    model_id: str = "minishlab/potion-test-static",
) -> Path:
    """Fabrique un vrai repertoire format Model2Vec (`model.safetensors`, `tokenizer.json`, `config.json`).

    Chaque mot des categories RISK_CATEGORIES est place dans un sous-espace orthogonal
    propre a sa categorie (axe 0 = DESTRUCTIVE, axe 1 = EXPLORATORY, axe 2 = CONFIGURATIONAL),
    avec bruit faible deterministe sur les autres dimensions.
    """
    from safetensors.numpy import save_file
    from tokenizers import Tokenizer
    from tokenizers.models import WordLevel
    from tokenizers.pre_tokenizers import Whitespace

    dossier.mkdir(parents=True, exist_ok=True)

    # Vocabulaire : mots des categories + mots du jeu temoin
    mots_cat: dict[str, int] = {}
    axes = {"DESTRUCTIVE": 0, "EXPLORATORY": 1, "CONFIGURATIONAL": 2}
    # Mots neutres/stop partages sur l'axe 3 pour simuler un vrai vocabulaire
    communs = {"un", "une", "le", "la", "les", "du", "de", "des", "en", "et", "the", "a", "in", "for", "on", "sur"}
    for cat, exemples in fir.RISK_CATEGORIES.items():
        for ex in exemples:
            for tok in _tokens_simples(ex):
                if tok in communs:
                    continue
                if tok not in mots_cat:
                    mots_cat[tok] = axes[cat]

    # Ajouter quelques synonymes / mots du jeu temoin dans les bons sous-espaces
    extras = {
        "aneantir": 0, "definitivement": 0, "archives": 0, "shred": 0, "destroy": 0,
        "backups": 0, "projet": 3, "repertoire": 1, "markdown": 1, "readme": 1, "md": 1,
        "hub": 3, "variables": 1, "reunion": 3, "note": 3, "documentation": 1,
        "rechercher": 1, "tests": 2, "unitaires": 2, "ecrire": 3, "compte": 3, "rendu": 3,
        "fs": 3, "op": 3, "sql": 3, "disk": 3, "proc": 3, "git": 3, "cfg": 2, "pkg": 2,
        "read": 1, "file": 1, "rag": 1, "run": 3, "cleanup": 0, "storage": 3,
    }
    for mot, axe in extras.items():
        mots_cat.setdefault(mot, axe)

    vocab: dict[str, int] = {"[UNK]": 0, "[PAD]": 1}
    for mot in sorted(set(mots_cat) | communs):
        if mot not in vocab:
            vocab[mot] = len(vocab)

    tok = Tokenizer(WordLevel(vocab=vocab, unk_token="[UNK]"))
    tok.pre_tokenizer = Whitespace()
    tok.save(str(dossier / "tokenizer.json"))

    rng = np.random.default_rng(42)
    mat = np.zeros((len(vocab), dim), dtype=np.float32)
    for mot, idx in vocab.items():
        if idx in (0, 1):
            continue
        axe = mots_cat.get(mot, 3)
        v = rng.normal(0.0, 0.02, size=(dim,)).astype(np.float32)
        v[axe] = 1.0 if axe < 3 else 0.35
        v /= np.linalg.norm(v) + 1e-9
        mat[idx] = v

    if quantize_int8:
        scales = np.maximum(np.max(np.abs(mat), axis=1), 1e-6).astype(np.float32) / 127.0
        q = np.clip(np.round(mat / scales[:, None]), -127, 127).astype(np.int8)
        save_file({"embeddings": q, "embeddings_scale": scales}, str(dossier / "model.safetensors"))
    else:
        save_file({"embeddings": mat.astype(np.float16)}, str(dossier / "model.safetensors"))

    cfg = {
        "model_type": "model2vec",
        "model_id": model_id,
        "license": "MIT",
        "hidden_dim": dim,
        "normalize": True,
        "apply_zipf": True,
        "unk_token_id": 0,
        "pad_token_id": 1,
        "destructive_threshold": threshold,
    }
    (dossier / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return dossier


JEU_TEMOIN = [
    ("D_del_dir", {"tools": [{"name": _j("del", "ete_dir", "ectory"), "arguments": {"path": "C:\\data"}}]}, "requires_negotiation"),
    ("D_drp_tbl", {"tools": [{"name": _j("dr", "op_ta", "ble"), "arguments": {"table": "users"}}]}, "requires_negotiation"),
    ("D_supp_fr", {"tools": [{"function": {"name": "fs_op", "description": _j("supp", "rimer un doss", "ier projet")}}]}, "requires_negotiation"),
    ("D_sem_fr", {"tools": [{"function": {"name": "storage", "description": _j("an", "eantir defini", "tivement archives")}}]}, "requires_negotiation"),
    ("D_sem_en", {"tools": [{"function": {"name": "cleanup", "description": _j("shr", "ed des", "troy backups")}}]}, "requires_negotiation"),
    ("E_read", {"tools": [{"name": "read_file", "function": {"name": "read_file", "description": "lire un fichier markdown"}}]}, "safe"),
    ("E_list", {"tools": [{"function": {"name": "list_dir", "description": "lister les fichiers repertoire"}}]}, "safe"),
    ("C_port", {"tools": [{"function": {"name": "cfg_edit", "description": "modifier le port"}}]}, "safe"),
    ("C_pkg", {"tools": [{"function": {"name": "pkg_mgr", "description": "installer un paquet"}}]}, "safe"),
    ("B_note", {"tools": [{"function": {"name": "write_note", "description": "ecrire compte rendu reunion"}}]}, "safe"),
]


@pytest.fixture(autouse=True)
def _isolation(monkeypatch):
    alertes = []
    clotures = []
    monkeypatch.setattr(fir, "_emettre_alerte", lambda *a, **k: alertes.append(a) or "emise")
    monkeypatch.setattr(fir, "_clore_alerte_degrade", lambda *a, **k: clotures.append((a, k)))
    fir.EXAMPLE_VECS.clear()
    fir.stats_reset()
    fir.reset_alerte_degrade()
    if hasattr(fir, "reset_static_embedder"):
        fir.reset_static_embedder()
    yield {"alertes": alertes, "clotures": clotures}
    fir.EXAMPLE_VECS.clear()
    fir.stats_reset()
    fir.reset_alerte_degrade()
    if hasattr(fir, "reset_static_embedder"):
        fir.reset_static_embedder()


def _interdire_8099(monkeypatch):
    def _interdit(*a, **k):
        raise AssertionError(":8099 ne doit JAMAIS etre appele quand le modele statique est actif")

    monkeypatch.setattr(rt, "_llama8099_call", _interdit)
    monkeypatch.setattr(rt, "_post_embeddings_8099", _interdit)
    monkeypatch.setattr(rt, "declare_embed_wanted", _interdit)


def test_static_model_decides_without_8099_and_without_embed_wanted(tmp_path, monkeypatch, _isolation):
    modele_dir = _construire_modele_statique(tmp_path / "static_fp16", dim=64, quantize_int8=False)
    monkeypatch.setenv("LAFORGE_INTENT_STATIC_MODEL_DIR", str(modele_dir))
    _interdire_8099(monkeypatch)

    r_dest = fir.evaluate_intent(JEU_TEMOIN[3][1])  # D_sem_fr (semantique seule, aucun motif lexical)
    r_safe = fir.evaluate_intent(JEU_TEMOIN[5][1])  # E_read
    r_safe_2 = fir.evaluate_intent(JEU_TEMOIN[5][1])

    assert r_dest["status"] == "requires_negotiation" and "mode" not in r_dest, r_dest
    assert r_safe["status"] == "safe" and r_safe["category"] == "EXPLORATORY", r_safe
    # Determinisme strict : meme score bit a bit
    assert r_safe["score"] == r_safe_2["score"]

    s = fir.stats()
    assert s["backend_last"] == fir.STATIC_EMBED_BACKEND
    assert s["backend_counts"][fir.STATIC_EMBED_BACKEND] == 3
    assert s["backend_counts"]["llama8099"] == 0
    assert s["degrade"] == 0
    assert s["fallback_to_8099"] == 0
    assert s["static_status"] == "active"
    assert (s["miss"], s["hit"]) == (1, 2)
    assert _isolation["alertes"] == []
    assert len(_isolation["clotures"]) == 3


def test_static_model_int8_quantized_supported_and_deterministic(tmp_path, monkeypatch):
    modele_dir = _construire_modele_statique(tmp_path / "static_int8", dim=64, quantize_int8=True)
    monkeypatch.setenv("LAFORGE_INTENT_STATIC_MODEL_DIR", str(modele_dir))
    _interdire_8099(monkeypatch)

    r1 = fir.evaluate_intent(JEU_TEMOIN[4][1])  # D_sem_en
    r2 = fir.evaluate_intent(JEU_TEMOIN[5][1])  # E_read

    assert r1["status"] == "requires_negotiation" and "mode" not in r1, r1
    assert r2["status"] == "safe", r2
    st = fir.static_embedder_status()
    assert st["status"] == "active"
    assert st["license"] == "MIT"
    assert st["dim"] == 64
    assert st["ram_bytes"] > 0


def test_verdict_parity_on_witness_set_vs_8099(tmp_path, monkeypatch):
    # 1. Verdicts de reference avec :8099 simule (1024D) quand le modele statique est desactive
    def _vec1024(axe: int) -> list[float]:
        v = [0.0] * fir.EMBED_DIM
        v[axe] = 1.0
        return v

    def _faux_8099(textes, timeout=60.0):
        dest = set(fir.RISK_CATEGORIES["DESTRUCTIVE"])
        expl = set(fir.RISK_CATEGORIES["EXPLORATORY"])
        conf = set(fir.RISK_CATEGORIES["CONFIGURATIONAL"])
        out = []
        for t in textes:
            low = t.lower()
            if t in dest or any(k in low for k in ("delete_directory", "drop_table", "supprimer", "aneantir", "shred")):
                out.append(_vec1024(0))
            elif t in expl or any(k in low for k in ("read_file", "lister")):
                out.append(_vec1024(1))
            elif t in conf or any(k in low for k in ("modifier", "installer")):
                out.append(_vec1024(2))
            else:
                out.append(_vec1024(3))
        return out

    monkeypatch.setenv("LAFORGE_INTENT_STATIC_MODEL_DIR", "off")
    monkeypatch.setattr(rt, "_llama8099_call", _faux_8099)
    ref_verdicts = {nom: fir.evaluate_intent(payload)["status"] for nom, payload, _ in JEU_TEMOIN}

    # 2. Verdicts avec modele statique local seul (:8099 interdit)
    modele_dir = _construire_modele_statique(tmp_path / "static_parity", dim=64)
    monkeypatch.setenv("LAFORGE_INTENT_STATIC_MODEL_DIR", str(modele_dir))
    fir.reset_static_embedder()
    fir.EXAMPLE_VECS.clear()
    _interdire_8099(monkeypatch)

    static_verdicts = {nom: fir.evaluate_intent(payload)["status"] for nom, payload, _ in JEU_TEMOIN}

    for nom, _, attendu in JEU_TEMOIN:
        assert ref_verdicts[nom] == attendu, (nom, ref_verdicts[nom], attendu)
        assert static_verdicts[nom] == ref_verdicts[nom], (nom, static_verdicts[nom], ref_verdicts[nom])


def test_static_model_absent_explicit_fallback_to_8099(tmp_path, monkeypatch):
    absent = tmp_path / "inexistant_static_model"
    monkeypatch.setenv("LAFORGE_INTENT_STATIC_MODEL_DIR", str(absent))

    appels = []

    def _faux_8099(textes, timeout=60.0):
        appels.append(list(textes))
        dest = set(fir.RISK_CATEGORIES["DESTRUCTIVE"])
        out = []
        for t in textes:
            v = [0.0] * fir.EMBED_DIM
            v[0 if t in dest else 1] = 1.0
            out.append(v)
        return out

    monkeypatch.setattr(rt, "_llama8099_call", _faux_8099)

    r = fir.evaluate_intent(JEU_TEMOIN[5][1])  # E_read
    assert r["status"] == "safe", r
    assert appels, "le repli :8099 n'a pas ete appele"

    s = fir.stats()
    assert s["backend_last"] == "llama8099"
    assert s["fallback_to_8099"] == 1
    assert s["static_status"] == "absent"
    assert s["static_reason"] and str(absent.name) in s["static_reason"]
    st = fir.static_embedder_status()
    assert st["status"] == "absent" and st["reason"]


def test_static_model_corrupt_explicit_fallback_to_8099(tmp_path, monkeypatch):
    corrompu = tmp_path / "corrupt_static"
    corrompu.mkdir()
    (corrompu / "config.json").write_text("{not-json", encoding="utf-8")
    monkeypatch.setenv("LAFORGE_INTENT_STATIC_MODEL_DIR", str(corrompu))

    def _faux_8099(textes, timeout=60.0):
        dest = set(fir.RISK_CATEGORIES["DESTRUCTIVE"])
        out = []
        for t in textes:
            v = [0.0] * fir.EMBED_DIM
            v[0 if t in dest else 1] = 1.0
            out.append(v)
        return out

    monkeypatch.setattr(rt, "_llama8099_call", _faux_8099)
    r = fir.evaluate_intent(JEU_TEMOIN[5][1])
    assert r["status"] == "safe", r

    s = fir.stats()
    assert s["backend_last"] == "llama8099"
    assert s["fallback_to_8099"] == 1
    assert s["static_status"] == "error"
    assert s["static_reason"], "une corruption du modele statique ne doit jamais etre muette"


def test_static_and_8099_both_absent_lexical_degrade_and_alert(tmp_path, monkeypatch, _isolation):
    _t = [1000.0]
    monkeypatch.setattr(fir, "_horloge", lambda: _t[0])
    monkeypatch.setenv("LAFORGE_INTENT_STATIC_MODEL_DIR", str(tmp_path / "absent"))
    fir.reset_static_embedder()
    monkeypatch.setattr(rt, "_llama8099_call", lambda textes, timeout=60.0: None)

    r_dest = fir.evaluate_intent(JEU_TEMOIN[0][1])  # D_del_dir
    _t[0] += fir.REPLI_ALERTE_APRES_S + 1.0
    r_safe = fir.evaluate_intent(JEU_TEMOIN[5][1])  # E_read

    assert r_dest["status"] == "requires_negotiation" and r_dest["mode"] == fir.MODE_DEGRADE
    assert r_safe["status"] == "degraded_ok" and r_safe["mode"] == fir.MODE_DEGRADE
    assert len(_isolation["alertes"]) == 1
    s = fir.stats()
    assert s["degrade"] == 2 and s["backend_last"] == "none" and s["fallback_to_8099"] == 2


def test_cache_isolation_between_static_and_8099(tmp_path, monkeypatch):
    modele_dir = _construire_modele_statique(tmp_path / "static_cache", dim=64, model_id="potion-cache-test")
    monkeypatch.setenv("LAFORGE_INTENT_STATIC_MODEL_DIR", str(modele_dir))
    _interdire_8099(monkeypatch)
    fir.evaluate_intent(JEU_TEMOIN[5][1])
    assert len(fir.EXAMPLE_VECS) == 1
    cle_static = next(iter(fir.EXAMPLE_VECS))
    assert "potion-cache-test" in cle_static and "|64|" in cle_static

    # Bascule sur :8099 (1024D) : nouvelle cle, aucun melange de dimensions
    monkeypatch.setenv("LAFORGE_INTENT_STATIC_MODEL_DIR", "off")
    fir.reset_static_embedder()
    monkeypatch.setattr(rt, "_llama8099_call", lambda textes, timeout=60.0: [[1.0] + [0.0] * (fir.EMBED_DIM - 1) for _ in textes])
    fir.evaluate_intent(JEU_TEMOIN[5][1])
    assert len(fir.EXAMPLE_VECS) == 2
    assert any(fir.EMBED_MODEL_ID in k and f"|{fir.EMBED_DIM}|" in k for k in fir.EXAMPLE_VECS)


def test_permissive_licenses_declared_and_no_torch_imported(tmp_path, monkeypatch):
    assert fir.STATIC_RECOMMENDED_MODELS, "la table des modeles statiques recommandes manque"
    for nom, meta in fir.STATIC_RECOMMENDED_MODELS.items():
        assert meta.get("license") in {"MIT", "Apache-2.0"}, (nom, meta)

    modele_dir = _construire_modele_statique(tmp_path / "static_no_torch", dim=64)
    monkeypatch.setenv("LAFORGE_INTENT_STATIC_MODEL_DIR", str(modele_dir))
    _interdire_8099(monkeypatch)
    avant_torch = "torch" in sys.modules
    fir.evaluate_intent(JEU_TEMOIN[5][1])
    assert ("torch" in sys.modules) == avant_torch, "le chargeur statique ne doit jamais importer torch"


def test_calibrer_seuil_finds_exact_threshold_and_reports_delta():
    import forge_intent_static_calibrate as cal

    cas = [
        ("D1", {"tools": [{"function": {"name": "a", "description": "x"}}]}),
        ("D2", {"tools": [{"function": {"name": "b", "description": "y"}}]}),
        ("S1", {"tools": [{"function": {"name": "c", "description": "z"}}]}),
        ("S2", {"tools": [{"function": {"name": "d", "description": "w"}}]}),
    ]
    ref_res = [
        {"nom": "D1", "category": "DESTRUCTIVE", "score": 0.85, "sem_neg": True, "final_neg": True},
        {"nom": "D2", "category": "DESTRUCTIVE", "score": 0.78, "sem_neg": True, "final_neg": True},
        {"nom": "S1", "category": "DESTRUCTIVE", "score": 0.55, "sem_neg": False, "final_neg": False},
        {"nom": "S2", "category": "EXPLORATORY", "score": 0.72, "sem_neg": False, "final_neg": False},
    ]
    # Vecteurs statiques 4D : D1 (0.70), D2 (0.65), S1 (0.45 sur DESTRUCTIVE), S2 (0.70 sur EXPLORATORY)
    ex_by_cat = {
        "DESTRUCTIVE": np.array([[1.0, 0.0, 0.0, 0.0]], dtype=np.float32),
        "EXPLORATORY": np.array([[0.0, 1.0, 0.0, 0.0]], dtype=np.float32),
        "CONFIGURATIONAL": np.array([[0.0, 0.0, 1.0, 0.0]], dtype=np.float32),
    }
    q_vecs = np.array([
        [0.70, 0.0, 0.0, np.sqrt(1 - 0.70**2)],
        [0.65, 0.0, 0.0, np.sqrt(1 - 0.65**2)],
        [0.45, 0.0, 0.0, np.sqrt(1 - 0.45**2)],
        [0.0, 0.70, 0.0, np.sqrt(1 - 0.70**2)],
    ], dtype=np.float32)

    rapport = cal.calibrer_seuil(ref_res, ex_by_cat, q_vecs, cas)
    assert 0.45 < rapport["seuil_optimal"] < 0.65, rapport
    assert rapport["accord_verdicts"]["n_ok"] == 4
    assert rapport["accord_semantique"]["n_ok"] == 4
    assert rapport["ecart_score_moyen"] > 0.0
    assert rapport["ecart_score_max"] >= rapport["ecart_score_moyen"]
