"""forge_frugal_cascade.py — Cascade LLM small→large pattern FrugalGPT (Chen et al. 2023).

Source veille 2026-05-29 : FrugalGPT (Stanford) + RouteLLM (LMSYS) + LiteLLM (BerriAI).

Principe : try cheapest model FIRST + confidence gate. Si confidence < threshold,
escalate to bigger model. Economie ~70% tokens vs always-large sans degradation
significative pour 80% des requetes (queries simples/standard).

Tiers (ordre cout croissant, qualite croissante) :
1. local_small  : qwen2.5-coder 7B llama-server :8080 (gratuit, ~5s/42tok CPU)
2. cloud_small  : Cerebras gpt-oss-120b free (~200-500ms, 50k tok/min)
3. cloud_medium : Groq llama-3.3-70b-versatile free (30 req/min)
4. cloud_large  : Mistral large free OR Cerebras zai-glm-4.7

Confidence scoring : (a) self-report LLM "score 0-10 confidence" + (b) heuristique
output coherence (length, format compliance, contradictions).

API : `cascade(prompt, use_case='general')` retourne `{response, model_used, tiers_tried, confidence}`.
"""

from __future__ import annotations
import json, logging, os, re, time, urllib.request, urllib.error
from pathlib import Path

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

logger = logging.getLogger("frugal_cascade")

ROOT = Path(__file__).resolve().parent.parent


def _heuristic_confidence(text: str, prompt: str) -> float:
    """Score 0-1 confidence based on output coherence heuristics.

    Signals :
    - Length appropriate (not truncated, not too short)
    - No "I don't know" / hedging markers
    - JSON format respected if asked
    - Has structure (newlines, bullets if expected)
    """
    if not text:
        return 0.0
    score = 0.5  # start neutral
    n = len(text)

    # Length sanity
    if n < 20:
        score -= 0.3
    elif 50 < n < 4000:
        score += 0.1

    # Hedging markers reduce confidence
    hedges = (
        "i don't know",
        "i'm not sure",
        "cannot determine",
        "unclear",
        "as an ai",
        "i cannot",
        "je ne sais pas",
        "incertain",
    )
    low = text.lower()
    for h in hedges:
        if h in low:
            score -= 0.2
            break

    # JSON requested but not present
    if "json" in prompt.lower() and not (text.strip().startswith("{") or text.strip().startswith("[")):
        score -= 0.2
    # JSON requested and parseable
    if "json" in prompt.lower():
        try:
            json.loads(text.strip())
            score += 0.3
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_frugal_cascade.py', 194, exc_info=True)

    # Has structure
    if "\n" in text or "- " in text or "1. " in text:
        score += 0.1

    return max(0.0, min(1.0, score))


def cascade(
    prompt: str,
    use_case: str = "general",
    max_tokens: int = 600,
    confidence_threshold: float | None = None,
    self_judge_at_last: bool = False,
) -> dict:
    """Execute FrugalGPT-style cascade. Returns dict with response + metadata.

    Args:
        prompt: user prompt
        use_case: 'general' | 'code' | 'reasoning' | 'fast'
        max_tokens: cap per call
        confidence_threshold: escalate if below this (default 0.6)
        self_judge_at_last: if True, ask last successful tier to self-rate (extra call)

    Returns:
        {
            "response": str | None,
            "model_used": str,
            "tiers_tried": list[str],
            "confidence": float,
            "latency_ms": float,
            "escalated": bool,
        }
    """
    t_start = time.time()
    motifs: dict = {}
    final = {
        "response": None,
        "model_used": None,
        "confidence": 0.0,
        "tiers_tried": [],
        "escalated": False,
        "latency_ms": 0.0,
    }

    # ROUTE GOUVERNEE D'ABORD (2026-08-30, recadrage owner). Ce module joignait les
    # providers par `urllib` sur des URL et des modeles EN DUR, hors du routeur
    # souverain : donc sans rotation de cles, sans circuit breaker, sans RPM -- et
    # surtout SANS REPLI LOCAL, puisque `CASCADE_BY_USE_CASE` n'aligne que du cloud
    # la ou toutes les chaines de `forge_llm_router` se terminent par
    # `lmstudio_native` puis `ollama_local`. Mesure du jour : les trois tiers cloud
    # rendaient 402 / 403 / 404 et la GUI generative etait morte, alors que la
    # machine porte un modele local. Les codes HTTP n'etaient donc pas le defaut :
    # ils etaient le SYMPTOME du contournement. Le routeur rend en prime
    # `attempts: [(slot, error)]`, c'est-a-dire le denominateur ET les raisons.
    try:
        from nokido_agent.app.forge_llm_router import get_router

        r = get_router().call_cascade(prompt, use_case=use_case,
                                      max_tokens=max_tokens, timeout=45)
        essais = r.get("attempts") or []
        final["tiers_tried"] = [str(s) for s, _e in essais] or [r.get("provider") or "?"]
        final["echecs"] = {str(s): str(e)[:120] for s, e in essais if e}
        final["latency_ms"] = round(
            r.get("elapsed_ms") or (time.time() - t_start) * 1000, 1)
        texte = (r.get("text") or "").strip()
        if r.get("ok") and texte:
            final.update({
                "response": texte,
                "model_used": r.get("provider") or r.get("model") or "routeur",
                "confidence": round(_heuristic_confidence(texte, prompt), 3),
                "escalated": len(essais) > 1,
                "route": "routeur souverain",
            })
            return final
        # Le routeur a REPONDU et aucun slot n'a abouti. On ne repasse PAS par les
        # appels directs : ce serait refaire le contournement qu'on retire ici, et
        # le routeur a deja essaye la chaine entiere, repli local compris.
        final["route"] = "routeur souverain : aucun slot n'a repondu"
        return final
    except Exception as e:  # noqa: BLE001 - routeur INDISPONIBLE : repli NOMME
        # Seul cas ou l'ancien chemin sert encore : le routeur ne s'importe pas.
        # Un repli silencieux ferait passer une panne de routeur pour un choix.
        final["route"] = "routeur indisponible (%s: %s) -- repli appels directs" % (
            type(e).__name__, str(e)[:70])
        motifs["_routeur"] = final["route"]
        logger.warning("[frugal] %s", final["route"])
        # FAIL-CLOSED (15/12, doctrine owner « degrade, jamais en securite ») : ce `except` attrape AUSSI une garde du
        # routeur qui refuse en levant (pre_flight, DLP, SecretGuard) ; les appels directs ci-dessous partaient alors
        # SANS aucune garde, le refus devenait un envoi en clair. Routeur indisponible = echec NOMME, aucun envoi.
        # NR tests/nr/test_frugal_cascade_ferme_sans_routeur_nr.py. Migration des appelants : B90-1 lot 3.
        final["route"] += " -- REFUSE : aucun appel cloud direct sans les gardes du routeur"
        final["echecs"] = motifs
        final["latency_ms"] = round((time.time() - t_start) * 1000, 1)
        return final


def main():
    """CLI test."""
    import sys

    if len(sys.argv) < 2:
        print("Usage: forge_frugal_cascade.py <prompt> [use_case]")
        return
    prompt = sys.argv[1]
    use_case = sys.argv[2] if len(sys.argv) > 2 else "general"
    result = cascade(prompt, use_case=use_case)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
