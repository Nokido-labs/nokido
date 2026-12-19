"""
FORGE INTELLIGENCE v3 [BLUE]
DATE:2026-03-25 | VER:v_batch_forge_llm_router
#FORGE:[score:75|agent:batch-hd-injector|temp:0.00|risk:0.30|ast:KO|test:KO|lint:KO|color:BLUE|attempt:1]
CONTRAINTE: header HD batch — statut initial

API ajoutee depuis le 2026-09-22 (premiere ligne de la docstring de chaque symbole) :
- `repli_oauth` — AGY puis Claude Code quand la cascade est epuisee par la CAPACITE ; None si non permis ou si les deux echouent.
- `repli_oauth_autorise` — Vrai seulement si AUCUNE garde n'a parle et si CHAQUE echec est un echec de capacite.
"""
from __future__ import annotations
__FORGE_COLOR__ = "BLUE"
__FORGE_TAGS__ = (
    "#FORGE:[score:75|agent:batch-hd-injector|temp:0.00|risk:0.30|ast:KO|test:KO|lint:KO|color:BLUE|attempt:1]"
)

"""
app/forge_llm_router.py — Routeur LLM Multi-Providers Ring 8
=============================================================
Orchestre les appels LLM en alternant les providers via LiteLLM.
Maximise le débit cumulé en cascadant les quotas gratuits.

Ordre de priorité par cas d'usage (configurable) :
  Vitesse    : groq → gemini-flash → ollama → deepseek
  Contexte   : gemini-pro (1M tokens) → deepseek → mistral
  Code       : deepseek-coder → qwen-local → hf-qwen → gemini
  EU/RGPD    : mistral → gemini → ollama (zéro données hors EU si possible)
  Gratuit max: gemini-flash → groq → mistral → hf → deepseek

Ring 8 — Exécution distante :
  Chaque provider est un "slot" avec son quota, son état et son dernier appel.
  Le routeur sélectionne le meilleur slot disponible selon le cas d'usage.
  Fallback automatique si HTTP 429 (rate limit) ou timeout.

Variables .env lues :
  GEMINI_API_KEY, GROQ_API_KEY, HF_TOKEN,
  DEEPSEEK_API_KEY, MISTRAL_API_KEY
  LITELLM_MODEL (provider par défaut)
  LAFORGE_ENV=dev → pas d'appels réels si aucune clé
"""

import os
import time
from pathlib import Path
from typing import Optional

# litellm : utiliser le cost-map LOCAL (évite un fetch github bloquant à l'import
# -> WinError 10013 socket + retry/délai par process). Doit être posé AVANT import litellm.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

# litellm >= 1.96 charge l'encodage tiktoken `cl100k_base` A L'IMPORT (chaine
# compression -> token_counter -> default_encoding). Deux pieges mesures le 2026-09-07 :
#
#  1. litellm ECRASE `TIKTOKEN_CACHE_DIR` par son dossier interne. La seule variable qu'il
#     respecte est `CUSTOM_TIKTOKEN_CACHE_DIR` (cf. son default_encoding.py) -- poser
#     l'autre ne sert a RIEN, verifie.
#  2. le fichier livre dans le paquet porte le bon NOM (sha1 de l'URL) mais pas le bon
#     CONTENU pour tiktoken 0.12 : sha256 59d2daf6... contre 223921b7... attendu. tiktoken
#     le rejette donc et RETELECHARGE.
#
# Consequence sans ce garde : l'import casse sur les DEUX comptes du hub -- WinError 10013
# sous un compte sans egress, PermissionError sous un compte qui a le reseau mais pas le
# droit d'ecrire dans site-packages. Le cache verifie par empreinte vit dans
# sandbox/tiktoken_cache. S'il est absent, on ne pose rien et litellm retombe sur son
# comportement d'origine : ce garde n'ajoute aucun echec, il en retire.
def _dossier_cache_tiktoken(racine: Path):
    """Le cache verifie : celui de `racine`, sinon celui du depot PRINCIPAL si `racine` est un worktree git.

    25/10 (CI de reference 1021fb487) : dans le worktree de preuve et ceux des executeurs, sandbox/tiktoken_cache
    n'existe pas (non versionne) ; litellm retombait sur son fichier au mauvais contenu et RETELECHARGEAIT -- echec
    hors ligne. Le fichier `.git` d'un worktree porte `gitdir: <principal>/.git/worktrees/<nom>`."""
    propre = racine / "sandbox" / "tiktoken_cache"
    if propre.is_dir():
        return propre
    try:
        ligne = (racine / ".git").read_text(encoding="utf-8").strip()
    except OSError:
        return None   # pas un worktree (ou .git illisible) : rien a poser, comportement d'origine
    if not ligne.startswith("gitdir:"):
        return None
    gitdir = Path(ligne.split(":", 1)[1].strip())
    if gitdir.parent.name != "worktrees":
        return None
    principal = gitdir.parent.parent.parent / "sandbox" / "tiktoken_cache"
    return principal if principal.is_dir() else None


_CACHE_TIKTOKEN = _dossier_cache_tiktoken(Path(__file__).resolve().parent.parent)
if _CACHE_TIKTOKEN is not None:
    os.environ.setdefault("CUSTOM_TIKTOKEN_CACHE_DIR", str(_CACHE_TIKTOKEN))

# Stratégies de retry LLM-aware (tenacity + rate-limit headers)
try:
    from tenacity import retry, stop_after_attempt
    from nokido_agent.app.forge_retry_strategies import (
        wait_retry_after,
        wait_rpm_budget,
        retry_if_rate_limited,
        wait_exp_jitter,
        CircuitBreaker,
        status_http,
        depassement_contexte,
        fallback_larger_context,
    )

    _HAS_TENACITY = True
except ImportError:
    _HAS_TENACITY = False

    # Fallback no-op CircuitBreaker si tenacity absent
    class CircuitBreaker:  # type: ignore[no-redef]
        def __init__(self, *a, **kw):
            pass

        def allow(self):
            return True

        def record_success(self):
            pass

        def record_failure(self):
            pass

        @classmethod
        def snapshot(cls):
            return {}


ROOT = Path(__file__).resolve().parent.parent


def _emit_nervous_event(event_type: str, payload: dict) -> None:
    """Fire-and-forget POST vers Deno nervous_system :8765."""
    import threading, urllib.request, json as _json, time as _t

    def _post():
        try:
            data = _json.dumps({"type": event_type, "payload": payload, "ts": _t.time()}).encode()
            req = urllib.request.Request(
                "http://127.0.0.1:8765/event", data=data, headers={"Content-Type": "application/json"}, method="POST"
            )
            urllib.request.urlopen(req, timeout=1)
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 118, exc_info=True)

    threading.Thread(target=_post, daemon=True).start()


# ── Configuration des providers ───────────────────────────────────────────────

# Un slot porteur de ce marqueur reste DECRIT ici (trace de ce qu'on a cru
# posseder) mais n'est plus jamais servi : voir chaine_active().
_PERIME_GITHUB = ("2026-08-18 : backend GitHub Models RETIRE — 410 Gone sur le "
                  "catalogue ET sur une inference reelle, avec un PAT models:read "
                  "valide (mesure tools/forge_token_probe.py)")

PROVIDERS = {
    # name : {models, env_key, base_url, rpm_limit, tpm_limit, ring, latency_ms}
    "gemini_flash": {
        # 2026-08-18 : quota gratuit compte PAR MODELE. `pro` = 429, `flash`
        # pleins = reponse vide ; seule la famille flash-lite repond (essai reel
        # sur 17 modeles, tools/forge_gemini_models_sync.py --essai --large).
        "models": ["gemini/gemini-flash-lite-latest", "gemini/gemini-3.5-flash-lite"],
        "env_key": "GEMINI_API_KEY",
        "base_url": None,
        "rpm": 15,
        "tpm": 1_000_000,
        "ring": 8,
        "latency": 800,
        "cost_tier": 1,
        "use_case": ["context", "inspect", "general"],
        "note": "1M context — idéal Inspecteur R4",
    },
    "gemini_pro": {
        # gemini-1.5-pro a disparu du catalogue ; gemini-2.5-pro est « no longer
        # available to new users » ; gemini-3.1-pro-preview rend 429 (quota).
        "models": ["gemini/gemini-3.5-flash-lite", "gemini/gemini-3.1-flash-lite"],
        "env_key": "GEMINI_API_KEY",
        "base_url": None,
        "rpm": 2,
        "tpm": 32_000,
        "ring": 8,
        "latency": 2000,
        "cost_tier": 3,
        "use_case": ["reasoning", "complex"],
        "note": "Raisonnement complexe",
    },
    "gemini_flash_lite": {
        "models": ["gemini/gemini-3.1-flash-lite", "gemini/gemini-2.5-flash-lite"],
        "env_key": "GEMINI_API_KEY",
        "base_url": None,
        "rpm": 10,
        "tpm": 250_000,
        "ring": 8,
        "latency": 600,
        "cost_tier": 1,
        "use_case": ["speed", "general", "classify_domain"],
        "note": "Flash Lite — 10 RPM, 250K ctx, léger",
    },
    "gemini_gemma": {
        # gemma-3-* ont disparu ; gemma-4-31b-it figure au catalogue mais ne rend
        # rien. On garde un flash-lite distinct des autres slots.
        "models": ["gemini/gemini-2.5-flash-lite"],
        "env_key": "GEMINI_API_KEY",
        "base_url": None,
        "rpm": 30,
        "tpm": 15_000,
        "ring": 8,
        "latency": 700,
        "cost_tier": 0,
        "use_case": ["general", "speed", "write_tests"],
        "note": "Gemma 3 open-weight — 30 RPM gratuit",
    },
    "openrouter_free": {
        # `openrouter/auto` est ABSENT du catalogue (mesure 2026-08-18). Le
        # nemotron :free, lui, est gratuit ANNONCE, appelle l'outil, 205 tok/s.
        #
        # POOL (2026-09-01) : cette liste n'est plus figee — elle est RECRITE au
        # demarrage par forge_agent_proxy.refresh_openrouter_free_slugs(), qui
        # interroge le catalogue par PRIX (entree ET sortie a zero, sortie texte,
        # tool-calling annonce). Mesure du jour : 420 modeles, 21 gratuits, 18
        # utilisables. Les valeurs ci-dessous sont le SOCLE hors ligne, pas la
        # verite : un slug code en dur est un point de defaillance unique, et les
        # slugs `:free` se font retirer sans preavis.
        #
        # models[0] = `openrouter/free`, le routeur gratuit COTE SERVEUR : seul
        # slug qui survive au retrait d'un modele. Prefixe `openrouter/` =
        # convention litellm, VERIFIEE : get_llm_provider rend ("openrouter/free",
        # "openrouter") et l'appel reel repond "pong" en 2,8 s.
        "models": ["openrouter/openrouter/free",
                   "openrouter/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"],
        "env_key": "OPENROUTER_API_KEY",
        "base_url": "https://openrouter.ai/api/v1",
        "cost_tier": 0,
        "ring": 8,
        "latency": 2000,
        "outils": True,          # MESURE : tool_calls conforme
        "debit_tok_s": 205,
        "mesure": "2026-08-18",
        "use_case": ["reasoning", "debate", "strategy", "tool_call"],
        "note": "nemotron :free — raisonnement, gratuit ANNONCE, appelle les outils",
    },
    "nvidia_nemotron_super": {
        # Remplace le 2026-10-30 : nvidia/nemotron-3-super-120b-a12b renvoie 404
        # "Function ... Not Found" (modele retire chez NVIDIA).
        # Remplacement par "nvidia/nemotron-3.5-super-vl-120b-a12b" (meme taille 120B, meme role).
        "models": ["nvidia/nemotron-3.5-super-vl-120b-a12b"],
        "env_key": "NVIDIA_API_KEY",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "openai_compat": True,   # endpoint OpenAI-compat : cf. _is_openai_compat_custom
        "cost_tier": 0,
        "ring": 8,
        "latency": 2500,
        "rpm_limit": 40,         # free dev key : 40 RPM, 1000 appels/mois
        "context": 32000,
        "use_case": ["reasoning", "debate", "strategy", "synthesis"],
        "note": "Nemotron-3-Super-120B (NVIDIA NIM free 40 RPM) — juge fort",
    },
    # Conseiller souverain (owner 24/10) : Ollama Cloud free, OpenAI-compat. Modeles LIMITES a
    # tools/forge_provider_catalogue.OLLAMA_CLOUD_FREE (source unique) : `_slot_ollama_cloud` refuse tout autre.
    "ollama_cloud_ultra": {
        "models": ["openai/nemotron-3-ultra"], "env_key": "OLLAMA_API_KEY",
        "base_url": "https://ollama.com/v1", "openai_compat": True, "cost_tier": 0, "ring": 8,
        "latency": 3000, "rpm": 20, "use_case": ["conseil"], "routeur_seul": True,
        "note": "Ollama Cloud free nemotron-3-ultra -- conseiller, 429 quota = indisponible",
    },
    "ollama_cloud_gptoss": {
        "models": ["openai/gpt-oss:120b"], "env_key": "OLLAMA_API_KEY",
        "base_url": "https://ollama.com/v1", "openai_compat": True, "cost_tier": 0, "ring": 8,
        "latency": 3000, "rpm": 20, "use_case": ["conseil"], "routeur_seul": True,
        "note": "Ollama Cloud free gpt-oss:120b -- conseiller",
    },
    "cloudflare_workers_ai": {
        # 02/12 MESURE (models/search, job_b6495ee17392) : les ids livres (`llama-3.3-70b-instruct`, `gemma-3-12b-it`)
        # n'existent pas (HTTP 400 « No such model ») ; ids reels du catalogue Text Generation du compte.
        # Quota PARTAGE avec l'embedder Cloudflare (memes secrets, 10 000 neurons/jour) : 429 si l'embed l'a vide.
        "models": ["openai/@cf/meta/llama-3.3-70b-instruct-fp8-fast", "openai/@cf/openai/gpt-oss-120b"],
        "env_key": "CLOUDFLARE_AI_API_KEY",
        "account_env_key": "CLOUDFLARE_ACCOUNT_ID",
        "base_url": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1",
        "openai_compat": True,
        "cost_tier": 0,
        "ring": 8,
        "latency": 1500,
        "rpm": 30,
        "context": 32768,
        "use_case": ["general", "chat", "code"],
        "routeur_seul": True,
        "note": "Cloudflare Workers AI free (10 000 Neurons/jour ~150 reponses), secrets embed reutilises",
    },
    "groq_gpt_oss_120b": {
        "models": ["groq/openai/gpt-oss-120b"], "env_key": "GROQ_API_KEY", "base_url": None,
        "rpm": 30, "tpm": 6000, "ring": 8, "latency": 800, "use_case": ["conseil"],
        "note": "Groq gpt-oss-120b -- 3e marche du conseiller (le 120b rend vide sur budget trop court)",
    },
    "groq_fast": {
        # 2026-08-18 : llama-3.1-8b-instant et llama-3.3-70b-versatile ont
        # disparu du catalogue Groq (mesure GET /openai/v1/models : 200, 13
        # modeles, aucun des deux). La cle etait valide — c'est le modele qui
        # etait mort, et la rotation accusait la cle.
        # gpt-oss-20b en TETE : mesure du 2026-08-18, c'est le seul Groq teste
        # qui APPELLE reellement un outil (359 tok/s, 0,26 s). Le 120b, lui,
        # rend un contenu vide sur budget court (modele de raisonnement).
        "models": ["groq/openai/gpt-oss-20b", "groq/openai/gpt-oss-120b"],
        "env_key": "GROQ_API_KEY",
        "base_url": None,
        "rpm": 30,
        "tpm": 6000,
        "ring": 8,
        "latency": 260,
        "outils": True,          # MESURE : tool_calls conforme, arguments JSON valides
        "debit_tok_s": 359,
        "mesure": "2026-08-18",
        "use_case": ["speed", "collab", "tool_call", "orchestration"],
        "note": "359 tok/s, 0,26 s — le plus rapide qui sache appeler un outil",
    },
    "groq_allam": {
        # 572 tok/s, 0,15 s : le plus rapide du parc entier — mais il REFUSE les
        # outils (`tool calling is not supported`). Le cabler en orchestration
        # aurait ete le pire choix possible, et c'etait le meilleur sur la seule
        # vitesse : d'ou un slot distinct plutot qu'un compromis.
        "models": ["groq/allam-2-7b"],
        "env_key": "GROQ_API_KEY",
        "base_url": None,
        "rpm": 30,
        "tpm": 6000,
        "ring": 8,
        "latency": 150,
        "outils": False,         # MESURE : refus explicite (HTTP 400)
        "debit_tok_s": 572,
        "mesure": "2026-08-18",
        "use_case": ["speed", "sentinel", "inspect"],
        "note": "572 tok/s — surveillance et classification, JAMAIS d'orchestration",
    },
    "groq_mixtral": {
        # mixtral-8x7b-32768 retire par Groq ; compound-mini est au catalogue.
        "models": ["groq/groq/compound-mini"],
        "env_key": "GROQ_API_KEY",
        "base_url": None,
        "rpm": 30,
        "tpm": 5000,
        "ring": 8,
        "latency": 300,
        "use_case": ["speed", "code"],
        "note": "MoE rapide",
    },
    # NOTE: anciens stubs DeepSeek "openrouter_gpt_oss"/"openrouter_qwen_coder"
    # supprimes (KEY_EXPIRED + dup keys ecrases plus bas par les vrais OpenRouter
    # entries lignes ~325/347). Cleanup 2026-05-02.
    "mistral_small": {
        # ministral-8b mesure le 2026-08-18 : appelle l'outil, 0,34 s, 112 tok/s.
        # `mistral-small-latest` reste en second : joignable, mais non teste sur
        # les outils — on ne promeut pas ce qu'on n'a pas mesure.
        "models": ["mistral/ministral-8b-2512", "mistral/mistral-small-latest"],
        "env_key": "MISTRAL_API_KEY",
        "base_url": None,
        "rpm": 30,
        "tpm": 100_000,
        "ring": 8,
        "latency": 340,
        "outils": True,          # MESURE : tool_calls conforme
        "debit_tok_s": 112,
        "mesure": "2026-08-18",
        "use_case": ["eu", "mesh", "tool_call", "orchestration", "general"],
        "note": "Souverain EU — appelle les outils, 0,34 s",
    },
    "mistral_codestral": {
        # MESURE 2026-09-25 (tools/forge_tool_call_probe.py --modeles) : codestral-latest
        # APPELLE l'outil. Modele de CODE, tete de la chaine `agent_code` (nokido/auto de la
        # passerelle :7777 -- opencode). Meme cle que mistral_small : quota PARTAGE.
        # Capacite (tpm, contexte) NON mesuree : non declaree ici plutot qu'inventee -- un
        # depassement se lira au 413 du fournisseur, et nokido/auto basculera.
        "models": ["mistral/codestral-latest"],
        "env_key": "MISTRAL_API_KEY",
        "base_url": None,
        "rpm": 30,
        "ring": 8,
        "outils": True,          # MESURE : tool_calls conforme (2026-09-25)
        "mesure": "2026-09-25",
        "use_case": ["code", "agent_code", "tool_call"],
        "note": "Codestral (Mistral) — code, appelle les outils",
    },
    "mistral_large": {
        "models": ["mistral/mistral-large-latest"],
        "env_key": "MISTRAL_API_KEY",
        "base_url": None,
        "rpm": 5,
        "tpm": 32_000,
        "ring": 8,
        "latency": 1500,
        "use_case": ["reasoning", "eu"],
        "note": "Raisonnement EU",
    },
    "hf_qwen_coder": {
        # Router HuggingFace v1 OpenAI-compat (2026-04)
        "models": ["openai/Qwen/Qwen2.5-Coder-32B-Instruct:novita"],
        "env_key": "HF_TOKEN",
        "base_url": "https://router.huggingface.co/v1",
        "rpm": 10,
        "tpm": 50_000,
        "ring": 8,
        "latency": 2000,
        "use_case": ["mermaid", "code"],
        "note": "Qwen coder via HF router :novita — gratuit",
    },
    "hf_llama": {
        # Router HuggingFace v1 OpenAI-compat - Llama-3.1-8B confirme OK 2026-04-17
        "models": ["openai/meta-llama/Llama-3.1-8B-Instruct:novita"],
        "env_key": "HF_TOKEN",
        "base_url": "https://router.huggingface.co/v1",
        "rpm": 10,
        "tpm": 30_000,
        "ring": 8,
        "latency": 1000,
        "use_case": ["general", "speed"],
        "note": "HF router Llama-3.1-8B — gratuit, 1s latency confirme",
    },
    "llamacpp_local": {
        # Serveur LLM local en mode OpenAI-compat.
        # llama-server Vulkan :8091 (Qwen2.5-Coder-7B + speculative decoding 1.5B draft).
        # Port configurable via env LAFORGE_LLAMACPP_PORT (defaut 8091 = llama-server Vulkan).
        # Lancer via NokidoLlamaNative NSSM ou tools/nokido_llamacpp_native.bat
        "models": [
            "laforge-coder",  # alias llama-server :8091 (Qwen2.5-Coder-7B Vulkan)
            "qwen2.5-coder",  # alias secondaire
            "openai/laforge-qwen:latest",
        ],
        "env_key": "FORGE_LLAMA_KEY",  # llama-server exige --api-key (auth obligatoire)
        "base_url": f"http://127.0.0.1:{os.environ.get('LAFORGE_LLAMACPP_PORT', '8091')}/v1",
        "rpm": 999,
        "tpm": 999_999,
        "ring": 3,
        "latency": 300,
        "use_case": ["speed", "code", "general", "collab", "debug", "synthesis", "orchestration"],
        "note": "Qwen2.5-Coder-7B Vulkan :8091 (speculative decoding, --mlock, KV q8) — prioritaire",
    },
    "lmstudio_native": {
        # `openai/local-model` etait un nom generique ; le serveur expose ses
        # vrais identifiants. Les deux mesures du 2026-08-18 APPELLENT l'outil.
        # ⚠️ Rend 401 sans `LMSTUDIO_TOKEN` — sans lui on le croit mort.
        # ⚠️ Identifiants NUS, sans prefixe `openai/` : mesure du 2026-08-18,
        # `openai/qwen2.5-7b-instruct` -> HTTP 400 en 70 ms, `qwen2.5-7b-instruct`
        # -> accepte. Le message rendu, « No models loaded. Please load a model »,
        # decrit un modele INCONNU et non un defaut de chargement : il m'a fait
        # chercher un reglage JIT pendant trois passes. Meme piege que `gemini/x`
        # contre `models/x`, documente le matin meme — un prefixe ne se suppose
        # jamais, il se lit dans `GET /v1/models`.
        "models": ["qwen2.5-7b-instruct", "qwen2.5-coder-7b-instruct"],
        "env_key": "LMSTUDIO_TOKEN",
        "base_url": "http://localhost:1234/v1",
        "rpm": 999,
        "tpm": 999_999,
        "ring": 3,
        "latency": 960,
        "outils": True,          # MESURE : tool_calls conforme
        "debit_tok_s": 15,
        "mesure": "2026-08-18",
        "use_case": ["code", "tool_call", "orchestration", "general"],
        "note": "local, sans quota ni egress — lent (15 tok/s) mais fiable",
    },
    "ollama_local": {
        "models": ["ollama/qwen2.5-coder:7b-instruct-q4_K_M", "ollama/laforge-qwen:latest"],
        "env_key": "",  # pas de clé — local
        "base_url": "http://localhost:11434",
        "rpm": 999,
        "tpm": 999_999,
        "ring": 3,
        "latency": 400,
        "use_case": ["speed", "code", "general", "collab", "debug"],
        "note": "Local fallback — toujours disponible, apres llama.cpp",
    },
    "docker_local": {
        # Docker comme backend LLM : Docker Model Runner (OpenAI-compat) OU tout conteneur
        # LLM (vLLM/LocalAI/ollama-in-docker) via env DOCKER_LLM_BASE. Sort le modèle lourd
        # de l'iGPU 780M (conteneur isolé) -> désature la VRAM partagée avec gemma + le pool.
        # Activer : `docker desktop enable model-runner --tcp 12434` + `docker model pull ai/<model>`.
        "models": ["ai/qwen2.5", "ai/llama3.2", "openai/docker-model"],
        "env_key": "",  # DMR sans auth par défaut (token optionnel via DOCKER_LLM_TOKEN côté proxy)
        "base_url": os.environ.get("DOCKER_LLM_BASE", "http://localhost:12434/engines/v1"),
        "rpm": 999,
        "tpm": 999_999,
        "ring": 3,
        "latency": 350,
        "use_case": ["speed", "code", "general", "collab", "debug", "orchestration"],
        "note": "Docker Model Runner :12434 (conteneur LLM souverain, runtime garanti forge_docker_keeper)",
    },
    "xai_grok3": {
        "models": ["xai/grok-3-latest", "xai/grok-3-mini-latest"],
        "env_key": "XAI_API_KEY",
        "base_url": "https://api.x.ai/v1",
        "rpm": 60,
        "tpm": 131_072,
        "ring": 8,
        "latency": 1500,
        "use_case": ["reasoning", "general", "context"],
        "note": "xAI Grok-3 — 131K context, raisonnement avancé",
    },
    "xai_grok3_mini": {
        "models": ["xai/grok-3-mini-latest"],
        "env_key": "XAI_API_KEY",
        "base_url": "https://api.x.ai/v1",
        "rpm": 60,
        "tpm": 131_072,
        "ring": 8,
        "latency": 800,
        "use_case": ["speed", "collab", "debate"],
        "note": "xAI Grok-3 Mini — rapide + raisonnement",
    },
    # GitHub Models free tier (ajout 2026-04-17 — 7 modeles testes OK)
    # PERIMES le 2026-08-18 : GitHub a RETIRE le backend. Mesure (forge_token_probe,
    # avec un PAT models:read valide, 200 sur /user) : catalogue 410 Gone, POST
    # d'inference 410 Gone, models.inference.ai.azure.com 404. Un 410 n'est ni un
    # 401 ni un 403 : ce n'est pas un droit qui manque, c'est le service qui n'est
    # plus la. Les slots restent ICI, marques — les supprimer effacerait la trace
    # de ce qu'on a cru posseder pendant quatre mois (regle SSoT : marquer
    # [PERIMEE], jamais supprimer).
    # Endpoint : https://models.github.ai/inference/chat/completions
    # Format model : "{publisher}/{model-id}"
    # Un SEUL GITHUB_MODELS_TOKEN avec scope models:read donne acces a TOUS
    "github_gpt41_mini": {
        "perime": _PERIME_GITHUB,
        "models": ["openai/gpt-4.1-mini"],
        "env_key": "GITHUB_MODELS_TOKEN",
        "base_url": "https://models.github.ai/inference",
        "rpm": 15,
        "tpm": 128_000,
        "ring": 8,
        "latency": 1000,
        "use_case": ["general", "speed", "collab"],
        "note": "GitHub GPT-4.1-mini — gratuit, 128K ctx, 1s latency",
    },
    "github_gpt4o_mini": {
        "perime": _PERIME_GITHUB,
        "models": ["openai/gpt-4o-mini"],
        "env_key": "GITHUB_MODELS_TOKEN",
        "base_url": "https://models.github.ai/inference",
        "rpm": 15,
        "tpm": 128_000,
        "ring": 8,
        "latency": 1800,
        "use_case": ["general", "inspect", "sentinel"],
        "note": "GitHub GPT-4o-mini — gratuit, 128K ctx, versatile",
    },
    "github_llama_70b": {
        "perime": _PERIME_GITHUB,
        "models": ["meta/Llama-3.3-70B-Instruct"],
        "env_key": "GITHUB_MODELS_TOKEN",
        "base_url": "https://models.github.ai/inference",
        "rpm": 10,
        "tpm": 128_000,
        "ring": 8,
        "latency": 1400,
        "use_case": ["reasoning", "debate", "strategy"],
        "note": "GitHub Llama-3.3-70B — gratuit, 128K ctx, 1.4s latency, raisonnement",
    },
    "github_phi4_mini": {
        "perime": _PERIME_GITHUB,
        "models": ["microsoft/Phi-4-mini-instruct"],
        "env_key": "GITHUB_MODELS_TOKEN",
        "base_url": "https://models.github.ai/inference",
        "rpm": 15,
        "tpm": 128_000,
        "ring": 8,
        "latency": 3400,
        "use_case": ["synthesis"],
        "note": "GitHub Phi-4-mini — gratuit, 128K ctx",
    },
    "github_deepseek_v3": {
        "perime": _PERIME_GITHUB,
        "models": ["deepseek/DeepSeek-V3-0324"],
        "env_key": "GITHUB_MODELS_TOKEN",
        "base_url": "https://models.github.ai/inference",
        "rpm": 10,
        "tpm": 128_000,
        "ring": 8,
        "latency": 900,
        "use_case": ["code", "mermaid"],
        "note": "GitHub DeepSeek-V3 — gratuit, 128K ctx, 0.9s latency TOP",
    },
    "github_codestral": {
        "perime": _PERIME_GITHUB,
        "models": ["mistral-ai/Codestral-2501"],
        "env_key": "GITHUB_MODELS_TOKEN",
        "base_url": "https://models.github.ai/inference",
        "rpm": 10,
        "tpm": 256_000,
        "ring": 8,
        "latency": 1400,
        "use_case": ["code", "mermaid"],
        "note": "GitHub Codestral-2501 — gratuit, 256K ctx, code dedie",
    },
    "github_cohere_rp": {
        "perime": _PERIME_GITHUB,
        "models": ["cohere/cohere-command-r-plus-08-2024"],
        "env_key": "GITHUB_MODELS_TOKEN",
        "base_url": "https://models.github.ai/inference",
        "rpm": 10,
        "tpm": 128_000,
        "ring": 8,
        "latency": 2800,
        "use_case": ["context"],
        "note": "GitHub Command R+ — gratuit, 128K ctx, RAG optimise",
    },
    # OpenRouter free tier (29 modeles gratuits, ajout 2026-04-16)
    "openrouter_gpt_oss": {
        "models": ["openrouter/openai/gpt-oss-120b:free"],
        "env_key": "OPENROUTER_API_KEY",
        "base_url": None,  # litellm gere
        "rpm": 20,
        "tpm": 131_072,
        "ring": 8,
        "latency": 1500,
        "use_case": ["general", "reasoning", "context"],
        "note": "OpenRouter GPT-OSS 120B — gratuit, 131K ctx, top pick",
    },
    "openrouter_glm_air": {
        "models": ["openrouter/z-ai/glm-4.5-air:free"],
        "env_key": "OPENROUTER_API_KEY",
        "base_url": None,
        "rpm": 20,
        "tpm": 131_072,
        "ring": 8,
        "latency": 1200,
        "use_case": ["general", "collab", "debate"],
        "note": "OpenRouter GLM 4.5 Air — gratuit, multi-langue",
    },
    "openrouter_qwen_coder": {
        # qwen3.6-35b mesure le 2026-08-18 : 262 144 tokens de contexte — le
        # SEUL du parc a cette echelle — 151 tok/s. ⚠️ Il ANNONCE `tools` et ne
        # les honore pas (« ni outil ni texte ») : exclu de l'orchestration.
        "models": ["openrouter/qwen/qwen3.6-35b-a3b"],
        "env_key": "OPENROUTER_API_KEY",
        "base_url": None,
        "rpm": 10,
        "tpm": 262_000,
        "ring": 8,
        "latency": 550,
        "outils": False,         # MESURE : annonce `tools`, n'appelle jamais
        "debit_tok_s": 151,
        "mesure": "2026-08-18",
        "use_case": ["context", "synthesis", "code"],
        "note": "262K ctx — digestion de logs ; JAMAIS d'orchestration (annonce sans honorer)",
    },
    # Cohere v2 free tier (ajout 2026-05-02 — 6 idle providers wiring)
    # https://api.cohere.com/v2/chat (OpenAI-compat via litellm "cohere/" prefix)
    "cohere_command_r_plus": {
        "models": ["cohere/command-r-08-2024"],
        "env_key": "COHERE_API_KEY",
        "base_url": None,
        "rpm": 20,
        "tpm": 128_000,
        "ring": 8,
        "latency": 1200,
        "use_case": ["context", "synthesis", "general"],
        "note": "Cohere Command R (free tier, command-r-plus=405 sur trial)",
    },
    "cohere_command_r": {
        "models": ["cohere/command-r-08-2024"],
        "env_key": "COHERE_API_KEY",
        "base_url": None,
        "rpm": 20,
        "tpm": 128_000,
        "ring": 8,
        "latency": 1200,
        "use_case": ["general", "speed", "synthesis"],
        "note": "Cohere Command R — gratuit (trial), 128K ctx, plus rapide que R+",
    },
    # SambaNova free tier (ajout 2026-05-02)
    # https://api.sambanova.ai/v1 (OpenAI-compat). Env key litterale dans Nokido.env :
    # "cloud.sambanova.ai_API_KEY" (point dans le nom — Python s'en accommode).
    "sambanova_llama_405b": {
        # 2026-08-18 : le 405B a quitte le palier gratuit SambaNova ; DeepSeek-V3.1
        # est au catalogue mesure (6 modeles).
        "models": ["sambanova/DeepSeek-V3.1"],
        "env_key": "SAMBANOVA_API_KEY",
        "base_url": "https://api.sambanova.ai/v1",
        "rpm": 10,
        "tpm": 16_000,
        "ring": 8,
        "latency": 2200,
        "use_case": ["reasoning", "debate", "strategy"],
        "note": "SambaNova Llama-3.1-405B — gratuit, 16K ctx, raisonnement lourd",
    },
    "sambanova_llama_70b": {
        # 3.1-70B remplace par 3.3-70B au catalogue.
        "models": ["sambanova/Meta-Llama-3.3-70B-Instruct"],
        "env_key": "SAMBANOVA_API_KEY",
        "base_url": "https://api.sambanova.ai/v1",
        "rpm": 20,
        "tpm": 16_000,
        "ring": 8,
        "latency": 1200,
        "use_case": ["general", "speed", "collab"],
        "note": "SambaNova Llama-3.1-70B — gratuit, ultra-rapide (Reconfigurable Dataflow)",
    },
    # NOTE: KAGGLE_API_TOKEN, SMITHERY_API : pas de chat-completion endpoint.
    # Kaggle = datasets/kernels (a router via forge_dataset_manager si besoin).
    # Smithery = MCP marketplace (a router via forge_clawhub_bridge si besoin).
    # NOTE: TAVILY_API_KEY deja wired dans app/forge_web_search.py::aggregate_search
    # (pas un LLM chat — search API).
}

# RED 6 du plan AGY (16/10) : les verdicts MESURES par `forge_free_tier_census --cible` (cle fournisseur:modele). Seule
# une preuve DEFINITIVE et RECENTE ecarte : 402 (payant), 404 (absent), 410 (retire), mesuree il y a moins de 7 jours.
# Un 429, un timeout, un 401 (notre cle, pas le modele), un verdict sans mesure ou un registre illisible n'ecartent rien :
# ecarter a tort tue un slot sain, garder a tort coute un essai -- le cout des deux erreurs n'est pas symetrique.
_MOTIFS_DEFINITIFS = ("HTTP 402", "HTTP 404", "HTTP 410")
_PREUVE_TTL_J = 7


_SEUIL_429 = 3          # RED6 (19/10) : echecs consecutifs pour qu'un 429 soit PERSISTANT
_TTL_429_H = 6.0        # un quota 429 se rouvre vite : la preuve ne vaut que quelques heures


# Recensement free tier garde en memoire par EMPREINTE du fichier (mtime_ns, taille) :
# le routeur le relisait et le reanalysait a chaque appel. Une entree par chemin, remplacee
# des que le fichier change : jamais de valeur perimee, jamais de croissance.
_CENSUS_CACHE: dict = {}


def _verdicts_census(chemin) -> dict:
    """Verdicts du recensement, relus seulement si le fichier a change. Leve OSError / ValueError
    comme la lecture directe : l'appelant garde son repli « incertitude = set() »."""
    import json as _json

    st = chemin.stat()
    empreinte = (st.st_mtime_ns, st.st_size)
    cle = str(chemin)
    en_cache = _CENSUS_CACHE.get(cle)
    if en_cache is not None and en_cache[0] == empreinte:
        return en_cache[1]
    verdicts = (_json.loads(chemin.read_text(encoding="utf-8")) or {}).get("verdicts") or {}
    _CENSUS_CACHE[cle] = (empreinte, verdicts)
    return verdicts


def injoignables_prouves(chemin=None, maintenant=None, ttl_j: float = _PREUVE_TTL_J, ttl_429_h: float = _TTL_429_H) -> set:
    """{fournisseur:modele} que le registre free tier PROUVE morts ; set() a la moindre incertitude. Morts DEFINITIFS
    (402/404/410) sur `ttl_j` jours ; 429 PERSISTANT (>= _SEUIL_429 echecs consecutifs) sur `ttl_429_h` heures."""
    import json as _json
    import time as _time
    from pathlib import Path as _P

    chemin = _P(chemin) if chemin else _P(__file__).resolve().parent.parent / "sandbox" / "free_tier_census.json"
    try:
        verdicts = _verdicts_census(chemin)
    except (OSError, ValueError, AttributeError):
        return set()
    if not hasattr(verdicts, "items"):  # un recensement dont `verdicts` n'est pas un dictionnaire = incertitude
        return set()
    maintenant = _time.time() if maintenant is None else maintenant
    prouves = set()
    for cle, v in verdicts.items():
        if not isinstance(v, dict) or v.get("joignable") is not False:
            continue
        motif = str(v.get("motif") or "")
        definitif = motif.startswith(_MOTIFS_DEFINITIFS)
        try:
            persistant = motif.startswith("HTTP 429") and int(v.get("echecs_consecutifs") or 0) >= _SEUIL_429
        except (TypeError, ValueError):  # muet-ok : compteur illisible = pas une preuve de persistance
            persistant = False
        if not (definitif or persistant):
            continue
        try:
            quand = _time.mktime(_time.strptime(str(v.get("mesure_le")), "%Y-%m-%dT%H:%M:%S"))
        except (ValueError, OverflowError):  # muet-ok : date illisible = pas une preuve, on s'abstient (UNKNOWN != NO)
            continue
        borne = ttl_j * 86400 if definitif else ttl_429_h * 3600
        if 0 <= maintenant - quand <= borne:
            prouves.add(cle)
    return prouves


_RACINE = __import__("pathlib").Path(__file__).resolve().parent.parent
_CENSUS_QUOTA = _RACINE / "sandbox" / "free_tier_census.json"


def quota_constate(slot: str, modeles, maintenant=None) -> bool:
    """True si un quota CONSTATE par l'executeur court encore pour ce slot (08/12 : list_providers disait available un
    Ollama Cloud sans credit). Deux ecrivains, aucun registre de plus : surfaces_indisponibles.json (fournisseur
    OLLAMA_CLOUD) et le census (`quota_epuise_jusqu_a`, TOUS les modeles du slot). Illisible ou muet -> False."""
    import json as _json
    import os as _os
    from pathlib import Path as _P

    t = time.time() if maintenant is None else float(maintenant)
    if slot.startswith("ollama_cloud"):
        chemin = _P(_os.environ.get("LAFORGE_SURFACES_INDISPO_FICHIER")
                    or _RACINE / "sandbox" / "surfaces_indisponibles.json")
        try:
            marque = _json.loads(chemin.read_text(encoding="utf-8")).get("OLLAMA_CLOUD") or {}
            if t < float(marque.get("jusqu_a") or 0.0):
                return True
        except (OSError, ValueError, TypeError, AttributeError):  # muet-ok : registre absent = aucun constat
            pass
    try:
        verdicts = _verdicts_census(_CENSUS_QUOTA)
        fins = [float((verdicts.get(str(m).replace("/", ":", 1)) or {}).get("quota_epuise_jusqu_a") or 0.0)
                for m in modeles]
    except (OSError, ValueError, TypeError, AttributeError):  # muet-ok : census absent = aucun constat
        return False
    return bool(fins) and all(t < f for f in fins)


_SCORE_TTL_J = 7.0


def scores_vivants(rows, maintenant, providers=None, morts=None, ttl_j: float = _SCORE_TTL_J) -> tuple:
    """(vivants tries par ttft, {provider: raison d'ecart}) depuis des lignes provider_scores status='ok'.

    N'est vivant que ce qui est PROUVE sur tous ses champs (liste blanche) : mesure datee de moins de `ttl_j` jours,
    slot non marque `perime` par le routeur, modele non prouve mort par le recensement free tier. Dette
    whoami_classe_vivant_un_modele_mort_20261017 : une ligne de 5 mois et un /health 200 passaient pour des vivants."""
    import time as _time
    providers = PROVIDERS if providers is None else providers
    morts = injoignables_prouves() if morts is None else morts
    vivants, ecartes = [], {}
    for r in rows:
        nom = str(r.get("provider") or "")
        try:
            quand = _time.mktime(_time.strptime(str(r.get("measured_at"))[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S"))
        except (ValueError, OverflowError):
            ecartes[nom] = "date de mesure illisible : fraicheur non prouvee"
            continue
        if quand - maintenant > 300:    # revue Codex 17/10 : une date future passait la fenetre (300 s = derive d'horloge)
            ecartes[nom] = "mesure datee du futur (+%.0f s) : fraicheur non prouvee" % (quand - maintenant)
            continue
        if maintenant - quand > ttl_j * 86400:
            ecartes[nom] = "mesure perimee (%.0f j > %.0f j)" % ((maintenant - quand) / 86400, ttl_j)
            continue
        if (providers.get(nom) or {}).get("perime"):
            ecartes[nom] = "slot perime selon le routeur : %s" % str(providers[nom]["perime"])[:80]
            continue
        if nom.replace("/", ":", 1) in morts:
            ecartes[nom] = "modele prouve mort par le recensement free tier"
            continue
        vivants.append(r)
    vivants.sort(key=lambda r: r.get("ttft_ms") or 0)
    return vivants, ecartes


def _slots_prouves_morts(noms) -> set:
    """Slots dont TOUS les modeles sont prouves morts (`groq/openai/gpt-oss-20b` -> `groq:openai/gpt-oss-20b`). Un
    seul modele vivant ou inconnu garde le slot : on s'abstient."""
    prouves = injoignables_prouves()
    if not prouves:
        return set()
    morts = set()
    for n in noms:
        cles = {str(m).replace("/", ":", 1) for m in (PROVIDERS.get(n) or {}).get("models") or []}
        if cles and cles <= prouves:
            morts.add(n)
    if morts:
        import logging as _logging
        _logging.getLogger("Nokido.Router").info(
            "[routeur] slot(s) ecarte(s), injoignables PROUVES au registre free tier : %s", sorted(morts))
    return morts


def chaine_active(use_case: str = "general") -> list[str]:
    """Chaine du cas d'usage, PRIVEE de ses slots perimes.

    Mesure du 2026-08-18 : sur 16 chaines, SEPT commencaient par un slot dont le
    backend n'existe plus (`collab`, `debate`, `sentinel`, `inspect`,
    `reasoning`, `eu`, `mesh`). Chaque appel de ces cas d'usage demarrait donc
    par un echec garanti, paye en latence a chaque fois, sans que rien ne le
    dise : le routeur mesurait l'EXISTENCE d'un slot, jamais sa joignabilite.

    Filtrer ici plutot que d'amputer les 16 listes garde l'historique lisible et
    ne laisse qu'un seul endroit ou la regle s'applique.
    """
    brute = list(USE_CASE_CHAINS.get(use_case) or USE_CASE_CHAINS["general"])
    active = [n for n in brute if not (PROVIDERS.get(n) or {}).get("perime")]
    morts = _slots_prouves_morts(active)
    active = [n for n in active if n not in morts]
    if active:
        return active
    # Une chaine entierement perimee ne doit pas rendre une liste vide (le
    # routeur tomberait sans candidat) : on rend le fallback absolu local.
    return [n for n in ("ollama_local", "llamacpp_local") if n in PROVIDERS]


# Cascades par cas d'usage (ordre = priorité)
# Reorganise 2026-04-17 selon diagnostic REEL des providers :
#   TOP : openrouter_gpt_oss + hf_qwen_coder (confirmes OK)
#   MID : openrouter_qwen_coder, openrouter_glm_air (rate-limit occasionnel mais OK)
#   GRAY: gemini_flash, groq_fast, xai (cles a regenerer, en attendant ils tombent vite en fallback)
#   LOCAL: ollama_local (toujours dispo — fallback absolu)
# ── CHAINES RECABLEES SUR MESURE, 2026-08-18 ────────────────────────────────
# L'ordre precedent datait d'avril et n'avait jamais ete confronte au reel :
# SEPT chaines sur seize demarraient par un slot dont le backend n'existe plus,
# et le seul critere disponible etait l'ordre de la liste. Chaque tete est
# desormais un slot dont la reponse a ete PROUVEE, et la mesure qui le justifie
# est ecrite a cote — pour que le prochain lecteur sache pourquoi, et puisse
# contester avec une mesure plutot qu'avec une intuition.
#
# Mesures (tools/forge_endpoint_profiling.py, tools/forge_tool_call_probe.py) :
#   groq_allam      572 tok/s · 0,15 s · REFUSE les outils
#   groq_fast       359 tok/s · 0,26 s · appelle
#   openrouter_free 205 tok/s · 0,44 s · appelle · raisonnement · gratuit annonce
#   qwen_coder      151 tok/s · 262 144 ctx · ANNONCE les outils sans les honorer
#   mistral_small   112 tok/s · 0,34 s · appelle · souverain EU
#   lmstudio         15 tok/s · local, sans quota ni egress · appelle
#
# INVARIANT : `orchestration` et `tool_call` ne contiennent QUE des slots dont
# `outils` est True. Un modele qui ignore l'outil repond une phrase polie et
# fait echouer la chaine EN SILENCE — c'est le faux-vert le plus cher.
USE_CASE_CHAINS = {
    # Court et nombreux : la vitesse prime, les outils ne servent pas.
    "speed": ["groq_allam", "groq_fast", "mistral_small", "openrouter_free",
              "lmstudio_native", "ollama_local"],
    "sentinel": ["groq_allam", "groq_fast", "gemini_flash", "mistral_small",
                 "lmstudio_native", "ollama_local"],
    "inspect": ["groq_allam", "groq_fast", "gemini_flash", "mistral_small",
                "lmstudio_native", "ollama_local"],
    # Echange soutenu : debit d'abord, puis souverainete.
    "collab": ["groq_fast", "mistral_small", "gemini_flash", "cohere_command_r",
               "lmstudio_native", "ollama_local"],
    "mesh": ["groq_fast", "mistral_small", "openrouter_free", "gemini_flash",
             "lmstudio_native", "ollama_local"],
    # Raisonnement : nemotron est un modele de RAISONNEMENT et il appelle.
    # nvidia_nemotron_super en tete : 120B mesure OK le 2026-08-28, quand la tete
    # precedente (nemotron :free, 30B) reste juste derriere en repli.
    "reasoning": ["nvidia_nemotron_super", "openrouter_free", "gemini_pro",
                  "mistral_large", "cohere_command_r_plus", "lmstudio_native",
                  "ollama_local"],
    "debate": ["nvidia_nemotron_super", "openrouter_free", "gemini_pro",
               "mistral_large", "cohere_command_r_plus", "lmstudio_native",
               "ollama_local"],
    "strategy": ["nvidia_nemotron_super", "openrouter_free", "gemini_pro",
                 "mistral_large", "cohere_command_r_plus", "lmstudio_native",
                 "ollama_local"],
    # Grande fenetre : qwen3.6-35b est le SEUL du parc a 262K.
    "context": ["openrouter_qwen_coder", "cohere_command_r_plus", "gemini_flash",
                "mistral_large", "lmstudio_native", "ollama_local"],
    "synthesis": ["openrouter_qwen_coder", "cohere_command_r_plus", "cohere_command_r",
                  "gemini_flash", "lmstudio_native", "ollama_local"],
    # Code : le local d'abord (illimite, aucun egress de source), cloud ensuite.
    "code": ["lmstudio_native", "openrouter_qwen_coder", "mistral_small",
             "openrouter_gpt_oss", "ollama_local", "llamacpp_local"],
    "mermaid": ["lmstudio_native", "openrouter_qwen_coder", "mistral_small",
                "openrouter_gpt_oss", "ollama_local", "llamacpp_local"],
    # Souverainete europeenne : Mistral, puis local. Aucun autre.
    "eu": ["mistral_small", "mistral_large", "lmstudio_native", "ollama_local",
           "llamacpp_local"],
    "general": ["mistral_small", "groq_fast", "gemini_flash", "openrouter_free",
                "cohere_command_r", "lmstudio_native", "ollama_local"],
    # INVARIANT : uniquement des slots `outils: True`, verifie par test NR.
    "orchestration": ["mistral_small", "groq_fast", "openrouter_free",
                      "lmstudio_native"],
    "tool_call": ["mistral_small", "groq_fast", "openrouter_free", "lmstudio_native"],
    # Agent de CODE (nokido/auto, passerelle :7777) : un tour = prompt + schemas d'outils
    # (~25 k jetons mesures pour opencode). Codestral en tete (code, appelle) ; groq_fast
    # (tpm 6000 declare) sera ecarte sur capacite ; lmstudio en dernier recours LOCAL.
    "agent_code": ["mistral_codestral", "mistral_small", "groq_fast", "openrouter_free",
                   "lmstudio_native"],
    # Conseiller souverain : free d'abord (Ollama Cloud), Claude EN DERNIER via repli_oauth (capacite
    # seulement). Pas de local : un avis fort. ORDRE FIGE (cf. call_cascade : ni usable_free ni DT).
    "conseil": ["ollama_cloud_ultra", "ollama_cloud_gptoss", "groq_gpt_oss_120b",
                "nvidia_nemotron_super", "mistral_large", "openrouter_free"],
}


def palier_ollama_cloud_ok(model_id: str) -> bool:
    """Vrai si `openai/<modele>` est dans OLLAMA_CLOUD_FREE (source unique : forge_provider_catalogue).

    Appele AU CHARGEMENT du module : sans la racine du depot dans sys.path (script ou job qui ne
    pose que `app/`), l'import `nokido_agent` tuait le routeur entier (mesure 24/10). On pose la
    racine comme les autres sites `nokido_agent.tools` (forge_autonomous_loops), sans changer la source.
    """
    try:
        from nokido_agent.tools.forge_provider_catalogue import OLLAMA_CLOUD_FREE
    except ModuleNotFoundError:
        import sys as _sys

        _racine = str(Path(__file__).resolve().parent.parent)
        if _racine not in _sys.path:
            _sys.path.insert(0, _racine)
        from nokido_agent.tools.forge_provider_catalogue import OLLAMA_CLOUD_FREE

    m = str(model_id).split("/", 1)[-1].strip().lower()
    return m in OLLAMA_CLOUD_FREE


# Garde a l'import : un slot ollama_cloud dont un modele sort du catalogue free est RETIRE (jamais choisi).
for _n in [n for n, c in PROVIDERS.items() if c.get("base_url") == "https://ollama.com/v1"]:
    if not all(palier_ollama_cloud_ok(m) for m in PROVIDERS[_n]["models"]):
        del PROVIDERS[_n]
        USE_CASE_CHAINS["conseil"] = [s for s in USE_CASE_CHAINS["conseil"] if s != _n]


# ── Repli OAuth de fin de cascade (owner 2026-09-25) ────────────────────────────
# « Au pire tu routes vers agy oauth ou claude code. » Mesure du jour : groq 403 (cle refusee),
# deepseek/cerebras/hf 402, mistral-large/medium/small hors palier (limite 0 req/min), zai/mammouth
# 429, locaux injoignables. L'ancien repli n'agissait que si TOUS les echecs etaient des 429, via un
# `gemini.cmd` code en dur en annoncant « gemini-2.5-pro » sans preuve. Desormais : fournisseurs
# DECLARES du proxy (gemini_cli = agy.exe, puis claude_cli), modele rendu = celui du fournisseur.
_REPLI_OAUTH = ("gemini_cli", "claude_cli")
_MARGE_PONT_S = 30  # au-dela du timeout de l'appel, le pont synchrone rend la main
# Liste BLANCHE : seul un echec de CAPACITE (le fournisseur ne PEUT pas servir) autorise le repli.
# PAS de « 403 » ni « forbidden » nus (debat CLAUDE<->AGY tour 2, 26/09, ACK-AUTOAMELIO) : un 403 de
# MODERATION de contenu cote fournisseur serait lu « capacite » et le prompt reroute = contournement d'un
# refus de contenu. Un 403 ne vaut capacite qu'avec un marqueur de palier ou de cle.
_ECHEC_CAPACITE = ("429", "rate limit", "rate_limit", "ratelimit", "resourceexhausted", "quota",
                   "402", "payment", "insufficient", "tier_not_allowed", "invalid_api_key", "invalid api key",
                   "401", "unauthorized", "ecartee", "indisponible", "unavailable", "cooldown", "timeout",
                   "timed out", "connection", "refused", "refusee", "reponse vide", "502", "503", "504",
                   # Depassement de TAILLE (audit ChatGPT 15/10, verifie : absent de la liste alors que le
                   # routeur documente le depassement de contexte de Codestral). Marqueurs PRECIS : jamais
                   # « context » ou « too large » seuls, qu'un refus de moderation pourrait contenir.
                   "413", "request too large", "payload too large", "request entity too large",
                   "context_length_exceeded", "context length", "maximum context", "context window",
                   "too many tokens", "prompt is too long")
# Plafond de replis OAuth par heure (debat tour 2) : sans lui, une panne large des API gratuites
# draine le quota des abonnements OAuth. Compte les TENTATIVES de repli, pas les reussites.
_REPLI_OAUTH_PLAFOND_H = 30
_REPLIS_RECENTS: list = []
# Un refus de GARDE ne reroute JAMAIS : la garde avait restreint la chaine (au local, souvent) ;
# rerouter vers le cloud la contournerait.
_REFUS_DE_GARDE = ("secretguard", "firewall", "pare-feu", "dlp", "injection", "security", "securite")


def repli_oauth_autorise(attempts, garde_a_parle: bool) -> bool:
    """Vrai seulement si AUCUNE garde n'a parle et si CHAQUE echec est un echec de capacite.
    Une cascade entierement ecartee (quota, disjoncteur, cooldown) n'a rien refuse : repli permis."""
    if garde_a_parle:
        return False
    for _slot, err in attempts:
        e = str(err).lower()
        if any(m in e for m in _REFUS_DE_GARDE) or not any(m in e for m in _ECHEC_CAPACITE):
            return False
    return True


def _demander_au_proxy(fournisseur: str, prompt: str, system: str, max_tokens: int, timeout: int) -> dict:
    """Appel SYNCHRONE d'un fournisseur declare du proxy. `call_cascade` est synchrone : meme pont
    `asyncio.run` que lmstudio_native, dans un fil dedie si une boucle tourne deja ici."""
    import asyncio
    import importlib

    _ap = importlib.import_module("nokido_agent.app.forge_agent_proxy")
    message = f"{system}\n\n{prompt}".strip() if system else prompt

    def _appel():
        return asyncio.run(_ap.ask(fournisseur, message, rag_context=False, max_tokens=max_tokens,
                                   timeout=timeout, raw=True))

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return _appel()
    import concurrent.futures as _cf

    # Pas de `with` : sa sortie attend la fin du fil MEME apres l'expiration de result(timeout),
    # et la borne ne protegerait rien. Le fil abandonne finit seul (le proxy borne son appel).
    import contextvars as _cv

    _ex = _cf.ThreadPoolExecutor(max_workers=1)
    try:
        # Un ThreadPoolExecutor ne copie pas les ContextVar : sans copy_context, le fil perdait l'acteur et le cas
        # d'usage, et le passeport ecrivait « direct » / INCONNU pour tout appel route ainsi (30/10).
        return _ex.submit(_cv.copy_context().run, _appel).result(timeout=timeout + _MARGE_PONT_S)
    finally:
        _ex.shutdown(wait=False)


def repli_oauth(attempts: list, garde_a_parle: bool, prompt: str, system: str, max_tokens: int,
                timeout: int, use_case: str, t0: float):
    """AGY puis Claude Code quand la cascade est epuisee par la CAPACITE. None si non permis ou si
    les deux echouent -- chaque echec est ajoute a `attempts` (dit, jamais avale)."""
    if not repli_oauth_autorise(attempts, garde_a_parle):
        return None
    maintenant = time.time()
    _REPLIS_RECENTS[:] = [t for t in _REPLIS_RECENTS if maintenant - t < 3600]
    if len(_REPLIS_RECENTS) >= _REPLI_OAUTH_PLAFOND_H:
        attempts.append(("repli_oauth", f"plafond horaire atteint ({_REPLI_OAUTH_PLAFOND_H}/h) -- pas de repli"))
        return None
    _REPLIS_RECENTS.append(maintenant)
    for fournisseur in _REPLI_OAUTH:
        try:
            r = _demander_au_proxy(fournisseur, prompt, system, max_tokens, max(timeout, 60)) or {}
        except Exception as exc:  # noqa: BLE001 - l'echec du repli est TRACE dans attempts
            attempts.append((fournisseur, f"{type(exc).__name__}: {str(exc)[:90]}"))
            continue
        texte = r.get("text") or ""
        if r.get("ok") and texte.strip():
            _emit_nervous_event("llm_response", {"provider": fournisseur, "use_case": use_case, "ok": True,
                                                 "fallback_reason": "cascade_capacite"})
            return {"ok": True, "text": texte, "provider": fournisseur, "model": r.get("model"),
                    "elapsed_ms": round((time.monotonic() - t0) * 1000, 1), "tokens": 0,
                    "use_case": use_case, "attempts": attempts,
                    "note": f"repli OAuth {fournisseur} (cascade epuisee par la capacite)"}
        attempts.append((fournisseur, str(r.get("error") or "reponse vide")[:100]))
    return None


# ── État des providers ────────────────────────────────────────────────────────


# Slots LOCAUX : leur is_available doit refleter la readiness REELLE (backend sert
# MAINTENANT), pas juste breaker/rpm. Sinon la cascade choisit un local cold ->
# cold-load 7B iGPU -> wedge (observe sur router_local, 120s). Sonde cachee 30s,
# fail-fast ; ollama = modele RESIDENT (/api/ps), autres serveurs = /models repond.
_LOCAL_SLOTS = {"ollama_local", "ollama_mimo_v2", "llamacpp_local", "lmstudio_native", "docker_local"}
_LOCAL_READY_CACHE: dict = {}
_LOCAL_READY_TTL = float(os.environ.get("LAFORGE_ROUTER_READY_TTL", "30"))


def _slot_local_ready(name: str, base_url: str, refresh: bool = True) -> bool:
    """Backend local sert MAINTENANT ? Cache (ts, ok, modele_CHARGE) TTL court.
    Capte AUSSI le modele reellement resident -> _resident_local_model l'utilise pour
    router la cascade vers LUI (pas le models[0] force = qwen-7b) => zero cold-load.

    refresh=False : chemin LISTING DE STATUT — rend le dernier verdict connu (meme
    perime) SANS sonder. Une sonde live coute jusqu'a 2s par slot froid et, sommee
    sequentiellement sur les 5 slots locaux, bloquait /api/agents >4s (et l'event-loop
    du hub, handle_list_providers n'ayant pas de to_thread). Le routage garde
    refresh=True (readiness FRAICHE avant d'envoyer du trafic vers un local)."""
    hit = _LOCAL_READY_CACHE.get(name)
    now = time.monotonic()
    if hit and now - hit[0] < _LOCAL_READY_TTL:
        return hit[1]
    if not refresh:
        return bool(hit[1]) if hit else False
    ok = False
    model = ""
    try:
        from nokido_agent.app.forge_agent_proxy import _http_ready  # reuse (lazy = pas de circular import)

        if name.startswith("ollama"):
            import json as _j
            import urllib.request as _ur

            with _ur.urlopen("http://localhost:11434/api/ps", timeout=2.0) as _r:
                _models = (_j.loads(_r.read()) or {}).get("models") or []
            # gen-ready = modele RESIDENT non purement-embedding (nomic seul != qwen pret).
            _gen = [m.get("name", "") for m in _models if "embed" not in (m.get("name", "").lower())]
            if _gen:
                ok, model = True, "ollama/" + _gen[0]  # route vers le CHARGE (LiteLLM prefix)
        elif name == "lmstudio_native":
            # LM Studio JIT-load : /v1/models = TELECHARGES, pas CHARGES. Exiger un LLM
            # reellement 'loaded' (API native) et router vers CE modele (sinon cold-load).
            import json as _j
            import urllib.request as _ur

            _tok = ""
            try:
                from nokido_agent.app.forge_secrets import get_secret as _gs

                _tok = _gs("LMSTUDIO_TOKEN") or ""
            except Exception:  # noqa: BLE001
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1001, exc_info=True)
            _b = base_url.rstrip("/").rsplit("/v1", 1)[0]
            _rq = _ur.Request(_b + "/api/v0/models", headers={"Authorization": "Bearer " + _tok} if _tok else {})
            with _ur.urlopen(_rq, timeout=2.0) as _r2:
                _ms = (_j.loads(_r2.read()) or {}).get("data") or []
            _gen = [m.get("id", "") for m in _ms if m.get("state") == "loaded" and m.get("type") != "embeddings"]
            if _gen:
                ok, model = True, _gen[0]  # id exact du modele charge dans LM Studio
        else:
            ok = _http_ready(base_url.rstrip("/") + "/models", timeout=2.0)
    except Exception:  # noqa: BLE001  (indispo = pas pret, jamais crasher le routage)
        ok, model = False, ""
    _LOCAL_READY_CACHE[name] = (now, ok, model)
    return ok


def _resident_local_model(name: str) -> str:
    """Modele local reellement CHARGE (capte par _slot_local_ready), '' sinon."""
    hit = _LOCAL_READY_CACHE.get(name)
    return hit[2] if hit and len(hit) > 2 else ""


def _modele_servi(resp) -> str:
    """Le modele que le FOURNISSEUR dit avoir servi (`resp.model`), sinon "UNKNOWN".

    Audit ChatGPT web du 15/10, verifie : les retours ne portaient que le modele DEMANDE
    (`slot.config["models"][0]`, ou le resident local) -- un alias dynamique cote fournisseur
    faussait l'attribution des scores et des limites. Jamais deduit de la configuration."""
    m = getattr(resp, "model", None)
    return str(m) if m else "UNKNOWN"


def _enregistrer_jetons(provider: str, entree: int, sortie: int) -> None:
    """Ecrit l'effort dans token_events (sandbox/token_usage.db) par l'enregistreur existant."""
    from nokido_agent.app.forge_token_watchdog import record_tokens
    record_tokens(provider, entree, sortie, session_id="llm_router")


def _emettre_effort(provider: str, resp) -> bool:
    """EMETTEUR de l'effort LLM (18/10) : token_events avait un recepteur et 0 ligne, personne n'ecrivait.

    Usage illisible -> rien d'emis (UNKNOWN n'est pas 0 jeton). Ne leve jamais : un emetteur
    ne fait pas echouer un appel LLM ; son echec est journalise, pas tu."""
    usage = getattr(resp, "usage", None)
    entree = getattr(usage, "prompt_tokens", None)
    sortie = getattr(usage, "completion_tokens", None)
    if not isinstance(entree, int) or not isinstance(sortie, int):
        return False
    try:
        _enregistrer_jetons(provider, entree, sortie)
        return True
    except Exception as e:  # noqa: BLE001
        import logging  # noqa: PLC0415 -- le module n'a pas de logger au niveau module
        logging.getLogger(__name__).warning("[effort] token_events non ecrit pour %s : %s", provider,
                                            type(e).__name__)
        return False


def capacite_epuisee(provider: str) -> str | None:
    """Motif si la capacite OBSERVEE du fournisseur est FRAICHE et epuisee (un compteur restant a 0 avant une
    reinitialisation a venir), sinon None. INCONNU, PERIMEE, compteur non lu ou lecteur en panne -> None : on n'ecarte
    jamais un slot sur un inconnu (bb:p2_capacite_fournisseur_observee_0925, 19/10)."""
    try:
        from nokido_agent.app.forge_quota_tracker import capacite_observee
        cap = capacite_observee(provider)
    except Exception:  # noqa: BLE001  # muet-ok : lecteur en panne = inconnu, le slot reste candidat
        return None
    if cap.get("etat") != "FRAICHE":
        return None
    reinit = {k.replace("reinit_", ""): v for k, v in (cap.get("reinitialisation") or {}).items()}
    for nom, c in (cap.get("compteurs") or {}).items():
        if nom.startswith("restant_") and c.get("etat") == "CONNU" and c.get("valeur") == 0:
            r = reinit.get(nom.replace("restant_", ""), {})
            if r.get("etat") != "CONNU" or float(r.get("dans_s") or 0) > 0:
                return "%s a 0 (capture FRAICHE de %s s)" % (nom, cap.get("age_s"))
    return None


def _noter_ttft(slot, t_appel: float) -> None:
    """TTFT mesure (de l'envoi a la reponse) vers le slot qui sait l'enregistrer ; un slot sans record_ttft (double
    de test, autre type de slot) n'est pas casse -- la mesure manque, elle ne s'invente pas."""
    f = getattr(slot, "record_ttft", None)
    if callable(f):
        f((time.monotonic() - t_appel) * 1000)


def _capter_capacite(provider: str, source) -> None:
    """Capacite OBSERVEE du fournisseur (en-tetes x-ratelimit-*, 2026-10-02).

    Observation seule : le routage n'en depend pas. Ne leve jamais -- un capteur ne fait
    pas echouer un appel LLM (cf. forge_quota_tracker.capturer_reponse)."""
    try:
        from nokido_agent.app.forge_quota_tracker import capturer_reponse
        capturer_reponse(provider, source)
    except Exception:  # noqa: BLE001  # muet-ok : capturer_reponse journalise ses propres echecs
        pass


class ProviderSlot:
    """État runtime d'un provider — quota tracking + cooldown."""

    def __init__(self, name: str, config: dict) -> None:
        """Init.

        Args:
            name: Description.
            config: Description.
        """
        self.name = name
        self.config = config
        self._calls = []  # timestamps des appels
        self._cooldown = 0.0  # timestamp fin de cooldown (rate-limit)
        self._failures = 0
        self._cooldown_modeles: dict = {}  # modele -> fin de cooldown (429)
        # Circuit breaker unifie (audit Gemini 2026-04)
        # Seuil 5 failures + recovery 120s (plus permissif que l'existant 3 failures)
        self._breaker = CircuitBreaker(
            f"llm_router::{name}",
            fail_threshold=5,
            recovery_time=120.0,
        )

    @property
    def env_key_name(self) -> str:
        """Env key name."""
        return self.config.get("env_key", "")

    @property
    def api_key(self) -> str:
        """Api key (rotation-aware : 1re clé saine du pool, '' si toutes mortes)."""
        k = self.env_key_name
        if not k:
            return "local"
        try:
            from nokido_agent.app.forge_key_rotation import resolve as _rot

            _m, _rk = _rot(k)
            if _m:
                return _rk or ""
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1112, exc_info=True)
        try:
            from nokido_agent.app.forge_secrets import get_secret as _gs

            return _gs(k) or ""
        except Exception:
            return os.environ.get(k, "")

    def resolved_base_url(self) -> Optional[str]:
        """base_url avec {account_id} resolu depuis account_env_key (coffre, puis env) ; None si le compte manque.
        METHODE, pas propriete : le livrable AGY 166013249 avait deplace le @property d'is_configured sur elle
        (tous les slots « configures », TypeError a chaque appel) -- NR test_cloudflare_chat_provider_nr."""
        base = self.config.get("base_url")
        if not base:
            return None
        acc_key = self.config.get("account_env_key", "")
        if acc_key and "{account_id}" in base:
            try:
                from nokido_agent.app.forge_secrets import get_secret as _gs
                acc = _gs(acc_key) or os.environ.get(acc_key, "")
            except Exception:
                acc = os.environ.get(acc_key, "")
            if not acc:
                return None
            return base.replace("{account_id}", acc)
        return base

    @property
    def is_configured(self) -> bool:
        """Is configured (rotation-aware : False si pool géré mais toutes les clés mortes -> skip)."""
        acc_key = self.config.get("account_env_key", "")
        if acc_key:
            try:
                from nokido_agent.app.forge_secrets import get_secret as _gs
                if not (_gs(acc_key) or os.environ.get(acc_key, "")):
                    return False
            except Exception:
                if not os.environ.get(acc_key, ""):
                    return False
        k = self.env_key_name
        if not k:
            return True  # local — toujours dispo
        try:
            from nokido_agent.app.forge_key_rotation import resolve as _rot

            _m, _rk = _rot(k)
            if _m:
                return bool(_rk)
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1133, exc_info=True)
        try:
            from nokido_agent.app.forge_secrets import get_secret as _gs

            return bool(_gs(k))
        except Exception:
            return bool(os.environ.get(k, ""))

    @property
    def is_available(self) -> bool:
        """Dispo pour ROUTER du trafic : readiness locale FRAICHE (sonde live)."""
        return self._is_available(refresh=True)

    def _is_available(self, refresh: bool = True) -> bool:
        """Verdict de disponibilite. refresh=False = LISTING de statut (dernier etat
        connu, aucune sonde live -> non bloquant)."""
        if not self.is_configured:
            return False
        if time.monotonic() < self._cooldown:
            return False
        if self._failures >= 3:
            # Reset après 5 min
            return False
        # Circuit breaker unifie (audit Gemini 2026-04)
        if not self._breaker.allow():
            return False
        # Slots locaux : exiger la readiness REELLE (backend sert MAINTENANT) pour ne
        # jamais router vers un local cold/mort qui cold-load (7B iGPU = wedge 120s).
        if self.name in _LOCAL_SLOTS and not _slot_local_ready(
                self.name, self.config.get("base_url", ""), refresh=refresh):
            return False
        # Capacite OBSERVEE (19/10) : seule une capture FRAICHE epuisee ecarte ; un inconnu n'ecarte jamais.
        if capacite_epuisee(self.name):
            return False
        if quota_constate(self.name, self.config.get("models", [])):
            return False
        return self._within_rpm()

    def _within_rpm(self) -> bool:
        """Within rpm."""
        now = time.monotonic()
        self._calls = [t for t in self._calls if now - t < 60]
        return len(self._calls) < self.config.get("rpm", 30)

    def record_call(self, ttft_ms: float | None = None) -> None:
        """Compte l'appel (debit) AVANT l'envoi. Le registre de confiance ne recoit une latence que MESUREE, apres une
        reponse reussie (record_ttft) -- 20/10 : la latence de CONFIGURATION y passait pour une mesure, echecs compris."""
        self._calls.append(time.monotonic())
        self._failures = 0
        self._breaker.record_success()
        if ttft_ms is not None:
            self.record_ttft(ttft_ms)

    def record_ttft(self, ttft_ms: float) -> None:
        """TTFT MESURE (horloge monotone, de l'envoi a la reponse) apres une reponse reussie -> registre de confiance,
        selon son contrat (« apres chaque reponse reussie avec le TTFT mesure »)."""
        try:
            from nokido_agent.app.forge_trust_score import TrustScoreRegistry

            TrustScoreRegistry.get().record_success(self.name, float(ttft_ms))
        except Exception as e:  # noqa: BLE001
            import logging as _lg

            # Chemin CHAUD : deduplication, sinon le remede noierait le journal.
            _n = getattr(self, "_pertes_trust", 0) + 1
            self._pertes_trust = _n
            if _n == 1 or _n % 200 == 0:
                _lg.getLogger(__name__).warning(
                    "[router] succes de %s NON compte au trust score (%s: %s) — %d "
                    "fois | consequence: le routage decide sur un score PERIME, et un "
                    "provider fiable peut rester deconsidere",
                    self.name, type(e).__name__, str(e)[:70], _n)

    def modele_actif(self) -> str:
        """Premier modele du slot hors cooldown (models[0] si tous le sont)."""
        now = time.monotonic()
        modeles = self.config["models"]
        return next((m for m in modeles if self._cooldown_modeles.get(m, 0.0) <= now), modeles[0])

    def record_rate_limit(self, retry_after: float = 60.0, model: str = "") -> None:
        """429 : ecarte le seul `model` tant qu'un autre modele du slot reste servable.

        Sans `model`, avec un modele hors liste (resident local) ou quand tous sont
        ecartes : cooldown du slot entier.
        """
        now = time.monotonic()
        modeles = self.config.get("models", [])
        if model in modeles:
            self._cooldown_modeles[model] = now + retry_after
            if any(self._cooldown_modeles.get(m, 0.0) <= now for m in modeles):
                return
        self._cooldown = now + retry_after

    def record_failure(self) -> None:
        """Record failure."""
        self._failures += 1
        self._breaker.record_failure()
        try:
            from nokido_agent.app.forge_trust_score import TrustScoreRegistry

            TrustScoreRegistry.get().record_failure(self.name)
        except Exception as e:  # noqa: BLE001
            import logging as _lg

            _n = getattr(self, "_pertes_trust", 0) + 1
            self._pertes_trust = _n
            if _n == 1 or _n % 200 == 0:
                _lg.getLogger(__name__).warning(
                    "[router] ECHEC de %s NON compte au trust score (%s: %s) — %d "
                    "fois | consequence: un provider defaillant garde un bon score et "
                    "continuera d'etre elu", self.name, type(e).__name__, str(e)[:70], _n)

    def status(self) -> dict:
        """Status."""
        now = time.monotonic()
        self._calls = [t for t in self._calls if now - t < 60]
        cooldown_s = max(0, self._cooldown - now)
        return {
            "name": self.name,
            "configured": self.is_configured,
            "available": self._is_available(refresh=False),
            "calls_last_min": len(self._calls),
            "rpm_limit": self.config.get("rpm", 30),
            "cooldown_s": round(cooldown_s, 1),
            "failures": self._failures,
            "latency_ms": self.config.get("latency", 1000),
            "ring": self.config.get("ring", 8),
            "note": self.config.get("note", ""),
            "models": self.config.get("models", [])[:2],
            "breaker_status": self._breaker.status,
        }


# ── Routeur principal ─────────────────────────────────────────────────────────


def _appliquer_force(chain: list, forced_provider: str) -> list:
    """Met `forced_provider` en tete de `chain` s'il y figure DEJA ; sinon chaine inchangee (B90-1 etape 2)."""
    if forced_provider and forced_provider in chain:
        return [forced_provider] + [s for s in chain if s != forced_provider]
    return list(chain)


class LLMRouter:
    """
    Routeur LLM Ring 8 — cascade multi-providers via LiteLLM.
    Sélectionne automatiquement le meilleur provider disponible
    selon le cas d'usage, le quota restant et la latence.
    """

    def __init__(self) -> None:
        """Init."""
        self._slots = {name: ProviderSlot(name, cfg) for name, cfg in PROVIDERS.items()}

    def _select_slot(self, use_case: str = "general", exclure=()) -> Optional[ProviderSlot]:
        """Sélectionne le slot avec meilleur TrustScore parmi les disponibles — §ROUTE:BEST.

        `exclure` : slots deja entendus, a ne pas re-servir. MESURE 2026-08-26 (premiere
        passe reelle du rendement collectif) : sans ce parametre, les N tentatives d'un
        fanout partaient TOUTES au meme modele -- la cascade rend toujours le meilleur
        slot disponible, et rien ne permettait d'en demander un autre. Comme les voix se
        comptent par FAMILLE DE MODELE (`forge_swarm_evidence.groupe_independance`),
        `voix_independantes` plafonnait a 1 et toute politique exigeant 2 voix ne pouvait
        JAMAIS conclure : 5 reponses justes sur 6, zero acceptee.

        Defaut vide : aucun appelant existant ne change de comportement.
        """
        exclus = {str(x) for x in (exclure or ())}
        chain = chaine_active(use_case)
        available = [n for n in chain
                     if n not in exclus and self._slots.get(n) and self._slots[n].is_available]
        if not available:
            # Le repli local reste, SAUF s'il a deja parle : rendre None dit « plus de
            # diversite disponible », ce qui est vrai, au lieu de re-servir une voix
            # deja entendue en la faisant passer pour une seconde.
            return None if "ollama_local" in exclus else self._slots.get("ollama_local")
        # §ROUTE:BEST — TrustScoreRegistry si >= 2 candidats
        if len(available) >= 2:
            try:
                from nokido_agent.app.forge_trust_score import TrustScoreRegistry

                best = TrustScoreRegistry.get().best_provider(available)
                return self._slots.get(best, self._slots.get(available[0]))
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1286, exc_info=True)
        return self._slots.get(available[0])

    def call_cascade(
        self,
        prompt: str,
        use_case: str = "general",
        max_tokens: int = 500,
        temperature: float = 0.7,
        system: str = "",
        timeout: int = 30,
        max_attempts: int = 5,
        json_mode: bool = False,
        inject_persona: bool = True,
        session_id: str = "",
        turn: int = 0,
        force_local: bool = False,
        forced_provider: str = "",
    ) -> dict:
        """Cascade reelle : itere sur la chain entiere jusqu'a une reussite.

        Marque chaque echec via record_failure(). Si un slot est rate-limited
        ou retourne 'Invalid API Key', on passe au suivant.

        Args:
            prompt: Prompt utilisateur
            use_case: Cas d'usage (cle de USE_CASE_CHAINS)
            max_tokens, temperature, system, timeout: standard
            max_attempts: limite de slots a tenter (defaut 5)

        Returns:
            {ok, text, provider, model, elapsed_ms, tokens, attempts: [(slot, error)]}
        """
        t0 = time.monotonic()

        # ── Routage sémantique LAZY (switchboard PR-A) ─────────────────────────────────
        # use_case="auto" → semantic_route(bge-m3) déduit le use_case depuis l'intent.
        # Opt-in (sentinelle) : zéro coût embed sur les appels normaux. Fallback general.
        if use_case == "auto":
            try:
                from nokido_agent.app.forge_semantic_route import semantic_route

                use_case = semantic_route(prompt)[0]
            except Exception:
                use_case = "general"

        chain = list(chaine_active(use_case))
        # B90-1 lot 2 P0 (16/12) : un use_case CRITIQUE ne tente que des slots qualifies ; aucun -> refus dit.
        _qualifies = _chaine_critique(use_case, chain)
        if _qualifies is not chain:
            if not _qualifies:
                return {"ok": False, "text": "", "provider": None, "attempts": [],
                        "elapsed_ms": int((time.monotonic() - t0) * 1000),
                        "error": "tache critique %r : aucun slot qualifie dans ce routeur (garde anti-Goodhart, "
                                 "forge_route_solver) -- refus, jamais un repli non qualifie" % use_case}
            chain = _qualifies

        # B90-1 etape 2 (16/12, d'apres AGY b22520aac) : slot prefere en tete, APRES le filtrage critique --
        # un slot exclu ne rentre jamais par le forcage. NR test_call_cascade_forced_provider_nr.py.
        chain = _appliquer_force(chain, forced_provider)
        _force_actif = bool(forced_provider) and forced_provider in chain

        # ── Priority FREE (Lot Gemini 2026-06-16) ──────────────────────────────────────
        # Si on a des slots gratuits disponibles, on peut les remonter en tête de chain
        # pour économiser les quotas Cloud payants sur les tâches courantes.
        # Bypassé si use_case=reasoning/complex ou force_local.
        if use_case not in ("reasoning", "complex", "conseil") and not force_local and not _force_actif:
            try:
                free_slots = self.usable_free()
                if free_slots:
                    # On insère les free_slots en tête s'ils font partie de la chaîne.
                    chain_free = [p for p in free_slots if p in chain]
                    chain_rest = [p for p in chain if p not in free_slots]
                    chain = chain_free + chain_rest
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1346, exc_info=True)

        # ── AXE 2 : CAPACITÉ (TRANSPORT ≠ APPLICATIF) ──────────────────────────
        # Une tâche (même triviale) qui exige un PAT ou un accès réseau authentifié
        # (ex: github) n'est pas "locale". Elle doit être exécutée par un agent (Claude/Antigravity).
        import re
        if re.search(r"\b(gh_run|github|gh api|pull request|pr|issue|pat)\b", prompt, re.IGNORECASE):
            force_local = False
            _cloud_slots = tuple(
                s for s, cfg in PROVIDERS.items()
                if s not in _LOCAL_SLOTS and not (cfg or {}).get("perime")
            )
            chain = (
                [s for s in chain if s in _cloud_slots]
                + [s for s in chain if s not in _cloud_slots]
                or list(_cloud_slots[:1])
            )
            import logging
            logging.getLogger("Nokido.Router").info("[capability] Tâche requiert réseau/PAT -> force_local annulé, escalade vers cloud")

        # ── force_local : grille DÉTERMINISTE (PEUT, binaire) demandée par l'appelant ──
        # Tâches stratégiques/sécurité (ex. CLI /secure) : on garde le routage qualité
        # ENTRE slots locaux (ordre de la chain préservé) mais zéro slot cloud, quelle
        # que soit la décision sémantique. Complète cortisol (quota) et firewall (DLP),
        # qui restent actifs plus bas. Cf. règle d'or sémantique vs grille déterministe.
        if force_local:
            _local_slots = ("ollama_local", "llamacpp_local", "lmstudio_native", "ollama_mimo_v2", "docker_local")
            chain = [s for s in chain if s in _local_slots] or ["ollama_local"]

        # ── Persona Nokido unifiée (AXE 8 PR-3) ───────────────────────────────────────
        # Englobe le system fourni dans la voix canonique (idempotent via marqueur).
        # La persona porte gestion-tokens + conditionnement succès/échec (mood).
        if inject_persona and "[LAFORGE_PERSONA]" not in (system or ""):
            try:
                from nokido_agent.app.forge_persona_engine import nokido_system

                system = nokido_system(role_overlay=system, ring=3, turn=turn, session_id=session_id)
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1377, exc_info=True)

        # ── JSON Mode : Phase 6 Structured Agentic Trajectory ──────────────────────────
        # Force LLM to produce strict JSON-RPC 2.0 (no prose). Auto-injecté system prompt.
        if json_mode:
            try:
                from nokido_agent.app.forge_trajectory import SYSTEM_PROMPT_JSON_MODE

                system = (system + "\n\n" + SYSTEM_PROMPT_JSON_MODE).strip() if system else SYSTEM_PROMPT_JSON_MODE
                temperature = min(temperature, 0.2)  # baisse hallucination
            except ImportError:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1388, exc_info=True)

        # ── Skip providers flagged dead_end (motivation Phase 6) ───────────────────────
        try:
            from nokido_agent.app.forge_motivation import is_dead_end

            chain = [s for s in chain if not is_dead_end(f"llm_call:{s}", use_case)]
        except ImportError:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1396, exc_info=True)

        # ── Skip providers dont quota mensuel est epuise (post 2026-06-15) ─────────────
        # Note : forge_provider_quota check via token_usage table (source-of-truth
        # log_call). Permet d'exclure claude_agent_sdk/claude_cli en cas de quota
        # Agent SDK Anthropic atteint, sans violer leur ToS.
        try:
            from nokido_agent.app.forge_provider_quota import filter_chain as _quota_filter

            before = list(chain)
            chain = _quota_filter(chain, threshold=1.0)
            skipped = set(before) - set(chain)
            if skipped and (hasattr(self, "log") or hasattr(self, "logger")):
                _logger = getattr(self, "log", getattr(self, "logger", None))
                if _logger:
                    _logger.info(f"[QUOTA] skip {len(skipped)} providers epuises : {sorted(skipped)}")
        except ImportError:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1413, exc_info=True)

        # ── Skip providers locaux dont le modele est trop lourd pour cet hote ─────────
        # forge_host_capabilities verifie VRAM/RAM dispo vs MODEL_FOOTPRINT_GB.
        # Ex : sur iGPU Radeon 780M, qwen32b inviable -> on prefere cloud directement
        # plutot que voir Ollama crasher OOM.
        try:
            from nokido_agent.app.forge_host_capabilities import can_run_locally

            local_providers = {"ollama_local", "llamacpp_local", "lmstudio_native", "ollama_mimo_v2"}
            local_chain = [p for p in chain if p in local_providers]
            if local_chain:
                # Map provider -> model representatif (a affiner via PROVIDER_SPECS)
                provider_default_model = {
                    "ollama_local": "qwen2.5-coder:7b-instruct-q4_K_M",
                    "llamacpp_local": "qwen2.5-coder:7b-instruct-q4_K_M",
                    "lmstudio_native": "qwen2.5-coder:7b-instruct-q4_K_M",
                    "ollama_mimo_v2": "mimo-v2-omni",
                }
                _filtered = list(chain)
                for p in local_chain:
                    model = provider_default_model.get(p, "")
                    if model:
                        ok, _reason = can_run_locally(model)
                        if not ok and p in _filtered:
                            _filtered.remove(p)
                if _filtered != chain:
                    _skipped_local = set(chain) - set(_filtered)
                    chain = _filtered
                    if hasattr(self, "log") or hasattr(self, "logger"):
                        _logger = getattr(self, "log", getattr(self, "logger", None))
                        if _logger:
                            _logger.info(f"[HOST_CAP] skip locaux trop lourds : {sorted(_skipped_local)}")
        except ImportError:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1447, exc_info=True)

        # ── Curiosity injection auto : si frustration sur use_case, inject exploration ──
        try:
            from nokido_agent.app.forge_motivation import _list_failures_for_target, FRUSTRATION_CURIOSITY, curiosity_prompt

            fails = _list_failures_for_target(use_case)
            top_fail = max((f for f in fails), key=lambda x: x.get("count", 0), default=None)
            if top_fail and top_fail.get("count", 0) >= FRUSTRATION_CURIOSITY:
                injection = curiosity_prompt(
                    method=top_fail["method"],
                    target=use_case,
                    error=top_fail.get("last_error", ""),
                    fail_count=top_fail["count"],
                )
                system = (system + "\n\n" + injection).strip() if system else injection
        except (ImportError, Exception):
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1464, exc_info=True)

        # ── Récepteur endocrinien CORTISOL : si quotas cloud sous stress, force local ──
        # Boucle autopoïétique : forge_token_monitor.daily_report émet CORTISOL_QUOTA_CLOUD,
        # forge_health_diagnostic la propage. Quand level > 0.5, on filtre la chain
        # pour ne garder que les slots locaux. Décay automatique fait revenir cloud.
        try:
            from nokido_agent.app.forge_endocrine import read as _hormone_read

            cortisol = _hormone_read("CORTISOL_QUOTA_CLOUD")
            if cortisol > 0.5:
                # gemini_cli = AGY (agy.exe, abonnement owner = GRATUIT) : echappatoire
                # cloud-qualite sous stress budget, sans toucher au budget $ (owner 23/07).
                _loc = ("ollama_local", "llamacpp_local", "lmstudio_native", "docker_local")
                try:  # LOT 2 : AGY reste echappatoire seulement si sa charge est MESUREE disponible
                    from nokido_agent.app.forge_econome import etat_agy as _etat_agy
                    _agy_ok = _etat_agy() == "DISPONIBLE"
                except Exception:
                    _agy_ok = False
                local_only = [s for s in chain if s in _loc or (_agy_ok and s == "gemini_cli")]
                if local_only:
                    chain = local_only
                    if hasattr(self, "log") or hasattr(self, "logger"):
                        getattr(self, "log", None) or getattr(self, "logger", None) and (
                            self.log if hasattr(self, "log") else self.logger
                        ).info(f"[router] CORTISOL={cortisol:.2f} > 0.5 → local-only cascade")
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1485, exc_info=True)

        # ── Hybrid topology via SemanticFirewall existant (Nokido v16.5+) ──
        # Utilise le firewall 4 couches deja implemente (forge_semantic_firewall.py):
        #   - redact_text() pour PII/secrets/paths
        #   - detect_injection() pour prompt injection
        #   - canary generation pour detection leak
        # Si DLP triggered ou injection detectee, force le routage local uniquement.
        dlp_triggered = False
        injection_detected = False
        garde_a_parle = False  # vrai des que le pare-feu refuse/restreint : interdit le repli OAuth
        try:
            from nokido_agent.app.forge_semantic_firewall import get_firewall

            fw = get_firewall()
            # On route en "cloud" par defaut pour laisser le FW decider de la redaction.
            # Si une substitution DLP a lieu OU injection detectee -> chain local-only.
            pf = fw.pre_flight(prompt, context=system, ring=3, provider="auto")
            dlp_triggered = pf.dlp_triggered
            injection_detected = pf.injection
            garde_a_parle = (not pf.ok) or bool(pf.dlp_triggered) or bool(pf.injection)
            if not pf.ok or pf.dlp_triggered:
                local_only = [s for s in chain if s in ("ollama_local", "llamacpp_local")]
                if local_only:
                    chain = local_only
                else:
                    # L4 (2026-09-12) — LE REPLI QUI N'EXISTAIT PAS.
                    # Quand aucun slot local n'est dans la chaine, `chain` restait
                    # INCHANGEE : un prompt dont le DLP venait de se declencher
                    # partait au cloud EN CLAIR, sans que rien ne le dise. Et ce
                    # n'est pas un cas rare — les backends locaux sont mesures hors
                    # service (`:11434` expire, `:8091`/`:8099` fermes), donc c'est
                    # le cas NOMINAL.
                    #
                    # ⚠️ `pf.safe_task` ne peut PAS servir de repli : mesure du
                    # jour, `pre_flight` ne redige JAMAIS. Il rend `ok=False` et un
                    # `safe_task` VIDE des que le DLP mord, et le prompt original
                    # inchange sinon. C'est un garde BINAIRE, pas un redacteur —
                    # contrairement a ce qu'annonce le protocole documente
                    # (`CLAUDE.md` §5 : « safe_task [...] redige, PII remplacees par
                    # placeholders »). Suivre cette doc aurait envoye un prompt VIDE
                    # au modele a chaque detection.
                    #
                    # On redige donc avec `redact_text`, qui lui substitue vraiment
                    # (verifie : une IP devient `[IP_INTERNAL_1]`), et on part avec
                    # la version redigee plutot qu'en clair. Rediger degrade la
                    # requete ; l'envoyer en clair perd le secret.
                    # ⚠️ CE MODULE N'A PAS DE `logger` GLOBAL (il utilise `_lg`
                    # local, cf. L906/L935). Les trois appels ci-dessous, ecrits
                    # avec `logger`, levaient un NameError — au moment PRECIS ou
                    # le garde devait dire qu'une donnee sensible partait au
                    # cloud non protegee. Et le `except ImportError` englobant ne
                    # rattrape pas un NameError : le garde ne se taisait pas, il
                    # CASSAIT l'appel. Troisieme occurrence du meme defaut dans
                    # la journee (cf. `forge_tool_annotations`, garde RSS du
                    # wrapper de job) : un garde AGIT d'abord, journalise ENSUITE,
                    # et son journal NE LEVE JAMAIS.
                    import logging as _lg_dlp

                    _log_dlp = _lg_dlp.getLogger(__name__)
                    try:
                        from nokido_agent.app.forge_semantic_firewall import redact_text

                        _redige, _map = redact_text(prompt)
                        if _map:
                            _log_dlp.warning(
                                "[router] DLP declenche et AUCUN slot local disponible "
                                "— %d donnee(s) sensible(s) redigee(s) avant envoi cloud "
                                "(motif: %s)", len(_map), pf.reason or "dlp")
                            prompt = _redige
                        else:
                            _log_dlp.error(
                                "[router] DLP declenche, AUCUN slot local, et la "
                                "redaction n'a RIEN substitue — le prompt part au "
                                "cloud tel quel (motif: %s)", pf.reason or "dlp")
                    except Exception as _re:  # noqa: BLE001
                        _log_dlp.error(
                            "[router] DLP declenche, aucun slot local, redaction "
                            "INDISPONIBLE (%s: %s) — envoi cloud NON protege",
                            type(_re).__name__, str(_re)[:90])
        except ImportError:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1566, exc_info=True)
        # ────────────────────────────────────────────────────────────────

        # ── DT Router : préférence apprise, priorité sur chain statique ──────
        try:
            from nokido_agent.app.forge_llm_router_dt import route_with_dt

            _dt_prov, _dt_conf, _dt_src = route_with_dt(use_case, prompt)
            if _dt_prov and _dt_conf >= 0.6 and _dt_prov in chain and use_case != "conseil":
                chain = [_dt_prov] + [s for s in chain if s != _dt_prov]
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1577, exc_info=True)
        # ─────────────────────────────────────────────────────────────────────

        attempts = []
        real_attempts = 0
        file_slots = list(chain)  # reordonnable APRES la position courante (repli contexte)

        for rang, slot_name in enumerate(file_slots):
            if real_attempts >= max_attempts:
                break
            slot = self._slots.get(slot_name)
            if not slot:
                attempts.append((slot_name, "slot inexistant"))
                continue
            if not slot.is_available:
                # Cause REELLE, dans l'ordre de _is_available. Le motif
                # "RPM limit" etait un else fourre-tout : le 2026-08-16 il a
                # masque 10 jours un runner Ollama casse, les slots locaux
                # sortant available=false faute de modele RESIDENT, pas par quota.
                # Un motif qui ne decrit pas sa cause cache la prochaine panne.
                if not slot.is_configured:
                    reason = "non configure"
                elif time.monotonic() < slot._cooldown:
                    reason = "cooldown %ds" % int(slot._cooldown - time.monotonic())
                elif getattr(slot, "_failures", 0) >= 3:
                    reason = "trop d echecs (%d)" % slot._failures
                elif getattr(slot, "_breaker", None) is not None and not slot._breaker.allow():
                    reason = "circuit ouvert"
                elif slot_name in _LOCAL_SLOTS:
                    _hit = _LOCAL_READY_CACHE.get(slot_name)
                    reason = ("backend local sans modele resident"
                              if (_hit is not None and not _hit[1])
                              else "backend local non pret")
                else:
                    reason = "indisponible (cause indeterminee)"
                attempts.append((slot_name, reason))
                continue

            real_attempts += 1
            model = ""  # lu par le `except` : jamais celui du slot precedent

            # Tentative avec ce slot
            # ── SCAN OUTBOUND (session5 — forge_secret_guard) ──────────────
            _is_local = slot_name in ("ollama_local", "llamacpp_local", "lmstudio_native", "docker_local")
            try:
                from nokido_agent.app.forge_secret_guard import scan_outbound as _scan_out

                _scan_out(prompt, provider=slot_name, local_only=_is_local)
            except ImportError:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1624, exc_info=True)
            except Exception as _sge:
                attempts.append((slot_name, f"SecretGuard: {_sge}"))
                continue  # bloque ce slot, essaie le suivant
            # ────────────────────────────────────────────────────────────────
            try:
                import litellm

                # CacheAligner — stabilise le préfixe pour HIT le prompt-cache provider
                # (vars LOCALES : ne mute pas system/prompt utilisés par lmstudio/fallback).
                try:
                    from nokido_agent.app.forge_cache_aligner import align as _ca_align
                    _sys_c, _prompt_c, _ = _ca_align(system, prompt)
                except Exception:
                    _sys_c, _prompt_c = system, prompt
                messages = []
                if _sys_c:
                    messages.append({"role": "system", "content": _sys_c})
                messages.append({"role": "user", "content": _prompt_c})

                _ma = getattr(slot, "modele_actif", None)  # doublures de slot sans la methode
                model = _ma() if callable(_ma) else slot.config["models"][0]
                _mt = max_tokens
                # Option B : router vers le modele reellement CHARGE (capte par la sonde
                # readiness) au lieu du models[0] force (qwen-7b) => zero cold-load/wedge.
                # is_available=True garantit qu'un modele resident existe pour ce slot local.
                if slot_name in _LOCAL_SLOTS:
                    _rm = _resident_local_model(slot_name)
                    if _rm:
                        model = _rm
                    # Regulation : borne la generation locale. laforge-coder n'emet pas de
                    # stop-token (finish=length) => remplit max_tokens ; iGPU lent (~8 tok/s)
                    # => sans borne un max_tokens 1400 = ~170s = wedge. Cap opt-out via env.
                    # NOM LIE APRES USAGE (pyflakes 2026-08-20) : `_gs` n'etait
                    # importe qu'aux lignes 712/781/802, dans D'AUTRES fonctions.
                    # Ici il levait un NameError -> le cap n'a JAMAIS ete applique,
                    # donc la borne anti-wedge decrite juste au-dessus n'existait
                    # pas. Meme classe que l'incident hub du 19/08.
                    try:
                        from nokido_agent.app.forge_secrets import get_secret as _gs
                    except Exception:  # noqa: BLE001 — repli env, jamais de crash sur un cap
                        import os as _o

                        _gs = _o.environ.get
                    _cap = int(_gs("LAFORGE_LOCAL_MAX_TOKENS") or "384")
                    if not _mt or _mt > _cap:
                        _mt = _cap
                kwargs = {
                    "model": model,
                    "messages": messages,
                    "max_tokens": _mt,
                    "temperature": temperature,
                    "timeout": timeout,
                    # FAIL-FAST : Nokido gère son propre fallback (cascade). Sans ça,
                    # litellm retente 40-100s une clé morte avant d'abandonner (cf.
                    # qualif endpoints 2026-06-08 : gemini_flash 102s, groq 40s).
                    "num_retries": 0,   # niveau litellm
                    "max_retries": 0,   # niveau SDK openai-compat (le vrai 2x20s=40s)
                }
                # Detection provider special
                _base_url = slot.config.get("base_url")

                if slot_name == "lmstudio_native":
                    import asyncio
                    from nokido_agent.app.forge_lmstudio import lms_call

                    # call_cascade est synchrone, on utilise asyncio.run
                    text = asyncio.run(
                        lms_call(messages, model=model, system=system, max_tokens=_mt, temperature=temperature)
                    )
                    if not text:
                        attempts.append((slot_name, "reponse vide ou serveur down"))
                        slot.record_failure()
                        continue
                    # Format de retour simule pour compatibilite succes
                    elapsed = round((time.monotonic() - t0) * 1000, 1)
                    _emit_nervous_event(
                        "provider_success", {"provider": slot_name, "use_case": use_case, "ms": elapsed}
                    )
                    return {
                        "ok": True,
                        "text": text,
                        "provider": slot_name,
                        "model": model,
                        "elapsed_ms": elapsed,
                        "tokens": 0,
                        "use_case": use_case,
                        "attempts": attempts,
                    }

                # llamacpp_local = llama-server OpenAI-compat (:8091) → même chemin que
                # github/hf : préfixe openai/ + api_base custom. Sinon litellm rejette
                # "LLM Provider NOT provided" (model 'laforge-coder' sans préfixe). Fix 2026-06-08.
                # La propriete se DECLARE, elle ne se DEDUIT PAS du nom. Ce test
                # portait sur le PREFIXE du slot ("github_", "hf_", llamacpp_local) :
                # tout endpoint OpenAI-compat nomme autrement tombait dans la branche
                # legacy, ou `api_base` n'est pose que pour les providers locaux —
                # litellm partait alors sur l'API publique avec un modele inconnu.
                # Mesure 2026-08-28 : c'est ce qui rendait `nvidia_nim` non routable
                # autrement qu'en le nommant `hf_*`, c'est-a-dire en mentant sur son
                # identite pour obtenir le bon comportement. Les prefixes restent
                # honores pour ne rien casser de l'existant.
                _is_openai_compat_custom = _base_url and (
                    slot.config.get("openai_compat")
                    or slot_name.startswith(("github_", "hf_"))
                    or slot_name == "llamacpp_local"
                )

                if _is_openai_compat_custom:
                    # Force litellm a utiliser le format openai/ avec base_url custom
                    # Pour github: model_id = "openai/gpt-4.1-mini", litellm detecte "openai" prefix
                    # mais on override api_base -> pointe sur GitHub/HF au lieu d'OpenAI
                    kwargs["model"] = model if model.startswith("openai/") else f"openai/{model}"
                    kwargs["api_base"] = _base_url
                    # llama-server local n'exige pas de clé réelle → factice (litellm openai exige non-vide).
                    kwargs["api_key"] = slot.api_key or "sk-local"
                    # Timeout plus court pour providers cloud custom (pas le local llamacpp).
                    if slot_name.startswith(("github_", "hf_")):
                        kwargs["timeout"] = min(timeout, 20)
                else:
                    # Logique legacy : api_base seulement pour providers locaux
                    _provider = model.split("/")[0] if "/" in model else "litellm"
                    _local_providers = {"ollama", "lm_studio", "vllm", "litellm"}
                    if slot.config.get("base_url") and _provider in _local_providers:
                        kwargs["api_base"] = slot.config["base_url"]
                    # La cle API ne doit PAS etre conditionnee au fait que le provider soit
                    # LOCAL : cette garde etait un copier-coller de celle d'api_base juste
                    # au-dessus, et elle est inversee — ce sont les locaux qui n'ont pas
                    # besoin de cle. Consequence mesuree le 2026-07-22 : pour
                    # openrouter/qwen/qwen3-coder:free, _provider vaut "openrouter", hors du
                    # set local, donc la cle n'etait jamais attachee ; litellm retombait sur
                    # la variable d'environnement et, absente du process, la requete partait
                    # sans credential -> OpenRouter 401 "No cookie auth credentials found".
                    # slot.api_key resout pourtant depuis le coffre (rotation puis secrets).
                    # Meme regle que _call_slot, qui lui ne filtre pas par provider.
                    if slot.api_key and slot.api_key != "local":
                        kwargs["api_key"] = slot.api_key

                slot.record_call()
                _t_appel = time.monotonic()
                resp = litellm.completion(**kwargs)
                _capter_capacite(slot_name, resp)
                _emettre_effort(slot_name, resp)  # call_cascade = chemin d'`ask router` (temoin reel du 18/10)
                text = (resp.choices[0].message.content or "").strip()

                if not text:
                    attempts.append((slot_name, "reponse vide"))
                    slot.record_failure()
                    continue
                _noter_ttft(slot, _t_appel)

                # SUCCESS (candidat) — escalade confiance-aware (inversé FrugalGPT) :
                # réponse refus/vide/très courte + provider plus fort dispo dans la
                # chaîne (faible->fort) => escalader au lieu d'accepter du médiocre.
                # Borné par chain[:max_attempts] (zéro boucle infinie). Défaut sûr.
                elapsed = round((time.monotonic() - t0) * 1000, 1)
                _t = (text or "").strip().lower()
                # Escalade UNIQUEMENT sur réponse vide ou refus explicite (2026-06-08 :
                # len<8 escaladait des réponses locales valides courtes ex "Bonjour."
                # → cassait le local-first sur prompts triviaux). Souveraineté local d'abord.
                if (not _t or any(r in _t[:200] for r in (
                        "je ne peux pas", "je ne sais pas", "i cannot", "i can't",
                        "i don't know", "as an ai", "en tant qu'ia", "unable to",
                        "i'm unable", "sorry, i can"))) and chain[chain.index(slot_name) + 1:max_attempts]:
                    attempts.append((slot_name, "low_confidence -> escalade vers plus fort"))
                    slot.record_failure()
                    continue
                _emit_nervous_event("provider_success", {"provider": slot_name, "use_case": use_case, "ms": elapsed})
                try:  # viz flux-de-réflexion (best-effort)
                    from nokido_agent.app.forge_swarm_bus import publish as _rp
                    _rp(kind="llm_provider_decision", data={"use_case": use_case, "provider": slot_name, "ok": True, "ms": elapsed}, topic="reasoning")
                except Exception:
                    __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1793, exc_info=True)
                _cache_stats = {}
                try:  # mesure cache provider (cached_tokens) — chiffres, pas vibes
                    from nokido_agent.app.forge_cache_aligner import cache_usage as _ca_usage
                    _cache_stats = _ca_usage(resp)
                    if _cache_stats.get("cached_tokens"):
                        _emit_nervous_event("cache_hit", {"provider": slot_name, **_cache_stats})
                except Exception:
                    __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1801, exc_info=True)
                return {
                    "ok": True,
                    "text": text,
                    "provider": slot_name,
                    "model": model,
                    "requested_model": model,
                    "served_model": _modele_servi(resp),
                    "elapsed_ms": elapsed,
                    "tokens": getattr(resp.usage, "total_tokens", 0) if hasattr(resp, "usage") else 0,
                    "cache": _cache_stats,
                    "use_case": use_case,
                    "attempts": attempts,
                }

            except Exception as e:
                _capter_capacite(slot_name, e)  # une 429 porte AUSSI les en-tetes de limite
                err = str(e)[:150]
                attempts.append((slot_name, err))
                # 429 CONFIRMEE sur un slot cloud : ecarte le seul MODELE, sans compter contre le fournisseur.
                _429_modele = _HAS_TENACITY and slot_name not in _LOCAL_SLOTS and status_http(e) == 429
                if not _429_modele:
                    slot.record_failure()
                # Réactif (pas de schtask) : si l'échec = mort d'auth (≠ quota),
                # alerte re-auth via forge_auth_sentinel. Best-effort, fail-open.
                try:
                    import sys as _s
                    import os as _o
                    _t = _o.path.join(_o.path.dirname(_o.path.dirname(_o.path.abspath(__file__))), "tools")
                    if _t not in _s.path:
                        _s.path.append(_t)
                    from nokido_agent.tools.forge_auth_sentinel import is_auth_dead, alert as _auth_alert
                    if is_auth_dead("", err):
                        _auth_alert(slot_name, "cascade", err)
                except Exception:
                    __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1833, exc_info=True)
                # Si rate-limit, marquer cooldown 60s (du modele, ou du slot si non confirme)
                if _429_modele:
                    slot.record_rate_limit(60.0, model)
                elif "429" in err or "rate" in err.lower():
                    slot.record_rate_limit(60.0)
                # Prompt trop long : essayer d'abord, DANS la chaine, une fenetre declaree plus grande.
                if _HAS_TENACITY and depassement_contexte(e):
                    _fen = {
                        n: self._slots[n].config["context"]
                        for n in file_slots[rang:]
                        if n in self._slots and self._slots[n].config.get("context")
                    }
                    _grand = fallback_larger_context(slot_name, _fen)
                    if _grand:
                        file_slots.remove(_grand)
                        file_slots.insert(rang + 1, _grand)
                continue

        # Toute la cascade a echoue — repli OAuth (AGY puis Claude Code) si elle a ete epuisee par
        # la CAPACITE et qu'aucune garde n'a parle (cf. repli_oauth, owner 2026-09-25).
        _repli = repli_oauth(attempts, garde_a_parle, prompt, system, max_tokens, timeout, use_case, t0)
        if _repli:
            return _repli

        return {
            "ok": False,
            "error": "Toute la cascade a echoue",
            "provider": None,
            "use_case": use_case,
            "elapsed_ms": round((time.monotonic() - t0) * 1000, 1),
            "attempts": attempts,
        }

    _SLOTS_LOCAUX_SORTIE = ("ollama_local", "llamacpp_local", "lmstudio_native", "docker_local")

    def _garde_sortante(self, prompt: str, system: str, slot_name: str):
        """Gardes de SORTIE de `call()` : les MEMES que `call_cascade` (pre_flight -> redaction
        par `redact_text`, puis `SecretGuard.scan_outbound`). Rend (prompt_a_envoyer, refus|None).

        Mesure 2026-09-26 : `router_call` -> `call()` appelait litellm SANS aucun de ces gardes
        -- ils ne vivaient que dans `call_cascade` -- et ses appelants envoyaient donc au cloud
        sans DLP ni scan de secrets. `pre_flight` est BINAIRE (safe_task VIDE des que le DLP
        mord) : on redige avec `redact_text`, comme le repli L4 de la cascade (2026-09-12).
        Un slot LOCAL recoit le prompt tel quel ; le scan de secrets s'applique a tous."""
        import logging as _lg_g

        _log = _lg_g.getLogger(__name__)
        local = slot_name in self._SLOTS_LOCAUX_SORTIE
        if not local:
            try:
                from nokido_agent.app.forge_semantic_firewall import get_firewall, redact_text

                pf = get_firewall().pre_flight(prompt, context=system, ring=3, provider=slot_name)
                if (not pf.ok) or pf.dlp_triggered:
                    _redige, _map = redact_text(prompt)
                    if _map:
                        _log.warning("[router.call] DLP declenche vers %s -- %d donnee(s) redigee(s) "
                                     "avant envoi (motif: %s)", slot_name, len(_map), pf.reason or "dlp")
                        prompt = _redige
                    else:
                        _log.error("[router.call] DLP declenche vers %s et la redaction n'a RIEN "
                                   "substitue (motif: %s)", slot_name, pf.reason or "dlp")
            except ImportError:
                _log.warning("[router.call] pare-feu semantique absent -- mode degrade vers %s", slot_name)
            except Exception as _e:  # noqa: BLE001
                # Cloud + pare-feu qui leve = on n'envoie pas : ne pas savoir n'est pas « propre ».
                return prompt, "pare-feu indisponible: %s: %s" % (type(_e).__name__, str(_e)[:90])
        try:
            from nokido_agent.app.forge_secret_guard import scan_outbound as _scan_out

            _scan_out(prompt, provider=slot_name, local_only=local)
        except ImportError:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1893, exc_info=True)
        except Exception as _sge:  # noqa: BLE001
            return prompt, "SecretGuard: %s" % _sge
        return prompt, None

    def call(
        self,
        prompt: str,
        use_case: str = "general",
        max_tokens: int = 500,
        temperature: float = 0.7,
        system: str = "",
        timeout: int = 30,
        exclure=(),
    ) -> dict:
        """
        Appel LLM avec cascade automatique.
        Retourne {ok, text, provider, model, elapsed_ms, tokens}.

        `exclure` : noms de slots deja entendus. Sert la DIVERSITE d'un fanout — voir
        `_select_slot`. Vide par defaut.
        """
        t0 = time.monotonic()
        slot = self._select_slot(use_case, exclure=exclure)

        if not slot:
            return {"ok": False,
                    "error": ("Aucun provider disponible hors des %d deja entendu(s)"
                              % len(exclure or ())) if exclure else "Aucun provider disponible",
                    "provider": None, "diversite_epuisee": bool(exclure)}

        prompt_origine = prompt
        prompt, refus = self._garde_sortante(prompt_origine, system, slot.name)
        if refus:
            return {"ok": False, "error": refus, "provider": slot.name, "garde_sortante": True}

        _ma = getattr(slot, "modele_actif", None)
        model = _ma() if callable(_ma) else slot.config["models"][0]
        slot.record_call()

        try:
            import litellm

            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})

            # Config par provider
            kwargs = {
                "model": model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "timeout": timeout,
            }
            _rb = getattr(slot, "resolved_base_url", None)
            base_url = _rb() if callable(_rb) else slot.config.get("base_url")
            if base_url:
                kwargs["api_base"] = base_url
            if slot.api_key and slot.api_key != "local":
                kwargs["api_key"] = slot.api_key

            _t_appel = time.monotonic()
            resp = litellm.completion(**kwargs)
            _capter_capacite(slot.name, resp)
            _emettre_effort(slot.name, resp)
            text = resp.choices[0].message.content or ""
            _noter_ttft(slot, _t_appel)
            elapsed = round((time.monotonic() - t0) * 1000, 1)

            return {
                "ok": True,
                "text": text,
                "provider": slot.name,
                "model": model,
                "requested_model": model,
                "served_model": _modele_servi(resp),
                "elapsed_ms": elapsed,
                "tokens": getattr(resp.usage, "total_tokens", 0),
                "use_case": use_case,
            }

        except Exception as e:
            _capter_capacite(slot.name, e)  # une 429 porte AUSSI les en-tetes de limite
            err = str(e)
            elapsed = round((time.monotonic() - t0) * 1000, 1)

            # Détection rate-limit précise via forge_retry_strategies
            _is_rl = (
                retry_if_rate_limited().predicate(e) if _HAS_TENACITY else ("429" in err or "rate_limit" in err.lower())
            )
            if _is_rl:
                # Lire le header Retry-After si disponible
                _retry_after = 60.0
                resp = getattr(e, "response", None)
                if resp is not None:
                    hdr = getattr(getattr(resp, "headers", {}), "get", lambda k: None)("Retry-After")
                    if hdr:
                        try:
                            _retry_after = float(hdr)
                        except (TypeError, ValueError):
                            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 1990, exc_info=True)
                if _HAS_TENACITY and slot.name not in _LOCAL_SLOTS and status_http(e) == 429:
                    slot.record_rate_limit(_retry_after, model)
                else:
                    slot.record_rate_limit(_retry_after)
                # Budget RPM partagé
                if _HAS_TENACITY:
                    wait_rpm_budget._calls.setdefault(slot.name, []).append(time.time())
            else:
                slot.record_failure()

            # Retry avec le suivant dans la chaîne
            chain = chaine_active(use_case)
            for next_name in chain:
                if next_name == slot.name:
                    continue
                next_slot = self._slots.get(next_name)
                if next_slot and next_slot.is_available:
                    # La relance repasse la garde POUR CE slot : un premier slot local n'a
                    # rien redige, et le suivant peut etre cloud.
                    p_next, refus_next = self._garde_sortante(prompt_origine, system, next_name)
                    if refus_next:
                        continue
                    # Récursion simple (une seule retry)
                    return self._call_slot(next_slot, p_next, system, max_tokens, temperature, timeout, use_case)

            return {"ok": False, "error": err[:120], "provider": slot.name, "elapsed_ms": elapsed}

    def _call_slot(
        self,
        slot: ProviderSlot,
        prompt: str,
        system: str,
        max_tokens: int,
        temperature: float,
        timeout: int,
        use_case: str,
    ) -> dict:
        """Appel direct sur un slot spécifique."""
        t0 = time.monotonic()
        _ma = getattr(slot, "modele_actif", None)
        model = _ma() if callable(_ma) else slot.config["models"][0]
        slot.record_call()
        try:
            import litellm

            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})
            kwargs = {
                "model": model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "timeout": timeout,
            }
            # Un slot qui n'a pas resolved_base_url (doublure, slot externe) garde le comportement d'avant.
            _rb = getattr(slot, "resolved_base_url", None)
            base_url = _rb() if callable(_rb) else slot.config.get("base_url")
            if base_url:
                kwargs["api_base"] = base_url
            if slot.api_key and slot.api_key != "local":
                kwargs["api_key"] = slot.api_key
            _t_appel = time.monotonic()
            resp = litellm.completion(**kwargs)
            _capter_capacite(slot.name, resp)
            _emettre_effort(slot.name, resp)
            text = resp.choices[0].message.content or ""
            _noter_ttft(slot, _t_appel)
            return {
                "ok": True,
                "text": text,
                "provider": slot.name,
                "model": model,
                "requested_model": model,
                "served_model": _modele_servi(resp),
                "elapsed_ms": round((time.monotonic() - t0) * 1000, 1),
                "tokens": getattr(resp.usage, "total_tokens", 0),
                "use_case": use_case,
            }
        except Exception as e:
            slot.record_failure()
            return {"ok": False, "error": str(e)[:80], "provider": slot.name}

    def slot(self, name: str) -> Optional[ProviderSlot]:
        """Le slot NOMME (config + sante vivante), ou None. Accesseur public : la passerelle
        :7777 (nokido/auto) lit l'ordre ET la sante ici au lieu de router en parallele."""
        return self._slots.get(name)

    def available_providers(self) -> list:
        """Retourne les providers configurés et disponibles."""
        return [s.status() for s in self._slots.values() if s.is_configured]

    def usable_free(self) -> list[str]:
        """
        Retourne les noms des slots gratuits (cost_tier=0) et configurés.
        Audit 2026-06-16 : priorité à l'économie pour les tâches simples.
        """
        return [
            n for n, s in self._slots.items()
            if s.config.get("cost_tier", 1) == 0 and s.is_available
        ]

    def all_status(self) -> dict:
        """État complet de tous les slots.

        `is_configured` n'est pas un attribut : c'est une propriete qui frappe le
        coffre (resolve -> pool -> 5 lectures vault). L'evaluer dans DEUX
        comprehensions doublait le cout d'un simple etat des lieux — ~300 acces
        DPAPI synchrones sur l'event-loop pour un `list_providers` (RCA hub mort
        2026-08-16). On l'evalue UNE fois par slot.
        """
        etats = [(s, s.is_configured) for s in self._slots.values()]
        configured = [s for s, ok in etats if ok]
        missing = [s for s, ok in etats if not ok]
        return {
            "configured": [s.status() for s in configured],
            "missing_keys": [
                {"name": s.name, "key": s.env_key_name, "note": s.config.get("note", "")} for s in missing
            ],
            "use_cases": list(USE_CASE_CHAINS.keys()),
        }

    def add_key(self, provider_name: str, api_key: str, persist: bool = True) -> bool:
        """
        Ajoute une clé API à chaud — sans redémarrage.
        persist=True : la VALEUR va au coffre DPAPI (forge_secrets.set_secret), jamais dans Nokido.env
        (decision owner 2026-10-01 : NOMS dans Nokido.env, VALEURS au coffre). CodeQL
        py/clear-text-storage-sensitive-data (public, 19/12) : la cle etait ecrite EN CLAIR dans Nokido.env.
        Coffre indisponible = False, sans repli en clair (echec ferme).
        """
        slot = self._slots.get(provider_name)
        if not slot or not slot.env_key_name:
            return False
        if persist:
            try:
                from nokido_agent.app.forge_secrets import set_secret
            except ImportError:
                from forge_secrets import set_secret  # type: ignore[no-redef]
            if not set_secret(slot.env_key_name, api_key):
                return False
        os.environ[slot.env_key_name] = api_key
        return True


# ── Singleton ─────────────────────────────────────────────────────────────────

_router: Optional[LLMRouter] = None

# Context:


def garde_tache_critique(task_type, disponibles):
    """B90-1 lot 2 (choix owner 15/12 « garde d'abord, puis lot 2 ») : la garde anti-Goodhart du routage, appliquee
    AVANT toute migration d'appelant. Source unique du set-point : tools/forge_route_solver (CRITICAL_TASKS,
    critical_capable_providers) -- appliquee ici, jamais recopiee.

    Tache non critique -> None (routage normal). Critique -> 1er provider de l'allowlist DISPONIBLE, sinon « claude »
    (terminal critical-capable) : jamais retrogradee vers un provider non capable. Garde en panne -> « claude » et
    WARNING (fail-closed : le Core peut se degrader, jamais sa securite)."""
    import logging as _lg
    t = str(task_type or "").strip().lower()
    try:
        from nokido_agent.tools import forge_route_solver as _rs
        if t not in {str(c).lower() for c in _rs.CRITICAL_TASKS}:
            return None
        dispo = {str(p).lower() for p in (disponibles or ())}
        for p in _rs.critical_capable_providers():
            if str(p).lower() in dispo:
                return p
        return "claude"
    except Exception as e:  # noqa: BLE001
        _lg.getLogger(__name__).warning(
            "garde anti-Goodhart en panne (%s: %s) : tache %r routee vers claude (fail-closed)",
            type(e).__name__, str(e)[:80], t)
        return "claude"


# B90-1 lot 2 P0 (16/12) : slots de CE routeur equivalents aux familles de l'allowlist critique (forge_route_solver :
# gemini, claude). Mesure job_c4b0c36e14b0 : pas de champ famille dans la config, aucun slot claude ici ; gemini_gemma
# est Gemma (pas Gemini), gemini_flash_lite exclu par prudence (plancher de qualite 0,8).
_SLOTS_CRITIQUES = ("gemini_flash", "gemini_pro")


def _chaine_critique(use_case, chain: list) -> list:
    """`chain` INCHANGEE (meme objet) si use_case n'est pas critique ; sinon ses seuls slots qualifies (eventuellement
    vide : l'appelant refuse). Allowlist illisible -> traitee comme critique (fail-closed)."""
    try:
        from nokido_agent.tools.forge_route_solver import CRITICAL_TASKS  # noqa: PLC0415

        critique = str(use_case or "").lower() in CRITICAL_TASKS
    except Exception as exc:  # noqa: BLE001
        __import__("logging").getLogger("Nokido.LLMRouter").warning(
            "[garde-critique] allowlist illisible (%s) : chaine restreinte (fail-closed)", type(exc).__name__)
        critique = True
    if not critique:
        return chain
    return [s for s in chain if s in _SLOTS_CRITIQUES]


def get_router() -> LLMRouter:
    """Get router."""
    global _router
    if _router is None:
        _router = LLMRouter()
    return _router


def router_call(prompt: str, use_case: str = "general", max_tokens: int = 500,
                *, context=None, **kwargs) -> dict:
    """Point d entrée simple — timeout adaptatif selon forge_system_mood.

    `context` : SwarmRequestContext (app/forge_share_policy). PORTE ICI, et non dans
    `**kwargs`, parce qu'un champ libre s'oublie en silence : mesure du 2026-09-02,
    cette fonction est le point de convergence des sorties LLM et AUCUN de ses cinq
    appelants ne lui transmettait la classe de la donnee envoyee.

    `context` est KEYWORD-ONLY (le `*` avant lui). Sans ce marqueur, un appelant
    passant un 4e argument POSITIONNEL le verrait atterrir dans `context` au lieu
    des kwargs -- une regression silencieuse qu'aucun test en mots-cles n'attrape.
    La mesure du 2026-09-02 n'a trouve AUCUN appel a plus de 3 positionnels, donc
    le cas ne se produisait pas ; le `*` le rend desormais IMPOSSIBLE plutot que
    simplement improbable, et le cout est nul.

    Le contexte est pour l'instant OBSERVE, jamais applique : il est retire des
    kwargs (il ne doit pas atteindre le fournisseur) et journalise avec la reponse.
    L'invariant « tout appel porte un contexte » est verifie par AST dans
    tests/nr/test_share_policy_couverture_nr.py -- un test, pas une convention.
    ATTENTION : `context=None` reste accepte, sinon tout appelant historique
    leverait TypeError et le corps se tairait d'un coup.
    """
    # Adapter le timeout au mood système (energy faible → timeout court → fallback rapide)
    if "timeout" not in kwargs:
        try:
            import sys as _ms, os as _mo

            _ma = _mo.path.join(_mo.path.dirname(__file__))
            if _ma not in _ms.path:
                _ms.path.insert(0, _ma)
            from nokido_agent.app.forge_system_mood import get_mood as _gm

            kwargs["timeout"] = int(_gm().recommended_timeout(base_s=30.0))
        except Exception:
            kwargs["timeout"] = 30
    # Passeport d'appel (tranche 2, 30/10) : le cas d'usage voyage dans le contexte jusqu'au proxy.
    try:
        from nokido_agent.app import forge_trace_context as _tc
        _jeton_uc = _tc.set_use_case(use_case)
        _jeton_marque = _tc.ouvrir_marque_passeport()
    except Exception:  # noqa: BLE001  # muet-ok : sans contexte, le passeport ecrit « direct » (dit, pas invente)
        _tc, _jeton_uc, _jeton_marque = None, None, None
    try:
        reponse = get_router().call(prompt, use_case, max_tokens, **kwargs)
        # Tranche 3 (30/10) : un appel en HTTP DIRECT (hors proxy) n'avait aucune ligne de passeport. Si le proxy ne
        # l'a pas ecrite, le routeur l'ecrit : fournisseur et modele de la reponse, endpoint INCONNU (jamais devine).
        if (_tc is not None and isinstance(reponse, dict) and reponse.get("ok") and reponse.get("provider")
                and not _tc.passeport_deja_ecrit()):
            try:
                import types as _ty

                from nokido_agent.app import forge_agent_proxy as _ap
                _ap._ecrire_passeport(_ty.SimpleNamespace(name=str(reponse.get("provider")),
                                                          model=reponse.get("model")),
                                      usage={"use_case": use_case, "served_model": reponse.get("model")})
            except Exception:  # noqa: BLE001  # muet-ok : un passeport ne casse jamais un appel
                pass
    finally:
        if _tc is not None:
            if _jeton_marque is not None:
                _tc.fermer_marque_passeport(_jeton_marque)
            if _jeton_uc is not None:
                _tc.reset_use_case(_jeton_uc)
    # Observation seule. Le contexte ne modifie AUCUN verdict ici : il rend visible,
    # appel par appel, si le chemin est instrumente -- c'est le denominateur sans
    # lequel on ne peut pas decider d'armer la politique de partage.
    try:
        if isinstance(reponse, dict):
            if context is None:
                reponse["contexte_partage"] = {"contexte": "ABSENT"}
            else:
                reponse["contexte_partage"] = context.resume()
        # PERSISTER, pas seulement joindre : une reponse n'est lue que par son
        # appelant. Sans agregat sur disque, le denominateur reste invisible depuis
        # l'exterieur du hub -- et sans denominateur, aucun armement possible.
        from nokido_agent.app.forge_share_policy import noter_appel as _noter

        _noter(context)
    except Exception:  # noqa: BLE001  # muet-ok : une observation ne casse jamais un appel
        pass
    return reponse


CONSEIL_CONTEXTE_MAX = 6000   # caracteres de contexte envoyes
CONSEIL_AVIS_MAX = 1500       # caracteres d'avis rendus


CONSEIL_ROLES_MAX = 6   # EX-ADV : borne du fanout multi-roles (un appel par role)


def _conseil_multi_roles(tache: str, etape: str, contexte: str, max_tokens: int, roles) -> dict:
    """EX-ADV-01..06 : un avis PAR PRISME DU CORPS (forge_audit_personas), chacun sur un slot distinct.

    Chaque role passe par `LLMRouter.call(use_case="conseil", system=build_persona(role), exclure=<entendus>)` :
    la diversite du fanout ET les gardes de sortie du routeur (pre_flight, redact_text, SecretGuard). Le local
    est exclu d'entree (un conseil vient d'un grand modele). Role inconnu : refuse SANS appel. Echec : dit par
    role (avis='', fournisseur=None, erreur), jamais un faux consensus."""
    try:
        from nokido_agent.app.forge_audit_personas import LENSES, build_persona
    except ImportError:
        from forge_audit_personas import LENSES, build_persona
    demandes = list(dict.fromkeys(str(r) for r in ([roles] if isinstance(roles, str) else roles or [])))
    retenus, ignores = demandes[:CONSEIL_ROLES_MAX], demandes[CONSEIL_ROLES_MAX:]
    ctx = str(contexte or "")
    prompt = (f"Tache: {tache}\nEtape: {etape}\nContexte:\n{ctx[:CONSEIL_CONTEXTE_MAX]}\n\n"
              "Donne ton avis depuis ton prisme : court, concret, actionnable (pas de code complet).")
    entendus, avis = {"ollama_local"}, []
    for role in retenus:
        if role not in LENSES:
            avis.append({"role": role, "avis": "", "fournisseur": None, "tronque": False,
                         "erreur": "role inconnu du corps (attendus : %s)" % ", ".join(LENSES),
                         "diversite_epuisee": False})
            continue
        try:
            r = get_router().call(prompt, use_case="conseil", max_tokens=max_tokens,
                                  system=build_persona(role), exclure=tuple(sorted(entendus))) or {}
        except Exception as e:  # noqa: BLE001 -- un role en echec est DIT, il ne tue pas le panel
            r = {"ok": False, "error": "%s: %s" % (type(e).__name__, str(e)[:120])}
        if r.get("provider"):
            entendus.add(str(r["provider"]))   # entendu ou en echec : jamais re-servi a un autre role
        texte = str(r.get("text") or "") if r.get("ok") else ""
        ok = bool(texte.strip())
        avis.append({"role": role, "avis": texte[:CONSEIL_AVIS_MAX], "fournisseur": r.get("provider") if ok else None,
                     "tronque": len(texte) > CONSEIL_AVIS_MAX,
                     "erreur": None if ok else (r.get("error") or "reponse vide"),
                     "diversite_epuisee": bool(r.get("diversite_epuisee"))})
    vus = [a["fournisseur"] for a in avis if a["fournisseur"]]
    return {"roles": avis, "fournisseurs_distincts": len(set(vus)) == len(vus),
            "contexte_tronque": len(ctx) > CONSEIL_CONTEXTE_MAX, "roles_ignores": ignores}


def conseiller(tache: str, etape: str, contexte: str = "", max_tokens: int = 400, roles=None) -> dict:
    """Avis d'un conseiller plus fort (patron advisor, souverain) : cascade `conseil` (Ollama Cloud free ->
    autres free -> Claude en dernier via repli_oauth). Rend {avis, fournisseur, escalade:[(slot, motif)],
    tronque, contexte_tronque}. Sorties BORNEES et DITES ; en echec avis='' et fournisseur=None.
    `roles` (EX-ADV, owner 13/12) : liste de prismes du corps -> un avis par role sur des slots distincts
    (`_conseil_multi_roles`) ; absent, le comportement historique est inchange (EX-ADV-05)."""
    if roles:
        return _conseil_multi_roles(tache, etape, contexte, max_tokens, roles)
    ctx = str(contexte or "")
    ctx_tronque = len(ctx) > CONSEIL_CONTEXTE_MAX
    prompt = (f"Tu es un conseiller. Tache: {tache}\nEtape: {etape}\nContexte:\n{ctx[:CONSEIL_CONTEXTE_MAX]}\n\n"
              "Donne un avis court, concret, actionnable (pas de code complet).")
    n = len(USE_CASE_CHAINS["conseil"])
    r = get_router().call_cascade(prompt, use_case="conseil", max_tokens=max_tokens, max_attempts=n) or {}
    avis = (r.get("text") or "") if r.get("ok") else ""
    tronque = len(avis) > CONSEIL_AVIS_MAX
    return {"avis": avis[:CONSEIL_AVIS_MAX], "fournisseur": r.get("provider") if r.get("ok") else None,
            "escalade": [tuple(a) for a in (r.get("attempts") or [])], "tronque": tronque,
            "contexte_tronque": ctx_tronque, "erreur": None if r.get("ok") else r.get("error")}


def router_status() -> dict:
    """Router status."""
    return get_router().all_status()


# ═══════════════════════════════════════════════════════════════════════════
# MONITORING GLOBAL CircuitBreaker (audit Gemini 2026-04)
# ═══════════════════════════════════════════════════════════════════════════


def get_circuit_breakers_snapshot() -> dict:
    """Retourne l etat de tous les circuit breakers des providers LLM.

    Utilise pour monitoring UI, commande @state, dashboard.

    Returns:
        Dict mapping provider_name -> {status, failures, open_since, time_since_open}
        Status possibles : CLOSED (sain), HALF_OPEN (test recovery), OPEN (defaillant).
    """
    if not _HAS_TENACITY:
        return {"_note": "tenacity indisponible - monitoring degrade"}
    try:
        snap = CircuitBreaker.snapshot()
        # Filtrer uniquement les providers LLM (prefixe llm_router::)
        return {k.replace("llm_router::", ""): v for k, v in snap.items() if k.startswith("llm_router::")}
    except Exception as e:
        return {"_error": str(e)}


def reset_circuit_breaker(provider_name: str) -> bool:
    """Reset un circuit breaker pour un provider donne (recovery manuelle).

    Args:
        provider_name: Nom du provider (ex: "gemini_flash", "groq_fast").

    Returns:
        True si reset effectue, False si provider inconnu ou tenacity absent.
    """
    if not _HAS_TENACITY:
        return False
    try:
        CircuitBreaker.reset(f"llm_router::{provider_name}")
        return True
    except Exception:
        return False


# ══════════════════════════════════════════════════════════════════════════════
# B90-1 lot 2 étape 1 : routage statique par famille (déplacé depuis forge_task_router)
# ══════════════════════════════════════════════════════════════════════════════

def _family_gs(k: str) -> str:
    """Secure secret access — WCM > .env > os.environ."""
    try:
        from nokido_agent.app.forge_secrets import get_secret
        return get_secret(k) or ""
    except Exception:
        return os.environ.get(k, "")


def _family_ping(url: str) -> bool:
    import urllib.request
    try:
        urllib.request.urlopen(url, timeout=1)
        return True
    except Exception:
        return False


def _family_has_codex_cli() -> bool:
    try:
        from nokido_agent.app.forge_agent_proxy import CodexCLI
        return CodexCLI().is_available()
    except Exception:
        return False


_FAMILY_PROVIDERS = {
    "llamacpp": {
        "cost": 0,
        "speed": "fast",
        "ctx": 8192,
        "models": ["gemma-4-E4B-it-Q4_K_M", "qwen2.5-coder-7b"],
        "best_for": ["code", "complete", "analyze", "local_fast", "classify"],
        "unavailable_if": lambda: not __import__("forge_llamacpp").is_available(),
    },
    "ollama": {
        "cost": 0,
        "speed": "medium",
        "ctx": 32000,
        "models": ["qwen2.5-coder:32b", "qwen2.5-coder:7b"],
        "best_for": ["code", "queries", "filter", "analyze", "classify"],
        "unavailable_if": lambda: not _family_ping("http://127.0.0.1:11434"),
    },
    "gemini": {
        "cost": 0,
        "speed": "fast",
        "ctx": 1000000,
        "models": ["gemini-2.5-flash"],
        "best_for": ["analyze_large", "report", "benchmark", "docs", "summarize"],
        "unavailable_if": lambda: not _family_gs("GEMINI_API_KEY"),
    },
    "groq": {
        "cost": 0,
        "speed": "ultra",
        "ctx": 131000,
        "models": ["llama-3.3-70b-versatile", "llama-4-scout-17b-16e-instruct"],
        "best_for": ["synthesis", "classify", "filter", "review_light", "summarize"],
        "unavailable_if": lambda: not _family_gs("GROQ_API_KEY"),
    },
    "hf": {
        "cost": 0,
        "speed": "medium",
        "ctx": 131000,
        "models": ["meta-llama/Llama-3.3-70B-Instruct"],
        "best_for": ["queries", "filter", "classify"],
        "unavailable_if": lambda: not _family_gs("HF_TOKEN"),
    },
    "openrouter_free": {
        "cost": 0,
        "speed": "medium",
        "ctx": 262000,
        "models": ["qwen/qwen3-coder:free", "nvidia/nemotron-3-super-120b-a12b:free"],
        "best_for": ["code", "analyze_large", "docs"],
        "unavailable_if": lambda: not _family_gs("OPENROUTER_API_KEY"),
    },
    "perplexity": {
        "cost": 1,
        "speed": "fast",
        "ctx": 128000,
        "models": ["llama-3.1-sonar-large-128k-online"],
        "best_for": ["web_search_llm", "fact_check", "current_events"],
        "unavailable_if": lambda: not _family_gs("PERPLEXITY_API_KEY"),
    },
    "deepseek": {
        "cost": 1,
        "speed": "fast",
        "ctx": 64000,
        "models": ["deepseek-chat"],
        "best_for": ["code", "analyze", "report"],
        "unavailable_if": lambda: not _family_gs("DEEPSEEK_API_KEY"),
    },
    "claude": {
        "cost": 3,
        "speed": "fast",
        "ctx": 200000,
        "models": ["claude-sonnet-4"],
        "best_for": ["architecture", "critical_code", "security"],
        "unavailable_if": lambda: False,
    },
    "codex_cli": {
        "cost": 0,
        "speed": "fast",
        "ctx": 128000,
        "models": ["gpt-5.5"],
        "best_for": ["code", "complete"],
        "unavailable_if": lambda: not _family_has_codex_cli(),
    },
}

ROUTING = {
    "vectorize": ["ollama"],
    "py_compile": ["local"],
    "rag_search": ["local"],
    "generate_queries": ["groq", "llamacpp", "ollama", "hf"],
    "filter_results": ["groq", "ollama", "hf"],
    "classify_domain": ["groq", "llamacpp", "ollama"],
    "synthesize_short": ["groq", "gemini", "ollama"],
    "summarize_log": ["groq", "gemini"],
    "summarize_long": ["gemini"],
    "write_tests": ["llamacpp", "ollama", "openrouter_free"],
    "write_docs": ["gemini", "ollama"],
    "analyze_code": ["llamacpp", "ollama", "openrouter_free"],
    "code_review": ["groq", "openrouter_free"],
    "analyze_large": ["gemini"],
    "write_report": ["gemini", "groq"],
    "benchmark_eval": ["gemini", "groq"],
    "write_orphans": ["gemini", "ollama"],
    "write_changelog": ["groq", "ollama"],
    "web_search_agent": ["perplexity"],
    "research": ["groq", "gemini"],
    "architecture": ["claude"],
    "critical_code": ["claude"],
    "security_audit": ["claude"],
    "design_decision": ["claude"],
}


def status() -> dict:
    """Etat de tous les providers (disponibilité par famille)."""
    result = {}
    for name, info in _FAMILY_PROVIDERS.items():
        unavail_fn = info.get("unavailable_if")
        try:
            unavail = unavail_fn() if unavail_fn else False
        except Exception:
            unavail = True
        result[name] = {
            "available": not unavail,
            "cost": info["cost"],
            "speed": info["speed"],
            "models": info["models"],
            "best_for": info["best_for"][:3],
        }
    return result


def _keystone_pool_provider(task_type):
    # KEYSTONE Ph2 efferent: map forge_pool_registry.best() -> route_task provider.
    try:
        import sys as _sys
        _root = Path(__file__).resolve().parent.parent
        _sys.path.insert(0, str(_root / "tools"))
        from nokido_agent.tools.forge_pool_registry import best as _best
    except Exception:
        return None
    member = _best(task_type)
    if not member:
        return None
    m = str(member).lower()
    if m == "cli:codex":
        return "codex_cli"
    if m == "cli:gemini":
        return "gemini"
    if m.startswith("cli:"):
        return None
    for prov in ("llamacpp", "ollama", "groq", "gemini", "hf", "codex_cli"):
        if prov in m:
            return prov
    return None


def select_provider_statique(task_type: str) -> str:
    """Selectionne le meilleur provider disponible pour la tache (fallback statique)."""
    try:
        import sys as _sys
        _root = Path(__file__).resolve().parent.parent
        _sys.path.insert(0, str(_root / "tools"))
        from nokido_agent.tools.forge_route_solver import CRITICAL_TASKS, critical_capable_providers
        if (task_type or "").lower() in CRITICAL_TASKS:
            _s = status()
            for _p in critical_capable_providers():
                if _p in _s and _s[_p].get("available"):
                    return _p
            return "claude"
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", "app/forge_llm_router.py", 0, exc_info=True)
    if os.getenv("LAFORGE_KEYSTONE_PH2") == "1":
        try:
            _kp = _keystone_pool_provider(task_type)
            if _kp:
                _s = status()
                if _kp in _s and _s[_kp].get("available"):
                    return _kp
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", "app/forge_llm_router.py", 0, exc_info=True)
    candidates = ROUTING.get(task_type, ["groq", "ollama", "gemini"])
    if candidates == ["local"]:
        return "local"
    s = status()
    for name in candidates:
        if name in s and s[name]["available"]:
            return name
    for name in ["groq", "gemini", "ollama", "hf"]:
        if name in s and s[name]["available"]:
            return name
    return "claude"


# ── B90-1 lot 2 étape 2 : route_taches et _local déplacés depuis forge_task_router ──


_FAMILLE_VERS_SLOTS: dict[str, list[str]] = {
    "llamacpp": ["llamacpp_local"],
    "ollama": ["ollama_local", "ollama_mimo_v2"],
    "gemini": ["gemini_flash", "gemini_pro", "gemini_flash_lite", "gemini_gemma"],
    "groq": ["groq_fast", "groq_gpt_oss_120b"],
    "hf": ["hf_kimi_k2", "hf_deepseek_v3"],
    "openrouter_free": ["openrouter_free"],
    "deepseek": ["deepseek"],
    "claude": ["claude_cli", "claude_agent_sdk"],
}


async def route_taches(task_type: str, payload: dict) -> dict:
    """Route une tache vers le bon provider et l'execute."""
    import asyncio

    # Couche DecisionTree : prédit depuis le contenu du prompt
    # Fallback automatique sur routing statique si conf < 0.6
    _prompt = payload.get("prompt") or payload.get("objective", "")
    _dt_provider = ""
    try:
        from nokido_agent.app.forge_llm_router_dt import route_with_dt, log_decision as _log_dt

        _dt_provider, _dt_conf, _dt_src = route_with_dt(task_type, _prompt)
        if _dt_src == "dt":
            import logging as _log

            _log.getLogger("Nokido.TaskRouter").debug(f"[DT] {task_type} -> {_dt_provider} conf={_dt_conf:.2f}")
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 310, exc_info=True)
    prompt = payload.get("prompt") or payload.get("objective", "")
    if not prompt:
        return {"ok": False, "error": "payload.prompt requis"}

    # Court-circuit local deterministe (py_compile, vectorize, provider="local")
    _forced = payload.get("provider", "")
    if _forced == "local" or ROUTING.get(task_type, [None])[0] == "local":
        return await _local(task_type, payload)

    # ── AXE 2 : CAPACITÉ (TRANSPORT ≠ APPLICATIF) ──────────────────────────
    # Une tâche (même triviale) qui exige un PAT ou un accès réseau authentifié
    # (ex: github) n'est pas "locale". Elle doit être exécutée par un agent avec le profil owner (Claude/Antigravity).
    import re
    _axe2_cloud = bool(re.search(r"\b(gh_run|github|gh api|pull request|pr|issue|pat)\b", prompt, re.IGNORECASE))
    if _axe2_cloud:
        payload["force_local"] = False
        import logging
        logging.getLogger("Nokido.TaskRouter").info("[capability] Tâche requiert réseau/PAT -> force_local ignoré, escalade vers agent cloud (claude/antigravity)")

    # ── GARDE ANTI-GOODHART (B90-1 lot 2 etape 2, 16/12) ─────────────────────
    # Source unique : forge_route_solver. Criticité illisible -> traitée comme critique (fail-closed).
    try:
        from nokido_agent.tools.forge_route_solver import CRITICAL_TASKS, critical_capable_providers

        _critique = str(task_type or "").lower() in CRITICAL_TASKS
        _capables = set(critical_capable_providers())
    except Exception as _ge:  # noqa: BLE001
        __import__("logging").getLogger("Nokido.TaskRouter").warning(
            "[garde-critique] allowlist illisible (%s) : claude seul (fail-closed)", type(_ge).__name__)
        _critique, _capables = True, {"claude"}
    if _critique:
        if bool(payload.get("force_local")):
            return {"ok": False, "task_type": task_type,
                    "error": "tache critique : routage local refuse (garde anti-Goodhart, forge_route_solver)"}

    # Délégation vers LLMRouter.call_cascade pour les familles dotées de slots (B90-1 étape 3)
    _famille = _forced or _dt_provider or (ROUTING.get(task_type, ["groq"])[0])
    if _axe2_cloud and _famille not in _capables:
        _famille = "claude"
    # Revue 16/12 : call_cascade juge la criticite sur use_case (autre vocabulaire que CRITICAL_TASKS) ;
    # une tache critique ne part donc JAMAIS forcee sur une famille non capable (groq, ollama...).
    if _critique and _famille not in _capables:
        _famille = next((f for f in _capables if f in _FAMILLE_VERS_SLOTS), "claude")
    if _famille in _FAMILLE_VERS_SLOTS:
        _slots = _FAMILLE_VERS_SLOTS[_famille]
        _forced_slot = _slots[0] if _slots else ""
        _res = await asyncio.to_thread(
            get_router().call_cascade,
            prompt=prompt,
            use_case=task_type,
            max_tokens=payload.get("max_tokens", 500),
            timeout=int(payload.get("timeout", 45)),
            force_local=bool(payload.get("force_local")),
            forced_provider=_forced_slot,
        )
        if _res and _res.get("ok"):
            _selected = _res.get("provider", _forced_slot)
            _res["task_type"] = task_type
            _res["selected_provider"] = _selected
            try:
                from nokido_agent.app.forge_llm_router_dt import log_decision as _log_dt

                _log_dt(_prompt, task_type, _selected, _res.get("elapsed_ms", 0), True)
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 389, exc_info=True)
            return _res
        _attempts = (_res or {}).get("attempts") or []
        _tried = [a[0] if isinstance(a, (list, tuple)) else str(a) for a in _attempts] or ([_forced_slot] if _forced_slot else [])
        return {"ok": False, "error": (_res or {}).get("error", "cascade épuisée"), "task_type": task_type, "tried": _tried}

    # Familles sans slot (perplexity, codex_cli) : repli explicite par forge_agent_proxy.ask
    # (firewall + SecretGuard depuis efa94386f), puis call_cascade sans forced_provider si indisponible/echec.
    _tried: list[str] = []
    _avail = status()
    if _avail.get(_famille, {}).get("available", False):
        _tried.append(_famille)
        _per_call = int(payload.get("timeout", 45))
        from nokido_agent.app.forge_agent_proxy import ask as _ask

        _ask_res = None
        try:
            _ask_res = await asyncio.wait_for(
                _ask(
                    provider_name=_famille,
                    message=prompt,
                    rag_context=payload.get("rag_context", False),
                    max_tokens=payload.get("max_tokens", 500),
                ),
                timeout=_per_call,
            )
        except (asyncio.TimeoutError, Exception):  # noqa: BLE001
            _ask_res = None
        if _ask_res and _ask_res.get("ok"):
            _ask_res["task_type"] = task_type
            _ask_res["selected_provider"] = _famille
            try:
                from nokido_agent.app.forge_llm_router_dt import log_decision as _log_dt

                _log_dt(_prompt, task_type, _famille, _ask_res.get("latency_ms", 0), True)
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 389, exc_info=True)
            return _ask_res

    _res = await asyncio.to_thread(
        get_router().call_cascade,
        prompt=prompt,
        use_case=task_type,
        max_tokens=payload.get("max_tokens", 500),
        timeout=int(payload.get("timeout", 45)),
        force_local=bool(payload.get("force_local")),
    )
    if _res and _res.get("ok"):
        _selected = _res.get("provider", "")
        _res["task_type"] = task_type
        _res["selected_provider"] = _selected
        try:
            from nokido_agent.app.forge_llm_router_dt import log_decision as _log_dt

            _log_dt(_prompt, task_type, _selected, _res.get("elapsed_ms", 0), True)
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_llm_router.py', 389, exc_info=True)
        return _res
    _attempts = (_res or {}).get("attempts") or []
    _cascade_tried = [a[0] if isinstance(a, (list, tuple)) else str(a) for a in _attempts]
    return {"ok": False, "error": (_res or {}).get("error", "cascade épuisée"), "task_type": task_type, "tried": _tried + _cascade_tried}


async def _local(task_type: str, payload: dict) -> dict:
    _root = Path(__file__).resolve().parent.parent
    if task_type == "py_compile":
        import py_compile

        path = str(_root / payload.get("filepath", ""))
        try:
            py_compile.compile(path, doraise=True)
            return {"ok": True, "filepath": payload.get("filepath")}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    if task_type == "vectorize":
        try:
            from sentence_transformers import SentenceTransformer
            import sqlite3, numpy as np

            db = _root / "RAG" / "embeddings.db"
            conn = sqlite3.connect(str(db))
            limit = payload.get("limit", 200)
            domain = payload.get("domain")
            q = "SELECT id,text FROM rag_chunks WHERE embedding IS NULL"
            params = []
            if domain:
                q += " AND domain=?"
                params.append(domain)
            q += " LIMIT ?"  # payload de route_task (MCP ring 3) : borne liee et entiere (audit SQL 16/12)
            params.append(max(1, int(limit)))
            rows = conn.execute(q, params).fetchall()
            if not rows:
                conn.close()
                return {"ok": True, "vectorized": 0}
            model = SentenceTransformer("BAAI/bge-small-en-v1.5")
            vecs = model.encode([r[1][:512] for r in rows], normalize_embeddings=True, show_progress_bar=False)
            for (uid, _), vec in zip(rows, vecs):
                conn.execute("UPDATE rag_chunks SET embedding=? WHERE id=?", (vec.astype(np.float32).tobytes(), uid))
            conn.commit()
            conn.close()
            return {"ok": True, "vectorized": len(rows), "domain": domain}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    return {"ok": False, "error": f"local task inconnu: {task_type}"}
