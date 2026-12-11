"""Coffre cloisonne : les comptes du bac ne lisent pas les identites ring <= 3.

__FORGE_COLOR__ = "immunitaire/reconnaissance-du-soi"

Logique pure. Mode "observation" : signale `aurait_refuse:<code>` sans bloquer.
Migration : plan en dry-run uniquement ; la migration reelle est une commande
owner (tray) et ce module la refuse (PermissionError). Aucune valeur de secret
n'apparait dans les plans ni dans les journaux. Client d'echange minimal inclus
(RFC 8693 demande, RFC 9449 preuve avec cle ephemere).
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, Iterable, List, Tuple

from app import forge_dpop
from app import forge_token_exchange as te

logger = logging.getLogger("forge.coffre_cloisonne")

RING_MAX_CLOISONNE = 3

GENRES_SAIN = frozenset({"identite", "signature_push", "fournisseur", "autre"})
_GENRES_OBSERVES_PAR_DEFAUT = frozenset({"identite", "signature_push"})

_CLES_IDENTITE = frozenset({
    "FORGE_MCP_TOKEN",
    "LAFORGE_ADMIN_TOKEN",
    "LAFORGE_SUPERVISOR_TOKEN",
})

_CLES_SIGNATURE_PUSH = frozenset({
    "GITHUB_TOKEN",
    "CODEBERG_TOKEN",
    "GITLAB_TOKEN",
    "NOKIDO_AGENT_APP_PRIVATE_KEY",
    "SOURCEFORGE_SSH_PASSKEY",
})

_CLES_FOURNISSEUR = frozenset({
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_API_KEY_ORG",
    "BRAVE_API_KEY",
    "CEREBRAS_API_KEY",
    "COHERE_API_KEY",
    "DEEPSEEK_API_KEY",
    "EXA_API_KEY",
    "FIREWORKS_API_KEY",
    "FREEBOX_APP_TOKEN",
    "GEMINI_API_KEY",
    "GITHUB_MODELS_TOKEN",
    "GROQ_API_KEY",
    "HF_TOKEN",
    "JINA_API_KEY",
    "KAGGLE_API_TOKEN",
    "MISTRAL_API_KEY",
    "NVIDIA_API_KEY",
    "OPENAI_API_KEY",
    "OPENROUTER_API_KEY",
    "PCVL_CLOUD_TOKEN",
    "PERPLEXITY_API_KEY",
    "QUANDELA_TOKEN",
    "REPLICATE_API_TOKEN",
    "SAMBANOVA_API_KEY",
    "SERPER_API_KEY",
    "SMITHERY_API",
    "TAVILY_API_KEY",
    "TOGETHER_API_KEY",
    "WOODPECKER_TOKEN",
    "XAI_API_KEY",
})


def genre_secret(cle: str) -> str:
    """Classe une cle de secret dans un genre sain de GENRES_SAIN."""
    if not cle:
        return "autre"
    if cle.startswith("FORGE_TOKEN_") or cle in _CLES_IDENTITE:
        return "identite"
    if cle in _CLES_SIGNATURE_PUSH:
        return "signature_push"
    base = re.sub(r"_[2-5]$", "", cle)
    if base in _CLES_FOURNISSEUR or base.endswith(("_API_KEY", "_API_TOKEN")):
        return "fournisseur"
    return "autre"


def normaliser_genre(genre: str) -> str:
    """Garantit que le genre appartient a la liste blanche GENRES_SAIN ; sinon journalise et rend 'autre'."""
    if genre in GENRES_SAIN:
        return genre
    logger.warning("Genre coffre hors liste blanche %r : journalise comme 'autre'", genre)
    return "autre"


def decision_lecture(compte: str, genre: str, ring: int, comptes_bac: Iterable[str],
                     mode: str = "observation", principal_exempte: str | None = None,
                     genres_bloques: Iterable[str] | None = None) -> Tuple[bool, str]:
    """(autorise, raison). Refus : compte du bac, genre cible, ring <= 3.

    `principal_exempte` (COF-1 tranche 1, plan owner 30/10) : le service PROUVE par le superviseur dont le lecteur
    descend (le hub : il compare les Bearer et verifie les codes HMAC des boites aux lettres, il lui faut les jetons
    en clair). Seule une preuve deja etablie par l'appelant l'exempte ; None = decision d'avant."""
    genre = normaliser_genre(genre)
    if principal_exempte:
        return True, "exempte:%s" % principal_exempte
    cibles = frozenset(normaliser_genre(g) for g in genres_bloques) if genres_bloques is not None else _GENRES_OBSERVES_PAR_DEFAUT
    if compte in set(comptes_bac) and genre in cibles and ring <= RING_MAX_CLOISONNE:
        if mode == "observation":
            return True, "aurait_refuse:bac_ring_le_3"
        return False, "bac_ring_le_3"
    return True, "ok"


def planifier_migration(entrees: Iterable[Dict[str, Any]], dry_run: bool = True) -> Dict[str, Any]:
    """Liste les identites ring <= 3 a deplacer vers le coffre owner. Noms seulement."""
    if not dry_run:
        raise PermissionError("migration reelle = commande owner au tray, jamais ici")
    dep: List[Dict[str, Any]] = [
        {"nom": e["nom"], "ring": e["ring"], "vers": "coffre_owner"}
        for e in entrees if e.get("genre") == "identite" and e.get("ring", 99) <= RING_MAX_CLOISONNE]
    return {"execute": False, "deplacements": dep}


def cle_ephemere():
    from cryptography.hazmat.primitives.asymmetric import ec
    return ec.generate_private_key(ec.SECP256R1())


def demande_echange(jeton_job: str, job_id: str, audience: str, scope: str, cle) -> Dict[str, Any]:
    return {"grant_type": te.GRANT_TYPE, "subject_token": jeton_job,
            "subject_token_type": te.TYPE_JOB, "job_id": job_id, "audience": audience,
            "scope": scope, "dpop_jwk": forge_dpop.jwk_public(cle)}


def preuve_appel(cle, methode: str, uri: str, jeton_acces: str) -> str:
    return forge_dpop.creer_preuve(methode, uri, jeton_acces=jeton_acces, cle=cle)
