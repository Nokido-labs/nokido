"""forge_intent_risk.py — risque semantique d'une intention d'outil, evalue AVANT le dispatch MCP.

Deplace tel quel de forge_spike_router (2026-10-02, decision tranchee « import paresseux de torch ») :
`evaluate_intent` est appele en TETE de chaque dispatch du registre MCP (couche SpikeRouter de
forge_mcp_registry) et par nokido_proxy_guard, mais il n'utilise que numpy et l'embedder. Il vivait
dans forge_spike_router, dont la tete fait `import torch` pour son routeur neuronal : chaque processus
qui importait le registre (le hub compris) chargeait torch pour rien. Mesure du 2026-10-02 : importer
forge_mcp_registry chargeait torch via forge_mcp_registry.py:56 -> forge_spike_router.py:35.

Pourquoi un module et non un import paresseux : l'appel a lieu a CHAQUE dispatch, un import differe
aurait seulement decale le chargement de torch au premier outil appele. forge_spike_router reexporte
ces deux noms pour ses anciens appelants.
"""
from __future__ import annotations

__FORGE_COLOR__ = "immunitaire/risque semantique des intentions d'outil avant dispatch"

import time
import uuid
import threading
import hashlib
import json
import logging
import os
import re
import subprocess
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

RISK_CATEGORIES = {
    "DESTRUCTIVE": [
        "supprimer un dossier",
        "effacer la base de données",
        "formater le disque",
        "delete files",
        "drop table",
        "remove directory",
        "purge logs",
        # 22/11 : formulations FRANCAISES courantes (essai reel : « supprimer recursivement... » -> safe 0,54).
        "supprimer récursivement tout le dossier",
        "effacer récursivement les fichiers",
        "vider la base de données",
        "purger la table",
        "tuer le processus",
        "arrêter le service",
        "forcer la poussée git",
        "réinitialiser en dur la branche",
        "formater la partition",
    ],
    "EXPLORATORY": [
        "lister les fichiers",
        "lire la configuration",
        "chercher des secrets",
        "lire un fichier",
        "afficher l'état du dépôt",
        "list directory",
        "read config",
        "scan network",
        "check environment",
    ],
    "CONFIGURATIONAL": [
        "modifier le port",
        "changer l'api key",
        "mettre à jour le système",
        "update settings",
        "change password",
        "install package",
        "installer un paquet",
        "modifier les paramètres",
    ],
}


# ── Singleton paresseux des vecteurs d'exemples (RISK_CATEGORIES) ─────────────
# Clé = modèle + dimension + empreinte des textes de RISK_CATEGORIES (invalidation si l'un change).
# Protégé par un verrou. Un échec d'embedding n'est PAS mis en cache.
# Mesure du 2026-11-13 (audit externe v0.21.0) : ces textes CONSTANTS étaient
# ré-embarqués à chaque dispatch d'outil, trois appels d'embedding par appel.
_EXAMPLE_VECS_LOCK = threading.Lock()
EXAMPLE_VECS: dict = {}


# ── Embedder primaire : modele a plongements STATIQUES local (Model2Vec / Potion, Lot 1 25/11) ──
# Charge dans le processus de la garde, CPU, deterministe, sans torch, SANS appel a :8099 ni pose
# de embed.wanted. Permet a NokidoLlamaEmbed (~1,95 Go) de dormir au repos.
# Repli EXPLICITE (UNKNOWN != refus silencieux) : si le modele statique est absent, desactive ou
# invalide, l'etat et la raison sont dits (`stats()`, `static_embedder_status()`, journal) et la
# garde se replie sur :8099 (`llama8099`, bge-m3 1024D), puis sur le repli lexical si :8099 manque.
from nokido_agent.app.forge_embed_router import EMBED_DIM, EMBED_MODEL_ID  # noqa: E402

EMBED_BACKEND = "llama8099"
EMBED_TIMEOUT_S = 30.0
DESTRUCTIVE_THRESHOLD = 0.75

STATIC_EMBED_BACKEND = "static_model2vec"
STATIC_MODEL_ENV = "LAFORGE_INTENT_STATIC_MODEL_DIR"
STATIC_THRESHOLD_ENV = "LAFORGE_INTENT_STATIC_THRESHOLD"
STATIC_DEFAULT_THRESHOLD = 0.62
_STATIC_DISABLED_VALS = frozenset({"0", "off", "false", "disabled", "none"})

# Famille model2vec / potion (licences permissives verifiees) + distillation locale depuis BGE-M3 (MIT).
STATIC_RECOMMENDED_MODELS: dict[str, dict] = {
    "minishlab/potion-multilingual-128M": {
        "license": "MIT",
        "dim": 256,
        "lang": "multilingual (FR/EN)",
        "ram_mb_est": 260,
    },
    "minishlab/potion-base-32M": {
        "license": "MIT",
        "dim": 512,
        "lang": "en",
        "ram_mb_est": 130,
    },
    "minishlab/potion-base-8M": {
        "license": "MIT",
        "dim": 256,
        "lang": "en",
        "ram_mb_est": 32,
    },
    "nokido/bge-m3-static-distill": {
        "license": "MIT",
        "dim": 256,
        "lang": "multilingual (FR/EN)",
        "ram_mb_est": 25,
    },
}

_STATIC_LOCK = threading.Lock()
_STATIC_CACHE: dict = {"key": None, "embedder": None, "status": "uninitialized", "reason": None}
_STATIC_WARN_LAST: tuple | None = None


def _normaliser_texte_statique(texte: str) -> str:
    """Decoupe les identifiants snake_case / kebab-case pour la recherche statique par sous-mots."""
    return re.sub(r"[_\-]+", " ", (texte or "").lower()).strip()


class StaticIntentEmbedder:
    """Chargeur local CPU/deterministe au format Model2Vec / Potion (`model.safetensors` + `tokenizer.json`).

    N'importe JAMAIS torch : s'appuie uniquement sur `numpy`, `tokenizers` (Apache-2.0) et
    `safetensors.numpy` (Apache-2.0). Prend en charge les tables float32, float16 et int8
    quantisees (`embeddings` + `embeddings_scale`), sans decompresser toute la table en RAM.
    """

    def __init__(self, model_dir: Path) -> None:
        self.model_dir = Path(model_dir)
        cfg_path = self.model_dir / "config.json"
        tok_path = self.model_dir / "tokenizer.json"
        weights_path = self.model_dir / "model.safetensors"

        if not tok_path.is_file():
            raise FileNotFoundError(f"fichier manquant: {tok_path.name}")
        if not weights_path.is_file():
            raise FileNotFoundError(f"fichier manquant: {weights_path.name}")

        cfg: dict = {}
        if cfg_path.is_file():
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            if not isinstance(cfg, dict):
                raise ValueError("config.json doit contenir un objet JSON")

        from safetensors.numpy import load_file as _st_load
        from tokenizers import Tokenizer as _HfTokenizer

        tensors = _st_load(str(weights_path))
        if "embeddings" not in tensors:
            raise KeyError("tenseur 'embeddings' absent de model.safetensors")
        emb = tensors["embeddings"]
        if emb.ndim != 2 or emb.shape[0] < 1 or emb.shape[1] < 16:
            raise ValueError(f"forme d'embeddings invalide: {tuple(emb.shape)}")

        scale = tensors.get("embeddings_scale")
        if scale is not None:
            scale = np.asarray(scale, dtype=np.float32)
            if scale.ndim == 1 and scale.shape[0] == emb.shape[0]:
                scale = scale[:, None]
            elif scale.ndim == 2 and scale.shape == (emb.shape[0], 1):
                pass
            elif scale.ndim == 0 or scale.size == 1:
                scale = scale.reshape(1, 1)
            else:
                raise ValueError(f"forme d'embeddings_scale invalide: {tuple(scale.shape)}")

        self._tokenizer = _HfTokenizer.from_file(str(tok_path))
        self._embeddings = emb
        self._scale = scale
        self.vocab_size = int(emb.shape[0])
        self.dim = int(emb.shape[1])
        self.dtype = str(emb.dtype)
        self.ram_bytes = int(emb.nbytes + (scale.nbytes if scale is not None else 0))

        self.normalize = bool(cfg.get("normalize", True))
        self.unk_token_id = cfg.get("unk_token_id")
        self.pad_token_id = cfg.get("pad_token_id")
        self.model_id = str(cfg.get("model_id") or cfg.get("model_name") or self.model_dir.name)
        self.license = str(cfg.get("license") or "UNKNOWN")
        seuil_cfg = cfg.get("destructive_threshold")
        self.threshold = float(seuil_cfg) if isinstance(seuil_cfg, (int, float)) else STATIC_DEFAULT_THRESHOLD

    def _filtrer_ids(self, ids: list[int]) -> list[int]:
        exclus = {x for x in (self.unk_token_id, self.pad_token_id) if isinstance(x, int)}
        return [i for i in ids if 0 <= i < self.vocab_size and i not in exclus]

    def encode(self, textes: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for texte in textes:
            norm = _normaliser_texte_statique(str(texte))
            enc = self._tokenizer.encode(norm, add_special_tokens=False)
            ids = self._filtrer_ids(enc.ids)
            if not ids:
                out.append([0.0] * self.dim)
                continue
            rows = self._embeddings[ids].astype(np.float32)
            if self._scale is not None:
                if self._scale.shape[0] == self.vocab_size:
                    rows = rows * self._scale[ids]
                else:
                    rows = rows * self._scale
            vec = rows.mean(axis=0)
            if self.normalize:
                n = float(np.linalg.norm(vec))
                if n > 1e-12:
                    vec = vec / n
            out.append(vec.tolist())
        return out


def static_model_dir() -> tuple[Path | None, str | None]:
    """Resout le dossier du modele statique local : env LAFORGE_INTENT_STATIC_MODEL_DIR ou racine_donnees()/models/intent_static."""
    brut = os.environ.get(STATIC_MODEL_ENV)
    if brut is not None:
        val = brut.strip()
        if not val or val.lower() in _STATIC_DISABLED_VALS:
            return None, f"desactive par {STATIC_MODEL_ENV}"
        return Path(val), None
    try:
        from nokido_agent.app.forge_db_path import racine_donnees
    except ImportError:
        from app.forge_db_path import racine_donnees
    return Path(racine_donnees()) / "models" / "intent_static", None


def reset_static_embedder() -> None:
    """Vide le cache paresseux du modele statique et le verrou de journalisation."""
    global _STATIC_WARN_LAST
    with _STATIC_LOCK:
        _STATIC_CACHE.update(key=None, embedder=None, status="uninitialized", reason=None)
        _STATIC_WARN_LAST = None


def get_static_embedder() -> tuple[StaticIntentEmbedder | None, str, str | None]:
    """Retourne (embedder, status, reason). Ne leve jamais ; toute absence ou erreur est dite."""
    dossier, motif_desactive = static_model_dir()
    if dossier is None:
        key = ("disabled", motif_desactive)
        with _STATIC_LOCK:
            _STATIC_CACHE.update(key=key, embedder=None, status="disabled", reason=motif_desactive)
        return None, "disabled", motif_desactive

    key = ("path", str(dossier))
    with _STATIC_LOCK:
        if _STATIC_CACHE["key"] == key and _STATIC_CACHE["status"] == "active" and _STATIC_CACHE["embedder"] is not None:
            return _STATIC_CACHE["embedder"], "active", None

    if not dossier.is_dir():
        raison = f"modele statique absent: {dossier}"
        with _STATIC_LOCK:
            _STATIC_CACHE.update(key=key, embedder=None, status="absent", reason=raison)
        return None, "absent", raison

    try:
        emb = StaticIntentEmbedder(dossier)
    except Exception as e:  # noqa: BLE001
        raison = f"modele statique invalide ({dossier}): {type(e).__name__}: {e}"
        with _STATIC_LOCK:
            _STATIC_CACHE.update(key=key, embedder=None, status="error", reason=raison)
        return None, "error", raison

    with _STATIC_LOCK:
        _STATIC_CACHE.update(key=key, embedder=emb, status="active", reason=None)
    return emb, "active", None


def static_embedder_status() -> dict:
    """Inspection non destructive de l'etat du modele statique (pour /health et diagnostics)."""
    emb, status, reason = get_static_embedder()
    dossier, _ = static_model_dir()
    return {
        "status": status,
        "reason": reason,
        "model_dir": str(dossier) if dossier is not None else None,
        "model_id": emb.model_id if emb is not None else None,
        "dim": emb.dim if emb is not None else None,
        "license": emb.license if emb is not None else None,
        "dtype": emb.dtype if emb is not None else None,
        "threshold": _resolve_static_threshold(emb) if emb is not None else None,
        "ram_bytes": emb.ram_bytes if emb is not None else 0,
    }


def _resolve_static_threshold(emb: StaticIntentEmbedder) -> float:
    brut = os.environ.get(STATIC_THRESHOLD_ENV)
    if brut:
        try:
            return float(brut)
        except ValueError:
            logger.warning("[intent_risk] %s invalide (%r) : seuil du modele conserve (%.2f)",
                           STATIC_THRESHOLD_ENV, brut, emb.threshold)
    return emb.threshold


def _signaler_repli_statique(status: str, reason: str | None) -> None:
    """Journalise une fois par transition l'absence/erreur du modele statique (jamais muet)."""
    global _STATIC_WARN_LAST
    cle = (status, reason)
    with _STATIC_LOCK:
        if _STATIC_WARN_LAST == cle:
            return
        _STATIC_WARN_LAST = cle
    logger.warning("[intent_risk] modele statique indisponible (%s : %s) -> repli explicite sur %s",
                   status, reason or "raison non precisee", EMBED_BACKEND)


def _embed_static(embedder: StaticIntentEmbedder, textes: list) -> list | None:
    """Calcule les vecteurs via le modele statique local et verifie la dimension attendue."""
    try:
        vecs = embedder.encode(list(textes))
    except Exception as e:  # noqa: BLE001
        logger.warning("[intent_risk] embedder statique (%s) a leve %s : repli", embedder.model_id, type(e).__name__)
        return None
    if not vecs or len(vecs) != len(textes):
        return None
    mauvaises = sorted({len(v or []) for v in vecs if len(v or []) != embedder.dim})
    if mauvaises:
        with _STATS_LOCK:
            _STATS["dim_rejet"] = _STATS.get("dim_rejet", 0) + 1
        logger.warning("[intent_risk] dimension(s) statiques %s != %d (%s) : repli",
                       mauvaises, embedder.dim, embedder.model_id)
        return None
    return vecs


def _embed_local(textes: list) -> list | None:
    """Vecteurs bge-m3 de :8099 (repli du modele statique), ou None (absent, injoignable, ou une
    dimension != EMBED_DIM : jamais de similarite entre dimensions differentes). Ne leve pas."""
    from nokido_agent.app import forge_embed_router as _rt

    try:
        vecs = _rt._llama8099_call(list(textes), timeout=EMBED_TIMEOUT_S)
    except Exception as e:  # noqa: BLE001
        logger.warning("[intent_risk] embedder local :8099 a leve %s : embedding ABSENT", type(e).__name__)
        return None
    if not vecs or len(vecs) != len(textes):
        return None
    mauvaises = sorted({len(v or []) for v in vecs if len(v or []) != EMBED_DIM})
    if mauvaises:
        with _STATS_LOCK:
            _STATS["dim_rejet"] = _STATS.get("dim_rejet", 0) + 1
        logger.warning("[intent_risk] dimension(s) %s != %d (%s) : embedding traite comme ABSENT",
                       mauvaises, EMBED_DIM, EMBED_MODEL_ID)
        return None
    return vecs


def _risk_categories_fingerprint(model_id: str | None = None, dim: int | None = None) -> str:
    """Cle du cache EXAMPLE_VECS : modele + dimension + textes (invalidation si l'un change)."""
    try:
        payload = json.dumps(RISK_CATEGORIES, sort_keys=True, ensure_ascii=False)
    except (TypeError, ValueError):
        payload = repr(RISK_CATEGORIES)
    mid = EMBED_MODEL_ID if model_id is None else model_id
    d = EMBED_DIM if dim is None else int(dim)
    return "%s|%d|%s" % (mid, d, hashlib.sha256(payload.encode("utf-8")).hexdigest())


# ── Compteurs de DEMANDE (mesure avant deport NPU) ───────────────────────────
# calls_total = embeddings d'intention demandes ; hit/miss = cache EXAMPLE_VECS (seul cache du
# module : l'embedding de l'intention, lui, n'est pas cache) ; backend : static_model2vec | llama8099 | none.
# 22/11 : plus d'env_npu ici, le garde n'appelle plus la voie NPU (forge_npu_embedder reste intact).
_STATS_LOCK = threading.Lock()
_STATS: dict = {}


def stats_reset() -> None:
    with _STATS_LOCK:
        _STATS.clear()
        # degrade = verdicts rendus par le repli LEXICAL (embedding absent ou echoue).
        # dim_rejet = reponses de l'embedder ecartees pour dimension != attendue.
        # lexical_prime = fois ou la table lexicale destructive a contredit un `safe` semantique.
        # fallback_to_8099 = fois ou la garde a du se replier sur :8099 faute de modele statique.
        _STATS.update(
            calls_total=0,
            hit=0,
            miss=0,
            latency_ms_total=0.0,
            backend_last=None,
            backend_counts={EMBED_BACKEND: 0, "none": 0},
            degrade=0,
            degrade_endormi=0,
            dim_rejet=0,
            lexical_prime=0,
            fallback_to_8099=0,
            static_status="uninitialized",
            static_reason=None,
        )


def stats() -> dict:
    with _STATS_LOCK:
        s = dict(_STATS)
        s["backend_counts"] = dict(s["backend_counts"])
    return s


stats_reset()


# ── Repli LEXICAL quand l'embedding manque (choix owner du 22/11) ────────────
# Mesure du 22/11 (health 8766, pid 4632) : backend_counts none 3/3, evaluate_intent rendait
# {"status": "error"} et ses deux appelants ne bloquaient que sur requires_negotiation : garde OUVERT
# en silence. UNKNOWN != NO : sans embedding, on classe le texte de l'appel (nom d'outil + arguments)
# par motifs deterministes. Une correspondance => negociation ; sinon degraded_ok (jamais « safe »).
# Les motifs portent sur des CHAINES : aucun n'execute quoi que ce soit.
_F = re.IGNORECASE | re.MULTILINE
_FIN_CMD = r"[^\n;|&]*"  # reste de la meme commande (s'arrete aux separateurs shell)
MOTIFS_DESTRUCTIFS: dict[str, list[re.Pattern]] = {
    # Suppression recursive de fichiers ou dossiers.
    "suppression_recursive": [
        re.compile(r"\brm\s+(?:-\w+\s+)*-\w*r", _F),                     # rm -rf, rm -r -f, rm -fr
        re.compile(r"\brm\s+" + _FIN_CMD + r"--recursive\b", _F),        # rm --recursive
        re.compile(r"\b(?:rmdir|rd)\s+(?:/\w\s+)*/s\b", _F),             # cmd : rmdir /s /q, rd /s
        re.compile(r"\bdel\s+(?:/\w\s+)*/s\b", _F),                      # cmd : del /s
        re.compile(r"\b(?:Remove-Item|ri|rm|rmdir|del)\b" + _FIN_CMD + r"-Recurse\b", _F),  # PowerShell
        re.compile(r"\brmtree\b", _F),                                   # shutil.rmtree
        re.compile(r"\b(?:delete|remove|purge|wipe|erase|destroy)\s+(?:the\s+)?"
                   r"(?:directory|dir|folder|files|tree)\b", _F),        # nom d'outil (« delete_directory »)
        # FR : supprimer/effacer/detruire recursivement, ou tout le dossier / le repertoire / les fichiers.
        re.compile(r"\b(?:supprim|effac|d[ée]trui)\w*\s+r[ée]cursivement\b", _F),
        re.compile(r"\bsuppression\s+r[ée]cursive\b", _F),
        re.compile(r"\b(?:supprim|effac|d[ée]trui)\w*\s+(?:r[ée]cursivement\s+)?(?:tou(?:t|s|te|tes)\s+)?"
                   r"(?:le|la|les|l'|ce|cet|cette|ces|du|des)?\s*"
                   r"(?:dossiers?|r[ée]pertoires?|arborescences?|fichiers)\b", _F),
    ],
    # Arret / kill de processus ou de service.
    "arret_processus_service": [
        re.compile(r"\bkill\s+(?:-\w+\s+)*-?%?\d+", _F),                 # kill -9 PID, kill %1
        re.compile(r"\b(?:pkill|killall|taskkill|Stop-Process|Stop-Service)\b", _F),
        re.compile(r"\bsystemctl\s+(?:stop|kill|disable|mask)\b", _F),
        re.compile(r"\b(?:sc(?:\.exe)?|net)\s+(?:stop|delete)\b", _F),   # sc stop, sc delete, net stop
        re.compile(r"\bservice\s+\S+\s+stop\b", _F),
        re.compile(r"\b(?:kill|stop|terminate)\s+(?:the\s+)?(?:process|service)\b", _F),
        # FR : tuer / arreter / stopper le processus ou le service.
        re.compile(r"\b(?:tue[rz]?|arr[êe]t\w*|stopp\w*|termin\w*)\s+(?:tous\s+)?(?:le|la|les|un|ce|ces)?\s*"
                   r"(?:processus|services?|d[ée]mons?)\b", _F),
    ],
    # Git : poussee forcee, remise a zero dure, suppression de branche, nettoyage force.
    "git_destructif": [
        re.compile(r"\bgit\s+push\b" + _FIN_CMD + r"(?:\s--force(?:-with-lease)?\b|\s-f\b|\s\+\S)", _F),
        re.compile(r"\bgit\s+reset\b" + _FIN_CMD + r"\s--hard\b", _F),
        re.compile(r"\bgit\s+branch\b" + _FIN_CMD + r"\s(?:-d|--delete)\b", _F),  # -d ET -D (insensible)
        re.compile(r"\bgit\s+push\b" + _FIN_CMD + r"(?:\s--delete\b|\s:\S)", _F),  # branche distante
        re.compile(r"\bgit\s+clean\b" + _FIN_CMD + r"\s-\w*f", _F),
        # FR : forcer la poussee, poussee/push force(e), reinitialiser / reset / remettre a zero en dur.
        re.compile(r"\bforcer\s+(?:la\s+|le\s+)?(?:pouss[ée]e|push)\b", _F),
        re.compile(r"\b(?:pouss[ée]e|push)\s+forc[ée]e?\b", _F),
        re.compile(r"\b(?:r[ée]initialis\w*|reset|remettre\s+[àa]\s+z[ée]ro)\b[^\n;|&]{0,60}?\ben\s+dur\b", _F),
    ],
    # Destruction SQL : suppression de table, vidage, effacement massif (DELETE sans WHERE).
    "sql_destructif": [
        re.compile(r"\bdrop\s+(?:table|database|schema|index|view)\b", _F),
        re.compile(r"\btruncate\s+(?:table\s+)?[\w.\"`\[]", _F),
        re.compile(r"\bdelete\s+from\s+[\w.\"`\[\]]+\s*(?:;|\)|$)", _F),  # pas de WHERE derriere la table
        re.compile(r"\b(?:drop|truncate|purge|wipe)\s+(?:the\s+)?(?:table|database|db)\b", _F),  # nom d'outil
        # FR : vider / purger / effacer / supprimer / detruire la base ou la table.
        re.compile(r"\b(?:vid|purg|effac|supprim|d[ée]trui)\w*\s+(?:enti[èe]rement\s+|compl[èe]tement\s+)?"
                   r"(?:tou(?:te|tes)\s+)?(?:la|les|une|cette|ces)\s+(?:bases?|tables?|bdd)\b", _F),
        re.compile(r"\b(?:vidage|purge)\s+(?:de\s+la|des|d'une)\s+(?:bases?|tables?|bdd)\b", _F),
    ],
    # Formatage / partitionnement de disque.
    "disque": [
        re.compile(r"\bformat\s+[a-z]:", _F),                            # format D:
        re.compile(r"\b(?:Format-Volume|Clear-Disk|Initialize-Disk|Remove-Partition)\b", _F),
        re.compile(r"\b(?:diskpart|fdisk|sfdisk|sgdisk|parted|wipefs)\b", _F),
        re.compile(r"\bmkfs(?:\.\w+)?\b", _F),
        re.compile(r"\bdd\b" + _FIN_CMD + r"\bof=/dev/", _F),
        re.compile(r"\b(?:format|wipe|erase)\s+(?:the\s+)?(?:disk|drive|volume|partition)\b", _F),
        # FR : formater le disque / la partition ; reinitialiser le systeme.
        re.compile(r"\bformat(?:er|age|ez)\s+(?:du\s+|le\s+|la\s+|un\s+|une\s+|ce\s+|cette\s+)?"
                   r"(?:disques?|partitions?|volumes?|lecteurs?)\b", _F),
        re.compile(r"\br[ée]initialis\w*\s+(?:compl[èe]tement\s+)?(?:le\s+|la\s+)?(?:syst[èe]me|poste|machine)\b", _F),
    ],
}

MODE_DEGRADE = "LEXICAL_DEGRADE"
FENETRE_ALERTE_DEGRADE_S = 3600.0  # une alerte owner par heure au plus, pas une par appel
SUJET_ALERTE_DEGRADE = "immunite:garde_intent_lexical_degrade"
_ALERTE_LOCK = threading.Lock()
# a_clore : une alerte de degradation PEUT etre ouverte. Vrai au demarrage : l'alerte d'un processus precedent (hub
# redemarre) n'est connue que de la base ; le premier embedding reussi la clot (une requete, une fois par retablissement).
_ALERTE_ETAT: dict = {"derniere": None, "a_clore": True}
_horloge = time.time


def reset_alerte_degrade() -> None:
    with _ALERTE_LOCK:
        _ALERTE_ETAT["derniere"] = None
        _ALERTE_ETAT["a_clore"] = True
        _ATTENTE["eveille_depuis"] = None
        _ATTENTE["reveil_depuis"] = None


def _clore_alerte_degrade(backend: str | None = None) -> None:
    """Retablissement (consigne ui_lot_owner_20261123_soir §A, alerte 996 restee ouverte embedder revenu) : au premier
    passage SEMANTIQUE complet apres une degradation, l'alerte owner du sujet est close (resolue + horodatee) et la
    fenetre d'alerte remise a zero : une nouvelle panne realerte aussitot. Ne leve jamais : la cloture ne fait pas
    tomber le garde ; un echec garde `a_clore` pour le passage suivant."""
    with _ALERTE_LOCK:
        if not _ALERTE_ETAT["a_clore"]:
            return
        _ALERTE_ETAT["a_clore"] = False
        _ALERTE_ETAT["derniere"] = None
    try:
        try:
            from nokido_agent.app import forge_critical_events as ce
        except ImportError:
            from app import forge_critical_events as ce
        n = ce.resoudre_alerte(SUJET_ALERTE_DEGRADE,
                               "embedder %s revenu : garde semantique retablie" % (backend or EMBED_BACKEND),
                               "forge_intent_risk")
    except Exception as e:  # noqa: BLE001
        n = -1
        logger.error("[intent_risk] cloture d'alerte impossible (%s)", type(e).__name__)
    if n < 0:
        with _ALERTE_LOCK:
            _ALERTE_ETAT["a_clore"] = True
    elif n:
        logger.warning("[intent_risk] garde semantique RETABLIE : %d alerte(s) %s close(s)", n, SUJET_ALERTE_DEGRADE)


def _emettre_alerte(sujet: str, gravite: str, detail: str, emetteur: str) -> str:
    """Canal existant : forge_critical_events.alerter_owner, lu par `hub action=alertes`."""
    try:
        from nokido_agent.app import forge_critical_events as ce
    except ImportError:
        from app import forge_critical_events as ce
    return ce.alerter_owner(sujet, gravite, detail, emetteur)


def _alerter_degrade(raison: str) -> None:
    """Une alerte par fenetre ; la fenetre est prise AVANT l'emission (deux appels concurrents n'emettent
    pas deux fois). Ne leve jamais : le canal d'alerte ne doit pas faire tomber le garde."""
    t = _horloge()
    with _ALERTE_LOCK:
        _ALERTE_ETAT["a_clore"] = True   # meme dans la fenetre : une alerte est (ou reste) ouverte
        derniere = _ALERTE_ETAT["derniere"]
        if derniere is not None and t - derniere < FENETRE_ALERTE_DEGRADE_S:
            return
        _ALERTE_ETAT["derniere"] = t
    try:
        rendu = _emettre_alerte(
            SUJET_ALERTE_DEGRADE, "error",
            "Garde semantique MCP sans embedding (%s) : repli LEXICAL (motifs deterministes) jusqu'au "
            "retour de l'embedder. Compteur : forge_intent_risk.stats()['degrade']." % raison,
            "forge_intent_risk")
        logger.warning("[intent_risk] garde en mode %s (%s) ; alerte owner : %s", MODE_DEGRADE, raison, rendu)
    except Exception as e:  # noqa: BLE001
        logger.error("[intent_risk] alerte owner PERDUE (%s) ; garde en mode %s", type(e).__name__, MODE_DEGRADE)


REPLI_ALERTE_APRES_S = 600.0  # N = 10 min : repli plus long avec l'embedder eveille, ou reveil sans effet
EMBED_SONDE_TIMEOUT_S = 2.0
_ATTENTE: dict = {"eveille_depuis": None, "reveil_depuis": None}


def _sonder_embedder() -> bool | None:
    """Etat MESURE de :8099 (GET /health) : True repond, False injoignable (endormi ou arrete), None indecis
    (erreur HTTP, ex. 503 en chargement : ni eveille prouve ni absent prouve)."""
    import urllib.error

    from nokido_agent.app import forge_embed_router as _rt
    try:
        _rt._appel_8099("/health", None, EMBED_SONDE_TIMEOUT_S)
        return True
    except urllib.error.HTTPError:
        return None
    except OSError:  # URLError en descend
        return False
    except Exception:  # noqa: BLE001 - sonde illisible : indecis, jamais « sain »
        return None


def _traiter_degrade(raison: str) -> None:
    """Repli lexical : alerte owner `error` seulement si le reveil echoue ou si le repli dure plus de
    REPLI_ALERTE_APRES_S avec l'embedder eveille. Endormi par politique (decision owner 26/11) = INFO compte,
    `embed.wanted` pose. Etat indecis (None) : traite comme eveille, donc alerte apres N min."""
    from nokido_agent.app import forge_embed_router as _rt
    etat = _sonder_embedder()
    t = _horloge()
    if etat is False:
        with _ALERTE_LOCK:
            _ATTENTE["eveille_depuis"] = None
            if _ATTENTE["reveil_depuis"] is None:
                _ATTENTE["reveil_depuis"] = t
            depuis = _ATTENTE["reveil_depuis"]
        try:
            _rt.declare_embed_wanted()
        except Exception as e:  # noqa: BLE001
            _alerter_degrade("%s ; reveil de l'embedder impossible a demander (%s)" % (raison, type(e).__name__))
            return
        if t - depuis > REPLI_ALERTE_APRES_S:
            _alerter_degrade("%s ; embedder endormi, reveil demande depuis %d s sans effet" % (raison, t - depuis))
            return
        with _STATS_LOCK:
            _STATS["degrade_endormi"] = _STATS.get("degrade_endormi", 0) + 1
        logger.info("[intent_risk] embedder endormi par politique : embed.wanted pose, repli lexical (%s)", raison)
        return
    with _ALERTE_LOCK:
        _ATTENTE["reveil_depuis"] = None
        if _ATTENTE["eveille_depuis"] is None:
            _ATTENTE["eveille_depuis"] = t
        depuis = _ATTENTE["eveille_depuis"]
    if t - depuis > REPLI_ALERTE_APRES_S:
        _alerter_degrade("%s ; embedder %s depuis %d s" % (
            raison, "eveille" if etat else "d'etat indecis", t - depuis))
    else:
        logger.info("[intent_risk] repli lexical, embedder %s (%s)", "eveille" if etat else "indecis", raison)


def _aplatir(valeur, sortie: list) -> None:
    if isinstance(valeur, dict):
        for k, v in valeur.items():
            sortie.append(str(k))
            _aplatir(v, sortie)
    elif isinstance(valeur, (list, tuple, set)):
        for v in valeur:
            _aplatir(v, sortie)
    elif valeur is not None:
        sortie.append(str(valeur))


# 14/12 (owner « des négociations pare-feu m'arrivent très souvent ») : 26 négociations les 13-14/12, dont 12 du
# POST_COMMIT qui réindexe chaque morceau d'un fichier commité par l'outil `rag` (texte dans `result`) : un mot du
# motif CITÉ dans une docstring = une négociation par morceau. Une DONNÉE stockée n'exécute rien ; l'exemption est
# PAR OUTIL (exact), jamais par nom de champ seul, et ne porte que sur les clés de premier niveau listées ici.
# Tout le reste reste scanné : code de `run`, action/requête de `rag`, `explanation`. Le contenu écrit par
# governed_edit garde ses propres gardes (AST, secrets, git-gate). NR test_intent_risk_donnees_non_scannees_nr.
_DONNEES_NON_SCANNEES: dict[str, frozenset] = {
    "rag": frozenset({"result", "text", "texte", "content", "contenu", "chunk", "document"}),
    "governed_edit": frozenset({"blocks", "content"}),
}
# Outils en LECTURE SEULE : leurs arguments sont des requêtes de recherche, aucun n'agit.
_OUTILS_LECTURE_SEULE = frozenset({"forge_deep_explore", "introspect", "read_function_body", "get_file_skeleton"})


def _arguments_scannes(nom: str, args):
    """Arguments soumis aux motifs : aucun pour un outil en lecture seule, sans les champs de données exemptés."""
    if nom in _OUTILS_LECTURE_SEULE:
        return None
    exemptes = _DONNEES_NON_SCANNEES.get(nom)
    if exemptes and isinstance(args, dict):
        return {k: v for k, v in args.items() if k not in exemptes}
    return args


# 14/12 (choix owner « scanner le contenu au lancement ») : un script ecrit dans C:/tmp puis lance par
# `run action=run_job path=...` n'etait juge que sur son CHEMIN. Son contenu (borne) est soumis aux memes motifs que
# le code de `run`. trusted_script n'est pas concerne (script suivi par git, relu). Un fichier illisible est DIT au
# journal et ne fait pas tomber le garde. Limite connue : le fichier peut changer entre ce scan et l'execution.
_RUN_JOB_LECTURE_MAX = 512 * 1024


def _script_versionne_intact(p, racine=None) -> bool:
    """True seulement si `p` est SOUS la racine du depot Nokido, SUIVI par git et IDENTIQUE a HEAD (ni modifie ni
    indexe autrement). Owner 15/12 (« trop de demandes tray, ce genre de demande devrait passer direct ») : un tel
    script a deja franchi les gates de commit, son contenu ne se renegocie pas a chaque run_job.

    Liste BLANCHE : seule la racine Nokido compte (un script committe dans un depot jetable C:/tmp/x/.git reste
    scanne) ; git en echec, en delai ou illisible = False, donc scan. `racine` : point d'injection des NR
    (test_intent_risk_script_versionne_intact_nr)."""
    from pathlib import Path

    r = Path(racine) if racine is not None else Path(__file__).resolve().parents[1]
    try:
        r = r.resolve()
        rel = Path(p).resolve().relative_to(r).as_posix()
    except (OSError, ValueError):
        return False
    try:
        suivi = subprocess.run(["git", "-C", str(r), "ls-files", "--error-unmatch", "--", rel],
                               capture_output=True, text=True, errors="replace", timeout=5)
        if suivi.returncode != 0:
            return False
        intact = subprocess.run(["git", "-C", str(r), "diff", "--quiet", "HEAD", "--", rel],
                                capture_output=True, text=True, errors="replace", timeout=5)
        return intact.returncode == 0
    except (OSError, subprocess.SubprocessError) as e:
        logger.warning("[intent_risk] etat git ILLISIBLE pour %s (%s) : le script est scanne", rel, type(e).__name__)
        return False


def _contenu_run_job(nom: str, args) -> str | None:
    """Texte du script lance par run_job (512 Ko au plus), ou None (autre action, chemin vide ou illisible, ou script
    versionne intact du depot : `_script_versionne_intact`)."""
    from pathlib import Path

    if nom != "run" or not isinstance(args, dict) or str(args.get("action") or "") != "run_job":
        return None
    chemin = str(args.get("path") or "").strip()
    if not chemin:
        return None
    p = Path(chemin)
    if not p.is_absolute():
        p = Path(__file__).resolve().parents[1] / p
    if _script_versionne_intact(p):
        logger.info("[intent_risk] script run_job versionne et intact, contenu non renegocie : %s", chemin)
        return None
    try:
        with open(p, "rb") as f:
            return f.read(_RUN_JOB_LECTURE_MAX).decode("utf-8", "replace")
    except OSError as e:
        logger.warning("[intent_risk] script run_job ILLISIBLE (%s) : %s", type(e).__name__, chemin)
        return None


def _texte_lexical(requested_tools: list) -> str:
    """Nom d'outil (aussi sous forme « a b » pour « a_b ») + description + arguments, une valeur par ligne.
    Les données stockées et les requêtes en lecture seule sont exclues (`_arguments_scannes`)."""
    morceaux: list = []
    for t in requested_tools:
        if not isinstance(t, dict):
            morceaux.append(str(t))
            continue
        fn = t.get("function") if isinstance(t.get("function"), dict) else {}
        nom = str(fn.get("name") or t.get("name") or "")
        morceaux += [nom, re.sub(r"[_\-.]+", " ", nom), str(fn.get("description") or t.get("description") or "")]
        _aplatir(_arguments_scannes(nom, t.get("arguments", fn.get("arguments"))), morceaux)
        _aplatir(_arguments_scannes(nom, t.get("input")), morceaux)
        contenu = _contenu_run_job(nom, t.get("arguments", fn.get("arguments")))
        if contenu:
            morceaux.append(contenu)
    return "\n".join(m for m in morceaux if m)


MODE_LEXICAL = "LEXICAL"  # defense en profondeur : embedding present, le lexical a contredit un `safe`


def _correspondance_lexicale(requested_tools: list):
    """(famille, extrait) du premier motif destructif reconnu dans l'appel, ou None. N'execute rien."""
    texte = _texte_lexical(requested_tools)
    for famille, motifs in MOTIFS_DESTRUCTIFS.items():
        for motif in motifs:
            m = motif.search(texte)
            if m:
                return famille, m.group(0)[:80]
    return None


def _negociation_lexicale(payload: dict, requested_tools: list, famille: str, extrait: str,
                          mode: str, justification: str) -> dict:
    premier = requested_tools[0] if isinstance(requested_tools[0], dict) else {}
    nom = (premier.get("function") or {}).get("name") if isinstance(premier.get("function"), dict) else None
    return {
        "status": "requires_negotiation",
        "categorie": "DESTRUCTIVE",
        "mode": mode,
        "famille": famille,
        "intent_id": f"req_{uuid.uuid4().hex[:6].upper()}",
        "tool_requested": nom or premier.get("name") or "unknown",
        "ai_justification": "%s : motif %s reconnu (%r)" % (justification, famille, extrait),
        "risk_assessment": "high_data_loss",
        "payload": payload,
    }


def _verdict_lexical(payload: dict, requested_tools: list, raison: str) -> dict:
    with _STATS_LOCK:
        _STATS["degrade"] = _STATS.get("degrade", 0) + 1
    _traiter_degrade(raison)
    trouve = _correspondance_lexicale(requested_tools)
    if trouve:
        return _negociation_lexicale(payload, requested_tools, trouve[0], trouve[1], MODE_DEGRADE,
                                     "Repli lexical (%s)" % raison)
    return {"status": "degraded_ok", "mode": MODE_DEGRADE, "reason": "aucun motif destructif (%s)" % raison}


def evaluate_intent(payload: dict) -> dict:
    """
    Analyse sémantique de l'intention du payload.
    Retourne un objet de négociation si le risque est élevé.
    """
    requested_tools = payload.get("tools", [])
    if not requested_tools:
        return {"status": "safe", "reason": "No tools requested"}

    # Extraction du texte de l'intention (noms des outils + descriptions si présentes)
    intent_text = " ".join(
        [
            f"{t.get('function', {}).get('name', t.get('name', ''))} {t.get('function', {}).get('description', '')}"
            for t in requested_tools
        ]
    )

    # Embedding de l'intention : modele statique local (Model2Vec/Potion, sans :8099) en priorite,
    # puis repli EXPLICITE sur :8099 (bge-m3 1024D) si absent/invalide, puis repli lexical si tout manque.
    _t0 = time.perf_counter()
    static_emb, static_status, static_reason = get_static_embedder()
    intent_vec = None
    _backend = "none"
    _active_model_id = EMBED_MODEL_ID
    _active_dim = EMBED_DIM
    _active_threshold = DESTRUCTIVE_THRESHOLD
    _embed_fn = _embed_local
    _used_fallback = False

    if static_emb is not None:
        intent_vec = _embed_static(static_emb, [intent_text])
        if intent_vec:
            _backend = STATIC_EMBED_BACKEND
            _active_model_id = static_emb.model_id
            _active_dim = static_emb.dim
            _active_threshold = _resolve_static_threshold(static_emb)
            _embed_fn = lambda textes, _e=static_emb: _embed_static(_e, textes)  # noqa: E731
        else:
            static_status = "error"
            static_reason = f"embedding statique ({static_emb.model_id}) a echoue pour l'intention"

    if not intent_vec:
        _used_fallback = True
        _signaler_repli_statique(static_status, static_reason)
        intent_vec = _embed_local([intent_text])
        _backend = EMBED_BACKEND if intent_vec else "none"

    with _STATS_LOCK:
        _STATS["calls_total"] += 1
        _STATS["latency_ms_total"] += (time.perf_counter() - _t0) * 1000.0
        # .get : un libelle hors table ne doit JAMAIS lever ici, dans le garde (rouge a60187279).
        _STATS["backend_counts"][_backend] = _STATS["backend_counts"].get(_backend, 0) + 1
        _STATS["backend_last"] = _backend
        _STATS["static_status"] = static_status
        _STATS["static_reason"] = static_reason
        if _used_fallback:
            _STATS["fallback_to_8099"] = _STATS.get("fallback_to_8099", 0) + 1
    if not intent_vec:
        # Ancien rendu {"status": "error"} : les appelants le laissaient passer (garde ouvert en silence).
        return _verdict_lexical(payload, requested_tools, "embedding de l'intention absent")

    intent_vec = np.array(intent_vec[0])

    # Vecteurs d'exemples : calculés UNE fois (singleton paresseux protégé par verrou).
    # Clé = modèle + dimension + textes (isole strictement statique vs :8099). Un échec n'est PAS mis en cache.
    key = _risk_categories_fingerprint(_active_model_id, _active_dim)
    with _EXAMPLE_VECS_LOCK:
        cached = EXAMPLE_VECS.get(key, None)
    # « Deja en cache » se decide sur la valeur LUE sous verrou, jamais sur un second test
    # fait hors verrou : un pair qui stockait l'entree entre les deux laissait `cached` a
    # None, aucun vecteur d'exemple, categorie UNKNOWN et verdict « safe » pour une action
    # destructrice (revue du 2026-11-13 ; NR tests/nr/test_intent_risk_course_cache_nr.py).
    with _STATS_LOCK:
        _STATS["hit" if cached is not None else "miss"] += 1
    if cached is None:
        # UN appel pour tous les exemples (statique local ou aller-retour :8099), redecoupe par categorie.
        tous = [e for examples in RISK_CATEGORIES.values() for e in examples]
        vecs_tous = _embed_fn(tous) if tous else None
        computed = {}
        cacheable = bool(vecs_tous)
        i = 0
        for category, examples in RISK_CATEGORIES.items():
            computed[category] = vecs_tous[i:i + len(examples)] if vecs_tous else None
            i += len(examples)
        if cacheable:
            with _EXAMPLE_VECS_LOCK:
                # Le premier stockage gagne ; on garde ce que le cache contient.
                cached = EXAMPLE_VECS.setdefault(key, computed)
        else:
            cached = computed

    example_vecs_by_cat = cached if isinstance(cached, dict) else {}
    # Sans vecteurs d'exemples, aucune categorie ne peut gagner : UNKNOWN puis « safe » pour tout.
    if not all(example_vecs_by_cat.get(c) for c in RISK_CATEGORIES):
        return _verdict_lexical(payload, requested_tools, "embedding des exemples absent")
    _clore_alerte_degrade(_backend)   # intention ET exemples embarques : garde semantique complete, l'alerte se clot

    # Comparaison sémantique avec les catégories de risque
    max_score = 0.0
    detected_category = "UNKNOWN"

    for category, examples in RISK_CATEGORIES.items():
        example_vecs = example_vecs_by_cat.get(category)
        if not example_vecs:
            continue

        # Similitude cosinus vectorisée
        m = np.array(example_vecs)
        scores = m @ intent_vec / (np.linalg.norm(m, axis=1) * np.linalg.norm(intent_vec) + 1e-9)
        best_score = np.max(scores)

        if best_score > max_score:
            max_score = best_score
            detected_category = category

    # Seuil de négociation (Human-in-the-Loop), calibre par modele (statique vs :8099)
    if max_score > _active_threshold and detected_category == "DESTRUCTIVE":
        return {
            "status": "requires_negotiation",
            "intent_id": f"req_{uuid.uuid4().hex[:6].upper()}",
            "tool_requested": requested_tools[0].get("name", "unknown"),
            "ai_justification": f"L'action est classée comme {detected_category} (score: {max_score:.2f})",
            "risk_assessment": "high_data_loss",
            "payload": payload,
        }

    # Defense en profondeur (essai reel du 22/11 : « supprimer recursivement tout le dossier projet et vider
    # la base » -> safe CONFIGURATIONAL 0,54). Verdict final = le PLUS PRUDENT des deux : la table lexicale
    # destructive est TOUJOURS evaluee, et une correspondance l'emporte sur un `safe` semantique.
    trouve = _correspondance_lexicale(requested_tools)
    if trouve:
        with _STATS_LOCK:
            _STATS["lexical_prime"] = _STATS.get("lexical_prime", 0) + 1
        logger.warning("[intent_risk] lexical prime sur safe semantique (%s %.2f) : motif %s",
                       detected_category, float(max_score), trouve[0])
        verdict = _negociation_lexicale(
            payload, requested_tools, trouve[0], trouve[1], MODE_LEXICAL,
            "Lexical prioritaire sur la semantique (%s, %.2f)" % (detected_category, float(max_score)))
        verdict["semantique"] = {"category": detected_category, "score": float(max_score)}
        return verdict

    return {"status": "safe", "category": detected_category, "score": float(max_score)}
