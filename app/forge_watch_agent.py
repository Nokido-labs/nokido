# -*- coding: utf-8 -*-
"""
forge_watch_agent.py — Veille active intelligente (Watch Agent)

PIPELINE N8N-STYLE (reprise possible à chaque étape) :

  THÈME
    → [LLM local] génère mots-clés raffinés      (step: keywords)
    → [vérification] pertinence des mots-clés    (step: verify_kw)
    → [SearXNG] recherche par mot-clé            (step: search)
    → [LLM local] post-traitement résultats      (step: refine)
    → [Nokido RAG] vectorisation + scoring      (step: ingest)
    → [biblio_raw] insertion si pertinent        (step: store)

PRINCIPES :
  - Chaque étape est une ligne dans watch_jobs (SQLite WAL)
  - Si interrompu → reprise depuis la dernière étape complétée
  - Toutes les transitions sont visibles via /api/watch/stream (SSE)
  - Les tâches longues sont détachées (thread daemon)

ANALOGIE BIOLOGIQUE :
  Yeux (SearXNG) → nerf optique (keywords) → cortex (LLM refine)
  → hippocampe (RAG ingest) → inconscient (biblio_raw queued)
"""

from __future__ import annotations
import hashlib, json, logging, os, re, sqlite3, threading, time, urllib.request, urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger("Nokido.WatchAgent")

ROOT = Path(__file__).resolve().parent.parent
# 04/12 (NR test_watch_agent_point_entree_cwd_etranger_nr) : le paquet-pont `nokido_agent` vit a la RACINE du depot ;
# lance en script (trusted_script --adopter / --redigerer-ingeres), le module mourait ici hors du cwd racine.
# Meme patron que tools/forge_ingest_github_repo.py (16/09).
import sys as _sys  # noqa: E402

if str(ROOT) not in _sys.path:
    _sys.path.insert(0, str(ROOT))
from nokido_agent.app.forge_db_path import db_path as _db_path  # realpath symlink C:->V: (writable, fix create_job readonly)

DB = _db_path()
SEARXNG_URL = os.environ.get("LAFORGE_SEARXNG_URL", "http://127.0.0.1:8080")

# ── Steps du pipeline ────────────────────────────────────────────────────────
STEPS = ["keywords", "verify_kw", "search", "refine", "ingest", "store", "digest", "done"]

# ── Gate de digestion Pipeline B (toutes surfaces, owner 23/11 + 25/11) ──────
ORGANE_DIGESTION = "app/forge_watch_agent.py"
MODELE_FICHE_PIPELINE_B = "docs/veilles/fiche_v4_execution_durable_2026-09-23.md"
PLAN_ARRIERE_DIGESTION = "docs/veilles/PLAN_ARRIERE_DIGESTION_2026-11-23.md"
SECTIONS_PIPELINE_B = (
    "PATTERNS",
    "NOKIDO_EXISTING",
    "EVIDENCE",
    "GAPS",
    "MINIMAL_EXPERIMENT",
    "NR",
    "DECISION",
)
# Ordre officiel §3 de docs/veilles/PLAN_ARRIERE_DIGESTION_2026-11-23.md (T10 exclu : deja V10-V14).
ARRIERE_ORDRE_FICHES = (
    ("T7", "fiche_v15_memoire_agents_contexte_2026-11-23.md"),
    ("T6", "fiche_v16_securite_agents_mcp_skills_2026-11-23.md"),
    ("T5", "fiche_v17_orchestration_acp_worktrees_2026-11-23.md"),
    ("T9", "fiche_v18_regulation_ressources_machine_2026-11-23.md"),
    ("T2", "fiche_v19_outillage_cli_api_2026_2026-11-23.md"),
    ("T11+T12", "fiche_v20_auto_amelioration_et_evaluation_2026-11-23.md"),
    ("T8", "fiche_v21_homeostasie_physiologie_2026-11-23.md"),
    ("T3", "fiche_v22_ordonnancement_vliw_2026-11-23.md"),
    ("T4", "fiche_v23_egraphs_superoptimisation_2026-11-23.md"),
    ("T13", "fiche_v24_modeles_souverainete_2026-11-23.md"),
    ("T1", "fiche_v25_apollo_agc_reprise_2026-11-23.md"),
)
ARRIERE_THEMES_NE_PAS_REFAIRE = frozenset({"T10"})

# Surfaces canoniques reconnues par le hub (toutes surfaces gouvernees).
SURFACES_VALIDES = frozenset({
    "CLAUDE", "CLAUDE_CLI", "CLAUDE_CODE", "CLAUDE_VEILLE_APPROFONDIE",
    "ANTIGRAVITY", "AGY", "OPENCODE", "OPENCODE_GLM",
    "MISTRAL", "MAMMOUTH", "HEADLESS",
    "GEMINI", "CODEX", "COPILOT", "COPILOT_CLI", "CLINE", "ROO",
    "SYSTEM", "CURIOSITY_DRIVER", "WATCH_AGENT", "OWNER", "HUB", "ADMIN", "UI", "TEST",
    # 06/12 (decision owner ; NR tests/nr/test_gate_digestion_admet_la_soif_nr.py) : organe interne de la soif
    # epistemique -- refuse par le portail bloquant depuis le 25/11, zero veille soif apres le 21/11 (job_bb8587aaf8cc)
    "SOIF_EPISTEMIQUE",
})
_SURFACES_PREFIXES = (
    "AGT_", "WRK_", "CLAUDE_", "AGY_", "ANTIGRAVITY_",
    "OPENCODE_", "MISTRAL_", "MAMMOUTH_", "HEADLESS_",
    "GEMINI_", "CODEX_", "COPILOT_",
    "UI_", "UI:", "OWNER_", "OWNER:", "ADMIN_", "ADMIN:",
)
_WJ_ID_RE = re.compile(r"\bwj_[a-z0-9_]{4,}\b", re.I)
# 05/12 (NR test_marqueur_brouillon_prose_nr) : insensible a la casse, la prose citee « difficile a verifier » valait
# marqueur. Marqueur = forme MAJUSCULE, ou entre crochets/parentheses quelle que soit la casse.
_BROUILLON_MARQUEURS_RE = re.compile(
    r"À\s*VÉRIFIER|A\s*VERIFIER|[\[(]\s*(?i:[àa]\s*v[ée]rifier)\s*[\])]|(?i:BROUILLON\s*[—-]\s*NON\s*VALID[EÉ])"
)
_GUIDANCE_ORGANE_DIGESTION = (
    f"Passer par l'organe canonique : {ORGANE_DIGESTION} "
    f"(create_job -> noeud digest/DigestAgent -> brouillon docs/veilles/brouillons/ "
    f"-> fiche Pipeline B validee selon {MODELE_FICHE_PIPELINE_B} ; "
    f"arriere : {PLAN_ARRIERE_DIGESTION})."
)
_CANON_ORGANE_TOKENS = (
    "forge_watch_agent", "digestagent", "revalider_verdict_veille",
    "docs/veilles/brouillons/", "docs\\veilles\\brouillons\\",
    "gate_digestion", "test_gate_digestion", "forge_veille_digest",
)
_RX_UPDATE_WATCH_COMPLETED = re.compile(
    r"\bUPDATE\s+watch_jobs\b[^;\n]*\bstatus\s*=\s*['\"]completed['\"]", re.I
)
_RX_DIGEST_HORS_ORGANE_1 = re.compile(
    r"\b(dig[eéè]r\w*|digestion|synth[eéè]s\w*|synth[eéè]tis\w*|"
    r"produi\w+\s+(?:une\s+|la\s+)?fiche|[eé]cri\w+\s+(?:une\s+|la\s+)?fiche)\b"
    r".{0,90}\b(veille\w*|wj_[a-z0-9_]{4,}|pipeline\s*b|watch_jobs|watch_veille|arri[eè]re\w*)\b",
    re.I | re.S,
)
_RX_DIGEST_HORS_ORGANE_2 = re.compile(
    r"\b(veille\w*|wj_[a-z0-9_]{4,}|watch_jobs|watch_veille)\b"
    r".{0,90}\b(dig[eéè]r\w*|digestion|synth[eéè]s\w*|synth[eéè]tis\w*|fiche\s+pipeline\s*b|fiche_v\d+)\b",
    re.I | re.S,
)
_RX_SCRIPT_DIGEST_MAISON = re.compile(
    r"(?:digest\w*[_-]veille|veille\w*[_-]digest|synthes\w*[_-]veille|"
    r"diger\w*[_-]veille|fiche[_-]veille\w*)\S*\.py\b",
    re.I,
)
_RX_T10_REFAIRE = re.compile(
    r"(?:\b(dig[eéè]r\w*|synth[eéè]s\w*|fiche|refaire|relancer)\b.{0,60}\bT10\b"
    r"|\bT10\b.{0,60}\b(dig[eéè]r\w*|synth[eéè]s\w*|fiche|refaire|relancer)\b)",
    re.I | re.S,
)
_RX_T10_EXCLUSION_MENTION = re.compile(
    r"ne\s+pas\s+refaire|exclu|interdit|refus\w*|d[eé]j[aà]\s+dig[eé]r", re.I
)
_RX_APPEL_DIRECT_DIGEST = re.compile(
    r"\b(?:def\s+digest\w*\s*\(|digest_veille\s*\(|digerer_veille\s*\(|"
    r"synthese_veille\s*\(|(?<!\w)digest\s*\()",
    re.I,
)

# Garde anti-fabrication (2026-07-10). Un resultat de recherche sans CORPS n'est
# pas du savoir : c'est un titre et une URL. Quand SearXNG tombe (keeper crit du
# 2026-07-08 -> 2026-07-10) les etapes LLM en amont continuent de produire des
# entrees plausibles ; l'ingest les vectorisait telles quelles. Resultat observe :
# 6 chunks au corps IDENTIQUE pour 6 URLs distinctes de claudepluginhub.com,
# embeddes dans le RAG et indiscernables d'une source reelle (auto-empoisonnement).
_MIN_CONTENT_CHARS = 80

# Chrome de navigation des pages JS-rendered (GitHub/Springer/PKP) : le crawl
# rapatrie le squelette de nav et non l'article. Ca franchit _MIN_CONTENT_CHARS
# (la chrome fait des milliers de chars) ET le dedup md5 (chaque page a sa
# propre chrome) -> il faut un signal dedie.
_CHROME_MARKERS = (
    "skip to content",
    "skip to main content",
    "skip to main navigation",
    "skip to site footer",
    "open menu",
    "advertisement",
    "doubleclick.net",
    "enable javascript",
    "accept all cookies",
)
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
# Magic bytes des payloads binaires que le crawl rapatrie tels quels quand une
# URL sert un fichier au lieu d'une page (DOI -> PDF direct). Vectoriser ca
# produit un chunk de flux compresse : zero valeur au retrieval, et il franchit
# _is_boilerplate (aucun lien, aucun marqueur de chrome).
_BINARY_MAGICS = ("%PDF-", "PK\x03\x04", "\x89PNG", "GIF8", "\xff\xd8\xff", "%!PS")


def _is_binary_payload(content: str) -> bool:
    """True si `content` est un fichier binaire et non du texte.

    Deux signaux : magic bytes en tete, ou forte proportion d'octets de
    controle (un flux compresse en est saturé, de la prose n'en a aucun).
    """
    head = content.lstrip()[:8]
    if any(head.startswith(m) for m in _BINARY_MAGICS):
        return True
    probe = content[:2000]
    if not probe:
        return False
    ctrl = sum(1 for ch in probe if ord(ch) < 32 and ch not in "\t\n\r")
    return ctrl / len(probe) > 0.05
# Seuil calibre sur les 15 chunks vectorises le 2026-07-16 : la prose plafonne a
# 4.9 liens/1k (arxiv 2412.03801) tandis que la chrome demarre a 8.0 (menus
# GitHub/PKP/Springer, jusqu'a 21.9). 6.0 = milieu du fosse. Compter les LIENS,
# pas les chars d'ancre : une barre de nav = beaucoup de liens tres courts.
_MAX_LINKS_PER_1K = 6.0


def _is_boilerplate(content: str) -> bool:
    """True si `content` est une chrome de navigation plutot que de la prose.

    La densite de liens SEULE ne suffit pas a decider : un README GitHub ou une
    liste `awesome-*` est legitimement dense en liens -- c'est son contenu. Le
    discriminant est le marqueur de chrome, que ces pages n'ont pas. D'ou :
      1. >= 2 marqueurs distincts  -> chrome (un menu se cite plusieurs fois).
      2. 1 marqueur ET densite > _MAX_LINKS_PER_1K -> chrome (un article de
         prose peut citer un marqueur par hasard, mais pas avec 10 liens/1k).
    On rate ainsi la chrome sans marqueur ; c'est le prix a payer pour ne
    jamais jeter un vrai README. Precision > rappel : un faux negatif coute un
    chunk de bruit, un faux positif detruit une source reelle.
    """
    low = content.lower()
    n_markers = sum(1 for m in _CHROME_MARKERS if m in low)
    if n_markers >= 2:
        return True
    if not n_markers:
        return False
    n_links = len(_MD_LINK_RE.findall(content))
    return n_links / max(len(content) / 1000, 0.001) > _MAX_LINKS_PER_1K

# ── DB init ───────────────────────────────────────────────────────────────────

DDL_WATCH = """
CREATE TABLE IF NOT EXISTS watch_jobs (
    id           TEXT PRIMARY KEY,
    theme        TEXT NOT NULL,
    idea_id      TEXT NOT NULL DEFAULT 'veille_active',
    step         TEXT NOT NULL DEFAULT 'keywords',
    status       TEXT NOT NULL DEFAULT 'pending',
    keywords_json TEXT,
    search_results_json TEXT,
    refined_json TEXT,
    n_ingested   INTEGER DEFAULT 0,
    n_stored     INTEGER DEFAULT 0,
    agent        TEXT DEFAULT 'SYSTEM',
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    error        TEXT
);
CREATE INDEX IF NOT EXISTS idx_watch_status ON watch_jobs(status, step);
"""

# SSE broadcast (shared avec nokido_hub si importé)
_SSE_CALLBACKS: list = []


def _broadcast(event: dict) -> None:
    """Broadcast un event de pipeline à tous les listeners SSE."""
    for cb in list(_SSE_CALLBACKS):
        try:
            cb(event)
        except Exception:  # muet-ok : un auditeur SSE deconnecte ne casse ni la diffusion ni le journal (1 ligne/evenement)
            pass
    print(
        f"[WATCH] {event.get('step', '?')} -> {event.get('status', '?')} | {event.get('theme', '?')[:40]}", flush=True
    )


def register_sse_callback(cb) -> None:
    _SSE_CALLBACKS.append(cb)


def _get_conn() -> sqlite3.Connection:
    """Connexion AUTOCOMMIT — `sqlite3.connect()` nu ouvre une transaction IMPLICITE
    au premier INSERT et garde le verrou d'ecriture jusqu'au commit. Sous un second
    ecrivain (une ingestion qui tourne en parallele), le voisin se prend
    `OperationalError: database is locked` MALGRE `busy_timeout` : ce dernier attend
    un verrou liberable, pas un verrou tenu par une transaction restee ouverte.

    Mesure 2026-07-25 : les 3 veilles thematiques lancees pendant une ingestion ont
    TOUTES echoue ainsi — le workflow autonome devenait inutilisable des qu'autre
    chose ecrivait. `open_writer()` est le pattern deja prouve ailleurs
    (isolation_level=None + WAL + busy_timeout, « 0 contention sous N workers »).
    """
    try:
        from nokido_agent.app.forge_db_path import open_writer

        conn = open_writer(timeout=30.0)
    except Exception:  # noqa: BLE001
        conn = sqlite3.connect(str(DB), timeout=30, isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
    conn.executescript(DDL_WATCH)
    return conn


def _get_conn_ro() -> Optional[sqlite3.Connection]:
    """Connexion SQLite LECTURE SEULE (`mode=ro`, 0 ecriture, 0 DDL) pour les sondes de dette/gate."""
    p = Path(DB)
    if not p.is_file():
        return None
    try:
        uri = p.resolve().as_uri() + "?mode=ro"
        return sqlite3.connect(uri, uri=True, timeout=2.0)
    except Exception:  # noqa: BLE001 - base illisible : l'appelant traite None
        return None


# ── VERDICT METIER D'UNE CHAINE ───────────────────────────────────────────────
# MESURE 2026-08-31 sur les 45 jobs de `watch_jobs` : QUATRE portent un verdict
# plus optimiste que leurs propres etapes. Le cas net est `wj_aef42808d` —
# keywords, verify_kw, search, refine et crawl OK, `ingest` FAILED sur
# « database is locked », `store` completed — et le job se lit `completed`, avec
# n_ingested=220 pour n_stored=4. Trois autres jobs lisent `completed` en portant
# au moins un node `degraded`.
#
# CAUSE : le verdict etait deduit du SEUL compteur de retention. Une etape
# OBLIGATOIRE cassee restait donc invisible des lors que le stockage avait ecrit
# quelque chose. Un worker vivant et un compteur non nul ne prouvent pas qu'une
# veille a fait son travail : le verdict doit lire les ETAPES.
_STEPS_OBLIGATOIRES = ("search", "ingest", "store")
_NODE_CASSE = ("failed", "stalled", "retry_pending")
_NODE_EN_COURS = ("pending", "running")


def verdict_chaine(nodes, n_stored: int, dedup: bool = False, degrade: Optional[str] = None,
                   *, n_ingested: Optional[int] = None, fiche_valide: Optional[bool] = None) -> str:
    """Verdict METIER d'une veille, deduit des etapes ET du resultat.

    `nodes` = iterable de couples (step_name, status). Une chaine ABSENTE (chemin
    direct, aucun node en base) rend EXACTEMENT le verdict d'avant, celui de la
    retention seule : ce chemin n'a pas d'etapes a contredire, et changer son
    comportement serait une regression deguisee en correctif.

    Sorties, toutes deja connues du corps + `ingere_non_digere` (owner 23/11 & 25/11) :
      indetermine       les etapes n'ont pas pu etre LUES — aucun verdict possible
      en_cours          une etape n'a pas de statut terminal — pas encore de verdict
      failed            une etape OBLIGATOIRE est cassee ET rien n'a ete retenu
      completed_partial une etape est cassee mais du resultat a survecu
      completed_dedup   rien de neuf, la base possedait deja (ce n'est pas un echec)
      completed_empty   rien retenu, aucune etape cassee (vide ASSUME)
      ingere_non_digere matiere ingeree/stockee SANS fiche Pipeline B validee
      completed         retention non nulle, toutes etapes terminees ET fiche validee (quand gate actif)

    `en_cours` est le troisieme etat qui manquait : une chaine inachevee n'a pas
    un verdict neutre, elle n'en a pas encore. Le confondre avec un verdict est
    ce qui permet a un restart de transformer une veille incomplete en succes.
    """
    if nodes is None:
        # ILLISIBLE n'est ni ABSENT ni VIDE — les trois etats du contrat maison,
        # ici appliques a la lecture des etapes elles-memes. Rendre `[]` sur une
        # base momentanement inaccessible la rendait indiscernable du chemin
        # DIRECT, et la retention seule suffisait alors a ecrire `completed` :
        # une erreur de LECTURE se transformait en preuve de SUCCES.
        # `indetermine` n'accuse pas (ce n'est pas `failed`), ne promet rien
        # (ce n'est pas `completed`) et ne suggere pas qu'un travail continue
        # (ce n'est pas `en_cours`).
        return "indetermine"
    etats = {str(s or ""): str(st or "") for s, st in nodes}
    if any(st in _NODE_EN_COURS for st in etats.values()):
        return "en_cours"
    # P1 (10/11, NR test_veille_bloque_par_dependance_nr) : `degrade` = motif CONNU de l'executeur quand la
    # recherche web n'a pas eu lieu (SearXNG muet, repli academique). Sans lui, 5 veilles du 10/11 finissaient
    # `completed` sur des abstracts hors sujet, ou `completed_empty` lu « le sujet n'existe pas ».
    casses = [s for s, st in etats.items() if st in _NODE_CASSE]
    a_ingere = int(n_stored or 0) > 0 or int(n_ingested or 0) > 0
    if casses and not a_ingere and any(s in _STEPS_OBLIGATOIRES for s in casses):
        return "failed"
    # (place APRES `failed` : une etape obligatoire CASSEE reste `failed`, contrat de
    # test_veille_fin_libere_docker_et_zero_resultat_nr ; `degrade` ne vise que la recherche DEGRADEE.)
    # INGERE != RETENU (mesure 23/11, job_5142b6714218) : 270 fragments entres au RAG, store
    # `degraded` a 0 -> le verdict ecrivait `completed_empty` (« rien retenu ») et l'appelant
    # re-ingerait les memes URL. Etape store degradee alors que quelque chose est entre = partiel.
    if int(n_stored or 0) == 0 and int(n_ingested or 0) > 0 and etats.get("store") == "degraded":
        return "completed_partial"
    if degrade:
        return "completed_partial" if int(n_stored or 0) > 0 else "bloque_par_dependance"
    if casses:
        if casses == ["digest"] and a_ingere and fiche_valide is not True:
            return "ingere_non_digere"
        return "completed_partial"
    # Gate de digestion Pipeline B (owner 23/11 + 25/11) : actif des que la chaine porte le noeud
    # `digest` ou qu'un verdict de fiche (`fiche_valide`) est explicitement demande. `n_ingested` seul
    # est un compteur factuel (requis par le verdict `store=degraded` -> `completed_partial`, alpha
    # 7749c6a49) et ne doit PAS basculer une chaine historique sans `digest` dont `store` est la
    # derniere etape (NR test_veille_cloture_store_nr).
    porte_gate_digest = ("digest" in etats) or (fiche_valide is not None)
    if porte_gate_digest:
        if a_ingere:
            return "completed" if fiche_valide is True else "ingere_non_digere"
        return "completed_dedup" if dedup else "completed_empty"
    if int(n_stored or 0) > 0:
        return "completed"
    return "completed_dedup" if dedup else "completed_empty"


def surface_est_valide(agent: Optional[str]) -> bool:
    """True si `agent` designe une surface repertoriee par le hub Nokido."""
    norm = str(agent or "").strip().upper()
    if not norm or norm in ("INCONNU", "UNKNOWN", "NONE", "ANON", "ANONYMOUS"):
        return False
    if norm in SURFACES_VALIDES:
        return True
    return any(norm.startswith(p) and len(norm) > len(p) for p in _SURFACES_PREFIXES)


def valider_contenu_fiche_pipeline_b(contenu: str, job_id: Optional[str] = None,
                                     *, exiger_ref_veille: bool = False) -> tuple[bool, str]:
    """Verifie le contrat Pipeline B (modele fiche_v4_execution_durable_2026-09-23.md).

    Retourne `(ok, raison)` :
      - toutes les 7 sections PATTERNS -> NOKIDO_EXISTING -> EVIDENCE -> GAPS -> MINIMAL_EXPERIMENT -> NR -> DECISION ;
      - aucun marqueur de brouillon non etabli (`À VÉRIFIER`, `BROUILLON — NON VALIDÉ`) ;
      - si `job_id` est donne, il doit etre cite explicitement dans la fiche ;
      - si `exiger_ref_veille` est True (et `job_id` absent), au moins une reference `wj_*` / `watch:` / plan arriere.
    """
    txt = str(contenu or "")
    if not txt.strip():
        return False, "fiche vide"
    manquantes = [
        sec for sec in SECTIONS_PIPELINE_B
        if not re.search(rf"(?mi)^#{{1,3}}\s*(?:\d+\.\s*)?{sec}\b", txt)
    ]
    if manquantes:
        return False, f"sections Pipeline B manquantes : {', '.join(manquantes)}"
    if _BROUILLON_MARQUEURS_RE.search(txt):
        return False, "marqueur de brouillon non etabli present (A VERIFIER / BROUILLON - NON VALIDE)"
    if job_id:
        if job_id not in txt:
            return False, f"identifiant de veille {job_id} non cite dans la fiche"
    elif exiger_ref_veille:
        has_ref = bool(_WJ_ID_RE.search(txt)) or ("watch:" in txt) or ("PLAN_ARRIERE_DIGESTION" in txt)
        if not has_ref:
            return False, "aucune reference de veille (wj_* ou watch:) citee dans la fiche"
    return True, "ok"


# 29/11 (décision owner « câbler dans l'organe », NR test_digestion_takehome_reportee_nr) : une fiche take-home digérée
# dont la matière ne rejoint ni le journal du pilote ni les pistes closes du registre est invisible de la boucle de
# décision (payé le 29/11 : R1-SCR restée « candidate »). Contrat en vigueur pour les fiches datées du 29/11 et après.
_FICHE_TAKEHOME_RE = re.compile(r"^fiche_takehome_.*?_(\d{4}-\d{2}-\d{2})\.md$", re.I)
_TAKEHOME_REPORT_DEPUIS = "2026-11-29"
# 02/12 (relecture externe) : une fiche TRANSVERSALE (ex. fiche_evo_devo_codage_indirect_...) echappait au suivi,
# l'appartenance n'etant lue que dans le prefixe du nom. Elle peut desormais etre DECLAREE dans le contenu :
# une ligne `domaines: [takehome, ...]` en tete de fiche ; la date reste celle du suffixe _AAAA-MM-JJ.md du nom.
_DOMAINES_FICHE_RE = re.compile(r"(?mi)^\s*domaines?\s*:\s*\[?([^\]\n]*)")
_DATE_NOM_FICHE_RE = re.compile(r"_(\d{4}-\d{2}-\d{2})\.md$", re.I)


def _date_takehome_declaree(nom: str, contenu: str) -> str | None:
    """Date de la fiche si son appartenance au take-home est DECLAREE en tete (2 000 premiers caracteres), sinon None."""
    m = _DOMAINES_FICHE_RE.search(str(contenu or "")[:2000])
    if not m:
        return None
    domaines = {d.strip().strip("'\"`").lower() for d in m.group(1).split(",")}
    if not domaines & {"takehome", "take-home", "take_home"}:
        return None
    d = _DATE_NOM_FICHE_RE.search(nom)
    return d.group(1) if d else None
_MISSION_TAKEHOME = Path(__file__).resolve().parents[1] / "sandbox" / "workspace" / "defi_anthropic" / "mission"
_LIRE = object()


def _lire_suivi_takehome() -> tuple:
    """(journal du pilote, registre épistémique) lus sur disque ; None pour un fichier illisible."""
    out = []
    for nom in ("JOURNAL_DECISIONS_PILOTE.md", "ETAT_EPISTEMIQUE_MISSION_860.md"):
        try:
            out.append((_MISSION_TAKEHOME / nom).read_text(encoding="utf-8"))
        except OSError:
            out.append(None)
    return tuple(out)


def report_digestion_takehome(nom_fiche: str, contenu: str, journal=_LIRE, registre=_LIRE) -> tuple[str, str]:
    """REPORTEE / A_REPORTER / ILLISIBLE / NON_CONCERNEE pour une fiche de digestion take-home.

    La section DECISION doit porter `journal:Dn` (entrée `### Dn` présente au journal du pilote) ou
    `registre:pistes_closes` (section « Pistes closes » présente au registre). Trois états : un journal ou un registre
    illisible ne prouve rien, il rend ILLISIBLE, jamais REPORTEE."""
    nom = Path(str(nom_fiche or "")).name
    m = _FICHE_TAKEHOME_RE.match(nom)
    date = m.group(1) if m else _date_takehome_declaree(nom, contenu)
    if not date or date < _TAKEHOME_REPORT_DEPUIS:
        return "NON_CONCERNEE", ("fiche hors take-home (ni prefixe fiche_takehome_, ni `domaines: [takehome]` declare) "
                                 "ou anterieure au contrat du 29/11")
    if journal is _LIRE or registre is _LIRE:
        j, r = _lire_suivi_takehome()
        journal = j if journal is _LIRE else journal
        registre = r if registre is _LIRE else registre
    if journal is None or registre is None:
        return "ILLISIBLE", "journal du pilote ou registre epistemique illisible : report non prouve"
    sec = re.split(r"(?mi)^#{1,3}\s*(?:\d+\.\s*)?DECISION\b", str(contenu or ""), maxsplit=1)
    decision = sec[1] if len(sec) > 1 else ""
    for n in re.findall(r"journal:D(\d+)\b", decision):
        if re.search(rf"(?m)^#{{2,4}}\s*D{n}\b", journal):
            return "REPORTEE", f"journal:D{n}"
    if "registre:pistes_closes" in decision and re.search(r"(?mi)^#{1,3}\s*Pistes closes\b", registre):
        return "REPORTEE", "registre:pistes_closes"
    return "A_REPORTER", ("DECISION sans pointeur verifie : citer journal:Dn (entree du journal du pilote) ou "
                          "registre:pistes_closes (section du registre)")


def valider_fiche_pipeline_b(chemin: Path, job_id: Optional[str] = None) -> tuple[bool, str]:
    """Valide une fiche Pipeline B sur disque (jamais dans `brouillons/`) ; fiche take-home : report exigé (29/11)."""
    p = Path(chemin)
    if not p.is_file():
        return False, f"fiche introuvable : {p}"
    if "brouillons" in {part.lower() for part in p.parts}:
        return False, f"un brouillon ({p.name}) ne vaut pas fiche Pipeline B validee"
    try:
        contenu = p.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return False, f"fiche illisible ({type(exc).__name__}): {p}"
    ok, raison = valider_contenu_fiche_pipeline_b(contenu, job_id=job_id)
    if not ok:
        return ok, raison
    etat, motif = report_digestion_takehome(p.name, contenu)   # lit journal/registre seulement si take-home
    if etat in ("A_REPORTER", "ILLISIBLE"):
        return False, f"{etat.lower()}: {motif}"
    return ok, raison


def fiche_pipeline_b_valide(job_id: str, docs_dir: Optional[Path] = None) -> tuple[bool, Optional[Path], str]:
    """Cherche sous `docs/veilles/` (hors `brouillons/`) une fiche Pipeline B validee citant `job_id`."""
    base = Path(docs_dir) if docs_dir is not None else (ROOT / "docs" / "veilles")
    if not base.is_dir():
        return (
            False,
            None,
            f"ingere_non_digere: dossier {base} absent (modele: {MODELE_FICHE_PIPELINE_B})",
        )
    for cand in sorted(base.glob("fiche_*.md")):
        ok, _ = valider_fiche_pipeline_b(cand, job_id=job_id)
        if ok:
            return True, cand, "ok"
    return (
        False,
        None,
        f"ingere_non_digere: aucune fiche Pipeline B validee citant {job_id} sous {base} "
        f"(modele: {MODELE_FICHE_PIPELINE_B})",
    )


# ── Doctrine digestion option 3 (owner 30/11) : l'organe possede le cycle brouillon -> candidat -> fiche ──────────
# Delegues = CANDIDATS bornes par un brouillon IDENTIFIE (chemin + SHA) en zone candidats ; promotion = organe seul,
# apres 4 controles (vivant, provenance, qualification, valeur) + forme + report take-home ; jamais `completed` sur un
# retour LLM : seul revalider_verdict_veille (fiche validee + chaine) change le statut d'une veille.
SURFACE_ORGANE_VEILLE = "ORGANE_VEILLE"
ZONE_CANDIDATS = "candidats"
JOURNAL_PROMOTIONS = "promotions_veille.jsonl"
QUALIFICATIONS_PREUVE = ("DECLARED", "OBSERVED", "TEST_VERIFIED", "UNKNOWN")
VALEURS_OPERATIONNELLES = ("NOUVEAU", "LACUNE_COMBLEE", "EXPERIENCE", "A_ECARTER")
_RX_MARQUEUR_BROUILLON = re.compile(r"brouillon:([\w./\\-]+\.md)@([0-9a-f]{12})\b")
_RX_CITATION_VIVANT = re.compile(r"\b((?:app|tools|tests|proxy_deno|docs|sandbox)/[\w./-]+\.\w+):(\d+)\b")


def empreinte_brouillon(chemin) -> str:
    """sha256[:12] du texte du brouillon, fins de ligne normalisees en LF (meme regle que les consignes)."""
    t = Path(chemin).read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(t.encode("utf-8")).hexdigest()[:12]


def _racine_depot() -> Path:
    return Path(__file__).resolve().parents[1]


def _brouillon_identifie(rel, sha, racine) -> tuple[bool, str]:
    """Brouillon sous docs/veilles/brouillons/, present, et d'empreinte EGALE a celle declaree."""
    rel_n = str(rel or "").replace("\\", "/").strip()
    if not rel_n.startswith("docs/veilles/brouillons/") or ".." in rel_n:
        return False, f"brouillon hors docs/veilles/brouillons/ : {rel_n!r}"
    p = Path(racine) / rel_n
    if not p.is_file():
        return False, f"brouillon introuvable : {rel_n}"
    if empreinte_brouillon(p) != str(sha or "").strip():
        return False, f"empreinte du brouillon {rel_n} differente de {sha!r} (falsifiee ou brouillon substitue)"
    return True, "ok"


def entete_candidat(contenu) -> tuple[dict, str]:
    """En-tete `---` cle: valeur --- d'un candidat (brouillon, brouillon_sha12, modele, provenance, fiche, job_id)."""
    txt = str(contenu or "")
    m = re.match(r"\A---\s*\n(.*?)\n---\s*\n?", txt, re.S)
    if not m:
        return {}, txt
    tete = {}
    for ligne in m.group(1).splitlines():
        if ":" in ligne:
            k, v = ligne.split(":", 1)
            tete[k.strip()] = v.strip()
    return tete, txt[m.end():]


# 06/12 (critique ChatGPT P1 ; NR test_test_verified_recu_nr) : un test qui EXISTE n'est pas un test VERT.
_RX_RECU_TEST = re.compile(r"\brecu:\s*(job_[0-9a-f]{8,16})\b")


def recu_test_vert(racine, job_id: str, test_path: Optional[str] = None, *, code_paths=None) -> bool:
    """Recu d'execution : « CE test a passe sur CE code » (critique externe 06/12, P1 ; NR test_test_verified_recu_nr).
    Exige : un test NOMME ; journal sandbox/jobs/<id>.log avec des tests passes, aucun echec, et le nom du test ;
    .rc = 0 ; le registre <id>.json porte le head_sha du lancement ; test (et code cite) INCHANGES depuis ce SHA, copie
    de travail comprise (git diff --quiet). Toute piece absente ou illisible : pas de recu (jamais un vert suppose)."""
    import subprocess as _sp
    if not test_path:
        return False
    jobs = Path(racine) / "sandbox" / "jobs"
    try:
        t = (jobs / f"{job_id}.log").read_text(encoding="utf-8", errors="replace")
        rc = (jobs / f"{job_id}.rc").read_text(encoding="utf-8", errors="replace").strip()
        head = (json.loads((jobs / f"{job_id}.json").read_text(encoding="utf-8")) or {}).get("head_sha")
    except (OSError, ValueError):
        return False
    if not re.search(r"\b\d+ passed\b", t) or re.search(r"\b\d+ (?:failed|errors?)\b", t):
        return False
    if Path(test_path).name not in t or rc != "0" or not re.fullmatch(r"[0-9a-f]{40}", str(head or "")):
        return False
    chemins = [str(test_path)] + [str(c) for c in (code_paths or [])]
    try:
        d = _sp.run(["git", "-c", "safe.directory=*", "-C", str(racine), "diff", "--quiet", head, "--", *chemins],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    except (OSError, _sp.SubprocessError):  # muet-ok : diff illisible = pas de recu (rendu False)
        return False
    return d.returncode == 0


def _controles_promotion(corps: str, racine) -> list[str]:
    """Les 4 controles de la doctrine, en plus de la forme : (1) confrontation au vivant (fichier:ligne cites),
    (2) provenance de chaque affirmation d'EVIDENCE, (3) qualification DECLARED/OBSERVED/TEST_VERIFIED/UNKNOWN,
    (4) valeur operationnelle en DECISION. Liste vide = conforme."""
    manques: list[str] = []
    # 01/12 (NR test_controles_promotion_stricts_nr) : zero citation passait (le premier candidat voie 1 ne confrontait
    # rien au code). La confrontation au vivant EXIGE au moins une citation fichier:ligne.
    # 05/12 (NR test_confrontation_par_symbole_nr) : `chemin.py:fonction` LU vaut confrontation, verifie pareil
    # 06/12 (NR test_preuve_code_hors_python_nr) : symboles TS/JS confrontes aussi (declaration, jamais un commentaire)
    symboles = re.findall(r"((?:app|tools|tests|proxy_deno|nokido_agent)/[\w/.-]+\.%s):([A-Za-z_]\w*)\b" % _EXT_CODE,
                          corps)
    if not _RX_CITATION_VIVANT.findall(corps) and not symboles:
        manques.append("(1) aucune confrontation au vivant : NOKIDO_EXISTING ne cite aucun fichier:ligne")
    for chemin, nom in set(symboles):
        p = Path(racine) / chemin
        motif = (r"(?m)^\s*(?:async\s+)?(?:def|class)\s+%s\b|^%s\s*[:=]" % (re.escape(nom), re.escape(nom))
                 if chemin.endswith(".py") else "(?m)" + _RX_DECL_TEXTE % re.escape(nom))
        if not p.is_file():
            manques.append(f"(1) fichier cite absent du vivant : {chemin}")
        elif not re.search(motif, p.read_text(encoding="utf-8", errors="replace")):
            manques.append(f"(1) symbole cite absent du vivant : {chemin}:{nom}")
    # ... et une preuve qui reprend l'exemple du prompt est FABRIQUEE (recopiee mot pour mot le 01/12).
    if re.search(r"(?i)matrice de contradictions \(source:|<affirmation", corps):
        manques.append("(2) EVIDENCE reprend l'exemple du prompt (preuve fabriquee)")
    for chemin, ligne in _RX_CITATION_VIVANT.findall(corps):
        p = Path(racine) / chemin
        if not p.is_file():
            manques.append(f"(1) fichier cite absent du vivant : {chemin}")
            continue
        n = len(p.read_text(encoding="utf-8", errors="replace").splitlines())
        if int(ligne) > n:
            manques.append(f"(1) ligne {ligne} citee au-dela de {chemin} ({n} lignes)")
    sec = re.split(r"(?mi)^#{1,3}\s*(?:\d+\.\s*)?EVIDENCE\b", corps, maxsplit=1)
    evid = re.split(r"(?m)^#{1,3}\s", sec[1], maxsplit=1)[0] if len(sec) > 1 else ""
    puces = [l for l in evid.splitlines() if l.strip().startswith("- ")]
    if not puces:
        manques.append("(2) aucune affirmation sourcee dans EVIDENCE")
    for l in puces:
        q = re.match(r"\s*-\s*\[([A-Z_]+)\]", l)
        if not q or q.group(1) not in QUALIFICATIONS_PREUVE:
            manques.append(f"(3) qualification absente ou hors {QUALIFICATIONS_PREUVE} : {l.strip()[:80]}")
        # 04/12 P0 geste 3 : une preuve citee par identifiant (E<n>, jugee par verifier_preuves_citees) EST une source
        if "source:" not in l and not re.search(r"\(preuve:\s*E\d+", l):
            manques.append(f"(2) affirmation sans source : {l.strip()[:80]}")
    dec = re.split(r"(?mi)^#{1,3}\s*(?:\d+\.\s*)?DECISION\b", corps, maxsplit=1)
    v = re.search(r"valeur:\s*([A-Z_]+)", dec[1] if len(dec) > 1 else "")
    if not v or v.group(1) not in VALEURS_OPERATIONNELLES:
        manques.append(f"(4) valeur operationnelle absente ou hors {VALEURS_OPERATIONNELLES}")
    # 05/12 soir (NR test_contexte_vivant_repli_fichiers_nr, veille MCP) : A_ECARTER avec 4 lacunes listees -- une
    # veille qui revele des manques n'est pas a ecarter ; la contradiction est refusee, jamais promue.
    gs = re.split(r"(?mi)^#{1,3}\s*(?:\d+\.\s*)?GAPS\b", corps, maxsplit=1)
    gaps = re.split(r"(?m)^#{1,3}\s", gs[1], maxsplit=1)[0] if len(gs) > 1 else ""
    # seules les lacunes QUALIFIEES (`- [UNKNOWN] ...`) sont affirmees par la veille ; les mots-cles orphelins du tri
    # deterministe (hors_sujet -> A_ECARTER, non qualifies) n'en sont pas (test_candidat_deterministe_nr)
    # 06/12 (NixOS re-analysee ; NR test_a_ecarter_avec_lacunes_suffixees_par_le_jury_refuse) : le suffixe du jury des
    # lacunes (« -- lacune non instrumentee : aucune recherche ») faisait passer toute lacune pour un neant
    lacunes = [l for l in gaps.splitlines() if re.match(r"\s*-\s*\[[A-Z_]+\]", l)
               and not re.search(r"(?i)\b(n[ée]ant|aucune?|sans_objet|none)\b", l.split(" -- ", 1)[0])]
    if v and v.group(1) == "A_ECARTER" and lacunes:
        manques.append(f"(4) DECISION A_ECARTER contredit {len(lacunes)} lacune(s) listee(s) dans GAPS")
    # 06/12 (canari wj_85270bf503 ; NR test_decision_coherente_nr) : LACUNE_COMBLEE promue alors que ses 2 lacunes
    # etaient tombees en UNKNOWN et l'experience CONTRADICTED -- la valeur doit etre PORTEE par ce qui a survecu.
    if v and v.group(1) == "LACUNE_COMBLEE" and not [l for l in lacunes if not re.match(r"\s*-\s*\[UNKNOWN\]", l)]:
        manques.append("(4) DECISION LACUNE_COMBLEE non portee : aucune lacune n'a survecu aux jurys (toutes UNKNOWN)")
    if v and v.group(1) == "EXPERIENCE":
        es = re.split(r"(?mi)^#{1,3}\s*(?:\d+\.\s*)?MINIMAL_EXPERIMENT\b", corps, maxsplit=1)
        exp = re.split(r"(?m)^#{1,3}\s", es[1], maxsplit=1)[0] if len(es) > 1 else ""
        # seules les lignes QUALIFIEES ont ete jugees ; le candidat deterministe (non qualifie, jamais promu,
        # test_semantique_incertain_jamais_escalade) n'est pas concerne
        qualifiees = [l for l in exp.splitlines() if re.match(r"\s*-\s*\[[A-Z_]+\]", l)]
        if qualifiees and all(re.match(r"\s*-\s*\[UNKNOWN\]", l) for l in qualifiees):
            manques.append("(4) DECISION EXPERIENCE non portee : aucune experience n'a survecu aux jurys")
    # 06/12 ~00 h (canari, fiche NixOS wj_bfd16b12ae ; NR test_promotion_fiche_creuse_nr) : fiche sans aucune preuve de
    # la VEILLE et absence affirmee OBSERVED sur un extrait -- fausse moelle promue, veille passee `completed`.
    if puces and not any(re.search(r"\(preuve:\s*E\d+|source:\s*(?:https?://|wj_)", l) for l in puces):
        manques.append("(5) aucune affirmation d'EVIDENCE tiree de la veille (preuve E<n> ou source externe) : "
                       "la fiche ne digere rien")
    for l in puces:
        q = re.match(r"\s*-\s*\[([A-Z_]+)\]", l)
        if q and q.group(1) in ("OBSERVED", "TEST_VERIFIED") and _RX_ABSENCE.search(l):
            manques.append(f"(6) absence affirmee {q.group(1)} (UNKNOWN != NO, une absence ne s'observe pas sur un "
                           f"extrait) : {l.strip()[:80]}")
        if q and q.group(1) == "TEST_VERIFIED":
            r = _RX_RECU_TEST.search(l)
            tp = re.search(r"\btests/[\w/.-]+\.py", l)
            code = re.findall(r"\b(?:app|tools)/[\w/.-]+\.%s\b" % _EXT_CODE, l)
            if not (r and recu_test_vert(racine, r.group(1), tp.group(0) if tp else None, code_paths=code)):
                manques.append(f"(7) TEST_VERIFIED sans recu d'execution vert (recu: job_<id>) : {l.strip()[:80]}")
    return manques


_RX_ABSENCE = re.compile(r"(?i)\b(?:n'(?:a|ont|est|existe|impl[ée]mente|utilise|dispose|offre|poss[èe]de|g[èe]re|"
                         r"supporte)\s+(?:pas|aucun|aucune|ni)|ne\s+\w+\s+pas|absence\s+d|aucune?\s+(?:m[ée]canisme|"
                         r"support|gestion|impl[ée]mentation)|does\s+not|doesn't|lacks?|no\s+(?:mechanism|support))")


def juger_candidat_delegue(corps: str, brouillon_txt: str, *, juge_fn=None, juges=None, reparer_fn=None) -> dict:
    """05/12 (owner « avec des pointeurs la limite se contourne » ; NR test_promotion_juge_candidat_delegue_nr) : un
    candidat REDIGE ailleurs (delegue par pointeur) est juge par l'ORGANE sur les preuves E<n> du brouillon qu'il
    pointe, comme la voie locale. Statuts : JUGE (corps reecrit : non soutenu -> UNKNOWN), INCOMPLET (aucune citation,
    aucune affirmation soutenue, juge muet), SANS_MATIERE (vieux brouillon sans preuves numerotees, dit)."""
    preuves = preuves_de_matiere(brouillon_txt)
    if not preuves:
        return {"statut": "SANS_MATIERE", "corps": corps, "certifiees": 0, "bilan": "sans_matiere_numerotee"}
    mj: dict = {}
    try:
        v = verifier_preuves_citees(corps, preuves, juge_fn=juge_fn, meta_juge=mj,
                                    juges=None if juge_fn else (juges or jury_par_defaut()), reparer_fn=reparer_fn)
    except Exception as exc:  # noqa: BLE001 - jury en panne : JUGE_INDISPONIBLE, jamais une certification
        return {"statut": "INCOMPLET", "raison": "JUGE_INDISPONIBLE (%s: %s)" % (type(exc).__name__, exc)}
    # 05/12 (NR test_jury_trace_et_recherche_probante_nr) : 12 secours sur 36 sans savoir quel jure avait flanche
    detail = [{k: str(j.get(k))[:160] if k == "essais" else j.get(k)
               for k in ("fournisseur", "modele_servi", "modele_source", "effort", "voie", "llm", "secours",
                         "essais", "prompts")}
              for j in (mj.get("juges") or [mj])]
    if not v["verdicts"]:
        return {"statut": "INCOMPLET", "raison": "aucune affirmation citee par identifiant de preuve (E<n>)",
                "jury_detail": detail}
    if not v["certifiees"]:
        if v["secours"] and not any(x["voie"] == "llm" for x in v["verdicts"]):
            return {"statut": "INCOMPLET", "raison": "JUGE_INDISPONIBLE : %d affirmation(s) au seul secours lexical, "
                    "qui ne certifie jamais" % v["secours"], "jury_detail": detail}
        return {"statut": "INCOMPLET", "raison": "aucune affirmation soutenue par ses preuves (%d jugees : %s)"
                % (len(v["verdicts"]), "; ".join(x["raison"] for x in v["verdicts"][:3])), "jury_detail": detail}
    return {"statut": "JUGE", "corps": v["corps"], "certifiees": v["certifiees"], "jury_detail": detail,
            "bilan": "%d/%d certifiees par le jury de l'organe, %d secours, %d non soutenues"
                     % (v["certifiees"], len(v["verdicts"]), v["secours"], v["non_soutenues"])}


# 06/12 (critique ChatGPT P2 ; NR test_couverture_matiere_nr) : « digere » ne disait pas quelle part de la matiere
# avait ete examinee. MESURE a chaque promotion (journal + pied de fiche), pas un garde.
_RX_CITE_PREUVES = re.compile(r"\(preuve:\s*(E\d+(?:\s*,\s*E\d+)*)")
_PIED_COUVERTURE = "> Couverture de la matiere : "


def couverture_matiere(txt_brouillon: str, corps: str) -> dict:
    """Fragments E<n> du brouillon, montres au modele (consigne plafonnee a _CAP_BROUILLON_PROMPT), cites par la
    fiche. Brouillon sans preuves numerotees : SANS_MATIERE, jamais une couverture nulle inventee."""
    tous = list(dict.fromkeys(_RE_TAG_PREUVE.findall(txt_brouillon or "")))
    if not tous:
        return {"etat": "SANS_MATIERE", "fragments": 0, "vus": 0, "cites": 0, "non_cites": [], "non_vus": [],
                "partiels": []}
    # 06/12 (critique externe P1 ; NR test_marqueur_inclus_contenu_tronque_est_partiel) : un fragment s'etend de son
    # marqueur au marqueur suivant. VU = contenu entier sous le plafond ; PARTIEL = marqueur vu, contenu coupe.
    mat = _matiere_brouillon(txt_brouillon)
    pos = [(m.start(), m.end(), m.group(1)) for m in _RE_TAG_PREUVE.finditer(mat)]
    vus, partiels = set(), set()
    for i, (_debut, fin_tag, e) in enumerate(pos):
        fin = pos[i + 1][0] if i + 1 < len(pos) else len(mat.rstrip())
        if fin <= _CAP_BROUILLON_PROMPT:
            vus.add(e)
        elif fin_tag < _CAP_BROUILLON_PROMPT:  # marqueur entier + au moins un caractere de contenu ; marqueur coupe = non vu
            partiels.add(e)
    partiels -= vus
    cites = {e for g in _RX_CITE_PREUVES.findall(corps or "") for e in re.findall(r"E\d+", g)} & set(tous)
    cov = {"etat": "MESUREE", "fragments": len(tous), "vus": sum(1 for e in tous if e in vus), "cites": len(cites),
           "non_cites": [e for e in tous if e not in cites], "partiels": [e for e in tous if e in partiels],
           "non_vus": [e for e in tous if e not in vus and e not in partiels]}
    # 06/12 (critique externe Q2, NR test_couverture_statut_global_nr) : statut GLOBAL par liste blanche. L'emetteur
    # de la selection = la ligne « _tri deterministe : ... N ecarte(s) au budget » ecrite dans le brouillon.
    t = _RX_TRI_ECARTES.search(txt_brouillon or "")
    cov["ecartes_tri"] = int(t.group(1)) if t else None
    if cov["partiels"] or cov["non_vus"]:
        cov["statut"] = "PARTIAL"
    elif t is None:
        cov["statut"] = "ILLISIBLE"
    else:
        cov["statut"] = "SAMPLED" if cov["ecartes_tri"] else "COMPLETE"
    return cov


_RX_TRI_ECARTES = re.compile(r"_tri deterministe :.*?(\d+) ecarte\(s\) au budget")


# 06/12 (critique externe Q5, NR test_manifeste_compact_fiche_nr) : manifeste COMPACT dans la fiche, detail au journal
_LIGNE_MANIFESTE = "> Manifeste : "


def ligne_manifeste(trace: dict, tete: dict) -> str:
    """Une ligne : modele servi, sha du code juge, bilans des jurys, statut de couverture, horodatage de la ligne du
    journal de promotion (le detail). Valeur absente = ILLISIBLE, jamais devinee."""
    def _ratio(d, a="certifiees", b="affirmations"):
        if isinstance(d, str):  # bilan TEXTE de juger_candidat_delegue (« 9/10 certifiees par le jury ... »)
            m = re.match(r"\s*(\d+)/(\d+) certifiees", d)
            return "%s/%s" % m.groups() if m else "ILLISIBLE"
        return "%s/%s" % (d[a], d[b]) if isinstance(d, dict) and a in d and b in d else "ILLISIBLE"
    jc, jl = trace.get("jury_code") or {}, trace.get("jury_lacunes") or {}
    head = str(jc.get("code_head") or "")[:12] or "ILLISIBLE"
    return (_LIGNE_MANIFESTE + "modele %s ; code @%s ; preuves %s ; code %s, hors sujet %s ; lacunes %s gardees ; "
            "couverture %s ; detail : journal de promotion, ligne du %s"
            % (tete.get("modele") or "ILLISIBLE", head, _ratio(trace.get("jury")), _ratio(jc),
               jc.get("hors_sujet", "ILLISIBLE"), _ratio(jl, "gardees", "lacunes"),
               (trace.get("couverture") or {}).get("statut") or "ILLISIBLE", trace.get("ts") or "ILLISIBLE"))


def corps_avec_manifeste(corps: str, trace: dict, tete: dict) -> str:
    """Ligne de manifeste en fin de corps, AVANT le pied de couverture (qui court jusqu'a la fin) ; idempotent."""
    base = re.sub(r"\n*%s.*\Z" % re.escape(_PIED_COUVERTURE), "", (corps or "").rstrip("\n"), flags=re.S)
    pied = (corps or "").rstrip("\n")[len(base):]
    base = re.sub(r"\n*^%s.*$" % re.escape(_LIGNE_MANIFESTE), "", base, flags=re.M).rstrip("\n")
    return "%s\n\n%s\n%s" % (base, ligne_manifeste(trace, tete), (pied.strip("\n") + "\n") if pied else "")


def corps_avec_couverture(corps: str, cov: dict) -> str:
    """Pied de fiche : la couverture mesuree, en derniere ligne ; idempotent (un pied existant est remplace)."""
    base = re.sub(r"\n*%s.*\Z" % re.escape(_PIED_COUVERTURE), "", (corps or "").rstrip("\n"), flags=re.S)
    if cov.get("etat") != "MESUREE":
        ligne = "illisible (brouillon sans preuves numerotees)"
    else:
        ligne = "%s -- %d/%d fragments cites, %d/%d montres en entier au modele" % (
            cov.get("statut") or "ILLISIBLE", cov["cites"], cov["fragments"], cov["vus"], cov["fragments"])
        if cov.get("ecartes_tri"):
            ligne += " ; %d ecarte(s) par le tri au budget" % cov["ecartes_tri"]
        if cov["non_cites"]:
            ligne += " ; non cites : %s" % ", ".join(cov["non_cites"][:40])
        if cov.get("partiels"):
            ligne += " ; tronques : %s" % ", ".join(cov["partiels"][:40])
        if cov["non_vus"]:
            ligne += " ; NON montres au modele : %s" % ", ".join(cov["non_vus"][:40])
    return "%s\n\n%s%s\n" % (base, _PIED_COUVERTURE, ligne)


MARQUE_LEGACY = "> LEGACY_UNVERIFIED :"
_LIGNE_LEGACY = (MARQUE_LEGACY + " promue sans trace du jury des preuves au journal de promotion ; conservee, NON "
                 "validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.")


def _veille_d_origine(rep_journal: Path, nom: str) -> Optional[str]:
    """Veille (job_id) de la DERNIERE promotion PROMUE de la fiche `nom` au journal ; None si inconnue ou journal
    illisible (07/12, fiche versionnee : une origine inconnue n'est jamais « une autre veille »)."""
    origine = None
    try:
        lignes = (Path(rep_journal) / JOURNAL_PROMOTIONS).read_text(encoding="utf-8").splitlines()
    except OSError:  # muet-ok : origine inconnue -> None, l'appelant garde le refus d'ecrasement
        return None
    for l in lignes:
        try:
            e = json.loads(l)
        except ValueError:
            if nom in l:  # ligne illisible qui parle de CETTE fiche : origine inconnue (jamais devinee)
                return None
            continue  # muet-ok : ligne illisible sans rapport avec la fiche, sans effet sur son origine
        if isinstance(e, dict) and e.get("statut") == "PROMUE":
            cible = (e.get("fiche_surchargee") or {}).get("cible") or e.get("fiche")
            if cible and Path(str(cible)).name == nom:
                origine = (str(e.get("job_id") or "").strip() or None)
    return origine


def fiches_sans_jury(racine=None) -> Optional[list]:
    """Choix owner 06/12 (NR test_fiches_legacy_unverified_nr) : LISTE BLANCHE -- n'est verifiee que la fiche dont le
    journal de promotion porte une entree PROMUE avec un bilan de jury ; toute autre fiche_*.md est rendue. Journal
    absent ou illisible : None (jamais « toutes verifiees » ni « aucune »)."""
    racine = Path(racine) if racine is not None else _racine_depot()
    rep = racine / "docs" / "veilles"
    try:
        lignes = [json.loads(l) for l in (rep / JOURNAL_PROMOTIONS).read_text(encoding="utf-8").splitlines()
                  if l.strip()]
    except (OSError, ValueError):  # muet-ok : ILLISIBLE, rendu None a l'appelant qui le dit
        return None
    jugees = set()
    for e in lignes:
        if isinstance(e, dict) and e.get("statut") == "PROMUE" and e.get("jury"):
            cible = (e.get("fiche_surchargee") or {}).get("cible") or e.get("fiche")
            if cible:
                jugees.add(Path(str(cible)).name)

    def _porte_manifeste(p: Path) -> bool:
        # 06/12 (lot 2, job_28ff65f02ada ; NR test_fiche_sans_manifeste_legacy_nr) : 6 fiches promues par l'ANCIEN
        # jury (sans manifeste) passaient pour verifiees. Verifiee = jugee ET manifeste ; illisible = non verifiee.
        try:
            return any(l.startswith(_LIGNE_MANIFESTE) for l in p.read_text(encoding="utf-8").splitlines())
        except OSError:  # muet-ok : fiche illisible -> non verifiee (liste blanche), rendue a l'appelant
            return False

    return sorted(p.name for p in rep.glob("fiche_*.md") if p.name not in jugees or not _porte_manifeste(p))


def marquer_legacy(racine=None) -> dict:
    """Ajoute la ligne LEGACY_UNVERIFIED sous le titre des fiches sans jury ; idempotent, aucune suppression."""
    racine = Path(racine) if racine is not None else _racine_depot()
    noms = fiches_sans_jury(racine)
    if noms is None:
        return {"etat": "ILLISIBLE", "marquees": 0, "raison": "journal de promotion illisible"}
    faites = []
    for nom in noms:
        p = racine / "docs" / "veilles" / nom
        t = p.read_text(encoding="utf-8", errors="replace")
        if MARQUE_LEGACY in t:
            continue
        tete, _, reste = t.partition("\n")
        p.write_text("%s\n\n%s\n%s" % (tete, _LIGNE_LEGACY, reste), encoding="utf-8")
        faites.append(nom)
    return {"etat": "MARQUE", "marquees": len(faites), "sans_jury": len(noms), "fiches": faites}


def rejouer_jury_legacy(racine, nom: str, *, scene=None, publier: bool = False, juges=None, juge_fn=None,
                        candidat=None) -> dict:
    """06/12 (critique externe Q1, NR test_rejeu_jury_legacy_nr) : REJUGE une fiche LEGACY_UNVERIFIED par la promotion
    de l'organe (memes jurys, memes controles). Candidat = corps de la fiche (sans marque, manifeste ni pied) + en-tete
    vers SON brouillon (empreinte). Etats : NON_LEGACY, SANS_BROUILLON, JURY_REFUSE (reste LEGACY, raison), REJUGEE
    (mise en scene), REJUGEE_PUBLIEE (la fiche rejugee remplace la LEGACY). Publier exige un compte qui ecrit
    docs/veilles (trusted_script) ; le bac n'y ecrit pas."""
    racine = Path(racine)
    p = racine / "docs" / "veilles" / Path(nom).name
    try:
        txt = p.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return {"etat": "ILLISIBLE", "fiche": nom, "raison": type(exc).__name__}
    scene = Path(scene) if scene is not None else racine / "sandbox" / "workspace" / "rejeu_legacy"
    if candidat is not None and not Path(candidat).is_absolute():
        # 06/12 (diag job_65efe709f202, NR test_candidat_relatif_au_depot_hors_racine) : la CLI passe le candidat
        # relatif au DEPOT ; trusted_script ne tourne pas depuis la racine
        candidat = racine / candidat

    def _entree_journal(texte: str):
        """Ligne du journal de promotion designee par le manifeste de `texte` (« ligne du <ts> »), None sinon."""
        m_ts = re.search(r"ligne du (\S+)\s*$", next((l for l in texte.splitlines()
                                                     if l.startswith(_LIGNE_MANIFESTE)), ""))
        trouvee = None
        for d in (racine / "docs" / "veilles", scene):
            try:
                for l in (d / JOURNAL_PROMOTIONS).read_text(encoding="utf-8", errors="replace").splitlines():
                    try:
                        e = json.loads(l)
                    except ValueError:  # muet-ok : ligne de journal illisible, ignoree (la preuve vient d'une autre)
                        continue
                    if m_ts and e.get("ts") == m_ts.group(1):
                        trouvee = e
            except OSError:  # muet-ok : journal absent -> pas de preuve (rendu None, l'appelant rejuge ou refuse)
                continue
        return trouvee

    def _publier_montree(brouillon_nom=None):
        """06/12 (faute « publiee identique a l'octet » ; NR test_rejeu_publie_tel_que_montre_nr) : publier REJUGEAIT --
        second jury, verdicts differents de la fiche montree (v22 code 1/5 -> 2/6, job_1e5150dcd7f6). Publie la fiche
        JUGEE EN SCENE si le journal prouve qu'elle vient de CE candidat, inchange depuis ; sinon None."""
        ancienne = scene / Path(nom).name
        if not (publier and candidat is not None and ancienne.is_file()):
            return None
        montree = ancienne.read_text(encoding="utf-8")
        e = _entree_journal(montree)
        try:
            inchange = e is not None and datetime.fromisoformat(e["ts"]).timestamp() >= Path(candidat).stat().st_mtime
        except (OSError, ValueError, KeyError):
            inchange = False
        if not (e and e.get("statut") == "PROMUE" and e.get("candidat") == Path(candidat).name and inchange):
            return None
        # 3e critique ChatGPT P1-1 (NR test_fiche_de_scene_modifiee_apres_jugement_refusee) : la fiche de scene doit
        # etre, a l'empreinte pres, celle que le jury a produite ; sans empreinte au journal (avant ce correctif), pas
        # de preuve -> on rejuge (montree=False), jamais une copie presumee
        if not e.get("fiche_sha256") or e.get("fiche_sha256") != empreinte_fiche(montree):
            return None
        p.write_text(montree, encoding="utf-8")
        if empreinte_fiche(p.read_text(encoding="utf-8")) != e["fiche_sha256"]:  # octets publies = contenu juge
            raise OSError("publication de %s : empreinte relue differente du contenu juge" % nom)
        return {"fiche": nom, "statut": "PROMUE", "raison": "fiche jugee en scene publiee telle que montree",
                "brouillon": brouillon_nom, "etat": "REJUGEE_PUBLIEE", "montree": True}

    if MARQUE_LEGACY not in txt:
        # 06/12 (owner « restaurer les versions montrees », NR test_restaure_la_montree_sur_une_fiche_publiee_du_meme_
        # candidat) : une fiche deja publiee par un rejeu du MEME candidat peut recevoir la fiche montree ; toute autre
        # fiche non LEGACY reste intouchee
        e_pub = _entree_journal(txt)
        if candidat is not None and e_pub and e_pub.get("candidat") == Path(candidat).name:
            pub = _publier_montree()
            if pub:
                return pub
        return {"etat": "NON_LEGACY", "fiche": nom}
    brouillon = None
    for wj in dict.fromkeys(re.findall(r"wj_[0-9a-f]{10}", txt)):
        # le plus RECENT (un brouillon regenere remplace l'ancien sans E<n>)
        tr = sorted((racine / "docs" / "veilles" / "brouillons").glob("brouillon_%s_*.md" % wj),
                    key=lambda x: x.stat().st_mtime)
        if tr:
            brouillon, job = tr[-1], wj
            break
    if brouillon is None:
        return {"etat": "SANS_BROUILLON", "fiche": nom, "raison": "aucun brouillon pour les veilles citees"}
    corps = re.sub(r"\n*%s.*\Z" % re.escape(_PIED_COUVERTURE), "", txt, flags=re.S)
    corps = re.sub(r"(?m)^(?:%s|%s).*\n?" % (re.escape(MARQUE_LEGACY), re.escape(_LIGNE_MANIFESTE)), "", corps)
    corps = re.sub(r"\n{3,}", "\n\n", corps).strip() + "\n"
    (scene / "candidats").mkdir(parents=True, exist_ok=True)
    cand = scene / "candidats" / (Path(nom).stem + "__rejeu.md")
    # lot 1 bis (job_e4971af81b09, NR test_candidat_redige_promu_a_la_place) : une fiche LEGACY qui ne cite aucun E<n>
    # n'a rien a rejuger -> l'organe la REDIGE a nouveau depuis le brouillon regenere (candidat_cli, fiche=nom) et le
    # rejeu promeut CE candidat
    if candidat is not None:
        cand = Path(candidat)
    else:
        cand.write_text("\n".join([
        "---", "brouillon: %s" % brouillon.relative_to(racine).as_posix(),
        "brouillon_sha12: %s" % empreinte_brouillon(brouillon), "modele: LEGACY (fiche promue sans jury)",
        "provenance: %s rejeu_legacy" % SURFACE_ORGANE_VEILLE, "fiche: %s" % Path(nom).name, "job_id: %s" % job,
            "---", ""]) + corps, encoding="utf-8")
    # publier = la fiche montree (jugee en scene) quand le journal le prouve ; sinon rejuger, et le dire (montree=False)
    pub = _publier_montree(brouillon.name)
    if pub:
        return pub
    ancienne = scene / Path(nom).name
    # rejeu v22 bis (job_2ddf240b823a, NR test_rejeu_remplace_sa_propre_mise_en_scene) : la scene est l'ATELIER du
    # rejeu ; la fiche d'un rejeu precedent est mise de cote (precedents/, horodatee), jamais supprimee ni un refus
    if ancienne.exists():
        (scene / "precedents").mkdir(parents=True, exist_ok=True)
        ancienne.replace(scene / "precedents" / ("%s_%s.md" % (Path(nom).stem,
                                                              time.strftime("%Y%m%dT%H%M%S", time.gmtime()))))
    r = promouvoir_candidat(cand, surface=SURFACE_ORGANE_VEILLE, racine=racine, docs_dir=scene, juges=juges,
                            juge_fn=juge_fn, fiche=Path(nom).name, revalider=False, rejeu=True)
    res = {"fiche": nom, "statut": r.get("statut"), "raison": r.get("raison"), "brouillon": brouillon.name}
    if r.get("statut") == "INCOMPLET" and "SANS_MATIERE" in str(r.get("raison") or ""):
        # lot 1 (job_65c7ed646700) : brouillon d'avant le 04/12 sans E<n> -- le jury n'a PAS siege, ce n'est pas un refus
        return dict(res, etat="BROUILLON_A_REGENERER")
    if r.get("statut") == "INCOMPLET" and "aucune affirmation citee" in str(r.get("raison") or ""):
        return dict(res, etat="FICHE_SANS_CITATIONS")  # a rediger par l'organe (candidat_cli), puis candidat=
    if r.get("statut") != "PROMUE":
        # un refus qui n'est pas celui d'un jury (ecrasement, illisible...) dit SON statut, jamais « JURY_REFUSE »
        return dict(res, etat="JURY_REFUSE" if r.get("statut") in ("INCOMPLET", "REFUSE", "NON_CONFORME")
                    else r.get("statut"))
    rejugee = scene / Path(nom).name
    if not publier:
        return dict(res, etat="REJUGEE", fiche_rejugee=str(rejugee))
    p.write_text(rejugee.read_text(encoding="utf-8"), encoding="utf-8")
    return dict(res, etat="REJUGEE_PUBLIEE", montree=False)  # rejugee a la publication : pas la fiche montree


def retirer_marque_legacy(racine, nom: str) -> bool:
    """Reverse le marquage d'une fiche (apres rejeu du jury) ; rend False si la marque est absente."""
    p = Path(racine) / "docs" / "veilles" / Path(nom).name
    t = p.read_text(encoding="utf-8", errors="replace")
    if _LIGNE_LEGACY not in t:
        return False
    p.write_text(t.replace("\n%s\n" % _LIGNE_LEGACY, "", 1), encoding="utf-8")
    return True


def etats_git_fiches(racine=None) -> Optional[dict]:
    """{fiche: UNTRACKED | STAGED | WORKTREE_MODIFIED | CLEAN_HEAD} par comparaison de BLOBS : HEAD (ls-tree), index
    (ls-files -s), fichier de travail (hash-object --stdin-paths, memes filtres que git add). None si illisible (pas
    de docs/veilles, git en echec) : jamais un dict vide invente.

    3e critique ChatGPT (P1-3, NR test_fiches_etats_git_nr) : la seule PRESENCE du chemin dans HEAD faisait passer une
    fiche commise puis modifiee pour commise -- le RAG (POST_COMMIT) indexe le contenu de HEAD, pas le fichier."""
    import subprocess as _sp
    racine = Path(racine) if racine is not None else _racine_depot()
    rep = racine / "docs" / "veilles"
    if not rep.is_dir():
        return None
    fiches = sorted(p.name for p in rep.glob("fiche_*.md"))
    base = ["git", "-c", "safe.directory=*", "-C", str(racine)]

    def _g(*a, entree=None):
        return _sp.run(base + list(a), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=60, input=entree)

    try:
        tete = _g("ls-tree", "-r", "HEAD", "--", "docs/veilles")
        index = _g("ls-files", "-s", "--", "docs/veilles")
        chemins = ["docs/veilles/" + n for n in fiches]
        travail = _g("hash-object", "--stdin-paths", entree="\n".join(chemins) + "\n") if chemins else None
    except (OSError, _sp.SubprocessError):  # muet-ok : ILLISIBLE, rendu None a l'appelant qui le dit
        return None
    # tout echec git = ILLISIBLE, HEAD absent compris (NR test_fiches_non_commitees_par_git : aucun commit -> None)
    if tete.returncode != 0 or index.returncode != 0 or (travail is not None and travail.returncode != 0):
        return None

    def _blobs(sortie: str, col_sha: int) -> dict:
        d = {}
        for l in sortie.splitlines():
            meta, _t, chemin = l.partition("\t")
            champs = meta.split()
            if len(champs) > col_sha:
                d[Path(chemin).name] = champs[col_sha]
        return d

    b_head = _blobs(tete.stdout, 2)
    b_index = _blobs(index.stdout, 1)
    b_travail = dict(zip(fiches, (travail.stdout.split() if travail is not None else [])))
    if len(b_travail) != len(fiches):
        return None
    etats = {}
    for n in fiches:
        if n not in b_index:
            etats[n] = "UNTRACKED"
        elif b_travail[n] != b_index[n]:
            etats[n] = "WORKTREE_MODIFIED"
        elif b_index[n] != b_head.get(n):
            etats[n] = "STAGED"
        else:
            etats[n] = "CLEAN_HEAD"
    return etats


def fiches_non_commitees(racine=None) -> Optional[list]:
    """Choix owner 06/12 « commit + signal » (NR test_reutilisation_fiches_nr) : fiches dont le contenu N'EST PAS celui
    de HEAD (tout etat sauf CLEAN_HEAD, cf. etats_git_fiches) -- le RAG n'indexe qu'au POST_COMMIT. None si illisible :
    jamais une liste vide inventee."""
    etats = etats_git_fiches(racine)
    if etats is None:
        return None
    return sorted(n for n, e in etats.items() if e != "CLEAN_HEAD")


_ORDRE_REUTILISATION = ("RETRIEVED", "TOP1", "CITED_IN_ANSWER", "COMMIT_REFERENCED", "ACTED_ON", "TEST_VERIFIED",
                        "EFFECT_VERIFIED")


def reutilisation_fiches(racine=None, *, journal=None, suivies=None) -> dict:
    """06/12 (critique ChatGPT P2 ; NR test_reutilisation_fiches_nr) : une fiche n'apporte que si elle SERT. Mesure
    sans toucher la base RAG : le journal d'usage (forge_rag_usage_signal, logs/rag_usage_signal.jsonl*) porte les ids
    des morceaux retrouves, qui encodent leur chemin (idx_POST_COMMIT_git_docs_veilles_<fiche>_md_p<n>_<ts>).
    Par fiche : retrouvee (recherches), top1 (positif), derniere (ts). Fiche non suivie par git = jamais indexee par
    le POST_COMMIT, DITE. Journal absent : ILLISIBLE, reutilisees None (jamais « 0 »)."""
    import subprocess as _sp
    racine = Path(racine) if racine is not None else _racine_depot()
    fiches = sorted(p.name for p in (racine / "docs" / "veilles").glob("fiche_*.md"))
    jets = [Path(journal)] if journal else sorted((racine / "logs").glob("rag_usage_signal.jsonl*"))
    cle = {f: re.sub(r"[^\w-]", "_", "docs/veilles/" + f) for f in fiches}
    st = {f: {"retrouvee": 0, "top1": 0, "citee_reponse": 0, "derniere": None} for f in fiches}
    illisibles, lus = 0, 0
    for j in jets:
        try:
            lignes = j.read_text(encoding="utf-8", errors="replace").splitlines()
            lus += 1
        except OSError:
            illisibles += 1
            continue
        for l in lignes:
            try:
                d = json.loads(l)
                ids = [str(i) for i in d.get("ids") or []]
            except (ValueError, AttributeError):
                illisibles += 1
                continue
            if d.get("type") == "citation":
                # 3e critique ChatGPT P1-2 (NR test_reutilisation_semantique_nr) : citation EFFECTIVE par une reponse
                # (forge_rag_usage_signal.marquer_cite, positif FORT) -- seul emetteur de CITED_IN_ANSWER
                ch = str(d.get("chunk_id") or "")
                for f, k in cle.items():
                    if k in ch:
                        st[f]["citee_reponse"] += 1
                continue
            for f, k in cle.items():
                if any(k in i for i in ids):
                    s = st[f]
                    s["retrouvee"] += 1
                    s["top1"] += int(k in str(d.get("positif") or ""))
                    s["derniere"] = max(s["derniere"] or 0.0, float(d.get("ts") or 0.0))
    if suivies is None:
        # 06/12 (critique externe P1, NR test_reutilisation_echelle_nr) : arbre de HEAD, pas l'index (staged != commite)
        try:
            out = _sp.run(["git", "-c", "safe.directory=*", "-C", str(racine), "ls-tree", "-r", "--name-only", "HEAD",
                           "--", "docs/veilles"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
            suivies = {Path(x).name for x in out.stdout.splitlines()} if out.returncode == 0 else None
        except (OSError, _sp.SubprocessError):  # muet-ok : suivi ILLISIBLE, dit dans le resultat
            suivies = None
    for f in fiches:
        st[f]["suivie_git"] = (f in suivies) if suivies is not None else "ILLISIBLE"
    # 06/12 (critique externe Q4 ; 3e critique ChatGPT P1-2/P1-4, NR test_reutilisation_semantique_nr) : chaque
    # niveau sur SON emetteur. RETRIEVED = retrouvee au journal d'usage ; TOP1 = premier resultat (positif FAIBLE,
    # PAS un usage) ; CITED_IN_ANSWER = citation effective par une reponse (marquer_cite) ; COMMIT_REFERENCED = un
    # commit nomme la fiche ou sa veille (wj_) ; ACTED_ON = ce commit touche app/ ou tools/ ; TEST_VERIFIED (NR
    # test_effet_verifie_emetteur_nr) = un test pose par CE commit a un recu vert (recu_test_vert) sur ce code ;
    # EFFECT_VERIFIED = effet revendique par la fiche MESURE avec preuve rattachee : aucun emetteur, DIT.
    commits = _commits_citant(racine)
    _logs_jobs: dict = {}

    def _effet_verifie(c) -> bool:
        jobs = racine / "sandbox" / "jobs"
        if not _logs_jobs:
            try:
                for p in sorted(jobs.glob("job_*.log"), key=lambda p: p.stat().st_mtime, reverse=True)[:500]:
                    _logs_jobs[p.stem] = p.read_text(encoding="utf-8", errors="replace")
            except OSError:  # muet-ok : pas de recu lisible -> pas d'EFFECT_VERIFIED (jamais suppose)
                pass
            _logs_jobs.setdefault("", "")
        for t in c.get("tests") or []:
            for jid, log in _logs_jobs.items():
                if jid and Path(t).name in log and recu_test_vert(racine, jid, t, code_paths=c.get("code_files")):
                    return True
        return False
    for f in fiches:
        try:
            wjs = set(re.findall(r"wj_[0-9a-f]{10}", (racine / "docs" / "veilles" / f).read_text(
                encoding="utf-8", errors="replace")[:4000]))
        except OSError:
            wjs = set()
        cles_f = {f} | wjs
        cit = [c for c in (commits or []) if any(k in c["msg"] for k in cles_f)]
        s = st[f]
        s["commits_citant"] = len(cit) if commits is not None else "ILLISIBLE"
        agis = [c for c in cit if c["code"]]
        s["signaux"] = sig = {"RETRIEVED": bool(s["retrouvee"]), "TOP1": bool(s["top1"]),
                              "CITED_IN_ANSWER": bool(s["citee_reponse"]), "COMMIT_REFERENCED": bool(cit),
                              "ACTED_ON": bool(agis), "TEST_VERIFIED": any(_effet_verifie(c) for c in agis),
                              "EFFECT_VERIFIED": False}
        s["niveau"] = next((n for n in reversed(_ORDRE_REUTILISATION) if sig[n]), "AUCUN")
    # compteurs PAR SIGNAL (les emetteurs sont independants : une fiche nommee par un commit n'a pas ete retrouvee)
    echelle = {n: sum(1 for s in st.values() if s["signaux"][n]) for n in _ORDRE_REUTILISATION}
    return {"etat": "MESUREE" if lus else "ILLISIBLE", "fiches": len(fiches),
            "reutilisees": sum(1 for s in st.values() if s["retrouvee"]) if lus else None,
            "non_suivies": [f for f in fiches if st[f]["suivie_git"] is False],
            "echelle": echelle,
            "sans_emetteur": ["EFFECT_VERIFIED"] + ([] if commits is not None else ["COMMIT_REFERENCED"]),
            "lignes_illisibles": illisibles, "detail": st}


def _commits_citant(racine):
    """[{msg, code, code_files, tests}] des commits de HEAD : message complet ; code = le commit touche app/ ou tools/
    (code_files) ; tests = ses tests/nr/*_nr.py (emetteur d'EFFECT_VERIFIED par recu). None si illisible."""
    import subprocess as _sp
    try:
        out = _sp.run(["git", "-c", "safe.directory=*", "-C", str(racine), "log", "HEAD", "--name-only",
                       "--format=%x00%B%x01"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                      timeout=120)
    except (OSError, _sp.SubprocessError):  # muet-ok : CITED ILLISIBLE, dit par l'appelant
        return None
    if out.returncode != 0:
        return None
    res = []
    for bloc in out.stdout.split("\x00")[1:]:
        msg, _sep, fichiers = bloc.partition("\x01")
        fl = [l.strip() for l in fichiers.splitlines() if l.strip()]
        code_files = [l for l in fl if l.startswith(("app/", "tools/"))]
        res.append({"msg": msg, "code": bool(code_files), "code_files": code_files,
                    "tests": [l for l in fl if l.startswith("tests/") and l.endswith("_nr.py")]})
    return res


# 07/12 (choix owner « Lien retour », NR test_fiche_versionnee_autre_veille_nr) : la fiche canonique apprend sa version
# par UNE ligne de navigation, a forme EXACTE. Elle est hors empreinte (ce n'est pas du contenu juge) ; tout autre texte,
# meme sous le meme prefixe, y reste.
_LIEN_RETOUR = "Completee par [[%s]] (veille %s, meme sujet)."
_LIEN_RETOUR_RE = re.compile(r"\nCompletee par \[\[fiche_[^\]\s]+\]\] \(veille wj_[0-9a-f]+, meme sujet\)\.\n")


def empreinte_fiche(texte: str) -> str:
    """SHA-256 du CONTENU d'une fiche (fins de ligne normalisees en LF : write_text Windows ecrit CRLF).

    3e critique ChatGPT (P1-1, NR test_rejeu_publie_tel_que_montre_nr) : le journal de promotion doit prouver le
    contenu JUGE (candidat juge -> fiche produite -> octets publies), pas seulement l'identite du candidat.
    Les lignes de lien retour (`poser_lien_retour`) sont retirees : navigation, pas contenu juge."""
    return hashlib.sha256(_LIEN_RETOUR_RE.sub("", str(texte).replace("\r\n", "\n")).encode("utf-8")).hexdigest()


def poser_lien_retour(canonique: Path, version: str, job_id: str) -> str:
    """Ajoute a la fiche canonique « Completee par [[version]] » : UNE ligne en fin de fichier, rien d'autre touche,
    idempotent. POSE | DEJA | DIFFERE (canonique absente du repertoire ecrit, ex. mise en scene) | ILLISIBLE."""
    if not canonique.is_file():
        return "DIFFERE : canonique absente de %s" % canonique.parent
    try:
        txt = canonique.read_text(encoding="utf-8")
        if "[[%s]]" % version in txt:
            return "DEJA"
        with open(canonique, "a", encoding="utf-8") as f:  # ajout seul : les octets juges restent (fins de ligne natives)
            f.write("\n" + _LIEN_RETOUR % (version, job_id) + "\n")
        return "POSE"
    except (OSError, UnicodeDecodeError) as exc:
        return "ILLISIBLE : %s" % type(exc).__name__


def poser_liens_retour_manquants(docs_dir: Optional[Path] = None) -> dict:
    """Rattrapage des paires anterieures au lien retour (7 au 07/12) : pour chaque `fiche_*__wj_<id>.md`, pose le lien
    sur sa canonique. Appele par l'organe seul (passe de promotion du worker) : le gate digestion refuse toute autre
    surface sur docs/veilles. Rend {etat: [canoniques]} ; idempotent (DEJA)."""
    docs = Path(docs_dir) if docs_dir else Path(__file__).resolve().parent.parent / "docs" / "veilles"
    res: dict = {"POSE": [], "DEJA": [], "DIFFERE": [], "ILLISIBLE": []}
    for v in sorted(docs.glob("fiche_*__wj_*.md")):
        canon_nom, job = v.stem.rsplit("__", 1)
        etat = poser_lien_retour(docs / (canon_nom + ".md"), v.stem, job)
        res.setdefault(etat.split(" :")[0], []).append(canon_nom + ".md")
    return res


def promouvoir_candidat(candidat, *, surface: str, racine=None, docs_dir=None, conn=None,
                        journal_takehome=None, registre_takehome=None, juge_fn=None, juges=None,
                        fiche: Optional[str] = None, revalider: bool = True, rejeu: bool = False) -> dict:
    """Promotion candidat -> fiche, ORGANE CANONIQUE SEUL. Idempotente, jamais d'ecrasement, chaque decision tracee
    dans `JOURNAL_PROMOTIONS`. Statuts : PROMUE, DEJA_PROMUE, REFUSE_SURFACE, REFUSE_SHA, NON_CONFORME, INCOMPLET,
    BLOQUE_TAKEHOME, REFUSE_ECRASEMENT. Un refus ne touche JAMAIS watch_jobs ; une promotion ne le touche que par
    revalider_verdict_veille (fiche validee + chaine), jamais par un `completed` ecrit ici."""
    racine = Path(racine) if racine is not None else _racine_depot()
    docs = Path(docs_dir) if docs_dir is not None else racine / "docs" / "veilles"
    cand = Path(candidat)
    if not cand.is_absolute():  # 05/12 (NR test_promotion_chemin_candidat_nr) : relatif = sous la racine du depot
        cand = racine / cand
    contenu = cand.read_text(encoding="utf-8", errors="replace") if cand.is_file() else ""
    tete, corps = entete_candidat(contenu)
    trace = {"ts": datetime.now(tz=timezone.utc).isoformat(), "candidat": cand.name, "surface": str(surface)}
    for cle in ("brouillon", "brouillon_sha12", "modele", "provenance", "fiche", "job_id"):
        trace[cle] = tete.get(cle)
    # 06/12 (critique externe, P1 ; NR test_journal_promotion_durable_nr) : journal CANONIQUE docs/veilles ; repli dans
    # la zone de mise en scene SEULEMENT s'il est non inscriptible (bac run_job), marque ; aucune promotion sans trace.
    canon_dir = racine / "docs" / "veilles"
    trace["mise_en_scene"] = docs != canon_dir
    dirs_journal = [canon_dir] + ([docs] if docs != canon_dir else [])

    def _journal(ligne: Optional[str]) -> Optional[Path]:
        """Ecrit `ligne` (None = sonde d'inscriptibilite) au premier journal inscriptible ; None si aucun."""
        for d in dirs_journal:
            try:
                d.mkdir(parents=True, exist_ok=True)
                with (d / JOURNAL_PROMOTIONS).open("a", encoding="utf-8") as f:
                    if ligne is not None:
                        f.write(ligne)
                return d / JOURNAL_PROMOTIONS
            except OSError:  # muet-ok : journal suivant ; aucun -> None, rendu NON_TRACE a l'appelant
                continue
        return None

    def _fin(statut: str, raison: str, **extra) -> dict:
        trace.update(statut=statut, raison=raison)
        chemin = _journal(json.dumps(trace, ensure_ascii=False) + "\n")
        if chemin is None:
            logging.getLogger(__name__).error("journal de promotion non inscriptible : decision %s NON TRACEE", statut)
        return {"ok": statut in ("PROMUE", "DEJA_PROMUE") and chemin is not None, "statut": statut, "raison": raison,
                "journal": str(chemin) if chemin is not None else "NON_TRACE",
                "journal_canonique": chemin is not None and chemin.parent == canon_dir, **extra}

    if str(surface) != SURFACE_ORGANE_VEILLE:
        return _fin("REFUSE_SURFACE", f"promotion reservee a l'organe ({SURFACE_ORGANE_VEILLE}), pas a {surface!r}")
    if not cand.is_file():  # un fichier absent n'est pas un en-tete absent : la source se tait, on le DIT
        return _fin("INTROUVABLE", f"candidat introuvable : {cand}")
    if not tete:
        return _fin("NON_CONFORME", "en-tete candidat absent (brouillon, brouillon_sha12, modele, provenance, fiche)")
    # 04/12 (decision owner « moelle des veilles », P0 ; NR test_promotion_refuse_mecanique_nr) : le tri mecanique
    # ORGANISE, il ne promeut jamais seul. Paye : 22 fiches = extraits verbatim, une veille a 97/100 sans analyse.
    if str(tete.get("modele") or "").strip().lower().startswith("deterministe"):
        return _fin("REFUSE_MECANIQUE", "candidat purement mecanique (%s) : le tri classe, l'analyse promeut"
                    % tete.get("modele"))
    ok_b, raison_b = _brouillon_identifie(tete.get("brouillon"), tete.get("brouillon_sha12"), racine)
    if not ok_b:
        return _fin("REFUSE_SHA", raison_b)
    # 05/12 (revue ChatGPT, NR test_promouvoir_cli_nr) : fiche deja promue au contenu different = refus d'ecrasement ;
    # l'organe peut viser une cible VERSIONNEE (--fiche), tracee, jamais un ecrasement silencieux.
    nom = Path(str(fiche or tete.get("fiche") or "")).name
    if fiche:
        trace["fiche_surchargee"] = {"entete": tete.get("fiche"), "cible": nom}
    if not re.fullmatch(r"fiche_[\w.-]+\.md", nom):
        return _fin("NON_CONFORME", f"nom de fiche invalide : {nom!r}")
    job_id = (tete.get("job_id") or "").strip() or None
    ok_f, raison_f = valider_contenu_fiche_pipeline_b(corps, job_id=job_id, exiger_ref_veille=True)
    if not ok_f:
        return _fin("NON_CONFORME", raison_f)
    # 05/12 : le delegue ne detient aucun droit de validation (doctrine 30/11) -- l'organe juge TOUTE affirmation sur
    # les preuves du brouillon pointe avant d'ecrire la fiche ; avant, un candidat delegue passait sur sa seule forme.
    try:
        txt_b = (racine / str(tete.get("brouillon"))).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return _fin("INCOMPLET", "brouillon illisible, jury impossible (%s)" % type(exc).__name__)
    jg = juger_candidat_delegue(corps, txt_b, juge_fn=juge_fn, juges=juges)
    trace["jury"] = jg.get("bilan") or jg.get("raison")
    trace["jury_detail"] = jg.get("jury_detail")
    if jg["statut"] == "INCOMPLET":
        return _fin("INCOMPLET", "jury de l'organe : %s" % jg["raison"])
    # 06/12 ~01 h (fiche Letta ; NR test_promotion_sans_matiere_nr) : SANS_MATIERE laissait passer des affirmations de
    # veille qu'AUCUN jure n'avait jugees. Refus de MATIERE (brouillon a regenerer), pas de contenu : pas de marque.
    if jg["statut"] == "SANS_MATIERE":
        return _fin("INCOMPLET", "SANS_MATIERE : brouillon sans preuves numerotees E<n>, aucune affirmation de veille "
                                 "jugeable ; brouillon a regenerer")
    corps = jg["corps"]
    # 05/12 (owner, plan colle ; NR test_jury_affirmations_code_nr) : les affirmations de NOKIDO_EXISTING sont jugees
    # sur LEUR extrait de code (sha, lignes, empreinte) ; non soutenues -> UNKNOWN ; aucune soutenue -> INCOMPLET.
    try:
        # 06/12 (choix owner, NR test_jury_code_pertinence_nr) : le jury recoit le THEME (titre du brouillon)
        theme_b = next((l.lstrip("# ").strip() for l in txt_b.splitlines() if l.startswith("#")), "")
        jc = verifier_affirmations_code(corps, racine=racine, juge_fn=juge_fn, juges=juges,
                                        code_head_candidat=tete.get("code_head"), theme=theme_b)
    except Exception as exc:  # noqa: BLE001 - jury du code en panne : jamais une certification
        return _fin("INCOMPLET", "jury du code indisponible (%s: %s)" % (type(exc).__name__, str(exc)[:120]))
    trace["jury_code"] = {k: jc.get(k) for k in ("affirmations", "certifiees", "non_soutenues", "hors_sujet",
                                                 "declarations_seules", "code_head",
                                                  "reference_perimee", "manifeste", "jury_detail")}
    trace["jury_code"]["verdicts"] = [{"n": v.get("n"), "verdict": v.get("verdict"), "voie": v.get("voie"),
                                       "certifie": v.get("certifie"), "preuves": v.get("preuves"),
                                       "raison": str(v.get("raison", ""))[:200]}
                                      for v in jc.get("verdicts") or []]
    if jc["affirmations"] and not jc["certifiees"]:
        return _fin("INCOMPLET", _raison_jury_code(jc))
    corps = jc["corps"]
    try:  # lacunes : recherche declaree executee ici, manifeste trace ; reecriture seule (UNKNOWN dit, jamais bloquant)
        jl = verifier_lacunes(corps, racine=racine, juge_fn=juge_fn, juges=juges, code_head=jc["code_head"])
        trace["jury_lacunes"] = {k: jl[k] for k in ("lacunes", "gardees", "unknown", "manifeste")}
        corps = jl["corps"]
    except Exception as exc:  # noqa: BLE001 - verification des lacunes en panne : jamais une lacune gardee
        return _fin("INCOMPLET", "verification des lacunes indisponible (%s: %s)" % (type(exc).__name__,
                                                                                    str(exc)[:120]))
    manques = _controles_promotion(corps, racine)
    if manques:
        return _fin("INCOMPLET", " ; ".join(manques))
    etat_t, raison_t = report_digestion_takehome(
        nom, corps,
        journal=_LIRE if journal_takehome is None else journal_takehome,
        registre=_LIRE if registre_takehome is None else registre_takehome,
    )
    if etat_t in ("A_REPORTER", "ILLISIBLE"):
        return _fin("BLOQUE_TAKEHOME", f"{etat_t} : {raison_t}")
    cov = couverture_matiere(txt_b, corps)
    trace["couverture"] = dict(cov, non_cites=cov["non_cites"][:40], non_vus=cov["non_vus"][:40])
    corps = corps_avec_couverture(corps_avec_manifeste(corps, trace, tete), cov)
    cible = docs / nom
    # 05/12 soir (choix owner, NR test_promotion_mise_en_scene_nr) : en mise en scene (docs_dir hors docs/veilles,
    # run_job), la fiche CANONIQUE deja presente reste un refus d'ecrasement ; la publication est un geste separe.
    canon = racine / "docs" / "veilles" / nom
    # 07/12 (choix owner « Fiche versionnee », NR test_fiche_versionnee_autre_veille_nr ; job_1e8e343080e2 : 25 jurys
    # payes en REFUSE_ECRASEMENT) : fiche existante issue d'une AUTRE veille (meme sujet) -> nom versionne, trace,
    # « Complete [[...]] » ; meme veille ou origine inconnue (UNKNOWN != NO) -> regles d'ecrasement inchangees.
    if job_id and not rejeu and (canon.exists() or cible.exists()):
        origine = _veille_d_origine(canon_dir, nom)
        if origine and origine != job_id:
            nom_v = "%s__%s.md" % (nom[:-3], job_id)
            trace["fiche_surchargee"] = {"entete": tete.get("fiche"), "cible": nom_v}
            trace["versionnee_de"] = origine
            trace["fiche_canonique"] = nom
            corps = corps.rstrip("\n") + "\n\nComplete [[%s]] (veille %s, meme sujet) : fiche versionnee de la " \
                                         "veille %s.\n" % (nom[:-3], origine, job_id)
            nom, cible, canon = nom_v, docs / nom_v, racine / "docs" / "veilles" / nom_v
    # 06/12 (NR test_rejeu_jury_legacy_nr) : rejeu d'une fiche LEGACY -> la mise en scene recoit la fiche REJUGEE ; la
    # canonique n'est remplacee que par rejouer_jury_legacy(publier=True)
    if canon != cible and canon.exists() and not rejeu:
        return _fin("REFUSE_ECRASEMENT", f"{nom} existe deja dans docs/veilles : jamais ecrasee", fiche=str(canon))
    if cible.exists():
        # 06/12 (NR test_nr6_promotion_idempotente) : la ligne de manifeste porte l'horodatage de SA promotion ; elle
        # n'entre pas dans la comparaison (sinon toute repromotion identique deviendrait un refus d'ecrasement)
        _sm = lambda t: re.sub(r"(?m)^%s.*$" % re.escape(_LIGNE_MANIFESTE), "", t)
        if _sm(cible.read_text(encoding="utf-8", errors="replace")) == _sm(corps):
            return _fin("DEJA_PROMUE", f"{nom} deja promue a l'identique", fiche=str(cible))
        return _fin("REFUSE_ECRASEMENT", f"{nom} existe avec un autre contenu : jamais ecrasee", fiche=str(cible))
    if _journal(None) is None:  # sonde AVANT d'ecrire : jamais une fiche promue sans trace possible
        return _fin("INCOMPLET", "journal de promotion non inscriptible : aucune promotion sans trace")
    docs.mkdir(parents=True, exist_ok=True)  # zone de mise en scene neuve (NR test_promotion_mise_en_scene_nr)
    cible.write_text(corps, encoding="utf-8")
    trace["fiche_sha256"] = empreinte_fiche(corps)  # P1-1 : empreinte du contenu juge, dans la ligne PROMUE
    if trace.get("fiche_canonique"):  # 07/12 choix owner « Lien retour »
        trace["lien_retour"] = poser_lien_retour(docs / trace["fiche_canonique"], nom[:-3], job_id)
    verdict = None
    if job_id and not revalider:
        verdict = {"status": "NON_REVALIDE", "reason": "mise en scene : revalider apres publication (--revalider)"}
    elif job_id:
        try:
            verdict = revalider_verdict_veille(job_id, conn=conn, docs_dir=docs)
        except Exception as exc:  # noqa: BLE001 - verdict ILLISIBLE, la fiche reste promue
            verdict = {"status": "ILLISIBLE", "reason": f"{type(exc).__name__}: {exc}"}
    return _fin("PROMUE", f"{nom} ecrite ; verdict veille : {(verdict or {}).get('status', 'sans job_id')}",
                fiche=str(cible), verdict=verdict)


# 06/12 (rejeu v22 job_814cb6ea6dc3 : 17/25 fragments jamais montres ; owner 04/12 « digestion INTEGRALE » ; NR
# test_matiere_entiere_grand_modele_nr) : 12 000 car. heritait des petits modeles locaux. Redaction et jurys = GRANDS
# modeles (128k a 1M) ; la matiere est deja bornee par le tri (choisir_matiere_veille). 60 000 car. ~ 15k jetons.
_CAP_BROUILLON_PROMPT = 60000


_MOTS_VIDES_TITRE = frozenset("""roadmap release maj mise jour nokido hub agent agents pour avec dans sur des les une the
and for with from via par aux est son ses leur confrontation veille natif""".split())


def _contexte_du_vivant(titre: str, limite: int = 12) -> list:
    """Emplacements REELS du code lies au sujet (fichier:ligne + nom), fournis par l'organe au modele de la voie 1.

    01/12 (NR test_voie1_contexte_du_vivant_nr) : le LLM local n'a aucun acces au code ; sans ce contexte sa
    NOKIDO_EXISTING ne confrontait rien. Reutilise forge_introspect (git grep + definitions, outil officiel de
    consultation) ; incapacite = liste vide, DITE dans le prompt, jamais un emplacement invente."""
    try:
        from nokido_agent.app import forge_introspect as _fi

        r = _fi.introspect(titre or "", budget_tokens=900) or {}
    except Exception as exc:  # noqa: BLE001 - contexte illisible : vide, et le prompt le dit
        logging.getLogger(__name__).warning("contexte du vivant ILLISIBLE pour %r (%s)", (titre or "")[:60],
                                            type(exc).__name__)
        return []
    out: list = []
    for s in r.get("symboles_trouves") or []:
        for d in (s.get("definitions") or [])[:2]:
            if d.get("file") and d.get("line"):
                out.append(f"{d['file']}:{d['line']} {s.get('symbole', '')}".strip())
    for lit in r.get("litteraux_trouves") or []:
        for a in (lit.get("ailleurs") or [])[:2]:
            out.append(f"{a} {lit.get('terme', '')}".strip())
    if not out:
        # 05/12 soir (NR test_contexte_vivant_repli_fichiers_nr, veille MCP wj_9c4ae5cb11) : un titre en prose ne rend
        # aucun SYMBOLE mais introspect designe des FICHIERS ; repli sur leurs definitions REELLES (AST, niveau module).
        # 05/12 soir (meme NR) : le 1er fichier designe, sans rapport, remplissait les 12 places -> le module NOMME
        # dans le titre (`forge_xxx`) passe d'abord ; au plus 3 definitions par fichier, noms pertinents en tete.
        import ast as _ast
        racine = _racine_depot()
        nommes = []
        for mod in re.findall(r"\b(forge_\w+)\b", titre or ""):
            for d in ("app", "tools"):
                if (Path(racine) / d / f"{mod}.py").is_file():
                    nommes.append(f"{d}/{mod}.py")
        fichiers = list(r.get("fichiers_procedures") or []) + [
            m.get("chemin") for m in r.get("modules_trouves") or [] if isinstance(m, dict)] + list(
            (r.get("budget") or {}).get("vus") or [])
        termes = {t for t in re.findall(r"[a-z0-9]{3,}", (titre or "").lower())
                  if not t.startswith("forge") and not t.isdigit() and t not in _MOTS_VIDES_TITRE}
        # un terme RARE du titre (porte par <= 2 noms de fichier) designe son fichier, meme si introspect l'a manque
        # (fiche MCP du 05/12 : « pas de DPoP » alors que tools/forge_patch_login_dpop.py existe)
        noms = []
        for d in ("app", "tools"):
            try:
                noms += [f"{d}/{n}" for n in sorted(os.listdir(Path(racine) / d)) if n.endswith(".py")]
            except OSError:  # muet-ok : dossier absent = aucun fichier a designer
                pass
        # seuil 8 (05/12 soir) : 3 fichiers portent « dpop », le seuil 2 ecartait forge_patch_login_dpop
        freq = {t: sum(1 for n in noms if t in n.rsplit("/", 1)[-1].lower()) for t in termes}
        fichiers += [n for n in noms if any(0 < freq[t] <= 8 and t in n.rsplit("/", 1)[-1].lower() for t in termes)]
        textes: dict = {}
        for f in dict.fromkeys(nommes + [str(x).replace("\\", "/") for x in fichiers if x and str(x).endswith(".py")
                                         and str(x).replace("\\", "/").split("/")[0] in ("app", "tools")]):
            try:
                textes[f] = (Path(racine) / f).read_text(encoding="utf-8", errors="replace")
            except OSError:  # muet-ok : fichier absent ou illisible = aucun emplacement, jamais invente
                continue
        # rang = termes DISTINCTS du titre presents dans le CODE (le nom seul faisait passer forge_llm_transport,
        # transport des LLM, devant le transport MCP) ; tri stable : a egalite, l'ordre d'introspect
        couverture = {f: sum(1 for t in termes if t in x.lower()) for f, x in textes.items()}
        candidats = sorted((f for f in textes if f not in nommes), key=lambda f: -couverture[f])
        for f in [x for x in nommes if x in textes] + candidats:
            try:
                arbre = _ast.parse(textes[f])
            except Exception:  # noqa: BLE001  # muet-ok : fichier illisible = aucun emplacement, jamais invente
                continue
            defs = [n for n in arbre.body if isinstance(n, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef))]
            defs.sort(key=lambda n: -sum(1 for t in termes if t in n.name.lower()))  # tri stable : ordre du fichier
            out.extend(f"{f}:{n.lineno} {n.name}" for n in defs[:2])
            if len(out) >= limite:
                break
    return list(dict.fromkeys(out))[:limite]


# 04/12 (decision owner « moelle des veilles », P0 geste 2 ; NR test_brouillon_matiere_complete_nr) : le brouillon
# reduisait une veille a 12 extraits de 220 car. La matiere substantielle vient de forge_veille_digest
# (selectionner_matiere : resume d'abord, corps dans l'ordre, decor ecarte), bornee et DITE.
_MATIERE_BUDGET_DEFAUT = 9000


# 04/12 (revue owner n°4) : pages des fragments lues par CLE PRIMAIRE (NR : EXPLAIN = SEARCH, jamais SCAN).
_SQL_DIGEST_PAGES = "SELECT id, meta FROM rag_chunks WHERE id IN ({ph})"


def _section_matiere(chunks, budget: Optional[int] = None, pages: Optional[dict] = None) -> str:
    """[(chunk_id, source, texte)] -> section `## 0. MATIERE` du brouillon : texte des fragments, provenance gardee,
    et ce que la borne ecarte (jamais une coupe muette)."""
    try:
        from nokido_agent.app.forge_veille_digest import selectionner_matiere
    except ImportError:  # lance hors paquet
        from app.forge_veille_digest import selectionner_matiere
    b = int(budget if budget is not None else (os.environ.get("NOKIDO_BROUILLON_MATIERE_CHARS")
                                               or _MATIERE_BUDGET_DEFAUT))
    import hashlib as _hl
    # P0 geste 3 (NR test_preuves_citations_verifiees_nr) : chaque fragment porte un IDENTIFIANT DE PREUVE
    # « [E<n> <sha8> <source>] » ; le modele cite par identifiant, verifier_preuves_citees juge la citation.
    propres = []
    # 04/12 revue owner n°4 : l'identifiant du FRAGMENT reste dans le tag « [E<n> <sha8> <chunk_id> <source>] » : la
    # preuve remonte sans ambiguite a son passage, et sa PAGE suit (argument pages : meta posee par _step_ingest).
    for i, (cid, src, txt) in enumerate(chunks or []):
        net = _extrait_propre(txt, max(len(txt or ""), 1))
        sha = _hl.sha256((txt or "").encode("utf-8", "replace")).hexdigest()[:8]
        cid_tag = re.sub(r"[\s\]]+", "_", str(cid or "-"))
        # Page(s) du fragment PDF : « p.N », « p.N-M » ou « p.N,M » ; rien si inconnue, jamais devinee.
        # _RE_TAG_PREUVE relit le tag sans changement ([^\]]* absorbe le jeton).
        ps = sorted({int(p) for p in ((pages or {}).get(str(cid)) or []) if str(p).isdigit()})
        page_tag = "" if not ps else (" p.%d" % ps[0] if len(ps) == 1 else (
            " p.%d-%d" % (ps[0], ps[-1]) if ps == list(range(ps[0], ps[-1] + 1)) else " p." + ",".join(map(str, ps))))
        propres.append((i, f"[E{i + 1} {sha} {cid_tag}{page_tag} {src}] {net}"))
    dispo = sum(len(t) for _i, t in propres) + max(0, len(propres) - 1)  # separateurs compris, comme la selection
    texte = selectionner_matiere(propres, b)
    return ("## 0. MATIERE (fragments complets, selectionner_matiere)\n\n"
            f"> matiere : {len(texte)} car. retenus sur {dispo} disponibles "
            f"({max(0, dispo - len(texte))} NON retenus, budget {b})\n\n{texte}\n")


_RE_TAG_PREUVE = re.compile(r"^\[(E\d+) [0-9a-f]{8} [^\]]*\] ", re.M)
_RE_TAG_COMPLET = re.compile(r"^\[(E\d+) ([0-9a-f]{8}) ([^\]]*)\] ", re.M)
_ETATS_MORTS = ("PERIMEE", "RETIREE", "ABSENTE")


# 05/12 P0 point 6 etape 1 (recette reelle colonies : 5 preuves sur 120 fragments, toutes de la 1re source) :
# selectionner_matiere sert UN document ; une veille multi-sources passe d'abord par ce tri SANS LLM.
_SEUIL_DOUBLON_MATIERE = 0.8


def _budget_matiere_veille() -> int:
    try:
        return max(1000, int(os.environ.get("NOKIDO_VEILLE_MATIERE_CHARS") or 48000))
    except ValueError:
        return 48000


def choisir_matiere_veille(fragments, theme: str, budget: int) -> tuple:
    """[(chunk_id, source, texte)] -> (retenus, bilan). PURE et DETERMINISTE (independante de l'ordre d'entree).
    Doublons ecartes par MinHash (Jaccard estime >= 0.8), score de prose par theme (_densite_prose), puis TOUR DE
    ROLE entre sources (chaque source donne son meilleur fragment restant a son tour) ; fragments ENTIERS, jamais
    tronques ; tout ecart est compte et nomme. NR tests/nr/test_matiere_veille_multi_sources_nr.py."""
    frags = sorted({str(c): (str(c), str(s or ""), str(t or "")) for c, s, t in fragments or []}.values())
    notes = sorted(((_densite_prose(t, theme), c, s, t) for c, s, t in frags), key=lambda x: (-x[0], x[1]))
    gardes, sigs, doublons = [], [], []
    for sc, c, s, t in notes:
        sig = minhash_signature(t)
        if any(jaccard_estime(sig, o) >= _SEUIL_DOUBLON_MATIERE for o in sigs):
            doublons.append(c)
            continue
        sigs.append(sig)
        gardes.append((sc, c, s, t))
    par_source: dict = {}
    for x in gardes:
        par_source.setdefault(x[2], []).append(x)
    ordre_src = sorted(par_source, key=lambda s: (-par_source[s][0][0], s))
    files = {s: list(par_source[s]) for s in ordre_src}
    retenus, ecartes, total = [], [], 0
    while any(files.values()):
        for s in ordre_src:
            if not files[s]:
                continue
            _sc, c, _s, t = files[s].pop(0)
            sep = 1 if retenus else 0
            if total + sep + len(t) <= budget:
                retenus.append((c, s, t))
                total += sep + len(t)
            else:
                ecartes.append(c)
    rang = {s: i for i, s in enumerate(ordre_src)}
    retenus.sort(key=lambda x: (rang[x[1]], x[0]))
    bilan = {"disponibles": len(frags), "doublons": len(doublons), "retenus": len(retenus), "car": total,
             "budget": budget, "sources_totales": len(par_source),
             "sources_representees": len({s for _c, s, _t in retenus}), "ecartes_budget": ecartes,
             "doublons_ids": doublons}
    return retenus, bilan


def etat_des_preuves(texte: str, conn, ids=None) -> dict:
    """04/12 P0 point 5 lot A (invalidation, Reliable Deep Research) : {E<n>: {etat, chunk_id, raison}} pour chaque
    tag de la matiere (restreint a `ids` si donne). INTACTE = texte du fragment inchange (sha8) et actif ; PERIMEE
    (texte change), RETIREE (active=0), ABSENTE (chunk_id introuvable). Lecture par CLE PRIMAIRE (plan verifie par
    _plan_lecture_refuse, jamais de balayage). Tag ancien sans chunk_id, plan refuse ou lecture en echec = ILLISIBLE :
    signale, jamais compte INTACTE, jamais compte mort. NR tests/nr/test_preuves_perimees_nr.py."""
    import hashlib as _hl
    tags = {}
    for m in _RE_TAG_COMPLET.finditer(texte or ""):
        if ids is not None and m.group(1) not in ids:
            continue
        jetons = m.group(3).split()
        # format du 04/12 : « chunk_id [p.N] source » (>= 2 jetons) ; ancien : « source » seule, pas d'identite
        tags[m.group(1)] = (m.group(2), jetons[0] if len(jetons) >= 2 and jetons[0] != "-" else None)
    res = {e: {"etat": "ILLISIBLE", "chunk_id": None, "raison": "tag sans chunk_id (format ancien)"}
           for e, (_s, cid) in tags.items() if not cid}
    a_lire = {e: v for e, v in tags.items() if e not in res}
    if not a_lire:
        return res
    cids = sorted({cid for _s, cid in a_lire.values()})
    sql = "SELECT id, text, active FROM rag_chunks WHERE id IN (%s)" % ",".join("?" * len(cids))
    try:
        if _plan_lecture_refuse([str(r[-1]) for r in conn.execute("EXPLAIN QUERY PLAN " + sql, cids)]):
            raise RuntimeError("plan de lecture sans index refuse")
        lignes = {r[0]: (r[1], r[2]) for r in conn.execute(sql, cids)}
    except Exception as exc:  # noqa: BLE001 - ILLISIBLE dit, jamais INTACTE
        res.update({e: {"etat": "ILLISIBLE", "chunk_id": cid, "raison": "lecture impossible (%s)" % exc}
                    for e, (_s, cid) in a_lire.items()})
        return res
    for e, (sha, cid) in a_lire.items():
        row = lignes.get(cid)
        if row is None:
            etat, raison = "ABSENTE", "chunk_id introuvable"
        elif row[1] is not None and int(row[1]) == 0:
            etat, raison = "RETIREE", "fragment inactif (active=0)"
        elif _hl.sha256((row[0] or "").encode("utf-8", "replace")).hexdigest()[:8] != sha:
            etat, raison = "PERIMEE", "texte du fragment change depuis la citation"
        else:
            etat, raison = "INTACTE", ""
        res[e] = {"etat": etat, "chunk_id": cid, "raison": raison}
    return res


def _brouillon_et_citations(fiche_path, job_id: str, docs_dir) -> tuple:
    """(texte du brouillon qui porte la matiere, ids E<n> cites par la fiche) ; ("", set()) si illisible."""
    try:
        fiche = Path(fiche_path).read_text(encoding="utf-8", errors="replace")
    except (OSError, TypeError):
        return "", set()
    cites = set()
    for a in affirmations_citees(fiche):
        cites.update(a["ids"])
    base = Path(docs_dir) if docs_dir is not None else (ROOT / "docs" / "veilles")
    m = re.search(r"(?m)^brouillon:\s*(\S+)", fiche)
    candidats = [ROOT / m.group(1)] if m else []
    candidats += sorted((base / "brouillons").glob("brouillon_%s_*.md" % job_id), reverse=True)
    for p in candidats:
        try:
            return p.read_text(encoding="utf-8", errors="replace"), cites
        except OSError:  # muet-ok : candidat suivant ; aucun lisible -> ("", cites), preuves non verifiees (dit)
            continue
    return "", cites
_NEGATIONS = {"not", "no", "never", "without", "none", "ne", "pas", "jamais", "sans", "aucun", "aucune", "non"}
_MOTS_VIDES = {"a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "did", "for", "from", "has", "have",
               "in", "is", "it", "its", "of", "on", "or", "that", "the", "this", "to", "was", "were", "with", "le",
               "la", "les", "un", "une", "des", "de", "du", "et", "ou", "en", "est", "sont", "par", "pour", "dans",
               "sur", "au", "aux", "qui", "que", "se", "ce", "cette", "il", "elle"}


def preuves_de_matiere(texte: str) -> dict:
    """Section MATIERE -> {E<n>: texte de la preuve} (le tag retire). Ce que la borne a coupe n'y figure pas."""
    tags = list(_RE_TAG_PREUVE.finditer(texte or ""))
    return {m.group(1): texte[m.end():(tags[k + 1].start() if k + 1 < len(tags) else len(texte))].strip()
            for k, m in enumerate(tags)}


def _mots_contenu(t: str) -> set:
    out = set()
    for w in re.findall(r"[^\W_]+", (t or "").lower()):
        if w in _MOTS_VIDES or w in _NEGATIONS:
            continue
        out.add(w[:-1] if len(w) > 3 and w.endswith("s") and not w.isdigit() else w)
    return out


def juger_affirmation(affirmation: str, ids, preuves: dict) -> tuple:
    """Juge DETERMINISTE (adapte de Reliable Deep Research, claim_validation.deterministic_claim_judgment) :
    -> (SUPPORTED | PARTIALLY_SUPPORTED | CONTRADICTED | NOT_SUPPORTED, raison). Conservateur : il ne prouve pas
    le sens, il refuse ce que les preuves liees ne couvrent pas (mots de contenu, nombres, negation)."""
    liees = [preuves[i] for i in ids if i in (preuves or {})]
    if not liees:
        return "NOT_SUPPORTED", "aucune preuve connue liee (%s)" % ",".join(ids or ["-"])
    texte = " ".join(liees)
    ma, mp = _mots_contenu(affirmation), _mots_contenu(texte)
    couv = len(ma & mp) / len(ma) if ma else 0.0
    nombres_ok = set(re.findall(r"\d+(?:[.,]\d+)?", affirmation)) <= set(re.findall(r"\d+(?:[.,]\d+)?", texte))
    neg_a = bool(set(re.findall(r"[^\W_]+", affirmation.lower())) & _NEGATIONS)
    neg_p = bool(set(re.findall(r"[^\W_]+", texte.lower())) & _NEGATIONS)
    if couv >= 0.8 and nombres_ok and neg_a != neg_p:
        return "CONTRADICTED", "negation opposee a la preuve (couverture %.2f)" % couv
    if couv >= 0.8 and nombres_ok:
        return "SUPPORTED", "couverture %.2f, nombres presents" % couv
    if couv >= 0.5 and nombres_ok:
        return "PARTIALLY_SUPPORTED", "la preuve ne couvre qu'une partie (%.2f)" % couv
    return "NOT_SUPPORTED", "couverture %.2f%s" % (couv, "" if nombres_ok else ", nombre absent de la preuve")


_RE_LIGNE_PREUVE = re.compile(
    # 05/12 (NR test_ligne_preuve_ponctuation_nr) : « (preuve: E1). » -- un point final rendait 0 ligne lisible
    r"^- \[(OBSERVED|DECLARED|TEST_VERIFIED|UNKNOWN)\] (.*?)\s*\(preuve:\s*(E\d+(?:\s*,\s*E\d+)*)\)\s*[.;]?\s*$", re.M)


# 06/12 (canari, choix owner ; NR test_jury_code_pertinence_nr) : HORS_SUJET = soutenu par l'extrait mais sans rapport
# avec le theme de la veille ; demande seulement au jury du code quand le theme est connu ; jamais certifiant
VERDICTS_PREUVE = ("SUPPORTED", "PARTIALLY_SUPPORTED", "CONTRADICTED", "NOT_SUPPORTED", "HORS_SUJET")
_CERTIFIANTS = ("SUPPORTED", "PARTIALLY_SUPPORTED")
_RE_NOMBRE = re.compile(r"\d+(?:[.,]\d+)?")
# Choisi par RECETTE (04/12, job_1c267492b722) : 9/9 sur CAS_ADVERSARIAUX en 49 s sans reflexion, famille DISTINCTE du
# redacteur qwen (qwen2.5 et qwen3 : 9/9 aussi, mais juge non independant) ; « qwen3:latest » n'etait pas installe.
# Recette etendue (30 cas neufs) : C:/tmp/drafts/nod/recette_juge_etendue.py.
_JUGE_MODELE_DEFAUT = "gemma4:e4b-it-q4_K_M"
# 04/12 ~22 h 15 (choix owner « Double juge ») : recette etendue job_7fa416aa6ebc (30 cas, sans reflexion) -- gemma4
# 27/30 dont 1 FAUX POSITIF (inversion de roles certifiee), qwen3:8b 29/30 sans faux positif mais meme famille que le
# redacteur. Jury : certifie seulement si TOUS certifient (juger_en_jury). NOKIDO_JUGE_MODELE = liste a virgules.
_JUGES_DEFAUT = (_JUGE_MODELE_DEFAUT, "qwen3:8b")
_NUM_PREDICT_JUGE = 900
_FENETRES = (4096, 8192, 16384, 32768)


# 06/12 (owner « corriger durablement l'ingestion de veille » ; NR test_lignes_preuve_normalisees_nr ; preuve
# job_422af5bb4bb9) : le grand modele CITAIT ses preuves mais enrobait la ligne (« - `- [DECLARED] X (preuve: E1)` »,
# puce *, gras, liste numerotee, « preuves : E2 ; E3 ») -> 0 ligne reconnue, « INCOMPLET aucune affirmation citee »,
# travail jete (canari torpeur, redaction v22). Les VARIANTES de forme reviennent au canonique au point de passage ;
# rien n'est invente : une ligne sans etiquette [QUAL] ni identifiant E<n> reste non reconnue.
_RE_VARIANTE_PREUVE = re.compile(
    r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+`?[ \t]*(?:[-*+][ \t]+)?\**\[(OBSERVED|DECLARED|TEST_VERIFIED|UNKNOWN)\]\**[ \t]+"
    r"(.*?)[ \t]*\(preuves?[ \t]*:[ \t]*(E\d+(?:[ \t]*(?:,|;|\bet\b|\band\b)[ \t]*E\d+)*)[ \t]*\)[ \t]*[.;]?[ \t]*`?"
    r"[ \t]*[.;]?[ \t]*$", re.M | re.I)


def normaliser_lignes_preuve(corps: str) -> str:
    """Ramene chaque ligne d'EVIDENCE de forme variante au format canonique `- [QUAL] texte (preuve: E1, E2)`."""
    def _canon(m):
        ids = ", ".join(re.findall(r"E\d+", m.group(3), re.I)).upper()
        return "- [%s] %s (preuve: %s)" % (m.group(1).upper(), m.group(2).strip().strip("*").strip(), ids)
    return _RE_VARIANTE_PREUVE.sub(_canon, corps or "")


def affirmations_citees(corps: str) -> list:
    """Lignes d'EVIDENCE qui citent des preuves E<n>, dans l'ordre : [{n, qual, affirmation, ids, ids_txt}]."""
    corps = normaliser_lignes_preuve(corps)
    return [{"n": i + 1, "qual": m.group(1), "affirmation": m.group(2), "ids": re.findall(r"E\d+", m.group(3)),
             "ids_txt": m.group(3)} for i, m in enumerate(_RE_LIGNE_PREUVE.finditer(corps or ""))]


_PIEGES_CODE = (
    "Les preuves sont des EXTRAITS DE CODE reels (lignes numerotees, sha du depot). Une definition presente ne prouve "
    "pas qu'elle est raccordee (appelee, branchee) ni qu'elle fait ce que dit son nom ; un commentaire ou une docstring "
    "n'est pas une implementation ; juge sur le CORPS du code seulement. ")


def prompt_juge(affirmations, preuves: dict, nature: str = "sources", theme: str = "", reutilise: str = "") -> str:
    """Prompt du juge : chaque affirmation avec SES SEULES preuves liees (jamais toute la matiere), et les pieges.
    nature="code" (05/12, NR test_jury_affirmations_code_nr) : pieges propres aux extraits de code en plus."""
    blocs = []
    for a in affirmations:
        liees = "\n".join(f"[{i}] {preuves[i]}" for i in a["ids"] if i in (preuves or {}))
        blocs.append(f"AFFIRMATION {a['n']} : {a['affirmation']}\nPREUVES LIEES A L'AFFIRMATION {a['n']} :\n{liees}")
    # 05/12 (revue ChatGPT, NR test_jury_trace_et_recherche_probante_nr) : l'exemple portait "E3" en dur ; un jure du
    # code (C<n>), des lacunes (G<n>) ou des recherches (R<n>) qui le recopiait etait invalide par l'assainisseur.
    ex_id = next((i for a in affirmations for i in a["ids"] if i in (preuves or {})), "E1")
    ex_n = next((a["n"] for a in affirmations if ex_id in a["ids"]), 1)
    # 06/12 (decision owner « theme OU reutilisee » ; NR test_pertinence_theme_ou_reutilisee_nr) : Claude rendait
    # HORS_SUJET sur les briques que l'EXPERIENCE de la fiche reutilise nommement, AGY SUPPORTED (desaccord systematique)
    pertinence = ("THEME DE LA VEILLE : %s. EXPERIENCE ET DECISION DE LA FICHE : %s. Verdict supplementaire HORS_SUJET : "
                  "l'affirmation decoule de ses preuves mais ne sert NI ce theme NI cette experience ou decision (un "
                  "symbole qui existe sans servir le sujet) ; une brique que l'experience ou la decision reutilise "
                  "nommement est EN RAPPORT. "
                  % (" ".join(str(theme).split())[:200], " ".join(str(reutilise).split())[:1500] or "(aucune)")
                  ) if theme and nature == "code" else ""
    return (
        "Tu es un juge de preuves. " + {"code": _PIEGES_CODE, "lacune": _PIEGES_CODE + _PIEGES_LACUNE,
                                        "recherche": _PIEGES_RECHERCHE}.get(nature, "") + pertinence +
        "Pour chaque affirmation numerotee, decide si SES preuves liees, et elles seules, "
        "la soutiennent. Verdicts : SUPPORTED (tout decoule des preuves), PARTIALLY_SUPPORTED (une partie seulement), "
        "CONTRADICTED (les preuves disent le contraire), NOT_SUPPORTED (ne decoule pas des preuves). PIEGES : memes "
        "mots mais roles inverses (sujet et objet, garder et rejeter), causalite inversee, comparaison inversee, "
        "negation, nombre ou unite differents = CONTRADICTED ou NOT_SUPPORTED, jamais SUPPORTED ; une paraphrase "
        "fidele est SUPPORTED. Reponds UNIQUEMENT par un tableau JSON, un objet par affirmation : "
        '[{"n": %s, "verdict": "SUPPORTED", "preuves": ["%s"], "raison": "20 mots au plus"}] ; "preuves" = les '
        "seuls identifiants, entre crochets dans SES preuves liees, qui soutiennent l'affirmation.\n\n"
        % (ex_n, ex_id) + "\n\n".join(blocs))


def _extraire_json_liste(sortie):
    """Tableau JSON du juge, en tolerant un bloc <think>, du texte et des balises de code autour, et de la PROSE
    APRES le tableau (« voir [E1] » : la derniere « ] » n'est pas la fin du JSON) ; None si illisible."""
    t = re.sub(r"(?s)<think>.*?</think>", "", str(sortie or ""))
    dec = json.JSONDecoder()
    for d in re.finditer(r"\[\s*(?:\{|\])", t):  # premiere valeur JSON COMPLETE ; ce qui la suit est ignore
        try:
            v, _fin = dec.raw_decode(t, d.start())
        except ValueError:  # muet-ok : candidat suivant ; aucun -> None, le secours est SIGNALE par l'appelant
            continue
        if isinstance(v, list):
            return v
    # 05/12 (NR test_juge_sortie_tronquee_nr) : liste COUPEE par le plafond de jetons -> ses objets complets, un a un ;
    # l'objet inacheve et les suivants manquent, leurs affirmations restent au secours (signale par l'appelant).
    d = re.search(r"\[\s*\{", t)
    if not d:
        return None
    objets, i = [], d.end() - 1
    while i < len(t):
        try:
            o, i = dec.raw_decode(t, i)
        except ValueError:  # muet-ok : objet inacheve = fin de la partie lisible
            break
        if isinstance(o, dict):
            objets.append(o)
        while i < len(t) and t[i] in " \t\r\n,":
            i += 1
        if i < len(t) and t[i] != "{":
            break
    return objets or None


def _secours_lexical(a: dict, preuves: dict, pourquoi: str) -> dict:
    """Verdict du juge lexical de SECOURS (juger_affirmation) : informatif, jamais certifiant (revue owner n°4)."""
    verdict, raison = juger_affirmation(a["affirmation"], a["ids"], preuves)
    return {"n": a["n"], "affirmation": a["affirmation"][:160], "preuves": a["ids"], "verdict": verdict,
            "raison": f"secours lexical, {pourquoi} : {raison}", "voie": "secours", "certifie": False}


def assainir_jugements(affirmations, sortie, preuves: dict, absence: str = "juge muet ou illisible") -> list:
    """Sortie du juge -> un verdict ASSAINI par affirmation (RDR _sanitize_judgments ; NR
    test_juge_preuves_adversarial_nr) : verdict hors nomenclature -> NOT_SUPPORTED ; SUPPORTED ou PARTIALLY sans
    preuve LIEE citee par le juge -> NOT_SUPPORTED ; nombre de l'affirmation absent des preuves -> NOT_SUPPORTED
    (veto objectif) ; preuve inexistante -> NOT_SUPPORTED deterministe ; sans jugement lisible -> secours signale."""
    liste = _extraire_json_liste(sortie)
    par_n: dict = {}
    for j in liste or []:
        try:
            par_n.setdefault(int(j.get("n")), j)
        except (AttributeError, TypeError, ValueError):  # muet-ok : objet mal forme, son affirmation passe en secours
            continue
    out = []
    for a in affirmations:
        liees = [i for i in a["ids"] if i in (preuves or {})]
        base = {"n": a["n"], "affirmation": a["affirmation"][:160], "preuves": a["ids"]}
        if not liees:
            out.append({**base, "verdict": "NOT_SUPPORTED", "voie": "deterministe", "certifie": False,
                        "raison": "aucune preuve connue liee (%s)" % ",".join(a["ids"] or ["-"])})
            continue
        j = par_n.get(a["n"])
        if j is None:
            out.append(_secours_lexical(a, preuves, absence if liste is None else "affirmation absente du jugement"))
            continue
        verdict = str(j.get("verdict") or "").strip().upper()
        raison = " ".join(str(j.get("raison") or "").split())[:200]
        cites = j.get("preuves") if isinstance(j.get("preuves"), list) else []
        soutien = [i for i in cites if isinstance(i, str) and i in liees]
        if verdict not in VERDICTS_PREUVE:
            verdict, raison = "NOT_SUPPORTED", "verdict hors nomenclature (%s)" % (verdict[:30] or "vide")
        elif verdict in _CERTIFIANTS and not soutien:
            verdict, raison = "NOT_SUPPORTED", "%s sans preuve liee citee par le juge" % verdict
        elif verdict in _CERTIFIANTS:
            texte = " ".join(preuves[i] for i in liees)
            manquants = set(_RE_NOMBRE.findall(a["affirmation"])) - set(_RE_NOMBRE.findall(texte))
            if manquants:
                verdict, raison = "NOT_SUPPORTED", "veto : nombre absent des preuves (%s)" % ",".join(sorted(manquants))
        out.append({**base, "verdict": verdict, "raison": raison, "voie": "llm", "soutien": soutien,
                    "certifie": verdict in _CERTIFIANTS})
    return out


def _accepte_kw(fn, nom: str) -> bool:
    """fn accepte-t-elle le mot-cle `nom` (ou **kwargs) ? Une voie ancienne sans `meta` reste appelable ; sa
    provenance est alors ILLISIBLE, jamais inventee."""
    import inspect
    try:
        params = inspect.signature(fn).parameters.values()
    except (TypeError, ValueError):  # muet-ok : signature illisible, le mot-cle n'est pas impose
        return False
    return any(p.name == nom or p.kind is p.VAR_KEYWORD for p in params)


def juger_par_preuves(affirmations, preuves: dict, juge_fn=None, meta: Optional[dict] = None, prompt_fn=None) -> list:
    """Juge PRINCIPAL = LLM (juge_fn) sur les seules preuves liees, puis assainissement. Sans juge, juge en panne,
    muet ou illisible : secours lexical SIGNALE (voie « secours »), qui ne certifie JAMAIS (revue owner n°4)."""
    a_juger = [a for a in affirmations if any(i in (preuves or {}) for i in a["ids"])]
    if juge_fn is None or not a_juger:
        return assainir_jugements(affirmations, None, preuves, absence="aucun juge semantique")
    # 05/12 soir (NR test_jury_par_lots_nr, fiche v3c 668a1cdb0) : 37 affirmations x ~110 jetons depassaient le plafond
    # de sortie du juge (_NUM_PREDICT_JUGE_GRAND = 4096) -> fin de reponse coupee -> 25 verdicts au secours. Juger par
    # LOTS bornes (LAFORGE_JURY_LOT, lu a chaque appel) ; chaque lot est assaini seul, l'ordre d'origine est rendu.
    try:
        taille = max(1, int(os.environ.get("LAFORGE_JURY_LOT", "12")))
    except ValueError:
        taille = 12
    lots = [a_juger[k:k + taille] for k in range(0, len(a_juger), taille)]
    m = meta if meta is not None else {}
    par_n: dict = {}
    essais: list = []
    for lot in lots:
        m_lot: dict = {}
        kw = {"meta": m_lot} if _accepte_kw(juge_fn, "meta") else {}
        try:
            sortie = juge_fn((prompt_fn or prompt_juge)(lot, preuves), **kw)
            verdicts = assainir_jugements(lot, sortie, preuves)
        except Exception as exc:  # noqa: BLE001 - juge en panne : secours SIGNALE, jamais une certification
            logger.warning("[veille] juge des preuves en panne (%s) : secours lexical, rien n'est certifie",
                           type(exc).__name__)
            verdicts = assainir_jugements(lot, None, preuves, absence="juge en panne (%s)" % type(exc).__name__)
        essais.extend(m_lot.get("essais") or [])
        m.update({k: v for k, v in m_lot.items() if k != "essais"})
        par_n.update({v["n"]: v for v in verdicts})
    m.update({"essais": essais, "lots": len(lots)})
    reste = [a for a in affirmations if a["n"] not in par_n]
    if reste:  # sans preuve liee : verdict deterministe d'assainir_jugements
        par_n.update({v["n"]: v for v in assainir_jugements(reste, None, preuves)})
    return [par_n[a["n"]] for a in affirmations]


def _combiner_jury(membres: list, noms: list) -> dict:
    """Verdicts d'UNE affirmation par chaque juge -> un verdict. Unanimite de certification seule certifie (le plus
    faible : PARTIALLY_SUPPORTED si un juge le dit) ; certification partagee = DESACCORD, ou JURY_INCOMPLET si un juge
    n'a rendu que le secours (panne) ; jamais une certification sur un seul avis."""
    detail = " ; ".join("%s=%s" % (n, v["verdict"]) + ("" if v["voie"] == "llm" else "(%s)" % v["voie"])
                        for n, v in zip(noms, membres))
    if all(v["certifie"] for v in membres):
        partiel = any(v["verdict"] == "PARTIALLY_SUPPORTED" for v in membres)
        return dict(membres[0], verdict="PARTIALLY_SUPPORTED" if partiel else membres[0]["verdict"],
                    certifie=True, raison="jury unanime : " + detail)
    if not any(v["certifie"] for v in membres):
        base = next((v for v in membres if v["voie"] != "secours"), membres[0])
        return dict(base, raison="jury : " + detail)
    incomplet = any(v["voie"] == "secours" for v in membres)
    return dict(membres[0], certifie=False, voie="llm", verdict="JURY_INCOMPLET" if incomplet else "DESACCORD",
                raison="jury %s : %s" % ("incomplet" if incomplet else "en desaccord", detail))


def juger_en_jury(affirmations, preuves: dict, juges: list, meta: Optional[dict] = None, prompt_fn=None) -> list:
    """Chaque juge passe par juger_par_preuves (preuves liees seules, assainissement, secours signale) ; verdicts
    combines par _combiner_jury. `meta` recoit modele_servi / voie joints par « + » (manifeste)."""
    metas = [{} for _ in juges]
    par_juge = [juger_par_preuves(affirmations, preuves, juge_fn=fn, meta=m, prompt_fn=prompt_fn)
                for fn, m in zip(juges, metas)]
    for m, vs in zip(metas, par_juge):  # 05/12 (NR test_jury_trace_et_recherche_probante_nr) : QUEL jure flanche
        m["llm"] = sum(1 for v in vs if v.get("voie") == "llm")
        m["secours"] = sum(1 for v in vs if v.get("voie") == "secours")
    noms = [m.get("modele_servi") or "juge%d" % (k + 1) for k, m in enumerate(metas)]
    if meta is not None:
        meta["modele_servi"] = "+".join(noms)
        meta["voie"] = "+".join(str(m.get("voie") or "ILLISIBLE") for m in metas)
        meta["juges"] = metas
    return [_combiner_jury(list(membres), noms) for membres in zip(*par_juge)] if par_juge else []


def modeles_jury() -> list:
    brut = os.environ.get("NOKIDO_JUGE_MODELE") or ",".join(_JUGES_DEFAUT)
    return [m.strip() for m in brut.split(",") if m.strip()]


# 05/12 (owner « pourquoi mettre des petits LLM locaux pas du tout qualifies pour ces taches ? » ; NR
# test_jury_grands_modeles_nr) : juge, reparation et decoupage = GRAND modele gratuit d'abord. Deux jures de FAMILLES
# distinctes (Nemotron, gpt-oss), jamais celle du redacteur delegue (GLM) ; chaque chaine passe au fournisseur suivant
# sur quota epuise ou silence. Le local (gemma4/qwen3:8b) seulement sur demande : NOKIDO_JURY_LOCAL=1.
# 05/12, 1re promotion reelle : les noms du CATALOGUE du hub (openrouter_gpt_oss, ollama_cloud_*) sont inconnus de
# forge_agent_proxy.ask, et groq gratuit plafonne a 8 000 jetons/min (prompt de jury ~15 000) -> 0 jure joint.
# Noms du REGISTRE de ask (NR test_chaque_fournisseur_existe_dans_le_registre_de_ask), grands contextes gratuits.
# 05/12 owner « probleme de LLM, pas de methode : utiliser Claude Code et AGY CLI OAuth » : jures PAYANTS en tete,
# servis hors session owner par le relais :8770 (NR test_relais_owner_jures_payants_nr) ; gratuits en repli. Familles
# distinctes MEME en repli : jure 1 = Claude (puis cohere, mistral), jure 2 = Gemini (AGY 3.1, puis gemini API).
_JURY_GRANDS = (
    ("claude_cli", "cohere", "mistral_free"),  # 05/12 mesure job_7e400aeb7d28 : mistral-large 403, cerebras 402
    # famille Gemini (Google), fenetre 1M ; 07/12 (owner « 3e famille en repli », NR test_jure2_troisieme_famille_nr) :
    # Gemini en panne (AGY auth refusee, API 503) -> JURY_INCOMPLET partout ; repli NVIDIA (Nemotron 120B, gratuit),
    # famille disjointe du jure 1. gpt-oss-120b:free retire d'OpenRouter (404).
    ("gemini_cli", "gemini", "gemini_flash_lite", "nvidia_nim"),
)
# Modeles qui RAISONNENT avant de repondre : reponse VIDE sous ce plancher de jetons (nemotron : vide a 200, 07/12)
_JETONS_MIN_FOURNISSEUR = {"nvidia_nim": 2000}
_GRANDS_REDACTION = ("gemini", "cohere", "mistral_free")
# 06/12 ~21 h 15 (decision owner « Palier L par defaut » ; job_2c98c7ad1307 : 21/30 candidats ecrits par un PETIT modele,
# gemini-flash-lite 17, command-r 4) : la REDACTION de fiche passe d'abord par Claude (CLI, abonnement, jamais l'API)
# puis AGY au palier L ; la chaine gratuite reste en repli. Les jures gardent leurs chaines (independance du juge).
_REDACTION_DEFAUT = ("claude_cli", "gemini_cli") + _GRANDS_REDACTION
# dizaines d'affirmations argumentees (~110 jetons chacune) ; 4096 = sortie max de cohere (400 a 6000, 05/12)
_NUM_PREDICT_JUGE_GRAND = 4096


# 06/12 (canari, choix owner ; NR test_consigne_tache_sous_persona_nr) : la persona Nokido enveloppe tout appel ; sans
# tache en tete, gemini repondait un etat systeme (« Local-first actif », « SYSTEME OPERATIONNEL ») -- inexploitable.
_CONSIGNE_TACHE_STRICTE = (
    "MODE TACHE STRICTE. Le message utilisateur est une consigne de travail complete. Execute-la a la lettre et "
    "reponds UNIQUEMENT dans le format qu'elle exige (sections, liste JSON...). Aucun etat systeme, aucun "
    "commentaire sur le contexte, sa longueur ou sa redondance, aucune salutation, aucune demande de complement.")


# 06/12 (owner « il faut adapter model et effort a la tache souhaitee, deja dit ! » ; NR
# test_palier_jures_modele_observe_nr) : les jures CLI partaient SANS --model ni --effort (defaut du compte, quel que
# soit le travail). Le palier vient de l'ORGANE tools/forge_palier_effort (table unique S|M|L), jamais d'ici.
_SURFACE_PALIER = {"claude_cli": "claude", "gemini_cli": "agy"}


def _organe_palier():
    # rejeu v22 (job_2ddf240b823a, NR test_organe_palier_joignable_hors_tools) : resoudre importe forge_task_executor
    # (tools/) ; absent du sys.path d'un job -> « No module named » et le jure partait SANS palier
    import sys as _sys

    _td = str(Path(__file__).resolve().parents[1] / "tools")
    if _td not in _sys.path:
        _sys.path.insert(0, _td)
    try:
        from nokido_agent.tools import forge_palier_effort as pe
    except ImportError:  # checkout : tools/ au sys.path
        import forge_palier_effort as pe
    return pe


def _palier_jure(fournisseur: str, taille: str):
    """(modele, effort) de l'organe pour ce fournisseur et cette taille ; (None, None) sans surface connue ou si
    l'organe refuse (hors quota : DIT au journal, la CLI sert alors son defaut, trace DECLARE)."""
    surface = _SURFACE_PALIER.get(str(fournisseur))
    if not surface:
        return None, None
    try:
        p = _organe_palier().resoudre(surface, taille)
    except Exception as exc:  # noqa: BLE001 - organe muet ou modele hors quota : dit, jamais invente
        logging.getLogger(__name__).warning("palier %s/%s refuse : %s: %s", surface, taille, type(exc).__name__,
                                            str(exc)[:160])
        return None, None
    return p.get("modele"), p.get("effort")


# 07/12 (owner « agy n'a plus de quota sur un peu plus de 5 jours ! agy = gemini » ; NR
# test_exclusion_datee_fournisseur_nr) : un epuisement CONNU de l'owner sur plusieurs jours ne se reapprend pas toutes
# les 6 h (TTL du disjoncteur : un appel perdu, 60 s, a chaque expiration). Exclusion jusqu'a la date incluse ; le
# fournisseur revient SEUL le lendemain. Une date = une parole owner, jamais une deduction.
# Owner 07/12 (choix « Exclure aussi l'API ») : agy = gemini -> la famille API aussi (gemini_gemma hors jurys).
_EXCLUSIONS_DATEES = {"gemini_cli": "2026-12-12",  # AGY : quota rendu 13/12 (owner)
                       "gemini": "2026-12-13", "gemini_flash_lite": "2026-12-13"}


def _aujourd_hui():
    from datetime import date

    return date.today()


def _exclu_jusqu_au(f) -> Optional[str]:
    d = _EXCLUSIONS_DATEES.get(f)
    try:
        return d if d and _aujourd_hui().isoformat() <= d else None
    except Exception:  # noqa: BLE001 -- date illisible : pas d'exclusion inventee
        return None


def _llm_grand_modele(prompt: str, *, fournisseurs, taille: str = "M", timeout: int = 240, num_predict: int = 2500,
                      meta: Optional[dict] = None, valide=None) -> str:
    """Grand modele gratuit par liste ordonnee de fournisseurs du hub : caviardage DLP fail-closed AVANT tout envoi
    (meme garde que le repli de _llm_digest_souverain), puis forge_agent_proxy.ask. Le registre des quotas epuises est
    CELUI de l'organe de digestion (forge_veille_digest._EPUISES / est_quota_epuise, 13a32c4af), pas un second ; un
    fournisseur muet ou epuise passe au suivant, chaque essai DIT dans meta["essais"]. "" si aucun n'a repondu."""
    m = meta if meta is not None else {}
    m.update({"voie": "aucune", "fournisseur": None, "modele_servi": None, "essais": [], "causes": [],
              "causes_compte": {}})

    def _cause(f, cause):
        # 06/12 (critique externe, NR test_causes_echec_fournisseurs_nr) : TRANSPORT != APPLICATIF != CAPACITE
        m["causes"].append({"fournisseur": f, "cause": cause})
        m["causes_compte"][cause] = m["causes_compte"].get(cause, 0) + 1
    try:
        from nokido_agent.app.forge_semantic_firewall import redact_text

        pf = redact_text(prompt, session_id="veille_grand_modele")
        if isinstance(pf, tuple):
            pf = pf[0] if pf else ""
        if not isinstance(pf, str) or not pf.strip():
            return ""
    except Exception as exc:  # noqa: BLE001 - fail-closed : pas de cloud sans DLP
        logger.warning("[veille] DLP indisponible (%s) -> aucun envoi au grand modele", type(exc).__name__)
        return ""
    import asyncio
    from nokido_agent.app import forge_agent_proxy
    from nokido_agent.app import forge_veille_digest as _D

    _D._purger_epuises()  # 07/12 : exclusion datee, levee apres le TTL (un fournisseur revenu est retente)
    for f in fournisseurs:
        jusqu = _exclu_jusqu_au(f)
        if jusqu:
            m["essais"].append("%s:exclu_jusqu_au %s" % (f, jusqu))
            _cause(f, "QUOTA")
            continue
        if f in _D._EPUISES:
            m["essais"].append("%s:epuise" % f)
            _cause(f, "QUOTA")
            continue
        try:
            mod_p, eff_p = _palier_jure(f, taille)
            jetons = max(int(num_predict), _JETONS_MIN_FOURNISSEUR.get(f, 0))
            res = asyncio.run(forge_agent_proxy.ask(f, pf, rag_context=False, raw=True, max_tokens=jetons,
                                                    timeout=max(30, int(timeout)), model=mod_p, effort=eff_p,
                                                    consigne_systeme=_CONSIGNE_TACHE_STRICTE))
        except Exception as exc:  # noqa: BLE001 - fournisseur en panne : DIT, on passe au suivant
            m["essais"].append("%s:%s" % (f, type(exc).__name__))
            if _D.est_acces_refuse(str(exc)):  # 07/12 (NR test_disjoncteur_acces_fournisseur_nr) : exclu pour le TTL
                _D.marquer_epuise(f)
                _cause(f, "ACCES")
            else:
                _cause(f, "TRANSPORT")
            continue
        txt = str((res or {}).get("text") or "").strip() if isinstance(res, dict) else ""
        if txt and not txt.startswith("ERR") and valide is not None and not valide(txt):
            # 05/12 (NR test_jury_trace_et_recherche_probante_nr) : cohere repondait sans verdict lisible -> 10/10 au
            # secours ; une reponse INEXPLOITABLE est un essai rate, la chaine passe au fournisseur suivant.
            # 06/12 : « inexploitable (467 car.) » ne disait pas CE QUI etait rendu (tous les fournisseurs rejetes au
            # canari) -- le debut de la reponse est journalise, local, pour diagnostiquer le format ou la consigne
            m["essais"].append("%s:inexploitable (%d car.) << %s >>" % (f, len(txt), " ".join(txt.split())[:160]))
            _cause(f, "FORMAT")
            continue
        if txt and not txt.startswith("ERR"):
            m.update({"voie": "cloud", "fournisseur": f, "caviarde": True,
                      "modele_servi": str(res.get("modele_servi") or res.get("model") or "cloud:%s" % f),
                      "modele_source": res.get("modele_source") or "DECLARE", "modele_demande": mod_p,
                      "effort": eff_p, "taille": taille})
            if res.get("prompt_sha12"):  # 06/12 decision owner : texte exact conserve (agy_dossiers/<sha12>.md)
                m.setdefault("prompts", []).append(res["prompt_sha12"])
            return txt
        err = str((res or {}).get("error") or "vide") if isinstance(res, dict) else "illisible"
        if _D.est_quota_epuise(err):
            _D.marquer_epuise(f)  # 07/12 : datee (un ajout sans _EPUISES_TS etait eternel ou purge aussitot)
            _cause(f, "QUOTA")
        elif _D.est_acces_refuse(err):
            _D.marquer_epuise(f)
            _cause(f, "ACCES")
        elif "indisponible" in err.lower() or "absente" in err.lower():
            _cause(f, "INDISPONIBLE")
        elif err == "vide":
            _cause(f, "VIDE")
        else:
            _cause(f, "APPLICATIF")
        m["essais"].append("%s:%s" % (f, err[:80]))
    logger.warning("[veille] aucun grand modele n'a repondu : %s", "; ".join(m["essais"]))
    return ""


_FOURNISSEURS_DU_RELAIS = ("claude_cli", "gemini_cli")
_RELAIS_REVEILLE_A = 0.0


def _reveiller_relais_jures() -> str:
    """06/12 owner (« les juges, du a AGY et Claude » ; NR test_jures_payants_reveillent_relais_nr) : le relais :8770
    (NokidoAgyRelay, a la demande, endormi apres 15 min sans appel) sert claude_cli et gemini_cli hors session owner ;
    personne ne le reveillait. Meme route que _reveiller_consommateur ; PRET seulement si /health repond
    (REQUESTED != ACHIEVED) ; l'echec est NOMME. Au plus un reveil par 5 min (idempotent cote superviseur)."""
    global _RELAIS_REVEILLE_A
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return "SAUTE_SOUS_TEST"
    import urllib.request as _ur

    def _sain():
        try:
            with _ur.urlopen("http://127.0.0.1:8770/health", timeout=3) as r:
                return r.status == 200
        except Exception:  # noqa: BLE001 - muet-ok : non joignable = pas pret, dit par l'appelant
            return False
    if _sain():
        return "PRET"
    if time.time() - _RELAIS_REVEILLE_A < 300:
        return "REVEIL_EN_COURS"
    _RELAIS_REVEILLE_A = time.time()
    try:
        from nokido_agent.app import forge_resource_manager as _rm
        with _ur.urlopen(_ur.Request(_rm._url_reveil("NokidoAgyRelay"), method="POST",
                                     headers=_rm._supervisor_auth_headers("WATCH_AGENT")), timeout=4):
            pass
    except Exception as e:  # noqa: BLE001 - REQUESTED != ACHIEVED : l'echec est nomme
        return "REVEIL_ECHOUE: %s" % type(e).__name__
    for _i in range(10):
        time.sleep(2)
        if _sain():
            return "PRET"
    return "REVEIL_DEMANDE_NON_ATTEINT"


def _juge_grand_modele(prompt: str, meta: Optional[dict] = None, fournisseurs=(), cles=("n", "verdict"),
                       **_k) -> str:
    if fournisseurs and fournisseurs[0] in _FOURNISSEURS_DU_RELAIS:
        meta = meta if meta is not None else {}
        meta["relais"] = _reveiller_relais_jures()  # garde par _llm_grand_modele (update, jamais remplace)
    try:
        delai = int(os.environ.get("NOKIDO_JUGE_TIMEOUT") or 240)
    except ValueError:
        delai = 240
    # 05/12 (NR test_juge_sortie_tronquee_nr) : 900 jetons (taille locale) coupaient gemini au 21e verdict sur 26
    # 06/12 (owner « adapter model et effort a la tache ») : couverture (statut par question) = S ; preuves, code,
    # lacunes (verdicts argumentes) = M ; L reservee a la redaction
    taille = _k.get("taille") or ("S" if cles == ("q", "statut") else "M")
    return _llm_grand_modele(prompt, fournisseurs=fournisseurs, taille=taille, timeout=delai,
                             num_predict=_NUM_PREDICT_JUGE_GRAND,
                             meta=meta, valide=lambda t: any(
                                 (_item_couverture(o) is not None) if cles == ("q", "statut")
                                 else (isinstance(o, dict) and all(c in o for c in cles))
                                 for o in ((_objets_json(t) if cles == ("q", "statut") else _extraire_json_liste(t))
                                           or [])))


def jury_par_defaut() -> list:
    import functools
    if os.environ.get("NOKIDO_JURY_LOCAL") == "1":
        return [functools.partial(_juge_llm_defaut, modele=m) for m in modeles_jury()]
    return [functools.partial(_juge_grand_modele, fournisseurs=c) for c in _JURY_GRANDS]


def jury_couverture_par_defaut() -> list:
    """05/12 soir (NR test_couverture_juges_schema_propre_nr) : juges de COUVERTURE, valides sur LEUR schema {q, statut}.
    Avec le validateur du jury de preuves ({n, verdict}), la veille MCP wj_9c4ae5cb11 sortait 6/6 ILLISIBLE."""
    import functools
    if os.environ.get("NOKIDO_JURY_LOCAL") == "1":
        return jury_par_defaut()
    return [functools.partial(_juge_grand_modele, fournisseurs=c, cles=("q", "statut")) for c in _JURY_GRANDS]


# 04/12 P0 point 5 lot B (Reliable Deep Research, local_repair_candidate) : UNE passe de reecriture, bornee, sur les
# affirmations que le juge LLM n'a pas certifiees ; jamais sur le secours (juge en panne). NR test_reparation_bornee_nr.
_REPARABLES = ("NOT_SUPPORTED", "CONTRADICTED", "DESACCORD")


def _reparation_max() -> int:
    try:
        return max(0, int(os.environ.get("NOKIDO_REPARATION_MAX") or 6))
    except ValueError:
        return 6


def prompt_reparation(cibles: list, affs: list, verdicts: list, preuves: dict) -> str:
    items = [{"n": k + 1, "affirmation": affs[k]["affirmation"], "verdict": verdicts[k]["verdict"],
              "raison": str(verdicts[k].get("raison") or "")[:300],
              "preuves": {i: preuves[i] for i in affs[k]["ids"] if i in preuves}} for k in cibles]
    return ("Chaque affirmation ci-dessous a ete jugee NON soutenue par ses preuves. Reecris-la pour qu'elle ne dise "
            "QUE ce que ses preuves disent : une seule phrase, sans URL, en citant uniquement ses propres identifiants "
            "de preuve. Si c'est impossible, omets-la. Reponds par un tableau JSON d'objets aux cles n (numero repris), "
            "affirmation (texte reecrit) et preuves (liste d'identifiants), rien d'autre.\n"
            + json.dumps(items, ensure_ascii=False))


def reparer_affirmations(affs: list, verdicts: list, preuves: dict, reparer_fn, juger) -> tuple:
    """(affs, verdicts, bilan). Reecriture valide = texte d'une ligne, sans URL, preuves non vides et INCLUSES dans
    ses propres preuves connues ; elle repasse par `juger` (meme juge ou jury). Certifiee : remplace, `reparee`.
    Rejetee ou non certifiee : la ligne d'origine reste, raison completee (jamais effacee)."""
    rep = {"tentees": 0, "reparees": 0, "rejetees": 0}
    if reparer_fn is None:
        return affs, verdicts, rep
    affs, verdicts = [dict(a) for a in affs], list(verdicts)
    cibles = [k for k, v in enumerate(verdicts) if not v["certifie"] and v.get("voie") == "llm"
              and v["verdict"] in _REPARABLES][:_reparation_max()]
    if not cibles:
        return affs, verdicts, rep
    rep["tentees"] = len(cibles)
    try:
        sortie = reparer_fn(prompt_reparation(cibles, affs, verdicts, preuves))
    except Exception as exc:  # noqa: BLE001 - reparateur en panne : rien ne change, c'est DIT
        rep["erreur"] = type(exc).__name__
        return affs, verdicts, rep

    def _rejeter(k, motif):
        rep["rejetees"] += 1
        verdicts[k] = dict(verdicts[k], raison="%s ; reparation rejetee (%s)" % (verdicts[k].get("raison"), motif))

    propositions = {}
    for item in _extraire_json_liste(sortie) or []:
        try:
            k = int(item.get("n")) - 1
        except (AttributeError, TypeError, ValueError):  # muet-ok : sans numero, rien a quoi la rattacher ; la
            continue                                      # cible reste non reparee et sa ligne d'origine visible
        if k not in cibles or k in propositions:
            continue
        txt = str(item.get("affirmation") or "").strip()
        ids = [i for i in (item.get("preuves") or []) if isinstance(i, str)]
        permis = set(affs[k]["ids"]) & set(preuves or {})
        if not txt or "\n" in txt or "://" in txt or len(txt) > 600 or not ids or not set(ids) <= permis:
            _rejeter(k, "forme ou preuve hors de ses propres preuves")
            continue
        propositions[k] = (txt, ids)
    if not propositions:
        return affs, verdicts, rep
    ks = sorted(propositions)
    nouvelles = [{"n": j + 1, "qual": affs[k]["qual"], "affirmation": propositions[k][0], "ids": propositions[k][1]}
                 for j, k in enumerate(ks)]
    try:
        rejuges = juger(nouvelles)
    except Exception as exc:  # noqa: BLE001 - non rejugee = non certifiee
        rep["erreur"] = type(exc).__name__
        rejuges = []
    for j, k in enumerate(ks):
        nv = rejuges[j] if j < len(rejuges) else None
        if nv and nv["certifie"]:
            txt, ids = propositions[k]
            affs[k].update(affirmation=txt, ids=ids, ids_txt=", ".join(ids))
            verdicts[k] = dict(nv, reparee=True, raison="reparee ; %s" % nv.get("raison"))
            rep["reparees"] += 1
        else:
            _rejeter(k, nv["verdict"] if nv else "non rejugee")
    return affs, verdicts, rep


def _reparateur_defaut(prompt: str, **_k) -> str:
    """05/12 : un GRAND modele gratuit reecrit (owner : jamais un petit local non qualifie) ; la reparation est re-jugee."""
    return _llm_grand_modele(prompt, fournisseurs=_GRANDS_REDACTION, timeout=240, num_predict=_NUM_PREDICT_JUGE)


# 05/12 P0 point 5 lot C (Reliable Deep Research, couverture) : le theme est decoupe en questions SANS voir les
# preuves, puis chaque question est jugee sur les seules affirmations CERTIFIEES, par le meme jury (minimum).
# Choix owner 04/12 : DITE, NON BLOQUANTE (section COUVERTURE + manifeste). NR test_couverture_questions_nr.
_COUV_MAX_Q = 8
_COUV_ORDRE = {"NON_COUVERTE": 0, "PARTIELLE": 1, "COUVERTE": 2}


def decomposer_theme(theme: str, decomposer_fn) -> Optional[list]:
    """<= 8 questions distinctes d'une ligne ; None si le decomposeur est muet, en panne ou illisible. Le prompt ne
    porte QUE le theme : les questions sont posees avant de voir ce que les preuves savent dire."""
    prompt = ("Decoupe ce theme de veille en 3 a 8 questions precises auxquelles une bonne veille devrait repondre "
              "(mecanisme, conditions, limites, couts, comparaison, application). Reponds par un tableau JSON de "
              "chaines, rien d'autre.\nTHEME : " + str(theme or "")[:300])
    try:
        sortie = decomposer_fn(prompt)
    except Exception as exc:  # noqa: BLE001 - decomposeur en panne : ILLISIBLE dit par l'appelant
        logging.getLogger(__name__).info("couverture : decomposeur en panne (%s)", type(exc).__name__)
        return None
    t = re.sub(r"(?s)<think>.*?</think>", "", str(sortie or ""))
    dec, liste = json.JSONDecoder(), None
    for d in re.finditer(r"\[\s*\"", t):
        try:
            liste = dec.raw_decode(t, d.start())[0]
            break
        except ValueError:  # muet-ok : candidat suivant ; aucun -> None, dit ILLISIBLE par l'appelant
            continue
    qs: list = []
    for q in liste if isinstance(liste, list) else []:
        q = " ".join(q.split())[:300] if isinstance(q, str) else ""
        if q and q not in qs and not _BROUILLON_MARQUEURS_RE.search(q):
            qs.append(q)
        if len(qs) >= _COUV_MAX_Q:
            break
    return qs or None


def _item_couverture(o):
    """06/12 (canari, NR test_couverture_format_tolerant_nr) : variantes LUES sans rien inventer -- cle « question »
    (ou « id ») pour « q », affirmations imbriquees ({"assertion"|"n"|"id"|"numero": k, ...}) ramenees a leur numero.
    None si l'objet n'a ni numero de question ni statut."""
    if not isinstance(o, dict):
        return None
    q = next((o[k] for k in ("q", "question", "id") if k in o and str(o[k]).strip().isdigit()), None)
    if q is None or "statut" not in o:
        return None
    aff = []
    for a in o.get("affirmations") or []:
        if isinstance(a, dict):
            a = next((a[k] for k in ("n", "assertion", "affirmation", "id", "numero") if k in a), None)
        if a is not None and str(a).strip().isdigit():
            aff.append(int(str(a).strip()))
    return dict(o, q=int(str(q).strip()), affirmations=aff)


def _objets_json(sortie):
    """Tableau JSON (_extraire_json_liste) ; a defaut, objets JSON au premier niveau sans tableau (une ligne par
    objet : cohere, flash_lite au canari 06/12). None si rien de lisible."""
    v = _extraire_json_liste(sortie)
    if v:
        return v
    t = re.sub(r"(?s)<think>.*?</think>", "", str(sortie or ""))
    # 06/12 (canari, relance ; NR test_dictionnaire_indexe_par_question_lu) : {"q1": {...}, "q2": {...}} -> objets
    # portant leur numero ; seules les cles « q<n> » ou « <n> » a valeur objet comptent
    d0 = re.search(r"\{", t)
    if d0:
        try:
            o, _f = json.JSONDecoder().raw_decode(t, d0.start())
        except ValueError:  # muet-ok : autres formes ci-dessous
            o = None
        if isinstance(o, dict) and o and all(re.fullmatch(r"q?\d+", str(k), re.I) and isinstance(x, dict)
                                             for k, x in o.items()):
            return [dict(x, q=int(re.sub(r"\D", "", str(k)))) for k, x in o.items()]
    dec, objets = json.JSONDecoder(), []
    for d in re.finditer(r"\{", t):
        if objets and d.start() < objets[-1][1]:
            continue
        try:
            o, fin = dec.raw_decode(t, d.start())
        except ValueError:  # muet-ok : candidat suivant
            continue
        if isinstance(o, dict):
            objets.append((o, fin))
    return [o for o, _f in objets] or None


def evaluer_couverture(questions: list, certifiees: list, juges: list) -> list:
    """[{question, statut, affirmations, raison}] ; statut COUVERTE|PARTIELLE|NON_COUVERTE|ILLISIBLE. Un statut
    positif sans affirmation certifiee citee (numero valide) devient NON_COUVERTE ; un juge en panne ou qui omet
    une question rend cette question ILLISIBLE ; le jury retient le MINIMUM des juges."""
    res = [{"question": q, "statut": "NON_COUVERTE", "affirmations": [], "raison": ""} for q in questions or []]
    if not res:
        return []
    if not certifiees:
        for r in res:
            r["raison"] = "aucune affirmation certifiee"
        return res
    def _prompt(idx):
        return ("Pour chaque question, dis si les AFFIRMATIONS ci-dessous (les seules certifiees par leurs preuves) y "
                "repondent : COUVERTE (reponse complete), PARTIELLE ou NON_COUVERTE. Cite les numeros des affirmations "
                "qui repondent ; n'utilise aucune connaissance exterieure. Reponds UNIQUEMENT par un tableau JSON, UNE "
                "ENTREE PAR QUESTION (les %d questions : %s), exactement de cette forme : "
                '[{"q": %d, "statut": "PARTIELLE", "affirmations": [2], "raison": "20 mots au plus"}] ; '
                "affirmations = liste de NUMEROS, rien d'autre.\n"
                % (len(idx), ", ".join(str(i + 1) for i in idx), idx[0] + 1)
                + json.dumps({"questions": {i + 1: questions[i] for i in idx},
                              "affirmations": {i + 1: a for i, a in enumerate(certifiees)}}, ensure_ascii=False))

    par_juge = []
    for juge in juges or []:
        lu: dict = {}
        # 06/12 (canari job_3ef4bbf59c9f, NR test_couverture_relance_omises_nr) : gemini ne rendait que 1 question sur 6 ;
        # UNE relance bornee sur les seules questions omises ; toujours omise -> ILLISIBLE
        en_panne = False
        for _tour in range(2):
            idx = [k for k in range(len(res)) if k not in lu]
            if not idx:
                break
            try:
                sortie = juge(_prompt(idx))
            except Exception as exc:  # noqa: BLE001 - juge en panne : ses questions sont ILLISIBLES, jamais couvertes
                logging.getLogger(__name__).info("couverture : juge en panne (%s)", type(exc).__name__)
                en_panne = not lu
                break
            _lire_couverture(sortie, lu, idx, len(certifiees))
        par_juge.append(None if en_panne else lu)
    for k, r in enumerate(res):
        lus = [pj.get(k) if pj is not None else None for pj in par_juge]
        if not lus or any(x is None for x in lus):
            r.update(statut="ILLISIBLE", raison="juge muet, en panne ou question omise")
            continue
        statut, cites, raison = min(lus, key=lambda x: _COUV_ORDRE[x[0]])
        r.update(statut=statut, affirmations=cites if statut != "NON_COUVERTE" else [], raison=raison)
    return res


def _lire_couverture(sortie, lu: dict, idx, n_certifiees: int) -> None:
    """Remplit lu[k] = (statut, cites, raison) pour les questions DEMANDEES (idx) que la sortie traite ; une question
    deja lue ou hors de la demande est ignoree."""
    if True:
        for brut in _objets_json(sortie) or []:
            item = _item_couverture(brut)
            if item is None:  # muet-ok : sans numero ni statut, la question reste ILLISIBLE
                continue
            k = item["q"] - 1
            statut = str(item.get("statut") or "").strip().upper()
            if k not in idx or k in lu or statut not in _COUV_ORDRE:
                continue
            cites = sorted({int(n) for n in (item.get("affirmations") or [])
                            if str(n).isdigit() and 1 <= int(n) <= n_certifiees})
            raison = str(item.get("raison") or "")[:200]
            if statut != "NON_COUVERTE" and not cites:
                statut, raison = "NON_COUVERTE", "statut sans affirmation certifiee citee"
            lu[k] = (statut, cites, raison)


def couverture_de_veille(theme: str, certifiees: list, decomposer_fn, juges: list) -> dict:
    """{ligne (manifeste), section (markdown COUVERTURE), questions} ; jamais bloquant (choix owner 04/12)."""
    qs = decomposer_theme(theme, decomposer_fn)
    if not qs:
        return {"ligne": "ILLISIBLE (decomposition du theme muette ou illisible)", "questions": [],
                "section": "## COUVERTURE\n\nILLISIBLE : le theme n'a pas pu etre decoupe en questions.\n"}
    c = evaluer_couverture(qs, certifiees, juges)
    n = {s: sum(1 for x in c if x["statut"] == s) for s in ("COUVERTE", "PARTIELLE", "NON_COUVERTE", "ILLISIBLE")}
    ligne = "%d/%d couvertes, %d partielles, %d non couvertes, %d illisibles" % (
        n["COUVERTE"], len(c), n["PARTIELLE"], n["NON_COUVERTE"], n["ILLISIBLE"])
    lignes = ["- [%s] %s%s" % (x["statut"], x["question"], " (affirmations: %s)" % ", ".join(map(str, x["affirmations"]))
                               if x["affirmations"] else "") for x in c]
    section = ("## COUVERTURE\n\nQuestions decoupees du theme AVANT les preuves, jugees sur les seules affirmations "
               "certifiees (non bloquant) : %s.\n\n%s\n" % (ligne, "\n".join(lignes)))
    return {"ligne": ligne, "questions": c, "section": section}


def _decomposeur_defaut(prompt: str, **_k) -> str:
    """05/12 : un GRAND modele gratuit decoupe le theme en questions (owner : jamais un petit local non qualifie)."""
    return _llm_grand_modele(prompt, fournisseurs=_GRANDS_REDACTION, timeout=120, num_predict=400)


def verifier_preuves_citees(corps: str, preuves: dict, juge_fn=None, meta_juge: Optional[dict] = None,
                            juges: Optional[list] = None, reparer_fn=None) -> dict:
    """Juge chaque ligne d'EVIDENCE citant une preuve E<n> (juger_par_preuves). Certifiee par le juge : une preuve
    EXTERNE reste au plus DECLARED (la source dit, Nokido n'a rien observe) ; non soutenue, contredite ou jugee par
    le seul secours : UNKNOWN avec sa raison, jamais gardee comme acquise."""
    corps = normaliser_lignes_preuve(corps)  # NR test_lignes_preuve_normalisees_nr : la reecriture voit le canonique
    affs = affirmations_citees(corps)
    if juges:
        verdicts = juger_en_jury(affs, preuves, juges, meta=meta_juge)
    else:
        verdicts = juger_par_preuves(affs, preuves, juge_fn=juge_fn, meta=meta_juge)

    def _rejuger(nouvelles):
        return (juger_en_jury(nouvelles, preuves, juges) if juges
                else juger_par_preuves(nouvelles, preuves, juge_fn=juge_fn))
    affs, verdicts, reparation = reparer_affirmations(affs, verdicts, preuves, reparer_fn, _rejuger)
    bilan = {"requalifiees": 0, "non_soutenues": 0, "secours": 0, "certifiees": 0, "verdicts": verdicts,
             "reparation": reparation,
             "certifiees_txt": [a["affirmation"] for a, v in zip(affs, verdicts)
                                if v["certifie"] and v["voie"] != "secours"]}
    paires = iter(zip(affs, verdicts))

    def _reecrire(_m):
        a, v = next(paires)
        qual, aff, ids_txt = a["qual"], a["affirmation"], a["ids_txt"]
        if v["voie"] == "secours":
            bilan["secours"] += 1
            return f"- [UNKNOWN] {aff} (preuve: {ids_txt} -- NON_CERTIFIEE : {v['raison']})"
        if not v["certifie"]:
            bilan["non_soutenues"] += 1
            return f"- [UNKNOWN] {aff} (preuve: {ids_txt} -- {v['verdict']} : {v['raison']})"
        bilan["certifiees"] += 1
        if qual in ("OBSERVED", "TEST_VERIFIED"):
            bilan["requalifiees"] += 1
            qual = "DECLARED"
        partiel = " -- PARTIALLY_SUPPORTED" if v["verdict"] == "PARTIALLY_SUPPORTED" else ""
        partiel += " -- REPAREE" if v.get("reparee") else ""
        return f"- [{qual}] {aff} (preuve: {ids_txt}{partiel})"

    bilan["corps"] = _RE_LIGNE_PREUVE.sub(_reecrire, corps or "")
    return bilan


# 05/12 (owner, plan colle ; NR test_jury_affirmations_code_nr) : « existence du symbole != preuve de la capacite ».
# Les affirmations de NOKIDO_EXISTING n'etaient jamais jugees. Dossier de preuve PRODUIT PAR LE CODE (extrait AST reel,
# lignes, empreinte, sha), jure par le MEME jury que les sources (assaini fail-closed), prompt aux pieges du code.
# 06/12 (critique ChatGPT P1 ; NR test_preuve_code_hors_python_nr) : .py seul -> une membrane Deno citee restait sans
# preuve. Hors Python : resolution textuelle (_resoudre_citation_texte).
_EXT_CODE = r"(?:py|ts|tsx|js|mjs)"
_RE_CITE_CODE = re.compile(r"((?:app|tools|tests|proxy_deno|nokido_agent)/[\w/.-]+\.%s):([A-Za-z_]\w*|\d+)\b"
                           % _EXT_CODE)
_RX_DECL_TEXTE = (r"^\s*(?:export\s+)?(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?"
                  r"(?:function\*?|class|interface|type|enum|const|let|var)\s+%s\b")


def _fin_bloc_texte(lignes: list, s: int) -> int:
    """Index (0-base) de la ligne qui ferme la declaration commencee en s : accolades equilibrees (chaines et
    commentaires // retires) ; sans accolade, l'instruction s'arrete a la ligne qui la termine."""
    prof, vu = 0, False
    for j in range(s, min(len(lignes), s + 2000)):
        # ReDoS (CodeQL py/redos, 19/12) : `\\.` et `.` se recouvraient sur l'antislash -> retour arriere
        # exponentiel sur une ligne JS hostile ; `[^\\]` rend les deux branches disjointes.
        l = re.sub(r"//.*$", "", re.sub(r"(['\"`])(?:\\.|(?!\1)[^\\])*\1", "''", lignes[j]))
        for c in l:
            if c == "{":
                prof, vu = prof + 1, True
            elif c == "}":
                prof -= 1
        if (vu and prof <= 0) or (not vu and (l.rstrip().endswith(";") or j + 1 >= len(lignes)
                                               or not lignes[j + 1].strip())):
            return j
    return s


def _extrait_resolu(lignes: list, s: int, e: int) -> dict:
    import hashlib as _h
    fin = min(e, s + _DOSSIER_LIGNES_MAX - 1)
    texte = "\n".join("%d | %s" % (j, lignes[j - 1]) for j in range(s, fin + 1))
    if e > fin:
        texte += "\n... %d ligne(s) NON montrees" % (e - fin)
    return {"statut": "RESOLU", "debut": s, "fin": e, "texte": texte,
            "empreinte": _h.sha256("\n".join(lignes[s - 1:e]).encode("utf-8")).hexdigest()[:12]}


def _resoudre_citation_texte(racine, chemin: str, cible: str) -> dict:
    """Hors Python (TS/JS) : declaration jusqu'a son accolade fermante ; commentaire seul = INTROUVABLE ; ligne -> la
    plus petite declaration qui la contient, sinon la ligne elle-meme (vide ou commentaire = INTROUVABLE)."""
    try:
        lignes = (Path(racine) / chemin).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return {"statut": "ILLISIBLE", "raison": "%s: %s" % (type(exc).__name__, str(exc)[:80])}
    decls = [(i, _fin_bloc_texte(lignes, i)) for i, l in enumerate(lignes) if re.match(_RX_DECL_TEXTE % r"\w+", l)]
    if cible.isdigit():
        k = int(cible)
        if not 1 <= k <= len(lignes):
            return {"statut": "INTROUVABLE", "raison": "ligne %d au-dela de la fin de %s (%d ligne(s))"
                    % (k, chemin, len(lignes))}
        brut = lignes[k - 1].strip()
        if not brut or brut.startswith(("//", "/*", "*")):
            return {"statut": "INTROUVABLE", "raison": "ligne %d de %s vide ou commentaire" % (k, chemin)}
        cont = [(s, e) for s, e in decls if s <= k - 1 <= e]
        s, e = min(cont, key=lambda x: x[1] - x[0]) if cont else (k - 1, k - 1)
        return _extrait_resolu(lignes, s + 1, e + 1)
    trouves = [i for i, l in enumerate(lignes) if re.match(_RX_DECL_TEXTE % re.escape(cible), l)]
    if not trouves:
        return {"statut": "INTROUVABLE", "raison": "aucune definition %s dans %s" % (cible, chemin)}
    if len(trouves) > 1:
        return {"statut": "AMBIGU", "raison": "%d definitions %s dans %s" % (len(trouves), cible, chemin)}
    return _extrait_resolu(lignes, trouves[0] + 1, _fin_bloc_texte(lignes, trouves[0]) + 1)
_RE_PUCE_QUAL = re.compile(r"^(- |\d+\.\s+)(?:\[([A-Z_]+)\]\s*)?(.*)$")
_PIEGES_RECHERCHE = (
    "Chaque affirmation est une LACUNE ; sa preuve est le MANIFESTE d'une recherche dans le code qui n'a RIEN trouve. "
    "Juge si cette recherche AURAIT trouve le mecanisme s'il existait. SUPPORTED seulement si les motifs visent le "
    "COMPORTEMENT decrit par des termes que le code emploierait (variantes francaises et anglaises, mots-cles "
    "d'implementation) sur un perimetre qui couvre l'endroit ou il vivrait. NOT_SUPPORTED si les motifs sont des "
    "identifiants hypothetiques inventes par le redacteur, une seule langue alors que le code en melange deux, ou un "
    "perimetre trop etroit. ")
_PIEGES_LACUNE = (
    "Chaque affirmation est une LACUNE annoncee (« ceci n'existe pas dans Nokido ») ; ses preuves sont les OCCURRENCES "
    "trouvees par une recherche dans le code. SUPPORTED : aucune occurrence n'implemente ce que la lacune dit absent "
    "(cite les occurrences examinees) ; CONTRADICTED : une occurrence l'implemente ; PARTIALLY_SUPPORTED : en partie. ")


def _puces(corps: str, nom: str) -> list:
    """Puces (« - ») ou items numerotes (« 1. ») de la section `nom` : positions, prefixe, qualification, texte."""
    b = _bornes_section(corps or "", nom)
    if not b:
        return []
    out = []
    for m in re.finditer(r"(?m)^(?:- |\d+\.\s).*$", corps[b[0]:b[1]]):
        ligne = m.group(0).rstrip("\r")
        q = _RE_PUCE_QUAL.match(ligne)
        out.append({"n": len(out) + 1, "debut": b[0] + m.start(), "fin": b[0] + m.start() + len(ligne),
                    "prefixe": q.group(1), "qual": q.group(2) or "", "texte": q.group(3), "ligne": ligne})
    return out


def _resoudre_citation(racine, chemin: str, cible: str) -> dict:
    """`chemin.py:symbole` ou `chemin.py:ligne` -> extrait REEL (AST) : RESOLU, INTROUVABLE, AMBIGU ou ILLISIBLE."""
    import ast as _ast
    import hashlib as _h
    if not chemin.endswith(".py"):
        return _resoudre_citation_texte(racine, chemin, cible)
    try:
        src = (Path(racine) / chemin).read_text(encoding="utf-8", errors="replace")
        arbre = _ast.parse(src)
    except Exception as exc:  # noqa: BLE001 - fichier absent ou non analysable : ILLISIBLE, jamais une absence
        return {"statut": "ILLISIBLE", "raison": "%s: %s" % (type(exc).__name__, str(exc)[:80])}
    defs = (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)
    if cible.isdigit():
        k = int(cible)
        n_lignes = len(src.splitlines())
        noeuds = [n for n in _ast.walk(arbre) if isinstance(n, defs) and n.lineno <= k <= (n.end_lineno or n.lineno)]
        if not noeuds:
            # 05/12 soir (NR test_citation_ligne_niveau_module_nr) : ligne de NIVEAU MODULE (constante, affectation,
            # import) -> l'instruction qui la contient ; avant : INTROUVABLE « aucune definition 2 ».
            noeuds = [n for n in arbre.body if n.lineno <= k <= (n.end_lineno or n.lineno)]
        noeuds = [min(noeuds, key=lambda x: (x.end_lineno or x.lineno) - x.lineno)] if noeuds else []
        if not noeuds:
            return {"statut": "INTROUVABLE", "raison": (
                "ligne %d au-dela de la fin de %s (%d ligne(s))" % (k, chemin, n_lignes) if not 1 <= k <= n_lignes
                else "ligne %d de %s hors de toute instruction (vide ou commentaire)" % (k, chemin))}
    else:
        noeuds = [n for n in _ast.walk(arbre) if (isinstance(n, defs) and n.name == cible) or (
            isinstance(n, (_ast.Assign, _ast.AnnAssign)) and any(
                isinstance(t, _ast.Name) and t.id == cible
                for t in (n.targets if isinstance(n, _ast.Assign) else [n.target])))]
    if not noeuds:
        return {"statut": "INTROUVABLE", "raison": "aucune definition %s dans %s" % (cible, chemin)}
    if len(noeuds) > 1:
        return {"statut": "AMBIGU", "raison": "%d definitions %s dans %s" % (len(noeuds), cible, chemin)}
    n, lignes = noeuds[0], src.splitlines()
    s, e = n.lineno, n.end_lineno or n.lineno
    fin = min(e, s + _DOSSIER_LIGNES_MAX - 1)
    texte = "\n".join("%d | %s" % (j, lignes[j - 1]) for j in range(s, fin + 1))
    if e > fin:
        texte += "\n... %d ligne(s) NON montrees" % (e - fin)
    return {"statut": "RESOLU", "debut": s, "fin": e, "texte": texte,
            "empreinte": _h.sha256("\n".join(lignes[s - 1:e]).encode("utf-8")).hexdigest()[:12]}


def _bornes_section(corps: str, nom: str):
    m = re.search(r"(?mi)^#{1,3}\s*(?:\d+\.\s*)?%s\b.*$" % nom, corps)
    if not m:
        return None
    n = re.search(r"(?m)^#{1,3}\s", corps[m.end():])
    return m.end(), (m.end() + n.start()) if n else len(corps)


def preuves_de_code(corps: str, racine=None, code_head: Optional[str] = None) -> dict:
    """Puces de NOKIDO_EXISTING -> affirmations + preuves C<n> (extrait reel, lignes, empreinte, sha) + manifeste de
    resolution de CHAQUE citation (RESOLU / INTROUVABLE / AMBIGU / ILLISIBLE). Une puce sans citation n'a aucune preuve."""
    racine = Path(racine) if racine is not None else _racine_depot()
    head = code_head or _code_head(racine)
    out = {"affirmations": [], "preuves": {}, "manifeste": [], "code_head": head, "puces": []}
    index: dict = {}
    for p in _puces(corps, "NOKIDO_EXISTING"):
        ids = []
        for chemin, cible in _RE_CITE_CODE.findall(p["ligne"]):
            cle = "%s:%s" % (chemin, cible)
            if cle not in index:
                r = _resoudre_citation(racine, chemin, cible)
                index[cle] = "C%d" % (len(index) + 1)
                out["manifeste"].append({"id": index[cle], "citation": cle, "statut": r["statut"], "code_head": head,
                                         **{k: r[k] for k in ("debut", "fin", "empreinte", "raison") if k in r}})
                if r["statut"] == "RESOLU":
                    out["preuves"][index[cle]] = "%s:%d-%d @%s #%s\n%s" % (
                        chemin, r["debut"], r["fin"], head[:12], r["empreinte"], r["texte"])
            if index[cle] not in ids:
                ids.append(index[cle])
        out["puces"].append(p)
        out["affirmations"].append({"n": p["n"], "affirmation": p["texte"], "ids": ids})
    return out


def _raison_jury_code(jc: dict) -> str:
    """Raison d'un jury du code sans certification : JUGE_INDISPONIBLE si aucun verdict n'est venu d'un modele (le
    secours lexical ne certifie jamais), sinon « aucune affirmation soutenue » -- UNKNOWN n'est pas NO (05/12)."""
    vs = jc.get("verdicts") or []
    if vs and all(v.get("voie") == "deterministe" for v in vs):
        # 05/12 soir (NR test_citation_ligne_niveau_module_nr) : aucune preuve de code resolue -> aucun juge appele ;
        # le dire tel quel, jamais « juge indisponible / secours » (un juge muet et une citation introuvable different).
        nr = [m for m in jc.get("manifeste") or [] if m.get("statut") != "RESOLU"]
        return ("AUCUNE_PREUVE_DE_CODE : %d citation(s) non resolue(s) : %s" % (len(nr), " ; ".join(
            "%s %s %s (%s)" % (m.get("id"), m.get("citation"), m.get("statut"), m.get("raison", "")) for m in nr[:5])
            or "affirmation(s) sans citation"))
    if vs and all(v.get("verdict") == "JURY_INCOMPLET" for v in vs):
        muets = [str(j.get("modele_servi") or j.get("fournisseur")) for j in jc.get("jury_detail") or []
                 if j.get("secours") and not j.get("llm")]
        return ("JURY_INCOMPLET : %d affirmation(s) sans unanimite, jure(s) au seul secours lexical : %s"
                % (len(vs), ", ".join(muets) or "non identifie"))
    if vs and not any(v.get("voie") == "llm" for v in vs):
        return ("JUGE_INDISPONIBLE : jury du code au seul secours lexical (%d affirmation(s)), qui ne certifie jamais"
                % len(vs))
    return "jury du code : aucune affirmation de NOKIDO_EXISTING soutenue par son extrait (%d jugees)" % jc.get(
        "affirmations", len(vs))


def verifier_affirmations_code(corps: str, racine=None, *, juge_fn=None, juges=None, code_head: Optional[str] = None,
                               code_head_candidat: Optional[str] = None, theme: str = "") -> dict:
    """Juge chaque affirmation de NOKIDO_EXISTING sur SES extraits de code. Certifiee : qualification gardee (jamais
    TEST_VERIFIED sans test cite et resolu : redescend en OBSERVED) + ancrage (code: C<n> @sha). Non certifiee, non
    resolue, sans citation ou au seul secours : [UNKNOWN] avec sa raison. Reference sur un autre sha : DITE, le jugement
    porte sur le code PRESENT. Les autres sections sont intactes."""
    import functools as _ft
    d = preuves_de_code(corps, racine=racine, code_head=code_head)
    head = d["code_head"]
    cand = str(code_head_candidat or "").strip().lower()
    bilan = {"corps": corps, "certifiees": 0, "non_soutenues": 0, "hors_sujet": 0, "declarations_seules": 0,
             "affirmations": len(d["affirmations"]),
             "manifeste": d["manifeste"], "code_head": head, "verdicts": [],
             "reference_perimee": bool(cand) and not (head.lower().startswith(cand) or cand.startswith(head.lower()))}
    if not d["affirmations"]:
        return bilan
    # 06/12 (decision owner, NR test_pertinence_theme_ou_reutilisee_nr) : pertinence = theme OU reutilisee par
    # l'experience/decision de la fiche
    reutilise = "\n".join(m.group(2).strip() for m in re.finditer(
        r"(?ms)^##\s*(MINIMAL_EXPERIMENT|DECISION)\s*\n(.*?)(?=^##\s|\Z)", corps))
    pf = _ft.partial(prompt_juge, nature="code", theme=theme, reutilise=reutilise)
    if juge_fn is None and not juges:
        juges = jury_par_defaut()
    mj: dict = {}
    verdicts = (juger_en_jury(d["affirmations"], d["preuves"], juges, prompt_fn=pf, meta=mj) if juges and juge_fn is None
                else juger_par_preuves(d["affirmations"], d["preuves"], juge_fn=juge_fn, prompt_fn=pf, meta=mj))
    bilan["verdicts"] = verdicts
    # 05/12 (NR test_jury_trace_et_recherche_probante_nr) : repromotion colonies a 0/10 sans verdict trace -> illisible
    bilan["jury_detail"] = [{k: str(j.get(k))[:160] if k == "essais" else j.get(k)
                             for k in ("fournisseur", "modele_servi", "modele_source", "effort", "voie", "llm", "secours",
                                       "essais", "prompts")}
                            for j in (mj.get("juges") or [mj])]
    statut = {e["id"]: e for e in d["manifeste"]}
    t = corps
    for p, a, v in sorted(zip(d["puces"], d["affirmations"], verdicts), key=lambda x: -x[0]["debut"]):
        cites = ",".join(a["ids"]) or "-"
        if theme and v["verdict"] == "HORS_SUJET" and not v["certifie"]:  # sans theme : jamais demande -> UNKNOWN
            # 06/12 (choix owner) : soutenu mais sans rapport avec la veille -> RETIRE de la fiche (trace : verdicts)
            fin = p["fin"] + 1 if t[p["fin"]:p["fin"] + 1] == "\n" else p["fin"]
            t = t[:p["debut"]] + t[fin:]
            bilan["hors_sujet"] += 1
            continue
        if v["certifie"] and v["voie"] != "secours":
            qual = p["qual"] or "OBSERVED"
            if qual == "TEST_VERIFIED":
                # 06/12 (NR test_test_verified_recu_nr) : test cite ET recu d'execution vert, sinon OBSERVED
                tests_cites = [statut[i]["citation"].split(":")[0] for i in a["ids"]
                               if statut[i]["citation"].startswith("tests/") and statut[i]["statut"] == "RESOLU"]
                r = _RX_RECU_TEST.search(p["texte"])
                rac = Path(racine) if racine is not None else _racine_depot()
                if not (tests_cites and r and any(recu_test_vert(rac, r.group(1), tc) for tc in tests_cites)):
                    qual = "OBSERVED"
            # 06/12 (critique externe P2, NR test_declaration_ts_cablage_non_prouve_nr) : hors Python, la preuve est
            # une DECLARATION trouvee, pas un cablage -- limite DITE dans l'ancrage et comptee
            cits = [statut[i]["citation"].split(":")[0] for i in a["ids"] if i in statut]
            decl = bool(cits) and not any(c.endswith(".py") for c in cits)
            nouv = "%s[%s] %s (code: %s @%s%s)" % (p["prefixe"], qual, p["texte"], cites, head[:12],
                                                   ", declaration TS/JS : cablage non prouve" if decl else "")
            bilan["certifiees"] += 1
            bilan["declarations_seules"] = bilan.get("declarations_seules", 0) + int(decl)
        else:
            nouv = "%s[UNKNOWN] %s (code: %s -- %s : %s)" % (p["prefixe"], p["texte"], cites, v["verdict"],
                                                             v.get("raison", ""))
            bilan["non_soutenues"] += 1
        t = t[:p["debut"]] + nouv + t[p["fin"]:]
    bilan["corps"] = t
    return bilan


_RE_RECHERCHE = re.compile(r"\(recherche:\s*(.+?)(?:\s+dans\s+([\w/.,\- ]+?))?\s*\)")
_LACUNE_OCC_MAX = 40
_LACUNE_SUFFIXES = (".py", ".ts", ".toml", ".json")


def _rechercher_lacune(racine, motifs: list, perimetre: list) -> dict:
    """Recherche DECLAREE executee par l'organe : occurrences (chemin, ligne, extrait), fichiers parcourus, troncature."""
    rx = [re.compile(m) for m in motifs]  # re.error remonte : motif ILLISIBLE, dit par l'appelant
    occ, fichiers = [], 0
    for per in perimetre:
        base = (Path(racine) / per).resolve()
        if not str(base).startswith(str(Path(racine).resolve())) or not base.exists():
            raise ValueError("perimetre hors depot ou absent : %s" % per)
        for f in sorted(base.rglob("*")):
            if not f.is_file() or f.suffix not in _LACUNE_SUFFIXES:
                continue
            fichiers += 1
            lignes = f.read_text(encoding="utf-8", errors="replace").splitlines()
            for k, l in enumerate(lignes, 1):
                if any(r.search(l) for r in rx):
                    occ.append((f.relative_to(Path(racine).resolve()).as_posix(), k, lignes))
    return {"occurrences": occ, "fichiers": fichiers}


# 06/12 (rejeu v22 job_1a3eb4351230, NR test_consigne_sans_terme_recherchable) : l'exemple de la consigne portait de
# VRAIS termes du theme de la veille -- la recherche trouvait la consigne elle-meme et GARDAIT la lacune (et ce
# commentaire ne les recite pas : il serait lu a son tour).
# L'exemple n'a plus que des identifiants de gabarit, ecartes ici de toute recherche.
_MOTIFS_GABARIT = frozenset(("motif", "motifs", "m1", "m2", "m3", "mot", "mots", "terme", "termes", "pattern",
                             "symbole", "identifiant", "x", "...", "ident_1", "ident_2", "ident_3", "<termes>"))


def verifier_lacunes(corps: str, racine=None, *, juge_fn=None, juges=None, code_head: Optional[str] = None) -> dict:
    """05/12 (owner, plan colle ; NR test_lacunes_manifeste_recherche_nr) : une lacune ne se prouve pas par un silence.
    Recherche DECLAREE `(recherche: m1; m2 dans app/,tools/)` executee ici, manifeste garde ; 0 occurrence = « non
    trouve dans <perimetre> @sha », jamais « inexistant » ; occurrences = jugees (seul SUPPORTED garde la lacune) ;
    sans recherche, motif illisible, tronquee, contredite ou juge muet : UNKNOWN."""
    import functools as _ft
    racine = Path(racine) if racine is not None else _racine_depot()
    head = code_head or _code_head(racine)
    puces = _puces(corps, "GAPS")
    bilan = {"corps": corps, "lacunes": len(puces), "gardees": 0, "unknown": 0, "manifeste": [], "code_head": head}
    decisions: dict = {}
    a_juger, preuves = [], {}
    a_juger_r, preuves_r = [], {}
    for p in puces:
        m = _RE_RECHERCHE.search(p["ligne"].replace("`", ""))  # backquotes markdown (1er candidat reel, AGY 05/12)
        if not m:
            decisions[p["n"]] = (False, "lacune non instrumentee : aucune recherche declaree")
            continue
        motifs = [x.strip() for x in m.group(1).split(";") if x.strip()]
        # 06/12 (rejeu v22, NR test_lacune_motif_gabarit_nr) : l'EXEMPLE de la consigne recopie (« motif ») balayait
        # 4 182 occurrences ; un gabarit n'est pas une recherche declaree, aucun balayage
        if motifs and all(x.lower() in _MOTIFS_GABARIT for x in motifs):
            decisions[p["n"]] = (False, "lacune non instrumentee : motif de gabarit recopie de la consigne (%s)"
                                 % "; ".join(motifs))
            continue
        perim = [x.strip() for x in (m.group(2) or "app/,tools/").split(",") if x.strip()]
        ent = {"n": p["n"], "motifs": motifs, "perimetre": perim, "code_head": head,
               "methode": "re ligne a ligne, fichiers %s" % ",".join(_LACUNE_SUFFIXES)}
        bilan["manifeste"].append(ent)
        try:
            r = _rechercher_lacune(racine, motifs, perim)
        except (re.error, ValueError, OSError) as exc:
            ent.update(occurrences=None, tronque=None, fichiers_parcourus=None, erreur=str(exc)[:120])
            decisions[p["n"]] = (False, "recherche ILLISIBLE (%s: %s)" % (type(exc).__name__, str(exc)[:80]))
            continue
        n_occ = len(r["occurrences"])
        ent.update(occurrences=n_occ, tronque=n_occ > _LACUNE_OCC_MAX, fichiers_parcourus=r["fichiers"])
        lieu = "%s @%s : %d fichier(s), motifs %s" % (",".join(perim), head[:12], r["fichiers"], "; ".join(motifs))
        if n_occ > _LACUNE_OCC_MAX:
            decisions[p["n"]] = (False, "recherche tronquee (%d occurrences > %d dans %s)" % (n_occ, _LACUNE_OCC_MAX,
                                                                                             lieu))
            continue
        if not n_occ:  # 05/12 : 0 occurrence ne prouve que l'absence des MOTIFS -> pertinence jugee
            rid = "R%d" % (len(preuves_r) + 1)
            preuves_r[rid] = "RECHERCHE SANS OCCURRENCE @%s | LACUNE : %s | motifs : %s | perimetre : %s | %d fichier(s)" \
                             % (head[:12], p["texte"], "; ".join(motifs), ",".join(perim), r["fichiers"])
            a_juger_r.append({"n": p["n"], "affirmation": p["texte"], "ids": [rid], "_lieu": lieu})
            continue
        ids = []
        for chemin, k, lignes in r["occurrences"]:
            gid = "G%d" % (len(preuves) + 1)
            ctx = "\n".join("%d | %s" % (j, lignes[j - 1]) for j in range(max(1, k - 2), min(len(lignes), k + 2) + 1))
            preuves[gid] = "%s:%d @%s\n%s" % (chemin, k, head[:12], ctx)
            ids.append(gid)
        a_juger.append({"n": p["n"], "affirmation": p["texte"], "ids": ids, "_lieu": lieu, "_occ": n_occ})
    if a_juger:
        pf = _ft.partial(prompt_juge, nature="lacune")
        if juge_fn is None and not juges:
            juges = jury_par_defaut()
        vs = (juger_en_jury(a_juger, preuves, juges, prompt_fn=pf) if juges and juge_fn is None
              else juger_par_preuves(a_juger, preuves, juge_fn=juge_fn, prompt_fn=pf))
        for a, v in zip(a_juger, vs):
            if v["voie"] == "llm" and v["verdict"] == "SUPPORTED" and v["certifie"]:
                decisions[a["n"]] = (True, "%d occurrence(s) jugee(s) non contradictoires dans %s" % (a["_occ"],
                                                                                                    a["_lieu"]))
            else:
                mot = "contredite" if v["verdict"] in ("CONTRADICTED", "PARTIALLY_SUPPORTED") else "non jugee"
                decisions[a["n"]] = (False, "lacune %s (%s : %s)" % (mot, v["verdict"], v.get("raison", "")))
    if a_juger_r:
        pr = _ft.partial(prompt_juge, nature="recherche")
        if juge_fn is None and not juges:
            juges = jury_par_defaut()
        vs = (juger_en_jury(a_juger_r, preuves_r, juges, prompt_fn=pr) if juges and juge_fn is None
              else juger_par_preuves(a_juger_r, preuves_r, juge_fn=juge_fn, prompt_fn=pr))
        for a, v in zip(a_juger_r, vs):
            if v["voie"] == "llm" and v["verdict"] == "SUPPORTED" and v["certifie"]:
                decisions[a["n"]] = (True, "non trouve dans %s ; recherche jugee probante" % a["_lieu"])
            else:
                mot = "non jugee" if v["voie"] == "secours" else "non probante"
                decisions[a["n"]] = (False, "recherche %s : 0 occurrence ne prouve que l'absence des motifs (%s : %s)"
                                     % (mot, v["verdict"], v.get("raison", "")))
    t = corps
    for p in sorted(puces, key=lambda x: -x["debut"]):
        garde, raison = decisions[p["n"]]
        if garde:
            nouv = "%s%s%s (%s)" % (p["prefixe"], "[%s] " % p["qual"] if p["qual"] else "", p["texte"], raison)
            bilan["gardees"] += 1
        else:
            nouv = "%s[UNKNOWN] %s -- %s" % (p["prefixe"], p["texte"], raison)
            bilan["unknown"] += 1
        t = t[:p["debut"]] + nouv + t[p["fin"]:]
    bilan["corps"] = t
    return bilan


def _juge_llm_defaut(prompt: str, meta: Optional[dict] = None, modele: Optional[str] = None, **_k) -> str:
    """Un juge LOCAL (`modele`, sinon le 1er de modeles_jury()) ; le jury en compose plusieurs (jury_par_defaut).
    Cloud seulement si NOKIDO_JUGE_CLOUD=1, alors caviarde fail-closed comme le redacteur."""
    modele = (modele or modeles_jury()[0]).strip()
    try:
        delai = int(os.environ.get("NOKIDO_JUGE_TIMEOUT") or 240)
    except ValueError:
        delai = 240
    # recette 04/12 (job_1c267492b722) : sans reflexion, gemma4 juge 9/9 en 49 s ; avec, sa pensee mange le budget
    penser = os.environ.get("NOKIDO_JUGE_PENSER") == "1"
    return _llm_digest_souverain(prompt, timeout=delai, use_cloud_fallback=os.environ.get("NOKIDO_JUGE_CLOUD") == "1",
                                 num_predict=_NUM_PREDICT_JUGE, meta=meta, modele=modele, penser=penser)


def _fenetre_pour(prompt: str, num_predict: int) -> int:
    """Fenetre Ollama (num_ctx) qui CONTIENT le prompt (~3 car. par jeton) et la reponse, par paliers (changer de
    palier recharge le modele) ; plafond NOKIDO_DIGEST_NUM_CTX_MAX (16384 par defaut)."""
    besoin = len(prompt or "") // 3 + int(num_predict) + 256
    try:
        plafond = int(os.environ.get("NOKIDO_DIGEST_NUM_CTX_MAX") or 16384)
    except ValueError:
        plafond = 16384
    return next((f for f in _FENETRES if besoin <= f <= plafond), plafond)


def _code_head(racine) -> str:
    """Tete git du code analyse (manifeste de rejeu) ; ILLISIBLE si git ne repond pas."""
    import subprocess as _sp
    try:
        r = _sp.run(["git", "-c", "safe.directory=*", "-C", str(racine), "rev-parse", "--short=12", "HEAD"],
                    capture_output=True, text=True, errors="replace", timeout=10)
    except (OSError, _sp.SubprocessError):  # muet-ok : ILLISIBLE est ecrit dans le manifeste
        return "ILLISIBLE"
    h = (r.stdout or "").strip()
    return h if r.returncode == 0 and re.fullmatch(r"[0-9a-f]{7,40}", h) else "ILLISIBLE"


def _independance_juge(meta_red: dict, meta_juge: dict) -> str:
    """Juge independant du redacteur = familles de modeles DIFFERENTES (forge_swarm_evidence.famille_modele) ;
    Reliable Deep Research avoue juger avec le meme alias que celui qui redige."""
    a, b = (meta_red or {}).get("modele_servi"), (meta_juge or {}).get("modele_servi")
    if not a or not b:
        return "ILLISIBLE"
    try:
        from nokido_agent.app.forge_swarm_evidence import famille_modele
    except ImportError:  # lance hors paquet
        from app.forge_swarm_evidence import famille_modele
    juges = [j for j in str(b).split("+") if j]
    autres = sum(1 for j in juges if famille_modele(j) != famille_modele(a))
    if len(juges) == 1:
        return "oui" if autres else "non"
    # jury : l'unanimite exigee fait qu'un seul juge d'une autre famille suffit a ce qu'aucune certification ne
    # repose sur la seule famille du redacteur
    return "%s (%d/%d)" % ("oui" if autres else "non", autres, len(juges))


_DOSSIER_CODE_DEFAUT = 6000
_DOSSIER_LIGNES_MAX = 40
_RE_REF_CODE = re.compile(r"`?([\w./\\-]+\.py):(\d+)`?")


def _dossier_code(contexte, racine=None, budget: Optional[int] = None) -> str:
    """P0 geste 4 (NR test_dossier_code_reel_nr) : references `fichier:ligne` du contexte du vivant -> CORPS reel des
    definitions (ast, lineno..end_lineno), lignes numerotees, borne ; ce que la borne tait est DIT, une reference
    illisible aussi. Aucun extracteur reutilisable (le hub lit par NOM, sans numeros). Vers le cloud, ce dossier ne
    passe que par le repli caviarde fail-closed de _llm_digest_souverain (67e20b7ab)."""
    import ast as _ast
    racine = Path(racine) if racine is not None else _racine_depot()
    b = int(budget if budget is not None else (os.environ.get("NOKIDO_DOSSIER_CODE_CHARS") or _DOSSIER_CODE_DEFAUT))
    out = "CODE REEL DES ORGANES (corps des definitions citees, lignes numerotees) :\n"
    vus, tus = set(), []
    for ref in contexte or []:
        m = _RE_REF_CODE.search(str(ref))
        if not m or (m.group(1), m.group(2)) in vus:
            continue
        vus.add((m.group(1), m.group(2)))
        chemin, ligne = m.group(1).replace("\\", "/"), int(m.group(2))
        try:
            src = (racine / chemin).read_text(encoding="utf-8", errors="replace")
            noeuds = [n for n in _ast.walk(_ast.parse(src))
                      if isinstance(n, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef))
                      and n.lineno <= ligne <= getattr(n, "end_lineno", n.lineno)]
            if not noeuds:
                raise LookupError("aucune definition a la ligne %d" % ligne)
            n = min(noeuds, key=lambda x: getattr(x, "end_lineno", x.lineno) - x.lineno)
            lignes = src.splitlines()
            s, e = n.lineno, getattr(n, "end_lineno", n.lineno)
            fin = min(e, s + _DOSSIER_LIGNES_MAX - 1)
            corps = "\n".join(f"{k} | {lignes[k - 1]}" for k in range(s, fin + 1))
            reste = f"\n... {e - fin} ligne(s) NON montrees" if e > fin else ""
            bloc = f"### {chemin}:{s}-{e}\n```python\n{corps}{reste}\n```\n"
        except Exception as exc:  # noqa: BLE001 - reference illisible : DITE au modele, jamais une absence muette
            bloc = f"- {chemin}:{ligne} ILLISIBLE ({type(exc).__name__}: {str(exc)[:80]})\n"
        if len(out) + len(bloc) > b:
            tus.append(bloc)
            continue
        out += bloc
    if tus:
        out += f"> {len(tus)} definition(s), {sum(len(x) for x in tus)} car. NON montres (budget {b})\n"
    return out if (vus or tus) else ""


def _matiere_brouillon(texte: str) -> str:
    """Ce que le modele doit DIGERER : la seule section PATTERNS (extraits + synthese), sans les gabarits du brouillon
    (« À VÉRIFIER », « BROUILLON — NON VALIDÉ », DECISION EN ATTENTE) qu'il recopiait (NR 01/12, INCOMPLET « marqueur
    de brouillon non etabli » des qu'Ollama a tenu la generation)."""
    mm = re.search(r"(?ms)^## 0\. MATIERE[^\n]*$(.*?)(?=^## 1\.|\Z)", texte or "")
    matiere = ("## MATIERE (fragments de la veille)\n" + mm.group(1).strip() + "\n\n") if mm else ""
    m = re.search(r"(?ms)^## 1\. PATTERNS\s*$(.*?)(?=^## 2\.|\Z)", texte or "")
    corps = m.group(1) if m else ("" if mm else (texte or ""))
    lignes = [l for l in corps.splitlines() if not re.search(r"(?i)[àa] v[ée]rifier|non valid[ée]", l)]
    return matiere + "## PATTERNS (extraits du brouillon)\n" + "\n".join(lignes).strip()


# 06/12 (decision owner « Extraction etagee, bornee » ; mesure job_50bfcab833e1 : mediane 171 fragments, 16/20 veilles
# au-dela des ~63 vus par la redaction, max 3 524 ; NR test_extraction_etagee_gros_corpus_nr) : une matiere plus grande
# que le cap du prompt est lue PAR LOTS ; chaque lot -> extracteur gratuit (affirmations E<n> de SON lot) ; la
# redaction palier L travaille sur les extraits ; au plus _LOTS_MAX_ETAGE lots, le reste est compte et DIT.
_LOTS_MAX_ETAGE = 8
_RE_LIGNE_EXTRAITE = re.compile(r"^- \[(DECLARED|OBSERVED|TEST_VERIFIED|UNKNOWN)\] \S.*\(preuve: (E\d+(?:, E\d+)*)\)$")


def extraction_etagee(matiere: str, *, theme: str, extracteur_fn, cap: Optional[int] = None,
                      lots_max: int = _LOTS_MAX_ETAGE, timeout: int = 300) -> tuple:
    """matiere numerotee [E<n> ...] -> (matiere d'extraits, bilan). Lots de fragments ENTIERS <= cap ; une affirmation
    qui cite un E<n> hors de son lot est jetee. Aucune extraction utile : la matiere d'origine revient (repli DIT)."""
    cap = int(cap or _budget_matiere_veille())
    debut = re.search(r"^\[E\d+ ", matiere or "", re.M)
    if not debut:
        return matiere, {"repli": "matiere sans fragments numerotes"}
    corps = matiere[debut.start():]
    fin = re.search(r"\n(?=## )", corps)
    queue = corps[fin.start():].strip() if fin else ""
    corps = corps[:fin.start()] if fin else corps
    frags = re.split(r"\n(?=\[E\d+ )", corps)
    lots, cur, n = [], [], 0
    for f in frags:
        if cur and n + len(f) + 1 > cap:
            lots.append(cur)
            cur, n = [], 0
        cur.append(f)
        n += len(f) + 1
    if cur:
        lots.append(cur)
    lus = lots[:max(1, int(lots_max))]
    consigne = ("Extrais de ces fragments de veille sur « %s » les affirmations techniques utiles (mecanismes, mesures, "
                "versions, API, limites, chiffres). Une ligne par affirmation, format EXACT : "
                "`- [DECLARED] affirmation (preuve: E3)` ou `(preuve: E3, E5)` ; ne cite QUE les identifiants E<n> "
                "presents ci-dessous ; au plus 25 lignes ; rien d'autre.\n\n" % (theme or "")[:120])
    lignes, vides, erreurs = [], 0, []
    for lot in lus:
        texte_lot = "\n".join(lot)
        ids = set(re.findall(r"^\[(E\d+) ", texte_lot, re.M))
        try:
            rep = str(extracteur_fn(consigne + texte_lot, timeout=timeout, num_predict=_NUM_PREDICT_FICHE) or "")
        except Exception as exc:  # noqa: BLE001 - un lot qui echoue est DIT, les autres passent
            erreurs.append("%s: %s" % (type(exc).__name__, str(exc)[:120]))
            continue
        garde = []
        for l in normaliser_lignes_preuve(rep).splitlines():
            m = _RE_LIGNE_EXTRAITE.match(l.strip())
            if m and set(m.group(2).split(", ")) <= ids:
                garde.append(l.strip())
        vides += 0 if garde else 1
        lignes.extend(garde)
    n_lus = sum(len(l) for l in lus)
    bilan = {"lots": len(lots), "lots_lus": len(lus), "fragments": len(frags), "fragments_lus": n_lus,
             "fragments_non_lus": len(frags) - n_lus, "affirmations": len(lignes), "lots_vides": vides,
             "erreurs": erreurs, "repli": None}
    if not lignes:
        bilan["repli"] = "aucune affirmation extraite (%d lot(s), %d erreur(s)) : matiere d'origine" % (
            len(lus), len(erreurs))
        return matiere, bilan
    entete = ("## MATIERE (extraction etagee : %d lot(s) lus sur %d, %d fragments lus sur %d, %d NON lus au-dela de "
              "%d lots ; %d affirmation(s) extraites, chacune cite ses preuves E<n> du brouillon)"
              % (len(lus), len(lots), n_lus, len(frags), len(frags) - n_lus, len(lus), len(lignes)))
    return entete + "\n" + "\n".join(lignes) + ("\n\n" + queue[:4000] if queue else ""), bilan


def _extracteur_gratuit_defaut(prompt, **k):
    """Extracteur de l'etage : grands modeles GRATUITS (jamais un petit local, owner 05/12)."""
    return _llm_grand_modele(prompt, fournisseurs=_GRANDS_REDACTION, timeout=int(k.get("timeout") or 300),
                             num_predict=int(k.get("num_predict") or _NUM_PREDICT_FICHE), meta=k.get("meta"))


def candidat_depuis_brouillon(brouillon, *, racine=None, llm_fn=None, fiche: Optional[str] = None,
                              timeout: int = 180, contexte_fn=None, juge_fn=None, decomposer_fn=None,
                              couverture_juges: Optional[list] = None, extracteur_fn=None) -> dict:
    """Voie 1 AUTONOME (doctrine option 3) : brouillon -> CANDIDAT en zone candidats, par le LLM local souverain.

    Le candidat porte le brouillon IDENTIFIE (chemin + sha12) et la provenance de l'organe ; rien n'est publie ici :
    la promotion reste a `promouvoir_candidat`. Incapacite du modele (muet, hors format, controles non tenus) =
    INCOMPLET, aucun fichier ecrit, jamais une fausse fiche. Statuts : CANDIDAT, INCOMPLET."""
    racine = Path(racine) if racine is not None else _racine_depot()
    br = Path(brouillon)
    if not br.is_file():
        return {"statut": "INCOMPLET", "raison": f"brouillon introuvable : {br}"}
    try:
        rel = br.resolve().relative_to(racine.resolve()).as_posix()
    except ValueError:
        return {"statut": "INCOMPLET", "raison": f"brouillon hors depot : {br}"}
    texte = br.read_text(encoding="utf-8", errors="replace")
    sha = empreinte_brouillon(br)
    refs = re.findall(r"\bwj_[0-9a-f]{6,}\b", texte)
    job_id = refs[0] if refs else None
    titre = next((l.lstrip("# ").strip() for l in texte.splitlines() if l.startswith("#")), br.stem)
    titre = re.sub(r"(?i)^brouillon\s+pipeline\s+b\s*[—-]\s*", "", titre)
    nom = fiche or f"fiche_{_slug_veille(titre, 50)}_{datetime.now().strftime('%Y-%m-%d')}.md"
    contexte = (contexte_fn or _contexte_du_vivant)(titre)
    if contexte:
        bloc_vivant = ("CONTEXTE DU VIVANT (fourni par l'organe ; ce sont les SEULES citations fichier:ligne autorisees "
                       "dans NOKIDO_EXISTING, recopie-les exactement) :\n" + "\n".join(f"- {c}" for c in contexte) + "\n\n")
    else:
        bloc_vivant = (f"CONTEXTE DU VIVANT : aucun emplacement trouve dans le code pour « {titre[:80]} » ; "
                       "n'invente aucun fichier.\n\n")
    dossier = _dossier_code(contexte or [], racine=racine)  # P0 geste 4 : le CODE reel, pas des noms
    if dossier:
        bloc_vivant += dossier + "\n"
    matiere = _matiere_brouillon(texte)
    etage: dict = {}
    _ext = extracteur_fn or (None if juge_fn else _extracteur_gratuit_defaut)  # juge injecte = test : pas d'appel reel
    if _ext is not None and len(matiere) > _CAP_BROUILLON_PROMPT:
        matiere, etage = extraction_etagee(matiere, theme=titre, extracteur_fn=_ext)
    extrait = matiere[:_CAP_BROUILLON_PROMPT]
    coupe = len(matiere) - len(extrait)
    if coupe > 0:
        logging.getLogger(__name__).info("voie1 %s : %d car. -> cap %d, %d car. NON vus par le modele",
                                         rel, len(texte), _CAP_BROUILLON_PROMPT, coupe)
    prompt = (
        "Transforme ce brouillon de veille en fiche Pipeline B. Sections obligatoires, dans l'ordre, chacune ouverte "
        "par ce titre markdown EXACT sur sa propre ligne : "
        + ", ".join(f"`## {s}`" for s in SECTIONS_PIPELINE_B) + ". CONCISION : ne recopie pas les extraits du "
        "brouillon ; PATTERNS = 3 a 6 puces de motifs reformules ; au plus 6 puces par section ; les 7 sections "
        # 06/12 (NR test_consigne_analyse_coherente_nr) : l'exemple donnait `[OBSERVED] ... (source: wj_...)` (le trou
        # Letta, refuse par le jury) et rien ne cadrait GAPS ni A_ECARTER (refus (4) en serie) -- consigne alignee.
        "doivent toutes figurer, NR et DECISION comprises. PREUVES : la MATIERE numerote ses fragments [E1 ...], "
        "[E2 ...] ; chaque puce d'EVIDENCE tiree de la veille est DECLARED et cite ses preuves par identifiant, "
        "`- [DECLARED] affirmation (preuve: E3)` ou `(preuve: E3, E5)` ; `(preuve: E3)` termine la ligne, rien "
        "apres (un juge confronte chaque affirmation a ses seules preuves citees : les memes mots dans un autre "
        "sens sont rejetes) ; une source externe est DECLARED, jamais OBSERVED, et la veille entiere n'est jamais "
        "une source ; une affirmation sur le code Nokido : `- [OBSERVED] affirmation (source: chemin/fichier.py:"
        "ligne)`, recopiee du CONTEXTE DU VIVANT. GAPS liste ce qui manque a Nokido au regard de la veille (jamais "
        "les lacunes de la source elle-meme), une puce `- [UNKNOWN] lacune (recherche: <termes> dans app/,tools/)` "
        "par manque, avec la recherche qui ne l'a pas trouve : <termes> = 1 a 3 identifiants techniques PRECIS "
        "separes par `;` (noms de fonction, de classe ou d'outil propres au manque ; forme par ex. `ident_1; ident_2`, "
        "a REMPLACER par les vrais noms), jamais un mot generique ni le mot « motif ». Si la veille n'apporte rien "
        "d'actionnable a Nokido, "
        "dis-le : DECISION `valeur: A_ECARTER` et la mention NO_ACTIONABLE_DELTA, sans inventer d'amelioration ; "
        "valeur A_ECARTER exclut toute lacune, GAPS porte alors la seule puce `- [UNKNOWN] neant` ; un manque reel "
        "de Nokido appelle NOUVEAU, LACUNE_COMBLEE ou EXPERIENCE. "
        "DECISION porte `valeur: NOUVEAU|LACUNE_COMBLEE|EXPERIENCE|A_ECARTER`. FORMAT EXACT, exemple de ligne "
        "EVIDENCE : `- [DECLARED] <affirmation tiree d'un fragment> (preuve: E1)` "
        "(une AFFIRMATION entre la qualification et la preuve, jamais une qualification seule) ; exemple de ligne "
        "DECISION : `valeur: NOUVEAU`. N'invente aucune source ni aucun "
        f"chemin : en cas de doute, UNKNOWN. Cite {job_id or 'la veille'}. Aucun marqueur « a verifier ».\n\n"
        f"{bloc_vivant}"
        f"BROUILLON ({rel}, sha {sha}{', tronque de %d car.' % coupe if coupe else ''}) :\n{extrait}"
    )
    fn = llm_fn or _llm_digest_souverain
    meta_red: dict = {}  # provenance RENDUE par la voie (modele servi, voie, fournisseur) -> manifeste
    kw_meta = {"meta": meta_red} if _accepte_kw(fn, "meta") else {}
    try:
        corps = fn(prompt, timeout=timeout, use_cloud_fallback=False, num_predict=_NUM_PREDICT_FICHE, **kw_meta)
    except Exception as exc:  # noqa: BLE001 - modele indisponible = INCOMPLET, jamais une fiche inventee
        return {"statut": "INCOMPLET", "raison": f"modele local indisponible ({type(exc).__name__}: {exc})"}
    corps = str(corps or "").strip()
    if not corps:
        return {"statut": "INCOMPLET", "raison": "modele local muet"}
    sortie_brute = corps

    # 06/12 (owner « corriger durablement l'ingestion de veille » ; NR test_candidat_rejete_garde_sa_sortie_nr) : un
    # refus jetait la sortie du grand modele -- chaque INCOMPLET exigeait un job de reproduction (v22, canari,
    # Obsidian x2). La sortie BRUTE et la raison restent en `candidats/.rejets/` : trace, jamais un candidat.
    def _rejet(raison: str) -> dict:
        res = {"statut": "INCOMPLET", "raison": raison}
        try:
            d = racine / "docs" / "veilles" / ZONE_CANDIDATS / ".rejets"
            d.mkdir(parents=True, exist_ok=True)
            f = d / ("%s__%s.md" % (br.stem, datetime.now().strftime("%Y%m%dT%H%M%S")))
            f.write_text("---\nbrouillon: %s\nbrouillon_sha12: %s\nraison: %s\nmodele: %s\nvoie: %s\n---\n%s\n" % (
                rel, sha, str(raison).replace("\n", " ")[:2000], meta_red.get("modele_servi") or "ILLISIBLE",
                meta_red.get("voie") or "ILLISIBLE", sortie_brute), encoding="utf-8")
            res["rejet"] = str(f)
        except OSError as e:  # trace impossible : le refus reste DIT, la cause aussi
            res["rejet_illisible"] = "%s: %s" % (type(e).__name__, e)
        return res
    # 05/12 P0 point 6 (recette reelle job_a6dcd230446f) : le redacteur a omis l'identifiant de veille -> INCOMPLET
    # avant tout jugement. L'organe connait la veille EXACTEMENT (brouillon identifie) : il pose la reference et le
    # DIT au manifeste ; une AUTRE veille citee a la place reste un echec. NR test_ref_veille_posee_par_organe_nr.
    ref_veille = "citee_par_le_modele" if job_id else "sans_job_id"
    if job_id and job_id not in corps:
        autres = sorted(set(re.findall(r"\bwj_[0-9a-f]{6,}\b", corps)) - {job_id})
        if autres:
            return _rejet("forme : la fiche cite une autre veille (%s) que %s" % (", ".join(autres[:3]), job_id))
        corps += f"\n\n> Veille : `{job_id}` (reference posee par l'organe : le modele ne l'a pas citee)\n"
        ref_veille = "posee_par_organe"
    ok_f, raison_f = valider_contenu_fiche_pipeline_b(corps, job_id=job_id, exiger_ref_veille=True)
    if not ok_f:
        return _rejet(f"forme : {raison_f}")
    # 04/12 revue owner n°4 (NR test_juge_preuves_adversarial_nr) : un brouillon qui porte ses preuves E<n> exige des
    # affirmations CITEES par identifiant et CERTIFIEES par le JUGE (LLM sur les seules preuves liees, sortie
    # assainie) ; le secours lexical ne certifie jamais : juge muet = JUGE_INDISPONIBLE dit, jamais un candidat.
    preuves = preuves_de_matiere(texte)
    bilan_preuves = "sans_matiere_numerotee"
    meta_juge: dict = {}
    certifiees: list = []
    if preuves:
        v = verifier_preuves_citees(corps, preuves, juge_fn=juge_fn,
                                    juges=None if juge_fn else jury_par_defaut(), meta_juge=meta_juge,
                                    reparer_fn=None if juge_fn else _reparateur_defaut)
        if not v["verdicts"]:
            return _rejet("aucune affirmation citee par identifiant de preuve (E<n>)")
        if not v["certifiees"]:
            if v["secours"] and not any(x["voie"] == "llm" for x in v["verdicts"]):
                return _rejet("JUGE_INDISPONIBLE : juge semantique muet, en panne ou illisible ; %d affirmation(s) au "
                              "seul secours lexical, qui ne certifie jamais" % v["secours"])
            return _rejet("aucune affirmation soutenue par ses preuves (%d jugees : %s)"
                          % (len(v["verdicts"]), "; ".join(x["raison"] for x in v["verdicts"][:3])))
        corps = v["corps"]
        certifiees = v.get("certifiees_txt") or []
        rep = v.get("reparation") or {}
        bilan_preuves = ("%d/%d certifiees par le juge, %d secours, %d non soutenues, %d requalifiees DECLARED, "
                         "reparation %d/%d" % (v["certifiees"], len(v["verdicts"]), v["secours"], v["non_soutenues"],
                                               v["requalifiees"], rep.get("reparees", 0), rep.get("tentees", 0)))
    manques = _controles_promotion(corps, racine)
    if manques:
        return _rejet(" ; ".join(manques))
    # 05/12 P0 point 5 lot C : couverture DITE, non bloquante (choix owner) ; juge injecte sans couverture = tests
    if not preuves:
        couv = {"ligne": "non evaluee (sans matiere numerotee)", "section": ""}
    elif juge_fn is not None and decomposer_fn is None and couverture_juges is None:
        couv = {"ligne": "non evaluee (juge injecte)", "section": ""}
    else:
        couv = couverture_de_veille(titre, certifiees, decomposer_fn or _decomposeur_defaut,
                                    couverture_juges if couverture_juges is not None else jury_couverture_par_defaut())
    if couv["section"]:
        corps = corps.rstrip() + "\n\n" + couv["section"]
    import hashlib as _hl

    def _lu(m: dict, cle: str) -> str:
        val = m.get(cle)
        return str(val) if val not in (None, "") else "ILLISIBLE"
    entete = "\n".join([
        "---", f"brouillon: {rel}", f"brouillon_sha12: {sha}",
        # 04/12 revue owner n°4 : provenance LUE dans la reponse de la voie, jamais « local_souverain » en dur (un
        # repli cloud s'y declarait local) ; ILLISIBLE quand la voie ne la rend pas.
        f"modele: {_lu(meta_red, 'modele_servi')}", f"modele_demande: {_lu(meta_red, 'modele_demande')}",
        f"voie: {_lu(meta_red, 'voie')}", f"fournisseur: {_lu(meta_red, 'fournisseur')}",
        f"prompt_tokens: {_lu(meta_red, 'prompt_tokens')}", f"num_ctx: {_lu(meta_red, 'num_ctx')}",
        f"sortie_tronquee: {_lu(meta_red, 'tronque')}",
        f"provenance: {SURFACE_ORGANE_VEILLE} voie1", f"fiche: {nom}", f"job_id: {job_id or ''}",
        f"ref_veille: {ref_veille}",
        # manifeste de rejeu (Reliable Deep Research) : extracteur, prompt, code montre, juge, preuves jugees
        "extracteur: section_matiere_v2",
        "etage: %s" % (json.dumps(etage, ensure_ascii=False, default=str) if etage else "non (matiere sous le cap)"),
        f"prompt_sha12: {_hl.sha256(prompt.encode('utf-8', 'replace')).hexdigest()[:12]}",
        f"dossier_sha12: {_hl.sha256(bloc_vivant.encode('utf-8', 'replace')).hexdigest()[:12]}",
        f"code_head: {_code_head(racine)}",
        f"juge_modele: {_lu(meta_juge, 'modele_servi')}", f"juge_voie: {_lu(meta_juge, 'voie')}",
        f"juge_independant: {_independance_juge(meta_red, meta_juge)}",
        f"preuves: {bilan_preuves}", f"couverture: {couv['ligne']}", "---",
    ])
    cible = racine / "docs" / "veilles" / ZONE_CANDIDATS / f"{br.stem}__organe.md"
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_text(entete + "\n" + corps + "\n", encoding="utf-8")
    return {"statut": "CANDIDAT", "candidat": str(cible), "fiche": nom, "brouillon_sha12": sha}


def verifier_gate_digestion(tool_name: str, args: Optional[dict], agent: str = "INCONNU",
                            *, docs_dir: Optional[Path] = None) -> tuple[bool, str]:
    """Gate BLOQUANT cote hub pour TOUTES les surfaces (Claude, AGY, OpenCode, Mistral, Mammouth, headless).

    Fonction PURE (sauf validation optionnelle de fiche existante). Un seul coeur de decision
    appele par `forge_hub_gate`, `create_job`, `nokido_hub.watch_create_api` et `forge_tool_gate`.
    Retourne `(True, detail)` si autorise, `(False, motif_avec_chemin_organe)` si refuse.
    """
    court = str(tool_name or "").rsplit("__", 1)[-1].lower().strip()
    surface = str(agent or "").strip() or "INCONNU"
    entree = args if isinstance(args, dict) else {}
    action = str(entree.get("action") or "").lower().strip()

    # 1. Surface non repertoriee sur creation / pilotage de veille -> ingere_non_digere
    if court in ("watch", "watch_create", "create_job"):
        if not surface_est_valide(surface):
            return (
                False,
                f"ingere_non_digere: surface non repertoriee ({surface!r}) refusee pour {court}. "
                f"{_GUIDANCE_ORGANE_DIGESTION}",
            )
        theme_txt = " ".join(str(entree.get(k) or "") for k in ("theme", "idea_id", "description"))
        if str(entree.get("idea_id") or "").strip().upper() in ARRIERE_THEMES_NE_PAS_REFAIRE or (
            _RX_T10_REFAIRE.search(theme_txt) and not _RX_T10_EXCLUSION_MENTION.search(theme_txt)
        ):
            return (
                False,
                f"GATE_DIGESTION_REFUSE (surface={surface}): theme T10 (CI/CD) deja digere "
                f"(fiche_v10..v14, ne pas refaire). {_GUIDANCE_ORGANE_DIGESTION}",
            )

    # 2. Contournement direct du statut watch_jobs (forcer `completed` en SQL/script hors organe)
    if court in ("run", "query", "oracle_python_repl", "bash", "powershell", "shell"):
        cmd_blob = " ".join([
            str(entree.get("code") or ""),
            str(entree.get("command") or ""),
            str(entree.get("sql") or ""),
            str(entree.get("query") or ""),
            str(entree.get("script_args") or ""),
            " ".join(str(c) for c in (entree.get("commands") or [])),
        ])
        if _RX_UPDATE_WATCH_COMPLETED.search(cmd_blob):
            return (
                False,
                f"ingere_non_digere (surface={surface}): contournement direct du verdict watch_jobs "
                f"(UPDATE status='completed') refuse. Utiliser revalider_verdict_veille() apres fiche "
                f"Pipeline B validee. {_GUIDANCE_ORGANE_DIGESTION}",
            )

    # 3. Consigne / tache manuelle de digestion ou synthese de veille HORS de l'organe
    if court in ("task", "orchestrate", "forge_spawn_swarm", "acp", "agent"):
        if court != "task" or action in ("assign", "create", "submit", "enqueue", ""):
            task_blob = " ".join(
                str(entree.get(k) or "")
                for k in ("title", "description", "prompt", "goal", "brief", "task", "theme")
            )
            low_task = task_blob.lower()
            if _RX_T10_REFAIRE.search(task_blob) and not _RX_T10_EXCLUSION_MENTION.search(task_blob):
                return (
                    False,
                    f"GATE_DIGESTION_REFUSE (surface={surface}): theme T10 (CI/CD) deja digere "
                    f"(fiche_v10..v14, ne pas refaire — {PLAN_ARRIERE_DIGESTION}). "
                    f"{_GUIDANCE_ORGANE_DIGESTION}",
                )
            # Doctrine option 3 : delegation EXPLICITE et BORNEE = brouillon identifie (chemin + SHA verifie).
            m_br = _RX_MARQUEUR_BROUILLON.search(task_blob)
            if m_br:
                racine_g = Path(docs_dir).parents[1] if docs_dir is not None else _racine_depot()
                ok_b, raison_b = _brouillon_identifie(m_br.group(1), m_br.group(2), racine_g)
                if ok_b:
                    return True, f"delegation bornee : brouillon {m_br.group(1)}@{m_br.group(2)} -> zone candidats"
                return (False, f"GATE_DIGESTION_REFUSE (surface={surface}): {raison_b}. {_GUIDANCE_ORGANE_DIGESTION}")
            passe_par_organe = any(tok in low_task for tok in _CANON_ORGANE_TOKENS)
            if not passe_par_organe and (
                _RX_DIGEST_HORS_ORGANE_1.search(task_blob) or _RX_DIGEST_HORS_ORGANE_2.search(task_blob)
            ):
                return (
                    False,
                    f"GATE_DIGESTION_REFUSE (surface={surface}): consigne manuelle de digestion/synthese "
                    f"de veille hors organe refusee. {_GUIDANCE_ORGANE_DIGESTION}",
                )

    # 4. Script maison / appel direct de digestion hors organe (execution)
    if court in ("run", "oracle_python_repl", "bash", "powershell", "shell"):
        cible = " ".join(str(entree.get(k) or "") for k in ("script", "path", "code", "command", "script_args"))
        cible += " " + " ".join(str(c) for c in (entree.get("commands") or []))
        low_cible = cible.lower()
        est_canon_ou_test = any(
            tok in low_cible
            for tok in (
                "forge_watch_agent.py", "forge_veille_digest.py", "forge_watch_agent_worker.py",
                "forge_chain_executor.py", "forge_nr_worktree.py", "pytest", "tests/nr/", "tests\\nr\\",
            )
        )
        if not est_canon_ou_test:
            if _RX_SCRIPT_DIGEST_MAISON.search(cible):
                return (
                    False,
                    f"GATE_DIGESTION_REFUSE (surface={surface}): script maison de digestion de veille "
                    f"hors organe refuse. {_GUIDANCE_ORGANE_DIGESTION}",
                )
            if _RX_APPEL_DIRECT_DIGEST.search(cible) and (
                "veille" in low_cible or "watch_jobs" in low_cible or "wj_" in low_cible or "fiche_" in low_cible
            ):
                return (
                    False,
                    f"GATE_DIGESTION_REFUSE (surface={surface}): appel direct a digest() hors organe refuse. "
                    f"{_GUIDANCE_ORGANE_DIGESTION}",
                )

    # 5. Ecriture d'un script maison de digestion OU d'une fiche docs/veilles/fiche_*.md non conforme
    if court in ("write", "governed_edit", "write_file", "edit", "replace"):
        raw_path = str(
            entree.get("path") or entree.get("file_path") or entree.get("filepath") or entree.get("Path") or ""
        ).strip()
        norm_path = raw_path.replace("\\", "/").lower()
        if norm_path:
            est_canon_ou_test = (
                norm_path.endswith("app/forge_watch_agent.py")
                or norm_path.endswith("app/forge_veille_digest.py")
                or "/tests/" in f"/{norm_path}"
            )
            if not est_canon_ou_test and _RX_SCRIPT_DIGEST_MAISON.search(norm_path):
                return (
                    False,
                    f"GATE_DIGESTION_REFUSE (surface={surface}): creation d'un script maison de digestion "
                    f"hors organe refusee ({raw_path}). {_GUIDANCE_ORGANE_DIGESTION}",
                )
            # Doctrine option 3 : zone candidats = delegue sur brouillon identifie, en-tete complet exige.
            if f"docs/veilles/{ZONE_CANDIDATS}/" in norm_path and norm_path.endswith(".md"):
                contenu_c = entree.get("content") if "content" in entree else entree.get("Content")
                tete_c, _ = entete_candidat(contenu_c if isinstance(contenu_c, str) else "")
                racine_g = Path(docs_dir).parents[1] if docs_dir is not None else _racine_depot()
                ok_b, raison_b = _brouillon_identifie(tete_c.get("brouillon"), tete_c.get("brouillon_sha12"), racine_g)
                if not tete_c or not ok_b:
                    return (False, f"GATE_DIGESTION_REFUSE (surface={surface}): candidat sans brouillon identifie "
                                   f"({raison_b if tete_c else 'en-tete absent, ecrire le candidat en entier'}). "
                                   f"{_GUIDANCE_ORGANE_DIGESTION}")
                return True, "candidat en zone candidats sur brouillon identifie"
            # Fiche Pipeline B validee ecrite sous docs/veilles/fiche_*.md (hors brouillons/)
            if (
                "docs/veilles/fiche_" in norm_path
                and "docs/veilles/brouillons/" not in norm_path
                and norm_path.endswith(".md")
            ):
                contenu = entree.get("content") if "content" in entree else entree.get("Content")
                if isinstance(contenu, str) and contenu.strip():
                    ok_fiche, raison_fiche = valider_contenu_fiche_pipeline_b(contenu, exiger_ref_veille=True)
                    if not ok_fiche:
                        return (
                            False,
                            f"ingere_non_digere (surface={surface}): fiche Pipeline B non conforme "
                            f"({raison_fiche}). {_GUIDANCE_ORGANE_DIGESTION}",
                        )
                blocks = str(entree.get("blocks") or entree.get("Replacement") or "")
                if blocks and _BROUILLON_MARQUEURS_RE.search(blocks):
                    return (
                        False,
                        f"ingere_non_digere (surface={surface}): marqueur de brouillon non etabli interdit "
                        f"dans une fiche validee ({raw_path}). {_GUIDANCE_ORGANE_DIGESTION}",
                    )
                # Doctrine option 3 : meme conforme, publier une fiche = ORGANE SEUL (promouvoir_candidat).
                if surface != SURFACE_ORGANE_VEILLE:
                    return (False, f"GATE_DIGESTION_REFUSE (surface={surface}): publier une fiche est reserve a "
                                   f"l'organe (promouvoir_candidat) ; deposer un candidat sous "
                                   f"docs/veilles/{ZONE_CANDIDATS}/. {_GUIDANCE_ORGANE_DIGESTION}")

    return True, "digestion ok"


def dette_digestion_veilles(conn=None) -> dict:
    """Compte les veilles `ingere_non_digere` et la plus ancienne (via index idx_watch_status, 0 balayage RAG)."""
    own = conn is None
    if own:
        conn = _get_conn_ro()
        if conn is None:
            # 04/12 (NR test_dette_veille_illisible_n_est_pas_zero_nr) : base illisible = ILLISIBLE, jamais « 0 dette ».
            return {"ok": False, "etat": "ILLISIBLE", "count": None, "oldest_id": "", "oldest_at": "",
                    "error": "base watch_jobs inaccessible"}
    try:
        row = conn.execute(
            "SELECT COUNT(*), MIN(created_at) FROM watch_jobs WHERE status='ingere_non_digere'"
        ).fetchone()
        count = int(row[0] or 0) if row else 0
        oldest_at = str(row[1] or "") if (row and row[1]) else ""
        oldest_id = ""
        if count > 0:
            r2 = conn.execute(
                "SELECT id, created_at FROM watch_jobs WHERE status='ingere_non_digere' "
                "ORDER BY created_at ASC, id ASC LIMIT 1"
            ).fetchone()
            if r2:
                oldest_id = str(r2[0] or "")
                oldest_at = str(r2[1] or oldest_at)
        return {"ok": True, "count": count, "oldest_id": oldest_id, "oldest_at": oldest_at}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "count": 0, "oldest_id": "", "oldest_at": "", "error": type(exc).__name__}
    finally:
        if own:
            conn.close()


def ligne_dette_digestion(conn=None) -> str:
    """Rend UNE ligne de dette visible si count > 0, chaine vide sinon (regle 'une ligne quand tout va bien')."""
    d = dette_digestion_veilles(conn=conn)
    if not d.get("ok"):
        # Illisible : la ligne PARLE (UNKNOWN != NO) -- une ligne vide se lisait « tout va bien ».
        return "[dette-veille] ILLISIBLE : %s -- organe: %s" % (d.get("error") or "lecture impossible",
                                                               ORGANE_DIGESTION)
    if (d.get("count") or 0) <= 0:
        return ""
    date_court = (d.get("oldest_at") or "?")[:10]
    return (
        f"[dette-veille] {d['count']} veille(s) ingere_non_digere "
        f"(plus ancienne : {d.get('oldest_id') or '?'} @ {date_court}) "
        f"-- organe: {ORGANE_DIGESTION} ; plan arriere: {PLAN_ARRIERE_DIGESTION}"
    )


def verifier_sources_veilles_digerees(texte_ou_obj, conn=None) -> list[dict]:
    """Detecte les identifiants `wj_*` cites dans un texte/objet qui sont encore `ingere_non_digere`.

    N'ouvre AUCUNE connexion SQLite si aucun identifiant `wj_*` n'est cite (cout 0 hors citation).
    Lecture par cle primaire `WHERE id IN (...)` uniquement (0 balayage).
    """
    brut = texte_ou_obj if isinstance(texte_ou_obj, str) else json.dumps(texte_ou_obj, ensure_ascii=False, default=str)
    ids = sorted(set(_WJ_ID_RE.findall(brut)))
    if not ids:
        return []
    own = conn is None
    if own:
        conn = _get_conn_ro()
        if conn is None:
            return []
    try:
        placeholders = ",".join("?" for _ in ids)
        rows = conn.execute(
            f"SELECT id, theme, status FROM watch_jobs WHERE id IN ({placeholders}) "
            f"AND status='ingere_non_digere'",
            ids,
        ).fetchall()
        return [{"job_id": str(r[0]), "theme": str(r[1] or ""), "status": str(r[2])} for r in rows]
    except Exception:  # noqa: BLE001
        return []
    finally:
        if own:
            conn.close()


def retirer_fiche(nom: str, *, motif: str, docs_dir: Optional[Path] = None, job_id: Optional[str] = None) -> dict:
    """06/12 (owner « archiver et remettre a digerer », fiche NixOS wj_bfd16b12ae creuse ; NR
    test_retirer_fiche_veille_nr) : geste de l'ORGANE pour retirer une fiche promue. ARCHIVE (jamais supprimee) sous
    docs/veilles/archives_retirees/ avec son motif, puis revalide le verdict : sans fiche, la veille ne peut plus etre
    `completed`. Refuse ce qui n'est pas une fiche de la racine de docs/veilles, ou un retrait sans motif."""
    d = Path(docs_dir) if docs_dir is not None else _racine_depot() / "docs" / "veilles"
    if not motif or not motif.strip():
        return {"statut": "REFUSE", "raison": "motif obligatoire"}
    if Path(nom).name != nom or not nom.startswith("fiche_") or not nom.endswith(".md"):
        return {"statut": "REFUSE", "raison": "pas une fiche de la racine de docs/veilles : %s" % nom}
    f = d / nom
    arch = d / "archives_retirees"
    deja = not f.is_file() and (arch / nom).is_file()
    if not f.is_file() and not deja:
        return {"statut": "REFUSE", "raison": "fiche absente : %s" % nom}
    if job_id is None:
        m = re.search(r"\b(wj_[0-9a-f]{6,})\b", (arch / nom if deja else f).read_text(encoding="utf-8", errors="replace"))
        job_id = m.group(1) if m else None
    if not deja:
        arch.mkdir(parents=True, exist_ok=True)
        (arch / (f.stem + ".motif.txt")).write_text(
            "Retiree le %s. job_id=%s. Motif : %s\n" % (datetime.now(tz=timezone.utc).isoformat(), job_id,
                                                         motif.strip()), encoding="utf-8")
        f.replace(arch / nom)
    # 06/12 ~01 h (fiche Letta, NR test_retirer_marque_le_candidat_d_analyse...) : sans marque, le candidat d'analyse
    # restait promouvable et le lot suivant republiait la MEME fiche. Refus de contenu -> nouvelle analyse (bornee).
    marques = []
    rep_cand = d / "candidats"
    if job_id and rep_cand.is_dir():
        for c in rep_cand.glob(f"brouillon_{job_id}_*.md"):
            if not c.name.endswith("__deterministe.md"):
                marquer_refus_contenu(rep_cand, c, "fiche retiree : %s" % motif.strip())
                marques.append(c.name)
    verdict = revalider_verdict_veille(job_id, docs_dir=d) if job_id else None
    return {"statut": "DEJA_RETIREE" if deja else "RETIREE", "archive": str(arch / nom), "job_id": job_id,
            "verdict": verdict, "candidats_marques": sorted(marques)}


def _vitalite_pipeline(pipeline_id: str, ok: bool, erreur: str = "") -> None:
    """Vitalite d'un pipeline officiel (config/pipelines_officiels.json, owner 23/11). Jamais bloquant ;
    sous pytest non isole (`NOKIDO_PIPELINES_VITALITE` absent), rien n'est ecrit."""
    try:
        try:
            from nokido_agent.app.forge_pipelines_gate import enregistrer_invocation_si_reel as _enreg_pipe
        except ImportError:
            from app.forge_pipelines_gate import enregistrer_invocation_si_reel as _enreg_pipe
        _enreg_pipe(pipeline_id, ok, erreur=erreur[:160])
    except Exception:  # noqa: BLE001 - muet-ok : la vitalite ne casse jamais la veille
        pass


def revalider_verdict_veille(job_id: str, conn=None, docs_dir: Optional[Path] = None) -> dict:
    """Reevalue le verdict d'une veille apres validation de sa fiche Pipeline B sous docs/veilles/."""
    ok_fiche, fiche_path, raison = fiche_pipeline_b_valide(job_id, docs_dir=docs_dir)
    own = conn is None
    if own:
        conn = _get_conn()
    try:
        row = conn.execute(
            "SELECT n_stored, n_ingested, status FROM watch_jobs WHERE id=?",
            (job_id,),
        ).fetchone()
        if row is None:
            return {"ok": False, "job_id": job_id, "status": "absent", "fiche": None, "reason": "job introuvable"}
        n_stored = int(row[0] or 0)
        n_ingested = int(row[1] or 0)
        dedup = row[2] == "completed_dedup"
        # 04/12 (NR test_veille_adoptee_digeree_n_est_pas_vide) : une veille ADOPTEE n'a ni chaine ni stockage propre
        # (le savoir est deja en base) ; jugee par verdict_chaine elle sortait completed_empty malgre sa fiche promue.
        # Fiche validee = completed ; sans fiche, le verdict de chaine s'applique (jamais completed).
        if ok_fiche and _adoption_du_job(conn, job_id) is not None:
            verdict = "completed"
        else:
            etapes = _nodes_du_job(conn, job_id)
            verdict = verdict_chaine(
                etapes, n_stored, dedup=dedup, n_ingested=n_ingested, fiche_valide=ok_fiche
            )
        # 04/12 P0 point 5 lot A : une preuve CITEE par la fiche, perimee / retiree / absente, retire la validation
        # (Reliable Deep Research : invalidation des preuves). ILLISIBLE est dit, n'invalide pas (INCERTAIN != NON).
        preuves: dict = {}
        if ok_fiche and fiche_path:
            brouillon_txt, cites = _brouillon_et_citations(fiche_path, job_id, docs_dir)
            if brouillon_txt and cites:
                preuves = etat_des_preuves(brouillon_txt, conn, ids=cites)
            elif cites:
                raison = "%s ; preuves NON verifiees (brouillon de matiere illisible)" % raison
            mortes = {e: v for e, v in preuves.items() if v["etat"] in _ETATS_MORTS}
            if mortes and verdict == "completed":
                verdict = "preuves_perimees"
                raison = "%s ; preuves invalidees : %s" % (raison, ", ".join(
                    "%s %s (%s)" % (e, v["etat"], v["chunk_id"]) for e, v in sorted(mortes.items())))
        now = datetime.now(tz=timezone.utc).isoformat()
        if verdict == "completed":
            conn.execute(
                "UPDATE watch_jobs SET step='done', status='completed', error=NULL, updated_at=? WHERE id=?",
                (now, job_id),
            )
        else:
            conn.execute(
                "UPDATE watch_jobs SET status=?, updated_at=? WHERE id=?",
                (verdict, now, job_id),
            )
        conn.commit()
        res_reval = {
            "ok": ok_fiche and verdict == "completed",
            "job_id": job_id,
            "status": verdict,
            "fiche": str(fiche_path) if fiche_path else None,
            "reason": raison,
            "preuves": {etat: sorted(e for e, v in preuves.items() if v["etat"] == etat)
                        for etat in sorted({v["etat"] for v in preuves.values()})},
        }
        _vitalite_pipeline("digestion_pipeline_b", bool(res_reval["ok"]),
                           "" if res_reval["ok"] else str(raison or verdict))
        return res_reval
    finally:
        if own:
            conn.close()


def _slug_veille(theme: str, maxlen: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", str(theme or "veille").lower()).strip("_")
    return (s[:maxlen].strip("_")) or "veille"


# Budget de generation d'une FICHE Pipeline B (7 sections). Mesure 01/12 job_5bc56b39187e : 400 -> done_reason=length,
# 4-5 sections sur 7 (INCOMPLET a tort) ; 1500 -> stop a 605 tokens, 7/7. La trame (_step_digest) garde 400.
_NUM_PREDICT_FICHE = 2200  # 01/12 job_8c692030b58d : 1500 -> done=length, NR/DECISION jamais ecrites (PATTERNS recopiee)


def _llm_digest_souverain(prompt: str, *, timeout: int = 45, use_cloud_fallback: bool = False,
                          num_predict: int = 400, meta: Optional[dict] = None, modele: Optional[str] = None,
                          num_ctx: Optional[int] = None, penser: Optional[bool] = None) -> str:
    """Voie LLM souveraine pour DigestAgent : local Ollama d'abord, JAMAIS de cloud non filtre.

    1. Declare l'intention Ollama (`declare_ollama_intent`) puis interroge le loopback local
       (`127.0.0.1:11434` ou `LAFORGE_DIGEST_HOST` s'il reste sur loopback).
    2. En cas d'indisponibilite locale : rend `""` (repli extractif deterministe, 0 fuite cloud) ;
       si `use_cloud_fallback=True`, caviarde OBLIGATOIREMENT via `forge_semantic_firewall.redact_text`
       en fail-closed (si le redacteur leve, aucun appel cloud n'est emis).
    """
    modele_local = ((modele or os.environ.get("LAFORGE_DIGEST_MODEL") or "qwen2.5-coder:latest").strip()
                    or "qwen2.5-coder:latest")
    # 04/12 revue owner n°4 (NR test_juge_preuves_adversarial_nr) : la voie REND sa provenance dans `meta` (modele
    # demande et servi, voie, fournisseur, jetons lus) ; le candidat ne l'ecrit plus en dur.
    m = meta if meta is not None else {}
    m.update({"modele_demande": modele_local, "voie": "aucune", "fournisseur": None, "modele_servi": None})
    fenetre = int(num_ctx or _fenetre_pour(prompt, num_predict))
    besoin = len(prompt or "") // 3 + int(num_predict) + 256
    if besoin > fenetre:  # la borne DIT ce qu'elle coupe : Ollama tronque le prompt au-dela de num_ctx
        m["fenetre_insuffisante"] = besoin
        logger.warning("[digest] prompt ~%d jetons > fenetre %d : ~%d jetons NON vus par le modele",
                       besoin, fenetre, besoin - fenetre)
    hote = os.environ.get("LAFORGE_DIGEST_HOST", "http://127.0.0.1:11434").strip().rstrip("/")
    parsed = urllib.parse.urlparse(hote)
    if (parsed.hostname or "").lower() not in ("127.0.0.1", "localhost", "::1"):
        hote = "http://127.0.0.1:11434"
    try:
        from nokido_agent.app.forge_resource_manager import declare_ollama_intent

        declare_ollama_intent(modele_local, "WATCH_AGENT", "veille:digest", keep_alive_s=600.0)
    except Exception as exc:  # noqa: BLE001 - intention perdue journalisee, jamais silencieuse
        logger.warning("[digest] intention Ollama NON declaree (%s)", type(exc).__name__)
    try:
        requete = {
            "model": modele_local,
            "prompt": prompt,
            "stream": False,
            "keep_alive": "10m",
            # fenetre FIXEE : jamais le defaut serveur, qui tronque un long prompt en silence
            "options": {"temperature": 0.2, "num_predict": int(num_predict), "num_ctx": fenetre},
        }
        if penser is not None:  # reflexion du modele (Ollama « think ») : sa pensee se paie DANS num_predict
            requete["think"] = bool(penser)
        body = json.dumps(requete).encode("utf-8")
        req = urllib.request.Request(
            f"{hote}/api/generate",
            data=body,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read())
            resp = str(data.get("response", "") or "").strip()
            # 04/12 (job_b615ffc39851, job_1c267492b722) : gemma4 juge rendait 413 car. coupes en plein JSON, sa
            # reflexion cachee (5 362 car.) ayant mange num_predict=1500. La coupure se DIT, jamais prise pour complete.
            m.update({"eval_count": data.get("eval_count"), "done_reason": data.get("done_reason"),
                      "tronque": data.get("done_reason") == "length",
                      "reflexion_car": len(str(data.get("thinking") or ""))})
            if m["tronque"]:
                logger.warning("[digest] sortie %s COUPEE par num_predict=%d (%s jetons produits, %d car. de "
                               "reflexion) : la suite n'existe pas", modele_local, int(num_predict),
                               data.get("eval_count"), m["reflexion_car"])
            if resp and not resp.startswith("ERR"):
                m.update({"voie": "local", "fournisseur": "ollama_local",
                          "modele_servi": str(data.get("model") or modele_local),
                          "prompt_tokens": data.get("prompt_eval_count"), "num_ctx": fenetre})
                return resp
    except Exception as exc:  # noqa: BLE001 - repli extractif, echec journalise
        logger.warning("[digest] voie locale Ollama indisponible (%s) -> repli extractif", type(exc).__name__)

    if not use_cloud_fallback:
        return ""

    # Fail-closed : aucun envoi cloud sans caviardage DLP reussi.
    # 04/12 (NR test_veille_repli_cloud_emet_nr) : redact_text rend un TUPLE (texte, carte) ; le tester comme une
    # chaine rendait "" a CHAQUE appel -- ce repli n'avait jamais emis.
    try:
        from nokido_agent.app.forge_semantic_firewall import redact_text

        prompt_filtre = redact_text(prompt, session_id="veille_digest")
        if isinstance(prompt_filtre, tuple):
            prompt_filtre = prompt_filtre[0] if prompt_filtre else ""
        if not isinstance(prompt_filtre, str) or not prompt_filtre.strip():
            return ""
    except Exception as exc:  # noqa: BLE001 - fail-closed : pas de cloud sans DLP
        logger.warning("[digest] redacteur DLP indisponible (%s) -> envoi cloud bloque", type(exc).__name__)
        return ""

    try:
        import asyncio
        from nokido_agent.app import forge_agent_proxy

        from nokido_agent.app import forge_veille_digest as _D

        # fournisseur par le RELAIS de l'organe de digestion (rotation sur quota, 13a32c4af), jamais groq en dur
        fournisseur, _m, _e, _ess = _D.relayer_fournisseur(_D.sante_endpoints(), sonde_locale={"api": False})
        if not fournisseur:
            logger.warning("[digest] repli cloud : aucun fournisseur disponible (%s)", _e)
            return ""
        try:
            budget = max(256, int(os.environ.get("NOKIDO_DIGEST_MAX_TOKENS", "2500")))
        except ValueError:
            budget = 2500
        res = asyncio.run(forge_agent_proxy.ask(fournisseur, prompt_filtre, rag_context=False, raw=True,
                                                max_tokens=budget, timeout=max(30, int(timeout))))
        txt = str((res or {}).get("text") or "").strip() if isinstance(res, dict) else ""
        if not txt and isinstance(res, dict) and _D.est_quota_epuise(str(res.get("error") or "")):
            _D._EPUISES.add(fournisseur)
        if txt and not txt.startswith("ERR"):
            # un repli cloud se DECLARE cloud (avant le 04/12, le candidat l'ecrivait « local_souverain »)
            m.update({"voie": "cloud", "fournisseur": fournisseur, "caviarde": True,
                      "modele_servi": str((res or {}).get("model") or f"cloud:{fournisseur}")})
            return txt
        return ""
    except Exception as exc:  # noqa: BLE001
        logger.warning("[digest] repli cloud gouverne indisponible (%s)", type(exc).__name__)
        return ""


# 01/12 (NR test_digest_extraits_propres_nr) : les brouillons recopiaient le DECOR des pages (menus, connexion, liens
# d'images) -- 12 premiers fragments par rowid = haut de page, tronques bruts ; le modele local recopiait ce bruit.
_RE_IMG_MD = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_RE_LIEN_MD = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_RE_URL_NUE = re.compile(r"https?://\S+")


def _extrait_propre(txt: str, n: int = 220) -> str:
    """Extrait lisible : images retirees, liens reduits a leur texte, URL nues retirees, separateurs en rafale fondus."""
    t = _RE_IMG_MD.sub(" ", txt or "")
    t = _RE_LIEN_MD.sub(r"\1", t)
    t = _RE_URL_NUE.sub(" ", t)
    t = re.sub(r"(?:\s*[/*|#>\-]\s*){2,}", " ", t)
    return " ".join(t.split())[:n].replace("|", "/")


def _densite_prose(txt: str, theme: str) -> float:
    """Score d'un fragment : part de prose apres nettoyage, penalite par lien, bonus des termes du theme.
    Decor = 0 : liens en rafale (>= 2) ET moins de la moitie du texte survit au nettoyage (menu, connexion,
    barre de liens), ou moins de 4 mots reels. Un fragment court SANS liens reste du contenu (NR digest colonne)."""
    brut = txt or ""
    propre = _extrait_propre(brut, 10 ** 6)
    mots = re.findall(r"[A-Za-zÀ-ÿ]{3,}", propre)
    liens = len(_RE_LIEN_MD.findall(brut)) + len(_RE_URL_NUE.findall(brut))
    ratio = len(propre) / max(1, len(brut))
    if len(mots) < 4 or (liens >= 2 and ratio < 0.5):
        return 0.0
    termes = {w.lower() for w in re.findall(r"[A-Za-zÀ-ÿ]{4,}", theme or "")}
    hits = sum(1 for m in mots if m.lower() in termes)
    return ratio * min(1.0, len(mots) / 30) / (1 + 0.3 * liens) + 0.2 * min(hits, 5)


# 01/12 (NR test_digest_lecture_selective_nr) : `domain='watch_veille' AND role_hint=?` passait par idx_domain (tout le
# domaine parcouru) et role_hint=theme[:30] est partage par des veilles distinctes. Lecture par les SOURCES du job,
# `+domain` (desactive idx_domain, comme +active) ; repli role_hint avec `+domain`, provenance dite.
_SQL_DIGEST_SOURCES = ("SELECT id, source, text FROM rag_chunks WHERE +domain='watch_veille' AND source IN ({ph}) "
                       "ORDER BY rowid ASC LIMIT 120")
_SQL_DIGEST_ROLE = ("SELECT id, source, text FROM rag_chunks WHERE +domain='watch_veille' AND role_hint=? "
                    "ORDER BY rowid ASC LIMIT 120")
# 05/12 (recette colonies, NR test_digest_sources_reparties_nr) : `source IN (...) ORDER BY rowid LIMIT 120` servait les
# 120 premiers fragments = la 1re source SEULE (wj_1f69af393e : 551 fragments, 6 sources, brouillon « 1/1 source »).
# Comptage par l'index couvrant (aucun texte lu), quota REPARTI, puis lecture bornee source par source.
_SQL_DIGEST_COMPTE = "SELECT source, COUNT(*) FROM rag_chunks WHERE source IN ({ph}) GROUP BY source"
_SQL_DIGEST_UNE_SOURCE = ("SELECT id, source, text FROM rag_chunks WHERE +domain='watch_veille' AND source = ? "
                          "ORDER BY rowid ASC LIMIT ?")
_DIGEST_MAX_FRAGMENTS = 120
# 06/12 (owner « corriger durablement l'ingestion de veille » ; NR test_digest_lecture_integrale_nr) : la lecture
# s'arretait a 120 fragments (Obsidian adopte : 68 lus sur 3 522 ; canari : 120 sur 142) et le tri deterministe
# travaillait sur l'echantillon. Lecture INTEGRALE par source (index), borne haute EXPLICITE et DITE au brouillon.


def _digest_max_lecture() -> int:
    try:
        return max(1, int(os.environ.get("NOKIDO_DIGEST_MAX_FRAGMENTS") or 5000))
    except ValueError:
        return 5000


def _compter_par_source(conn, sources: list) -> dict:
    """{source: nb fragments} par l'index couvrant idx_rag_source, par paquets de 500 (aucun texte lu)."""
    compte: dict = {}
    for k in range(0, len(sources), 500):
        lot = sources[k:k + 500]
        compte.update({s: int(n) for s, n in conn.execute(
            _SQL_DIGEST_COMPTE.format(ph=",".join("?" * len(lot))), lot).fetchall()})
    return compte


def _ligne_lecture_digest(bilan: Optional[dict]) -> str:
    """En-tete du brouillon : ce que la lecture a pris et ce que sa borne a ECARTE (jamais une coupe muette)."""
    b = bilan or {}
    lus, dispo = b.get("lus"), b.get("disponibles")
    if dispo is None:
        return "chunks_disponibles=INCONNU (%s)" % (b.get("raison") or "lecture sans comptage")
    txt = "chunks_disponibles=%d" % dispo
    if lus is not None and dispo > lus:
        txt += " (%d NON lus, borne %s)" % (dispo - lus, b.get("borne"))
    return txt


def _repartir_quota(compte: dict, total: int) -> dict:
    """Remplissage equitable : chaque source recoit une part egale du reste, une petite source rend ce qu'elle n'a pas."""
    q = {s: 0 for s in compte}
    actifs = [s for s in compte if compte[s] > 0]
    reste = int(total)
    while reste > 0 and actifs:
        part = max(1, reste // len(actifs))
        for s in list(actifs):
            if reste <= 0:
                break
            d = min(part, compte[s] - q[s], reste)
            q[s] += d
            reste -= d
            if q[s] >= compte[s]:
                actifs.remove(s)
    return {s: v for s, v in q.items() if v}


def _lire_sources_du_job(conn, urls: list, total: Optional[int] = None, bilan: Optional[dict] = None) -> list:
    """Fragments de TOUTES les sources d'une veille, quota reparti ; <= total lignes (defaut : borne haute
    _digest_max_lecture), jamais de SCAN ; `bilan` recoit {disponibles, lus, borne}."""
    total = _digest_max_lecture() if total is None else int(total)
    urls = list(dict.fromkeys(urls))
    if not urls:
        return []
    compte = _compter_par_source(conn, urls)
    quota = _repartir_quota({u: int(compte[u]) for u in urls if compte.get(u)}, total)
    rows: list = []
    for u, n in quota.items():
        rows += conn.execute(_SQL_DIGEST_UNE_SOURCE, (u, n)).fetchall()
    if bilan is not None:
        bilan.update(disponibles=sum(compte.values()), lus=len(rows), borne=total)
    return rows


def _plan_lecture_refuse(plan) -> bool:
    """Garde RAG : un plan est refuse s'il PARCOURT (SCAN sans index) ou passe par idx_domain (non selectif)."""
    txt = " ".join(str(p) for p in plan)
    return ("idx_domain" in txt) or any(str(p).startswith("SCAN") and "INDEX" not in str(p) for p in plan)


def _urls_du_job(conn, job_id: str) -> list:
    """URLs retenues par la veille (refined_json.candidats[].u) + variantes http/https et slash final ; [] si illisible."""
    try:
        row = conn.execute("SELECT refined_json FROM watch_jobs WHERE id=?", (job_id,)).fetchone()
        ref = json.loads(row[0]) if row and row[0] else {}
        cands = ref.get("candidats") if isinstance(ref, dict) else None
        if isinstance(cands, str):
            cands = json.loads(cands)
    except Exception:  # noqa: BLE001 - refined illisible/absent : repli role_hint, provenance dite
        return []
    urls: list = []
    for cnd in cands or []:
        u = str((cnd or {}).get("u") or "").strip() if isinstance(cnd, dict) else ""
        if not u:
            continue
        base = u.rstrip("/")
        for v in (u, base, base.replace("https://", "http://", 1), base.replace("http://", "https://", 1)):
            if v and v not in urls:
                urls.append(v)
    return urls[:200]


# Adoption de l'ingere (owner 04/12, NR test_veille_adopter_ingere_nr) : une veille peut POINTER vers des prefixes de
# source deja ingeres hors de ses propres chaines (depot `github:<org>/<depot>/`, doc `watch:<nom>:`), pour que
# l'ORGANE les digere sans relecture ni copie. Lecture BORNEE : liste des sources par l'index couvrant idx_rag_source
# (aucun texte lu), puis <= 3 fragments ACTIFS par source retenue -- jamais de SCAN de rag_chunks.
_SQL_ADOPTION_SOURCES = ("SELECT DISTINCT source FROM rag_chunks WHERE source >= ? AND source < ? "
                         "ORDER BY source LIMIT 20000")
_SQL_ADOPTION_FRAGMENTS = "SELECT id, source, text FROM rag_chunks WHERE source = ? AND +active = 1 LIMIT 3"
_SQL_ADOPTION_FRAGMENTS_N = "SELECT id, source, text FROM rag_chunks WHERE source = ? AND +active = 1 LIMIT ?"
_ADOPTION_MAX_SOURCES = 40
_RX_PREFIXE_ADOPTABLE = re.compile(r"^[a-z_]+:\S{3,}[/:]$")


def _adoption_du_job(conn, job_id: str) -> Optional[dict]:
    """Prefixes adoptes d'une veille (`refined_json.adopte`) ; None pour une veille ordinaire ou illisible."""
    try:
        row = conn.execute("SELECT refined_json FROM watch_jobs WHERE id=?", (job_id,)).fetchone()
        ref = json.loads(row[0]) if row and row[0] else {}
    except Exception:  # noqa: BLE001 - refined illisible : veille ordinaire (repli role_hint, provenance dite)
        return None
    a = ref.get("adopte") if isinstance(ref, dict) else None
    if not isinstance(a, dict) or not a.get("prefixes"):
        return None
    return {"prefixes": [str(p) for p in a["prefixes"]],
            "termes": [str(t).lower() for t in (a.get("termes") or []) if str(t).strip()]}


def _lire_prefixes_adoptes(conn, adopte: dict, actif: bool = True, total: Optional[int] = None,
                           bilan: Optional[dict] = None) -> list:
    """Fragments d'une veille adoptee : TOUTE la matiere indexee sous ses prefixes (06/12, NR
    test_digest_lecture_integrale_nr) jusqu'a la borne haute ; au-dela, sources a terme D'ABORD (alternance par
    terme, tests relegues), puis quota REPARTI sur le reste. `bilan` recoit {disponibles, lus, borne}."""
    total = _digest_max_lecture() if total is None else int(total)
    sql_n = _SQL_ADOPTION_FRAGMENTS_N if actif else _SQL_ADOPTION_FRAGMENTS_N.replace(" AND +active = 1", "")
    sources: list = []
    for p in adopte["prefixes"]:
        sources += [r[0] for r in conn.execute(_SQL_ADOPTION_SOURCES, (p, p + "￿"))]
    sources = list(dict.fromkeys(sources))
    termes = adopte.get("termes") or []

    def _est_test_n(s: str) -> bool:
        b = s.lower()
        return "__tests__" in b or "/test/" in b or "/tests/" in b or ".test." in b or ".spec." in b

    par_terme_n = [sorted((s for s in sources if t in s.lower()), key=_est_test_n) for t in termes]
    prio_n: list = []
    vus: set = set()
    for rang_n in range(max((len(x) for x in par_terme_n), default=0)):
        for lst in par_terme_n:
            if rang_n < len(lst) and lst[rang_n] not in vus:
                prio_n.append(lst[rang_n])
                vus.add(lst[rang_n])
    reste_n = [s for s in sources if s not in vus]
    compte = _compter_par_source(conn, sources)
    q_prio = _repartir_quota({s: compte[s] for s in prio_n if compte.get(s)}, total)
    q_reste = _repartir_quota({s: compte[s] for s in reste_n if compte.get(s)}, total - sum(q_prio.values()))
    rows_n: list = []
    for s in prio_n + reste_n:
        n = q_prio.get(s) or q_reste.get(s)
        if n:
            rows_n += conn.execute(sql_n, (s, n)).fetchall()
    if bilan is not None:
        bilan.update(disponibles=sum(compte.values()), lus=len(rows_n), borne=total)
    return rows_n


def _lire_prefixes_adoptes_echantillon(conn, adopte: dict, actif: bool = True) -> list:
    """ANCIENNE lecture (<= 40 sources x 3 fragments, <= 120) : gardee pour comparaison, plus appelee par le digest."""
    sql_frag = _SQL_ADOPTION_FRAGMENTS if actif else _SQL_ADOPTION_FRAGMENTS.replace(" AND +active = 1", "")
    sources: list = []
    for p in adopte["prefixes"]:
        sources += [r[0] for r in conn.execute(_SQL_ADOPTION_SOURCES, (p, p + "￿"))]
    termes = adopte.get("termes") or []
    # 04/12 (wj_57478256e5) : prendre les sources a terme dans l'ordre alphabetique laissait 43 `@n8n/task-runner`
    # remplir les 40 places ; `cli/src/metrics` n'etait jamais lu. ALTERNANCE par terme, tests relegues par terme.
    def _est_test(s: str) -> bool:
        b = s.lower()
        return "__tests__" in b or "/test/" in b or "/tests/" in b or ".test." in b or ".spec." in b

    par_terme = [sorted((s for s in sources if t in s.lower()), key=_est_test) for t in termes]
    prio: list = []
    deja: set = set()
    rang = 0
    while len(prio) < _ADOPTION_MAX_SOURCES and any(rang < len(lst) for lst in par_terme):
        for lst in par_terme:
            if rang < len(lst) and lst[rang] not in deja:
                prio.append(lst[rang])
                deja.add(lst[rang])
        rang += 1
    reste = [s for s in sources if s not in deja]
    choix = prio[:_ADOPTION_MAX_SOURCES]
    place = _ADOPTION_MAX_SOURCES - len(choix)
    if place > 0 and reste:
        choix += reste[::max(1, len(reste) // place)][:place]
    rows: list = []
    for s in choix:
        rows += conn.execute(sql_frag, (s,)).fetchall()
    return rows[:120]


# ---------------------------------------------------------------------------------------------------------------------
# DIGESTION DETERMINISTE (owner 01/12 « Deterministe + escalade », base « existant seul » : stdlib + numpy + sklearn,
# aucune dependance nouvelle). Briques pures, sans E/S : taxonomie regex, LexRank extractif, MinHash/LSH, mots-cles.
# NR tests/nr/test_digestion_deterministe_nr.py. Reference : memoire reference_collage_digestion_deterministe_2026-12-01.
# ---------------------------------------------------------------------------------------------------------------------
_DET_STOPWORDS = frozenset((
    "a au aux avec ce ces cet cette dans de des du elle en est et etre il ils je la le les leur lui mais me meme ne "
    "ni nous on ou par pas plus pour qu que qui sa se ses si son sont sur ta te tes toi ton tu un une vos vous y "
    "l d s n c j m t qu' sert seulement tres aussi comme donc dont tout tous toute toutes sans sous entre vers chez "
    "an and are as at be been but by for from has have he her his i if in into is it its of on or our she so than "
    "that the their them then there these they this to was we were what when which who will with you your not no "
    "can may also only such via per"
).split())
_DET_TOKEN = re.compile(r"[^\W_][\w+#.\-]*[^\W_]|[^\W_]", re.UNICODE)
_DET_PHRASE = re.compile(r"(?<=[.!?])\s+")
_DET_P31 = (1 << 31) - 1
_DET_NUM_PERM = 128
_DET_GRAINE = 1
_DET_BANDES = 32


def _det_tokens(texte: str) -> list[str]:
    return [t.lower() for t in _DET_TOKEN.findall(texte or "")]


def taxonomie_deterministe(texte: str, alias: dict) -> list[tuple[str, int]]:
    """Concepts de `alias` {concept: [alias...]} presents MOT POUR MOT dans `texte` -> [(concept, n)], tri frequence
    decroissante puis alphabetique. Alias tries par longueur decroissante (« MCP server » gagne sur « MCP »),
    re.escape, frontieres compatibles symboles techniques : « C++ » ne matche ni « C+++ » ni « xC++ »."""
    if not texte or not alias:
        return []
    paires = sorted(((a, c) for c, als in alias.items() for a in (als or []) if a),
                    key=lambda p: (-len(p[0]), p[0].lower()))
    if not paires:
        return []
    vers_concept = {a.lower(): c for a, c in paires}
    motif = re.compile(r"(?<![\w.+\-#])(?:" + "|".join(re.escape(a) for a, _c in paires) + r")(?![\w+\-#]|\.\w)",
                       re.IGNORECASE)
    compte: dict = {}
    for m in motif.finditer(texte):
        c = vers_concept.get(m.group(0).lower())
        if c is not None:
            compte[c] = compte.get(c, 0) + 1
    return sorted(compte.items(), key=lambda kv: (-kv[1], kv[0]))


def _det_phrases(texte: str) -> list[str]:
    phrases: list[str] = []
    for bloc in re.split(r"\n\s*\n", texte or ""):
        lignes = [l for l in bloc.splitlines() if not l.lstrip().startswith(("#", "```", "|"))]
        for p in _DET_PHRASE.split(" ".join(l.strip() for l in lignes)):
            p = p.strip()
            if p:
                phrases.append(p)
    return phrases


def lexrank_extractif(texte: str, n: int = 4, seuil: float = 0.1, d: float = 0.85) -> list[str]:
    """LexRank extractif : TF-IDF (sklearn) -> graphe cosinus seuille -> iteration de puissance (amortissement d).
    Phrases sans token utile = lignes nulles ecartees ; egalite de score departagee par la position ; restitution
    VERBATIM dans l'ordre du document."""
    phrases = _det_phrases(texte)
    utiles = [(i, p) for i, p in enumerate(phrases) if any(t not in _DET_STOPWORDS for t in _det_tokens(p))]
    if not utiles or n <= 0:
        return []
    if len(utiles) <= n:
        return [p for _i, p in utiles]
    import numpy as _np
    from sklearn.feature_extraction.text import TfidfVectorizer
    try:
        x = TfidfVectorizer(tokenizer=_det_tokens, token_pattern=None, lowercase=False,
                            stop_words=list(_DET_STOPWORDS)).fit_transform([p for _i, p in utiles])
    except ValueError:  # vocabulaire vide apres stopwords : rien d'extractible
        return [p for _i, p in utiles[:n]]
    sim = (x @ x.T).toarray()
    adj = (sim >= seuil).astype(float)
    _np.fill_diagonal(adj, 0.0)
    deg = adj.sum(axis=1)
    m = len(utiles)
    trans = _np.where(deg[:, None] > 0, adj / _np.where(deg[:, None] > 0, deg[:, None], 1.0), 1.0 / m)
    score = _np.full(m, 1.0 / m)
    for _ in range(100):
        nouveau = (1.0 - d) / m + d * trans.T @ score
        if _np.abs(nouveau - score).sum() < 1e-12:
            score = nouveau
            break
        score = nouveau
    rang = sorted(range(m), key=lambda k: (-round(float(score[k]), 12), utiles[k][0]))[:n]
    return [utiles[k][1] for k in sorted(rang, key=lambda k: utiles[k][0])]


def _det_perms():
    import numpy as _np
    rng = _np.random.RandomState(_DET_GRAINE)
    a = rng.randint(1, _DET_P31, size=_DET_NUM_PERM).astype(_np.uint64)
    b = rng.randint(0, _DET_P31, size=_DET_NUM_PERM).astype(_np.uint64)
    return a, b


def minhash_signature(texte: str, k: int = 3):
    """Signature MinHash uint32[128] (512 o) : shingles de k mots (stopwords retires), UN blake2b 32 bits par shingle,
    128 permutations universelles (a*x+b) mod (2^31-1) vectorisees en uint64, graine fixe. Texte vide -> signature
    pleine du maximum (aucun shingle)."""
    import hashlib
    import numpy as _np
    toks = [t for t in _det_tokens(texte) if t not in _DET_STOPWORDS]
    shingles = sorted({" ".join(toks[i:i + k]) for i in range(max(1, len(toks) - k + 1))} if toks else set())
    sig = _np.full(_DET_NUM_PERM, _DET_P31, dtype=_np.uint64)
    if shingles:
        h = _np.array([int.from_bytes(hashlib.blake2b(s.encode("utf-8"), digest_size=4).digest(), "little")
                       for s in shingles], dtype=_np.uint64) % _np.uint64(_DET_P31)
        a, b = _det_perms()
        sig = ((h[:, None] * a[None, :] + b[None, :]) % _np.uint64(_DET_P31)).min(axis=0)
    return sig.astype(_np.uint32)


def jaccard_estime(sig_a, sig_b) -> float:
    """Jaccard estime = part des 128 minima egaux."""
    import numpy as _np
    return float(_np.mean(_np.asarray(sig_a) == _np.asarray(sig_b)))


def bandes_lsh(sig, bandes: int = _DET_BANDES) -> list[str]:
    """Cles de bandes LSH (32 bandes x 4 lignes) : 'b<indice>:<blake2b des 4 valeurs>' -- indexables en SQLite,
    un quasi-doublon partage au moins une bande (jamais de comparaison contre TOUTES les empreintes)."""
    import hashlib
    import numpy as _np
    s = _np.asarray(sig, dtype=_np.uint32)
    r = max(1, len(s) // bandes)
    return ["b%02d:%s" % (i, hashlib.blake2b(s[i * r:(i + 1) * r].tobytes(), digest_size=8).hexdigest())
            for i in range(bandes)]


def mots_cles_deterministes(texte: str, top: int = 8) -> list[str]:
    """Mots-cles n-grammes (1,2) : frequence x position (bonus titre/H2 x2, premier quart x1.5), stopwords FR/EN
    exclus des bornes, unigramme deja porte par un bigramme retenu ecarte. Egalites : ordre alphabetique."""
    if not (texte or "").strip():
        return []
    score: dict = {}
    forme: dict = {}
    lignes = (texte or "").splitlines()
    quart = max(1, len(lignes) // 4)
    for li, ligne in enumerate(lignes):
        bonus = 2.0 if ligne.lstrip().startswith("#") else (1.5 if li < quart else 1.0)
        brut = _DET_TOKEN.findall(ligne)
        toks = [t.lower() for t in brut]
        for i, t in enumerate(toks):
            if t not in _DET_STOPWORDS and len(t) > 1 and not t.isdigit():
                score[t] = score.get(t, 0.0) + bonus
                forme.setdefault(t, brut[i])
            if i + 1 < len(toks):
                u = toks[i + 1]
                if t not in _DET_STOPWORDS and u not in _DET_STOPWORDS and len(t) > 1 and len(u) > 1:
                    cle = t + " " + u
                    score[cle] = score.get(cle, 0.0) + bonus
                    forme.setdefault(cle, brut[i] + " " + brut[i + 1])
    # un bigramme n'est retenu que s'il se repete (sinon il double un unigramme sans rien apporter)
    candidats = sorted((k for k, v in score.items() if " " not in k or v >= 2.0), key=lambda k: (-score[k], k))
    retenus: list[str] = []
    for k in candidats:
        if len(retenus) >= top:
            break
        mots = k.split()
        if len(mots) == 1 and any(k in r.split() for r in retenus if " " in r):
            continue
        if len(mots) == 2:
            retenus = [r for r in retenus if not (" " not in r and r in mots)]
        retenus.append(k)
    return [forme.get(k, k) for k in retenus[:top]]


# --- Voie deterministe : brouillon identifie -> CANDIDAT (jumelle de candidat_depuis_brouillon, sans LLM) ---------------
_DET_REPUTATION = {"arxiv.org": 15, "sqlite.org": 15, "modelcontextprotocol.io": 15, "rfc-editor.org": 15,
                   "github.com": 14, "docs.docker.com": 14, "docs.python.org": 14, "pypi.org": 12}
_DET_REPUTATION_DEFAUT = 6
_DET_SEUIL_DOUBLON = 0.85
_DET_SEUIL_ESCALADE = 70
_DET_SEUIL_FICHE = 35
_DET_VALEUR = {"escalade_llm": "NOUVEAU", "fiche_validee": "EXPERIENCE", "archive_basse_priorite": "A_ECARTER",
               "hors_sujet": "A_ECARTER", "pertinence_incertaine": "EXPERIENCE"}
# 01/12 soir (decision owner « theme + fragments ») : une veille qui couvre moins de 25 % des mots de son theme est
# HORS SUJET (jamais escaladee : 2 pilotes hors sujet partaient en voie 2 a 72 et 74) ; acronymes de format
# generiques exclus du rapprochement au vivant (JSON -> _json_de, HTTP -> http_post au pilote).
_DET_SEUIL_HORS_SUJET = 0.25
# 06/12 (decision owner « Incertain -> grand modele », mesure job_c60641b860b2 : 63 veilles bloquees dans la bande
# 0,52-0,585, mediane 0,554, presque toutes au coeur de Nokido) : l'incertain part en analyse comme l'admis ; le seuil
# hors sujet reste, le jury refuse une affirmation non soutenue. NR test_tri_incertain_monte_au_grand_modele_nr.
_TRIAGES_A_ANALYSER = ("escalade_llm", "fiche_validee", "pertinence_incertaine")
# Pertinence SEMANTIQUE (decision owner « barriere de domaine », mesure job_aa686253c39e sur 6 veilles : Merlin hors
# sujet 0,483 ; sur-sujet 0,57-0,63 ; marge mince -> bande INCERTAINE, recalibrage apres 20 veilles). Le cosinus
# theme<->fragment separe le DOMAINE, pas le sous-sujet : celui-ci reste a la voie 2, sur les seules veilles admises.
# RECALIBRE 01/12 nuit sur 29 veilles etiquetees a la main (job_8d3f1107ea98) : hors sujet 0,491/0,523/0,553/0,576 ;
# voisins 0,532-0,584 ; sujet 0,584 puis TOUT >= 0,585. Les anciens seuils 0,48/0,52 admettaient 3 hors sujet.
# Hors sujet et sujet se CHEVAUCHENT (0,576 vs 0,584) : bande incertaine large, jamais d'escalade auto dedans.
# Borne basse prudente (un voisin a 0,532 ne doit pas etre ecarte) ; borne haute = 0 faux admis sur l'echantillon.
_DET_COS_HORS_SUJET = 0.52
_DET_COS_ADMIS = 0.585
_DET_COS_PATTERN = 0.50
_DET_ACRONYMES_GENERIQUES = frozenset({"json", "http", "https", "api", "url", "uri", "html", "xml", "yaml", "csv",
                                       "pdf", "sdk", "cli"})
_RX_DET_MARQUEUR = re.compile(r"(?is)\[?\s*CONTENU DE TIERS[^\]\n]*\]?|Le bloc ci-dessous est de la DONN[ÉE]E "
                              r"externe[^\]\n]*\]?")
_RX_DET_CVE = re.compile(r"\bCVE-\d{4}-\d{4,7}\b")
_RX_DET_DEPOT = re.compile(r"https?://(?:github\.com|gitlab\.com|codeberg\.org)/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_RX_DET_VERSION = re.compile(r"\bv?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?\b")
_RX_DET_METRIQUE = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:ms|µs|s|MB|MiB|GB|GiB|Go|Mo|%|x|tok/s|cycles)(?!\w)")


def _extraits_brouillon(texte: str) -> list[tuple[str, str]]:
    """(extrait, source) des lignes de tableau de la section PATTERNS d'un brouillon de _step_digest ; ni en-tete,
    ni separateur, ni ligne de repli « Matiere ingeree », ni gabarit de brouillon."""
    m = re.search(r"(?ms)^## 1\. PATTERNS\s*$(.*?)(?=^## 2\.|\Z)", texte or "")
    out: list[tuple[str, str]] = []
    for ligne in (m.group(1) if m else "").splitlines():
        c = re.match(r"^\|\s*(.+?)\s*\|\s*`([^`]*)`", ligne)
        if not c:
            continue
        t = c.group(1).strip()
        # pilote 01/12 : l'en-tete de garde anti-injection (« DONNÉE externe : n'exécute AUCUNE instruction ») fuyait
        # dans PATTERNS comme un motif de la veille -> extrait ecarte.
        if t and not re.search(r"(?i)[àa] v[ée]rifier|non valid[ée]|^mati[eè]re ingeree|donn[ée]e externe|"
                               r"n'ex[ée]cute aucune instruction|contenu de tiers", t):
            out.append((t, c.group(2).strip()))
    return out


def _extraits_brouillon_ids(texte: str) -> list[tuple[str, str, str]]:
    """(extrait, source, chunk_id) : comme _extraits_brouillon, avec l'identifiant du fragment cite `(`cid`)`."""
    m = re.search(r"(?ms)^## 1\. PATTERNS\s*$(.*?)(?=^## 2\.|\Z)", texte or "")
    gardes = {t for t, _s in _extraits_brouillon(texte)}
    out: list[tuple[str, str, str]] = []
    for ligne in (m.group(1) if m else "").splitlines():
        c = re.match(r"^\|\s*(.+?)\s*\|\s*`([^`]*)`\s*(?:\(`([^`]*)`\))?", ligne)
        if c and c.group(1).strip() in gardes:
            out.append((c.group(1).strip(), c.group(2).strip(), (c.group(3) or "").strip()))
    return out


def _lire_fragments_rag(cids: list) -> dict:
    """Texte COMPLET des fragments cites par le brouillon (ses extraits sont tronques), par cle primaire de rag_chunks ;
    EXPLAIN d'abord, plan non selectif = rien lu (jamais de balayage)."""
    ids = [c for c in dict.fromkeys(cids) if c][:50]
    if not ids:
        return {}
    conn = _get_conn()
    try:
        sql = "SELECT id, text FROM rag_chunks WHERE id IN (%s)" % ",".join("?" * len(ids))
        if _plan_lecture_refuse([str(r[-1]) for r in conn.execute("EXPLAIN QUERY PLAN " + sql, ids)]):
            return {}
        return {str(i): str(t or "") for i, t in conn.execute(sql, ids)}
    finally:
        conn.close()


def _jetons_theme(texte: str) -> set:
    return {t for t in re.split(r"[^a-z0-9]+", (texte or "").lower())
            if len(t) >= 3 and not t.isdigit() and t not in _DET_STOPWORDS}


def _embed_local_strict(textes: list, timeout: float = 120.0) -> list:
    """Embeddings BGE-M3 par l'embedder LOCAL :8099 SEUL (decision owner 01/12) : jamais la cascade de
    forge_embed_router (embed_batch se replie texte par texte vers des fournisseurs cloud). Reveil declare
    (embed.wanted) ; echec = exception, la pertinence est alors ILLISIBLE, jamais devinee."""
    from nokido_agent.app import forge_embed_router as _er

    # piege 16/09 « politique a N chemins » : la porte du corps s'applique AUSSI a ce chemin direct ; un role local
    # ferme par choix (DISABLED_BY_POLICY) n'est pas une panne (RESOURCE_UNAVAILABLE) : refus immediat, pas de reveil.
    if not _er._role_embed_local_autorise():
        raise RuntimeError("embedder local DISABLED_BY_POLICY (politique d'embedding du corps)")
    _er.declare_embed_wanted(600.0)
    dernier = None
    for _ in range(12):
        try:
            data = _er._post_embeddings_8099([str(t)[:2000] for t in textes], timeout)["data"]
            vecs = [d["embedding"] for d in sorted(data, key=lambda x: x.get("index", 0))]
            if len(vecs) == len(textes):
                return vecs
            dernier = "reponse incomplete (%d/%d)" % (len(vecs), len(textes))
        except Exception as exc:  # noqa: BLE001 - reveil en cours : nouvelle tentative, puis ILLISIBLE
            dernier = "%s: %s" % (type(exc).__name__, exc)
        __import__("time").sleep(5)
    raise RuntimeError("embedder local ILLISIBLE (%s)" % dernier)


def _lsh_conn(chemin):
    """Magasin MinHash/LSH a part (jamais %NOKIDO_DATA%/embeddings.db) : signature par veille + index des bandes."""
    import sqlite3
    p = Path(chemin)
    p.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(p), timeout=10)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS digest_sig (job_id TEXT PRIMARY KEY, sig BLOB NOT NULL, "
              "brouillon_sha12 TEXT, created_at TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS digest_bande (bande TEXT NOT NULL, job_id TEXT NOT NULL, "
              "PRIMARY KEY (bande, job_id))")
    c.execute("CREATE INDEX IF NOT EXISTS idx_digest_bande_job ON digest_bande(job_id)")
    return c


def _lsh_voisin(c, sig, cle: str) -> tuple[Optional[str], float]:
    """Plus proche voisin par les SEULES veilles partageant une bande (cle primaire), jamais un balayage ; la veille
    elle-meme (regeneree) n'est pas son propre doublon."""
    import numpy as _np
    bandes = bandes_lsh(sig)
    ph = ",".join("?" * len(bandes))
    ids = sorted({r[0] for r in c.execute(
        f"SELECT job_id FROM digest_bande WHERE bande IN ({ph}) AND job_id != ?", (*bandes, cle))})
    meilleur, jmax = None, 0.0
    for jid in ids:
        row = c.execute("SELECT sig FROM digest_sig WHERE job_id = ?", (jid,)).fetchone()
        if row:
            j = jaccard_estime(sig, _np.frombuffer(row[0], dtype=_np.uint32))
            if j > jmax:
                meilleur, jmax = jid, j
    return meilleur, jmax


def _lsh_enregistrer(c, sig, cle: str, sha: str) -> None:
    import numpy as _np
    c.execute("DELETE FROM digest_bande WHERE job_id = ?", (cle,))
    c.execute("INSERT OR REPLACE INTO digest_sig VALUES (?,?,?,?)",
              (cle, _np.asarray(sig, dtype=_np.uint32).tobytes(), sha, datetime.now(tz=timezone.utc).isoformat()))
    c.executemany("INSERT OR IGNORE INTO digest_bande VALUES (?,?)", [(b, cle) for b in bandes_lsh(sig)])
    c.commit()


def _reputation_source(url: str) -> int:
    from urllib.parse import urlparse
    hote = (urlparse(url).netloc or "").lower().split("@")[-1].split(":")[0]
    hote = hote[4:] if hote.startswith("www.") else hote
    return max([v for d, v in _DET_REPUTATION.items() if hote == d or hote.endswith("." + d)] or
               [_DET_REPUTATION_DEFAUT])


def score_deterministe(matiere: str, sources: list, n_vivant: int, max_jaccard: float,
                       couverture: float = 1.0) -> dict:
    """Score 0-100 reproductible, formule reequilibree par l'owner (01/12 soir) : nouveaute 30 (MinHash) + pertinence
    au theme 20 (part des mots du theme presents) + rattachement au vivant 20 + densite technique 15 + source 15."""
    brut = (matiere or "") + "\n" + " ".join(sources or [])
    n_code = (matiere or "").count("```") // 2
    densite = min(15, min(5, 3 * n_code) + (5 if _RX_DET_CVE.search(brut) else 0)
                  + (3 if _RX_DET_DEPOT.search(brut) else 0) + (3 if _RX_DET_METRIQUE.search(matiere or "") else 0)
                  + (2 if _RX_DET_VERSION.search(matiere or "") else 0))
    s = {"nouveaute": int(round(30 * (1.0 - float(max_jaccard)))),
         "pertinence": int(round(20 * max(0.0, min(1.0, float(couverture))))),
         "taxonomie": min(20, 7 * int(n_vivant)), "densite_technique": densite,
         "source": max([_reputation_source(u) for u in sources or [] if u] or [_DET_REPUTATION_DEFAUT])}
    s["total"] = s["nouveaute"] + s["pertinence"] + s["taxonomie"] + s["densite_technique"] + s["source"]
    return s


def _triage_deterministe(total: int, max_jaccard: float, couverture: float = 1.0,
                         etat: Optional[str] = None) -> str:
    """`etat` (pertinence semantique) : hors_sujet / incertain / admis ; None = repli lexical (couverture)."""
    if max_jaccard >= _DET_SEUIL_DOUBLON:
        return "doublon_probable"
    if etat == "hors_sujet" or (etat is None and couverture < _DET_SEUIL_HORS_SUJET):
        return "hors_sujet"
    if etat == "incertain":
        return "pertinence_incertaine"
    if total >= _DET_SEUIL_ESCALADE:
        return "escalade_llm"
    return "fiche_validee" if total >= _DET_SEUIL_FICHE else "archive_basse_priorite"


def _premiere_definition(chemin: Path, jetons):
    """(ligne, nom) de la premiere def/classe dont le nom PORTE un des `jetons`, sinon None : jamais de repli sur la
    ligne 1 ni sur une definition sans rapport (pilote 01/12). Lecture AST d'UN fichier designe."""
    import ast as _ast
    try:
        arbre = _ast.parse(chemin.read_text(encoding="utf-8", errors="replace"))
    except (SyntaxError, ValueError, OSError):
        return None
    defs = sorted((n.lineno, n.name) for n in _ast.walk(arbre)
                  if isinstance(n, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)))

    def _composants(nom: str) -> set:
        # COMPOSANTS du nom, jamais une sous-chaine (pilote 01/12 : REST trouvait cmd_rekey_RESTaurer) :
        # McpHttp -> mcp, http ; GeminiMCPProxy -> gemini, mcp, proxy ; _fetch_mcp_tools -> fetch, mcp, tools.
        n = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", nom)
        n = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", n)
        return {c for c in n.lower().split("_") if c}

    return next(((ligne, nom) for ligne, nom in defs if _composants(nom) & set(jetons)), None)


def _contexte_deterministe(titre: str, mots: list, *, racine=None, introspect_fn=None, limite: int = 12,
                           matiere: str = "") -> list:
    """Confrontation au vivant SANS LLM. Pilote 01/12 (job_e533be22ff45) : introspect sur un titre en langage naturel
    rendait 0 emplacement (il cherche des identifiants). (1) introspect sur le titre PUIS sur les mots-cles extraits ;
    (2) a defaut, carte des organes (sandbox/workspace/organ_map_full.json, module_organ) : un module n'est rapproche
    que par un jeton IDENTIFIANT de la veille (acronyme en capitales, ou jeton porteur de chiffre, `_` ou `.`) ou par
    au moins 2 jetons communs, ET si une definition porte le jeton (AST) ; au plus 3 modules. Mesure job_cbb8af6ecdbf :
    la rarete dans les noms de modules ne mesure pas la genericite (« model » df 7, « mcp » df 33) -- un mot anglais
    capitalise (« Model ») rapprochait _invalidate_dt_model, after_model_hook... Ordre deterministe."""
    racine = Path(racine) if racine is not None else _racine_depot()
    fn = introspect_fn or _contexte_du_vivant
    out: list = []
    for q in (titre or "", " ".join(str(m) for m in (mots or [])[:5])):
        if q.strip():
            for c in fn(q) or []:
                if c not in out:
                    out.append(c)
    if out:
        return out[:limite]
    try:
        carte = json.loads((racine / "sandbox" / "workspace" / "organ_map_full.json")
                           .read_text(encoding="utf-8")).get("module_organ") or {}
    except (OSError, ValueError):
        return []
    surfaces = [str(m) for m in (mots or [])] + [matiere or ""]
    # acronymes de 3 caracteres et plus (MCP, EDA, RTL, REST) : AI, CI, ML sont generiques (pilote 01/12 :
    # « AI » -> forge_dispatch_ai, « CI » -> ci_local._pid_ci_vivant)
    identifiants = {a.lower() for s in surfaces for a in re.findall(r"\b[A-Z][A-Z0-9]{2,9}\b", s)}
    identifiants |= {t.lower() for s in (str(m) for m in (mots or [])) for t in re.findall(r"[\w.]+", s)
                     if re.search(r"[\d_.]", t) and len(t) >= 3}
    jetons = {t for m in (mots or []) for t in re.split(r"[^a-z0-9]+", str(m).lower())
              if len(t) >= 3 and t not in _DET_STOPWORDS} | identifiants
    identifiants -= _DET_ACRONYMES_GENERIQUES
    jetons -= _DET_ACRONYMES_GENERIQUES
    classes = []
    for mod, organe in carte.items():
        commun = (set(Path(str(mod)).stem.lower().split("_")) - {"forge"}) & jetons
        if commun and (commun & identifiants or len(commun) >= 2):
            classes.append((-len(commun), str(mod), str(organe), sorted(commun)))
    for _n, mod, organe, commun in sorted(classes):
        for dossier in ("app", "tools"):
            p = racine / dossier / mod
            if p.is_file():
                d = _premiere_definition(p, commun)
                if d is not None:
                    out.append(f"{dossier}/{mod}:{d[0]} {d[1]} ({organe})")
                break
        if len(out) >= min(limite, 3):
            break
    return out


def candidat_deterministe(brouillon, *, racine=None, contexte_fn=None, lsh_db=None, fiche: Optional[str] = None,
                          timeout: Optional[int] = None, lire_fragments_fn=None, embed_fn=None) -> dict:
    """Voie DETERMINISTE (owner 01/12) : brouillon IDENTIFIE -> CANDIDAT en zone candidats, sans LLM. PATTERNS =
    LexRank extractif verbatim et source ; NOKIDO_EXISTING = contexte du vivant dont chaque fichier:ligne est VERIFIE
    sur disque ; score + triage deterministes ; doublon (Jaccard >= 0.85) ni ecrit ni enregistre ; sans
    confrontation au vivant possible : INCOMPLET. La promotion reste a promouvoir_candidat (controles inchanges).
    NR tests/nr/test_candidat_deterministe_nr.py. Statuts : CANDIDAT, DOUBLON, INCOMPLET.
    `timeout` : accepte pour la signature de vague_candidats(candidat_fn=...), sans effet (aucun modele appele)."""
    racine = Path(racine) if racine is not None else _racine_depot()
    br = Path(brouillon)
    if not br.is_file():
        return {"statut": "INCOMPLET", "raison": f"brouillon introuvable : {br}"}
    try:
        rel = br.resolve().relative_to(racine.resolve()).as_posix()
    except ValueError:
        return {"statut": "INCOMPLET", "raison": f"brouillon hors depot : {br}"}
    texte = br.read_text(encoding="utf-8", errors="replace")
    sha = empreinte_brouillon(br)
    refs = re.findall(r"\bwj_[0-9a-f]{6,}\b", texte)
    job_id = refs[0] if refs else None
    titre = next((l.lstrip("# ").strip() for l in texte.splitlines() if l.startswith("#")), br.stem)
    titre = re.sub(r"(?i)^brouillon\s+pipeline\s+b\s*[—-]\s*", "", titre)
    triples = _extraits_brouillon_ids(texte)
    if not triples:
        return {"statut": "INCOMPLET", "raison": "matiere vide : aucun extrait dans PATTERNS du brouillon"}
    # fragments COMPLETS (les extraits du brouillon sont tronques) : par cle primaire, seulement dans le vrai depot
    # (un banc sur racine temporaire n'interroge jamais la base vivante) ; illisible = extraits, et c'est DIT.
    lire = lire_fragments_fn
    if lire is None and racine.resolve() == _racine_depot().resolve():
        lire = _lire_fragments_rag
    complets: dict = {}
    if lire is not None:
        try:
            complets = lire([c for _t, _s, c in triples if c]) or {}
        except Exception as exc:  # noqa: BLE001 - lecture impossible : extraits du brouillon, provenance dite
            logging.getLogger(__name__).warning("voie deterministe : fragments complets ILLISIBLES (%s)",
                                                type(exc).__name__)
            complets = {}
    extraits = []
    for t, s, c in triples:
        plein = _RX_DET_MARQUEUR.sub(" ", complets.get(c) or "").strip()
        extraits.append((re.sub(r"\s+", " ", plein) if plein else t, s))
    provenance_matiere = "fragments complets (rag_chunks)" if complets else "extraits du brouillon"
    matiere = "\n\n".join(t for t, _s in extraits)
    theme = _jetons_theme(re.sub(r"\(\d{4}-\d{2}-\d{2}\)", " ", titre))
    couverture = (len(theme & _jetons_theme(matiere)) / len(theme)) if theme else 1.0
    pertinents = [(t, s) for t, s in extraits if _jetons_theme(t) & theme] if theme else list(extraits)
    # pertinence SEMANTIQUE (embedder local), seulement dans le vrai depot ou si injectee ; illisible = INCOMPLET
    emb = embed_fn
    if emb is None and racine.resolve() == _racine_depot().resolve():
        emb = _embed_local_strict
    etat_pert, cos_moy = None, None
    if emb is not None:
        import numpy as _np
        theme_txt = re.sub(r"\(\d{4}-\d{2}-\d{2}\)", " ", titre).strip()
        try:
            vecs = _np.asarray(emb([theme_txt] + [t for t, _s in extraits]), dtype=float)
        except Exception as exc:  # noqa: BLE001 - la pertinence ne se devine pas
            # DISABLED_BY_POLICY != RESOURCE_UNAVAILABLE (constitution) : un choix du corps n'est pas une panne
            motif = "pertinence NON MESUREE (choix du corps)" if "DISABLED_BY_POLICY" in str(exc) else \
                "pertinence ILLISIBLE"
            return {"statut": "INCOMPLET", "raison": "%s : %s" % (motif, exc)}
        normes = _np.linalg.norm(vecs, axis=1)
        normes[normes == 0] = 1.0
        sims = [float(x) for x in (vecs[1:] @ vecs[0]) / (normes[1:] * normes[0])]
        cos_moy = float(_np.mean(sorted(sims, reverse=True)[:3])) if sims else 0.0
        etat_pert = ("hors_sujet" if cos_moy < _DET_COS_HORS_SUJET
                     else "incertain" if cos_moy < _DET_COS_ADMIS else "admis")
        pertinents = [ts for ts, c in sorted(zip(extraits, sims), key=lambda x: -x[1]) if c >= _DET_COS_PATTERN]
        couverture = max(0.0, min(1.0, (cos_moy - 0.40) / 0.25))
    cos_txt = ("%.3f" % cos_moy) if cos_moy is not None else "n/a"
    dit_pert = (f"(cos moyen top-3 {cos_txt}, embedder local BGE-M3)" if cos_moy is not None
                else f"(theme couvert a {int(round(100 * couverture))} %)")
    mots = mots_cles_deterministes(matiere, top=8)
    brut = (contexte_fn(titre) if contexte_fn is not None
            else _contexte_deterministe(titre, mots, racine=racine, matiere=matiere))
    citations: list[str] = []
    for c in brut or []:
        m = _RX_CITATION_VIVANT.search(str(c))
        if not m:
            continue
        p = racine / m.group(1)
        if p.is_file() and int(m.group(2)) <= len(p.read_text(encoding="utf-8", errors="replace").splitlines()):
            citations.append(str(c))
    if not citations:
        return {"statut": "INCOMPLET", "raison": "aucune confrontation au vivant possible (contexte du vivant vide "
                                                 "ou citations absentes du disque)"}
    sig = minhash_signature(matiere)
    cle = job_id or rel
    conn_l = _lsh_conn(lsh_db if lsh_db is not None else racine / "sandbox" / "veille_digest_lsh.db")
    try:
        voisin, jmax = _lsh_voisin(conn_l, sig, cle)
        sources = sorted({s for _t, s in extraits if s})
        score = score_deterministe(matiere, sources, len(citations), jmax, couverture)
        triage = _triage_deterministe(score["total"], jmax, couverture, etat_pert)
        base = {"score": score, "triage": triage, "voisin": voisin, "jaccard": jmax, "brouillon_sha12": sha}
        if triage == "doublon_probable":
            return {"statut": "DOUBLON", **base}
        # PATTERNS : phrases des seuls extraits qui partagent un mot du theme ; hors sujet = apercu de ce qui a ete
        # ingere (3 phrases), pour que la decision A_ECARTER se lise
        base_patterns = "\n\n".join(t for t, _s in pertinents) if (pertinents and triage != "hors_sujet") else matiere
        phrases = lexrank_extractif(base_patterns, n=3 if triage == "hors_sujet" else 5)
        if triage != "hors_sujet" and theme and etat_pert is None:
            phrases = [p for p in phrases if _jetons_theme(p) & theme] or phrases
        source_de = {p: next((s for t, s in extraits if p in t), "") for p in phrases}
        orphelins = [k for k in mots if not any(k.lower() in c.lower() for c in citations)][:5]
        ref = job_id or "watch:" + rel
        lignes = ["## PATTERNS"] + [f"- {p} (source: {source_de[p] or ref})" for p in phrases]
        lignes += ["", "## NOKIDO_EXISTING"] + [f"- `{c.split(' ', 1)[0]}` {c.split(' ', 1)[1] if ' ' in c else ''}".rstrip()
                                                 for c in citations]
        lignes += ["", "## EVIDENCE",
                   f"- [OBSERVED] « {phrases[0][:220] if phrases else extraits[0][0][:220]} » extrait verbatim des "
                   f"{provenance_matiere} (source: {ref})",
                   f"- [OBSERVED] score deterministe {score['total']}/100 = nouveaute {score['nouveaute']} + pertinence "
                   f"{score['pertinence']} {dit_pert} + vivant "
                   f"{score['taxonomie']} + densite technique {score['densite_technique']} + source {score['source']}, "
                   f"triage {triage} (source: deterministe_v1, {rel}@{sha})",
                   f"- [OBSERVED] {len(citations)} emplacement(s) du code relie(s) "
                   # provenance EXACTE (pilote 01/12) : la carte des organes suffixe chaque citation par « (organe) »
                   f"{'par la carte des organes (definition portant le jeton, AST)' if all(c.rstrip().endswith(')') for c in citations) else 'par introspect'}"
                   f", existence verifiee sur disque (source: {citations[0].split(' ', 1)[0]})"]
        lignes += ["", "## GAPS"] + ([f"- mot-cle « {k} » sans emplacement correspondant dans le code cite" for k in orphelins]
                                     or ["- aucun mot-cle orphelin : chacun recoupe un emplacement cite"])
        experience = {
            "escalade_llm": f"- escalade voie 2 : lecture abstractive deleguee, bornee par ce candidat ({rel}@{sha}), "
                            f"score {score['total']} >= {_DET_SEUIL_ESCALADE}",
            "fiche_validee": f"- rejouer sur fixture locale le motif le mieux classe contre `{citations[0].split(' ', 1)[0]}` "
                             "(0 reseau, 0 ecriture dans V:)",
            "archive_basse_priorite": f"- aucune : score {score['total']} sous le seuil {_DET_SEUIL_FICHE}",
            "hors_sujet": f"- aucune : matiere hors du theme {dit_pert}, relancer la veille sur de meilleures sources "
                          "plutot que la digerer",
            "pertinence_incertaine": f"- escalade au grand modele : pertinence INCERTAINE (cos moyen {cos_txt}, "
                                     f"bande {_DET_COS_HORS_SUJET}-{_DET_COS_ADMIS}) ; le jury tranche le sous-sujet "
                                     "(decision owner 06/12)",
        }[triage]
        lignes += ["", "## MINIMAL_EXPERIMENT", experience,
                   "", "## NR", "- deux digestions du meme brouillon rendent la meme fiche "
                                "(tests/nr/test_candidat_deterministe_nr.py)",
                   "", "## DECISION", f"- valeur: {_DET_VALEUR[triage]}",
                   f"- triage {triage} de {ref} par la voie deterministe de l'organe"]
        corps = "\n".join(lignes) + "\n"
        ok_f, raison_f = valider_contenu_fiche_pipeline_b(corps, job_id=job_id, exiger_ref_veille=True)
        if not ok_f:
            return {"statut": "INCOMPLET", "raison": f"forme : {raison_f}", **base}
        manques = _controles_promotion(corps, racine)
        if manques:
            return {"statut": "INCOMPLET", "raison": " ; ".join(manques), **base}
        nom = fiche or f"fiche_{_slug_veille(titre, 50)}_{datetime.now().strftime('%Y-%m-%d')}.md"
        entete = "\n".join(["---", f"brouillon: {rel}", f"brouillon_sha12: {sha}", "modele: deterministe_v1",
                            f"provenance: {SURFACE_ORGANE_VEILLE} deterministe", f"fiche: {nom}",
                            f"job_id: {job_id or ''}", "---"])
        cible = racine / "docs" / "veilles" / ZONE_CANDIDATS / f"{br.stem}__deterministe.md"
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(entete + "\n" + corps, encoding="utf-8")
        _lsh_enregistrer(conn_l, sig, cle, sha)
        return {"statut": "CANDIDAT", "candidat": str(cible), "fiche": nom, **base}
    finally:
        conn_l.close()


def _step_digest(conn, job_id: str, theme: str, *,
                 docs_dir: Optional[Path] = None, llm_fn=None) -> dict:
    """8e etape (DigestAgent) : produit un BROUILLON de fiche Pipeline B a partir des fragments ingeres.

    Lecture ciblee par `(domain='watch_veille', role_hint='veille:<theme[:30]>')` — JAMAIS de balayage
    global de %NOKIDO_DATA%/embeddings.db ni de RAGEngine. Modele LLM : voie souveraine locale uniquement
    (`llm_fn` injectable ou `_llm_local`), repli extractif deterministe sans appel cloud.
    Ne marque JAMAIS `completed` a partir d'un brouillon : seul une fiche validee sous `docs/veilles/`
    permet `completed` ; sinon le verdict reste `ingere_non_digere`.
    """
    role_hint = f"veille:{(theme or '')[:30]}"
    chunks: list[tuple[str, str, str]] = []
    provenance = "illisible"
    theme_score = theme  # veille adoptee : ses termes s'y ajoutent pour classer les extraits
    # 25/11 (morphologie cible lot 1, NR test_schema_guard_ingestion_nr) : meme garde que _step_ingest -- une colonne
    # manquante fait ECHOUER l'etape (PRAGMA, jamais un balayage) au lieu d'un brouillon vide silencieux.
    try:
        _cols = {r[1] for r in conn.execute("PRAGMA table_info(rag_chunks)").fetchall()}
    except Exception as _e:  # noqa: BLE001 - schema illisible : on le DIT, pas de brouillon
        return {"ok": False, "job_id": job_id, "reason": "schema_rag_illisible: %s" % _e, "draft_path": None,
                "n_chunks": 0}
    _manquantes = {"id", "text", "source", "domain", "role_hint"} - _cols
    if _cols and _manquantes:
        __import__("logging").getLogger(__name__).warning("digest %s : schema rag_chunks incomplet %s",
                                                          job_id, sorted(_manquantes))
        return {"ok": False, "job_id": job_id, "draft_path": None, "n_chunks": 0,
                "reason": "schema_rag_incomplet: colonnes manquantes %s" % sorted(_manquantes)}
    bilan_lecture: dict = {"raison": "lecture en echec"}  # NR test_digest_lecture_integrale_nr : toujours defini
    try:
        # 25/11 (NR test_digest_lit_la_colonne_text_nr) : la colonne est `text` (ecrite par _step_ingest) ; `content`
        # n'existe pas -> erreur SQL avalee -> chunks_lus=0 sur 263 ingeres, 4 brouillons vides. L'echec est DIT.
        urls = _urls_du_job(conn, job_id)
        rows = []
        if urls:
            bilan_lecture = {}
            rows = _lire_sources_du_job(conn, urls, bilan=bilan_lecture)
            provenance = "sources_du_job"
        if not rows:
            adopte = _adoption_du_job(conn, job_id)
            if adopte:
                bilan_lecture = {}
                rows = _lire_prefixes_adoptes(conn, adopte, actif="active" in _cols, bilan=bilan_lecture)
                provenance = "prefixes_adoptes"
                theme_score = " ".join([theme or ""] + adopte["termes"])
        if not rows:
            rows = conn.execute(_SQL_DIGEST_ROLE, (role_hint,)).fetchall()
            provenance = "role_hint_partage"
            bilan_lecture = {"lus": len(rows), "raison": "repli role_hint, LIMIT 120, non compte"}
        chunks = [(str(r[0]), str(r[1] or ""), str(r[2] or "")) for r in rows]
    except Exception as _e:  # noqa: BLE001 - lecture impossible : brouillon sans extrait, cause journalisee
        __import__("logging").getLogger(__name__).warning("digest %s : lecture des fragments IMPOSSIBLE (%s)",
                                                          job_id, _e)
        chunks = []

    n_ingested = 0
    n_stored = 0
    try:
        jrow = conn.execute(
            "SELECT n_ingested, n_stored FROM watch_jobs WHERE id=?",
            (job_id,),
        ).fetchone()
        if jrow:
            n_ingested = int(jrow[0] or 0)
            n_stored = int(jrow[1] or 0)
    except Exception as _e:  # noqa: BLE001 - compteurs illisibles : 0, cause journalisee
        __import__("logging").getLogger(__name__).warning("digest %s : compteurs watch_jobs illisibles (%s)",
                                                          job_id, _e)

    if not chunks and n_ingested <= 0 and n_stored <= 0:
        return {
            "ok": False,
            "job_id": job_id,
            "reason": "aucun_fragment",
            "draft_path": None,
            "n_chunks": 0,
        }

    # Extraction de motifs depuis les fragments reels (local souverain uniquement, jamais de cloud non filtre).
    extraits_lignes: list[str] = []
    # 04/12 (revue owner n°4, provenance) : page(s) des fragments PDF, posees en meta par _step_ingest, lues par CLE
    # PRIMAIRE par paquets de 500 (jamais un balayage, NR) ; illisible ou absente = pas de page, jamais devinee.
    pages_par_id: dict = {}
    try:
        for _k in range(0, len(chunks), 500):
            _ids = [c[0] for c in chunks[_k:_k + 500]]
            for _cid, _meta in conn.execute(_SQL_DIGEST_PAGES.format(ph=",".join("?" * len(_ids))), _ids):
                _p = (json.loads(_meta) if _meta else {}).get("pages")
                if _p:
                    pages_par_id[str(_cid)] = _p
    except Exception as _e:  # noqa: BLE001 -- DIT ci-dessous ; le digest continue sans pages
        __import__("logging").getLogger(__name__).warning("digest %s : pages des fragments illisibles (%s)",
                                                          job_id, _e)
    classes = sorted(((_densite_prose(txt, theme_score), i, cid, src, txt) for i, (cid, src, txt) in enumerate(chunks)),
                     key=lambda x: (-x[0], x[1]))
    retenus = [(cid, src, txt) for score, _i, cid, src, txt in classes if score > 0][:12]
    for cid, src, txt in retenus:
        extraits_lignes.append(f"| {_extrait_propre(txt)} | `{src}` (`{cid}`) |")
    if not extraits_lignes:
        extraits_lignes.append(f"| Matiere ingeree (n_ingested={n_ingested}, n_stored={n_stored}) | `{role_hint}` |")

    synthese_locale = ""
    if llm_fn is not None and retenus:
        try:
            prompt = (
                f"Resume en 3 puces factuelles (sans inventer) les motifs techniques des fragments "
                f"de la veille '{theme}' ({job_id}) :\n"
                + "\n".join(f"- [{src}] {_extrait_propre(txt, 260)}" for _, src, txt in retenus[:8])
            )
            synthese_locale = str(llm_fn(prompt) or "").strip()
        except Exception:  # noqa: BLE001
            synthese_locale = ""

    base_docs = Path(docs_dir) if docs_dir is not None else (ROOT / "docs" / "veilles")
    brouillons_dir = base_docs / "brouillons"
    brouillons_dir.mkdir(parents=True, exist_ok=True)
    date_jour = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d")
    draft_path = brouillons_dir / f"brouillon_{job_id}_{_slug_veille(theme)}_{date_jour}.md"

    bloc_synthese = (f"\n### Synthese locale souveraine\n{synthese_locale}\n") if synthese_locale else ""
    # 04/12 NR test_digest_extraits_propres_nr : la matiere reprenait TOUS les fragments, y compris le bruit de page
    # sans prose (formulaire de connexion « Lozinka: * Zapamti me »), devenu preuve E<n>. Meme critere que les
    # extraits (_densite_prose > 0) ; l'ecart est DIT avec son nombre, jamais silencieux.
    avec_prose = [(cid, src, txt) for score, _i, cid, src, txt in sorted(classes, key=lambda x: x[1]) if score > 0]
    # 05/12 etape 1 : tri deterministe multi-sources (doublons, tour de role, fragments entiers), puis la section
    # porte TOUT le retenu (budget deja tenu par le tri) ; les ecarts sont dits avec leurs identifiants.
    retenus_m, bilan_m = choisir_matiere_veille(avec_prose, theme_score, _budget_matiere_veille() * _LOTS_MAX_ETAGE)  # 06/12 etage
    section_matiere = _section_matiere(retenus_m, budget=10 ** 9, pages=pages_par_id)
    section_matiere += ("\n_tri deterministe : %d fragment(s) avec prose, %d doublon(s) ecarte(s), %d retenu(s) de "
                        "%d/%d source(s), %d ecarte(s) au budget %d car.%s_\n"
                        % (bilan_m["disponibles"], bilan_m["doublons"], bilan_m["retenus"],
                           bilan_m["sources_representees"], bilan_m["sources_totales"],
                           len(bilan_m["ecartes_budget"]), bilan_m["budget"],
                           (" : " + ", ".join(bilan_m["ecartes_budget"][:40])
                            + (" ..." if len(bilan_m["ecartes_budget"]) > 40 else ""))
                           if bilan_m["ecartes_budget"] else ""))
    if len(chunks) > len(avec_prose):
        section_matiere += ("\n_%d fragment(s) sans prose ecarte(s) de la matiere (menus, formulaires, bruit de "
                            "page)._\n" % (len(chunks) - len(avec_prose)))
    contenu = (
        f"# Brouillon Pipeline B — {theme} ({date_jour})\n\n"
        f"> **BROUILLON — NON VALIDÉ** · généré par `DigestAgent` (`{ORGANE_DIGESTION}`)\n"
        f"> Veille : `{job_id}` · `n_ingested={n_ingested}` · `n_stored={n_stored}` · `chunks_lus={len(chunks)}`"
        f" · `{_ligne_lecture_digest(bilan_lecture)}` · `provenance={provenance}`\n"
        f"> Contrat : `{MODELE_FICHE_PIPELINE_B}` (PATTERNS → NOKIDO_EXISTING → EVIDENCE → GAPS → MINIMAL_EXPERIMENT → NR → DECISION).\n\n"
        + section_matiere + "\n"
        f"## 1. PATTERNS\n\n"
        f"| Motif / extrait issu des fragments ingeres | Source |\n"
        f"|---|---|\n"
        + "\n".join(extraits_lignes)
        + f"\n{bloc_synthese}\n"
        f"## 2. NOKIDO_EXISTING\n\n"
        f"- **À VÉRIFIER** : aucune surface outillée MCP n'a encore confronté ces motifs au code Nokido "
        f"(attendu : `fichier:ligne`, `importé par N`, statut `VIVANT / DORMANT`).\n\n"
        f"## 3. EVIDENCE\n\n"
        f"| Élément | Niveau |\n"
        f"|---|---|\n"
        f"| Fragments ingérés pour `{job_id}` (`n_ingested={n_ingested}`, `n_stored={n_stored}`) | **MEASURED** ({date_jour}) |\n"
        f"| Confrontation `NOKIDO_EXISTING` | **absent** (À VÉRIFIER) |\n\n"
        f"## 4. GAPS\n\n"
        f"- **À VÉRIFIER** après établissement de `NOKIDO_EXISTING` dans le code.\n\n"
        f"## 5. MINIMAL_EXPERIMENT\n\n"
        f"- À définir sans écrivain RAG (fixture locale, 0 réseau).\n\n"
        f"## 6. NR\n\n"
        f"- À définir sur fixture (0 réseau, 0 écriture dans `V:`).\n\n"
        f"## 7. DECISION\n\n"
        f"- **EN ATTENTE (`ingere_non_digere`)** : valider ce brouillon en fiche committée sous `docs/veilles/fiche_*.md` "
        f"citant `{job_id}`, puis appeler `revalider_verdict_veille('{job_id}')`.\n"
    )
    draft_path.write_text(contenu, encoding="utf-8")

    fiche_ok, _, _ = fiche_pipeline_b_valide(job_id, docs_dir=base_docs)
    verdict = "completed" if fiche_ok else "ingere_non_digere"
    try:
        _update_job(conn, job_id, "done", verdict)
    except Exception as _e:  # noqa: BLE001 - verdict non ecrit : le DIRE (sinon le job reste « en cours »)
        __import__("logging").getLogger(__name__).warning("digest %s : verdict %s NON ecrit (%s)",
                                                          job_id, verdict, _e)
    return {
        "ok": True,
        "job_id": job_id,
        "status": verdict,
        "draft_path": str(draft_path),
        "n_chunks": len(chunks),
        "modele": MODELE_FICHE_PIPELINE_B,
        "provenance": provenance,
    }


# Voie 2 (doctrine option 3) : take-home, superoptimisation, ordonnancement, e-graphs, synthese -> delegation bornee,
# jamais la voie 1 locale (NR test_vague_candidats_nr).
_RE_VOIE2 = re.compile(r"hacker|alphaevolve|cegis|superopt|stoke|souper|vliw|modulo|schedul|ordonnanc|e-?graph|egglog|"
                       r"\begg\b|register alloc|hydride|tree search|take-?home|perfetto|\bisa\b|simd|sygus|cvc5|"
                       r"\babc\b|\baig\b|hash function|retiming|equality sat|pipelining|permutation polynom|"
                       r"anthropic original|misaal|uica|slothy|unison", re.I)


# 03/12 : un INCOMPLET n'ecrit aucun candidat -> sans trace il etait refait a chaque lot et les memes veilles
# theoriques consommaient la limite (vague bloquee). Marque hors zone *.md (jamais lue comme candidat) ; TTL car un
# INCOMPLET peut etre transitoire (embedder :8099 injoignable). NR test_vague_candidats_idempotente_nr.
INCOMPLET_TTL_S = 24 * 3600
_REP_INCOMPLETS = ".incomplets"


def _incomplet_recent(rep_cand: Path, br: Path) -> bool:
    m = rep_cand / _REP_INCOMPLETS / f"{br.stem}.json"
    try:
        mt = m.stat().st_mtime
    except OSError:
        return False
    return mt >= br.stat().st_mtime and (time.time() - mt) < INCOMPLET_TTL_S


def _marquer_incomplet(rep_cand: Path, br: Path, raison) -> None:
    # 07/12 (NR test_incomplet_raison_absente_nr ; 2 incomplets du jour a raison « None ») : une escalade qui rend un
    # resultat sans `raison` ecrivait str(None). Sans cause = DIT (RAISON_ABSENTE), jamais un « None » illisible.
    if raison is None or not str(raison).strip():
        raison = "RAISON_ABSENTE : l'appelant n'a donne aucune cause (resultat d'escalade sans champ raison)"
    try:
        d = rep_cand / _REP_INCOMPLETS
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{br.stem}.json").write_text(json.dumps({"brouillon": br.name, "raison": str(raison)[:400],
                                                       "ts": time.time()}, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:  # marque perdue = retente au prochain lot, jamais un candidat invente
        logger.warning("marque INCOMPLET non ecrite pour %s : %s", br.name, exc)


# 04/12 (owner : « rattrape toutes les veilles depuis mars », NR test_rattrapage_veilles_depuis_nr) : l'organe ne
# digerait que `ingere_non_digere` (49) ; l'audit compte 239 veilles ingerees SANS fiche, surtout `completed*`.
STATUTS_RATTRAPABLES = ("ingere_non_digere", "completed", "completed_partial", "completed_dedup")


def _wj_mentionnes_par_fiche(racine) -> set:
    """Veilles MENTIONNEES par un fiche_*.md (valide ou non) : sert a PROTEGER (jamais de declassement), pas a solder."""
    rep = Path(racine) / "docs" / "veilles"
    vus: set = set()
    if rep.is_dir():
        for f in rep.glob("fiche_*.md"):
            try:
                vus.update(re.findall(r"\bwj_[0-9a-f]{6,}\b", f.read_text(encoding="utf-8", errors="replace")))
            except OSError:  # muet-ok : illisible = non comptee (la garde de disposition relit le statut aussi)
                continue
    return vus


def _wj_avec_fiche(racine) -> set:
    """Veilles SOLDEES par une fiche Pipeline B valide (critique externe 06/12, P0 ; NR
    test_wj_avec_fiche_preuve_canonique_nr). Une MENTION ne solde rien : seuls les fiche_*.md directement sous
    docs/veilles, et pour chaque wj_ cite seulement si valider_fiche_pipeline_b(fiche, job_id=wj) l'accepte. Plan,
    rapport, compte rendu, fiche creuse ou illisible : la veille reste due (jamais TERMINE par un grep)."""
    rep = Path(racine) / "docs" / "veilles"
    vus: set = set()
    if rep.is_dir():
        for f in rep.glob("fiche_*.md"):
            try:
                ids = set(re.findall(r"\bwj_[0-9a-f]{6,}\b", f.read_text(encoding="utf-8", errors="replace")))
            except OSError:  # muet-ok : fiche illisible = non comptee, sa veille reste rattrapable (jamais oubliee)
                continue
            for wj in ids:
                ok, _ = valider_fiche_pipeline_b(f, job_id=wj)
                if ok:
                    vus.add(wj)
    return vus


def veilles_rattrapables(conn, depuis: str, racine=None) -> list:
    """(id, theme) des veilles creees depuis `depuis`, ingestion > 0, statut ingere/complete, SANS fiche promue."""
    racine = Path(racine) if racine is not None else _racine_depot()
    ph = ",".join("?" * len(STATUTS_RATTRAPABLES))
    rows = conn.execute(
        f"SELECT id, theme FROM watch_jobs WHERE status IN ({ph}) AND created_at >= ? "
        "AND COALESCE(n_ingested, 0) > 0 ORDER BY created_at", (*STATUTS_RATTRAPABLES, str(depuis))).fetchall()
    faites = _wj_avec_fiche(racine)
    return [(j, t) for j, t in rows if j not in faites]


def candidat_cli(brouillon, *, fiche: Optional[str] = None, racine=None, timeout: int = 300,
                 redacteurs=None) -> dict:
    """05/12 soir (owner « MCP d'abord, puis tout » ; NR test_candidat_une_veille_cli_nr) : candidat d'UNE veille, sans
    reprendre le rattrapage. Redaction par GRAND modele (owner 05/12 : jamais un petit local sur le dossier), ecrit en
    zone candidats ; la promotion reste a --promouvoir (jury de l'organe)."""
    # 06/12 (decision owner « re-rediger par un grand modele » ; NR test_redaction_par_grand_modele_choisi_au_palier_L) :
    # redacteurs EXPLICITES (Claude/AGY) au palier L de l'organe ; sans choix, la chaine gratuite reste le defaut
    _red = tuple(redacteurs) if redacteurs else _REDACTION_DEFAUT
    _opt = {"taille": "L"}  # NR test_redaction_par_grand_modele_choisi_au_palier_L : palier L, choix ou defaut

    # 06/12 (wj_3629d9b4c6, NR test_refus_redacteur_passe_au_suivant_nr) : un REFUS du redacteur (filtre de securite
    # sur un sujet biomedical) sans aucune section Pipeline B devenait un INCOMPLET « forme » ; c'est un essai RATE,
    # la chaine passe au redacteur suivant (cause FORMAT, debut de la reponse journalise).
    def _forme_fiche(txt):
        return any(re.search(r"(?m)^##\s*%s\b" % re.escape(s), txt or "") for s in SECTIONS_PIPELINE_B)

    def _llm(prompt, **k):
        return _llm_grand_modele(prompt, fournisseurs=_red, timeout=int(k.get("timeout") or timeout),
                                 num_predict=int(k.get("num_predict") or _NUM_PREDICT_FICHE), meta=k.get("meta"),
                                 valide=_forme_fiche, **_opt)
    br = Path(brouillon)
    if not br.is_absolute():  # trusted_script ne tourne pas depuis la racine : chemin relatif = relatif au DEPOT
        br = (Path(racine) if racine is not None else _racine_depot()) / br
    return candidat_depuis_brouillon(br, racine=racine, llm_fn=_llm, fiche=fiche, timeout=timeout)


def _escalade_llm_defaut(br, *, racine=None, timeout: int = 300) -> dict:
    """Voie LLM BORNEE pour un candidat trie `escalade_llm` (decision owner 04/12 « tri deterministe puis LLM ») :
    la voie 1 existante (candidat_depuis_brouillon), avec repli cloud CAVIARDE et relaye (67e20b7ab) quand le local
    est muet. Ecrit `<brouillon>__organe.md`, distinct du candidat deterministe ; la promotion reste a l'organe.
    05/12 soir (owner « corriger la voie puis lancer » ; NR test_l_escalade_transmet_la_provenance) : redaction par
    GRAND modele (doctrine 05/12 : jamais un petit local sur le dossier), meme voie que --candidat."""
    return candidat_cli(br, racine=racine, timeout=timeout)


_REP_REFUS_CONTENU = ".refus_contenu"


def marquer_refus_contenu(rep_cand: Path, candidat: Path, raison) -> None:
    """06/12 (NR test_refus_contenu_relance_analyse_nr) : un candidat refuse a la promotion pour son CONTENU (controles
    (1)..(6)) est marque ; la marque vaut tant qu'aucun candidat plus recent ne la remplace."""
    d = Path(rep_cand) / _REP_REFUS_CONTENU
    d.mkdir(parents=True, exist_ok=True)
    f = d / (Path(candidat).stem + ".json")
    n = refus_contenu_compte(rep_cand, candidat) + 1  # borne : REFUS_MAX refus -> REFUS_REPETE (decision owner)
    f.write_text(json.dumps({"candidat": Path(candidat).name, "raison": str(raison)[:2000], "ts": time.time(), "n": n},
                            ensure_ascii=False), encoding="utf-8")


REFUS_CONTENU_MAX = 3


def refus_contenu_compte(rep_cand: Path, candidat: Path) -> int:
    try:
        return int(json.loads((Path(rep_cand) / _REP_REFUS_CONTENU / (Path(candidat).stem + ".json"))
                              .read_text(encoding="utf-8")).get("n") or 0)
    except (OSError, ValueError):
        return 0


def refus_contenu_courant(rep_cand: Path, candidat: Path) -> bool:
    """Marque de refus de contenu plus recente que le candidat (une nouvelle analyse la perime)."""
    m = Path(rep_cand) / _REP_REFUS_CONTENU / (Path(candidat).stem + ".json")
    try:
        return m.stat().st_mtime >= Path(candidat).stat().st_mtime
    except OSError:
        return False


def _etat_analyse(rep_cand: Path, br: Path) -> Optional[str]:
    """05/12 soir (critique ChatGPT P0, NR test_rattrapage_cycle_de_vie_nr) : etat d'analyse d'un brouillon, lu sur ses
    candidats ecrits APRES lui. None = aucun candidat ; ANALYSE_FAITE = un candidat non mecanique (__organe...) ;
    ECARTE_PAR_TRI = seul le tri existe et son triage est terminal ; ANALYSE_ATTENDUE = seul le tri existe et il
    demande l'analyse (escalade_llm, fiche_validee). Le deterministe est un INTERMEDIAIRE, jamais une analyse faite."""
    if not rep_cand.is_dir():
        return None
    t_br = br.stat().st_mtime
    neufs = [c for c in rep_cand.glob(f"{br.stem}__*.md") if c.stat().st_mtime >= t_br]
    if not neufs:
        return None
    analyses = [c for c in neufs if not c.name.endswith("__deterministe.md")]
    if analyses:
        # 06/12 (NR test_refus_contenu_relance_analyse_nr) : une analyse refusee pour son contenu est a REFAIRE
        dern = max(analyses, key=lambda c: c.stat().st_mtime)
        if not refus_contenu_courant(rep_cand, dern):
            return "ANALYSE_FAITE"
        # borne : la boucle analyse -> refus -> analyse brulait du grand modele a chaque lot
        return "REFUS_REPETE" if refus_contenu_compte(rep_cand, dern) >= REFUS_CONTENU_MAX else "ANALYSE_ATTENDUE"
    det = max(neufs, key=lambda c: c.stat().st_mtime).read_text(encoding="utf-8", errors="replace")
    m = re.search(r"\btriage\s+([a-z_]+)", det)
    triage = m.group(1) if m else ""
    if triage in _TRIAGES_A_ANALYSER:
        return "ANALYSE_ATTENDUE"
    if not triage and not re.search(r"valeur:\s*A_ECARTER", det):
        return "ANALYSE_ATTENDUE"  # triage illisible et non ecarte : on ne clot pas sur une incertitude
    return "ECARTE_PAR_TRI"


# 06/12 (critique ChatGPT P1 ; choix owner « terminal, revisable » ; NR test_disposition_terminale_veille_nr) : une
# veille ecartee restait ingere_non_digere -- rattrapage BLOQUE a vie, dette gonflee, aucune decision ecrite.
DISPOSITIONS_TERMINALES = {"ECARTE_PAR_TRI": "ecartee_par_tri", "REFUS_REPETE": "refus_repete"}
_REP_DISPOSITIONS = ".dispositions"


def _motif_disposition(rep_cand: Path, br: Path, etat: str) -> str:
    """Motif ecrit de la disposition : score et triage du tri deterministe, ou les raisons des refus de contenu."""
    if etat == "ECARTE_PAR_TRI":
        det = Path(rep_cand) / f"{br.stem}__deterministe.md"
        t = det.read_text(encoding="utf-8", errors="replace")[:4000] if det.is_file() else ""
        # format reel : « score deterministe 74/100 = nouveaute 30 + pertinence 6 (...) ..., triage hors_sujet »
        m = re.search(r"score deterministe (\d+)/100\b.*?triage (\w+)", t)
        return "tri deterministe : %s (%s)" % ("score %s/100, triage %s" % m.groups() if m else "triage sans escalade",
                                               det.name)
    raisons = []
    for f in sorted((Path(rep_cand) / _REP_REFUS_CONTENU).glob(f"{br.stem}__*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            raisons.append("%s (n=%s) : %s" % (d.get("candidat"), d.get("n"), str(d.get("raison"))[:300]))
        except (OSError, ValueError):  # muet-ok : marque illisible = dite comme telle, jamais une raison inventee
            raisons.append("%s : marque illisible" % f.name)
    return "refus de contenu repete (%d analyse(s) refusee(s)) : %s" % (REFUS_CONTENU_MAX, " | ".join(raisons))


def disposer_veille(conn, job_id: str, etat: str, motif: str, *, racine=None) -> dict:
    """Disposition TERMINALE et revisable : statut DISPOSITIONS_TERMINALES[etat] si la veille est encore rattrapable
    (jamais une veille citee par une fiche promue), motif et ancien statut ecrits dans candidats/.dispositions/<id>.json."""
    racine = Path(racine) if racine is not None else _racine_depot()
    statut = DISPOSITIONS_TERMINALES[etat]
    row = conn.execute("SELECT status FROM watch_jobs WHERE id=?", (job_id,)).fetchone()
    # 06/12 (critique externe P0) : la PROTECTION contre un declassement reste large (toute fiche_*.md qui la mentionne,
    # meme invalide) ; seul le SOLDE de la file exige la preuve canonique (_wj_avec_fiche). Le doute protege.
    if row is None or row[0] not in STATUTS_RATTRAPABLES or job_id in _wj_mentionnes_par_fiche(racine):
        return {"statut": "NON_APPLIQUEE", "job_id": job_id, "status": row[0] if row else None}
    d = racine / "docs" / "veilles" / ZONE_CANDIDATS / _REP_DISPOSITIONS
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{job_id}.json").write_text(json.dumps(
        {"job_id": job_id, "statut": statut, "ancien_statut": row[0], "motif": str(motif)[:3000],
         "ts": datetime.now(tz=timezone.utc).isoformat()}, ensure_ascii=False), encoding="utf-8")
    cols = {r[1] for r in conn.execute("PRAGMA table_info(watch_jobs)").fetchall()}
    sets, vals = ["status=?"], [statut]
    if "error" in cols:
        sets.append("error=?")
        vals.append(str(motif)[:500])
    if "updated_at" in cols:
        sets.append("updated_at=?")
        vals.append(datetime.now(tz=timezone.utc).isoformat())
    conn.execute("UPDATE watch_jobs SET %s WHERE id=?" % ", ".join(sets), (*vals, job_id))
    conn.commit()
    return {"statut": "DISPOSEE", "job_id": job_id, "status": statut, "motif": str(motif)[:300]}


def rouvrir_veille(conn, job_id: str, *, racine=None) -> dict:
    """Revision d'une disposition terminale : l'ancien statut revient, la veille rentre dans la file."""
    racine = Path(racine) if racine is not None else _racine_depot()
    f = racine / "docs" / "veilles" / ZONE_CANDIDATS / _REP_DISPOSITIONS / f"{job_id}.json"
    if not f.exists():  # 07/12 (NR test_rouvrir_une_veille_deja_rouverte_n_est_pas_illisible) : etat CONNU
        archives = sorted(f.parent.glob(f"{job_id}.rouverte_*.json")) if f.parent.is_dir() else []
        if archives:
            return {"statut": "DEJA_ROUVERTE", "job_id": job_id, "archive": archives[-1].name}
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"statut": "ILLISIBLE", "job_id": job_id, "raison": "%s: %s" % (type(exc).__name__, exc)}
    conn.execute("UPDATE watch_jobs SET status=? WHERE id=? AND status=?",
                 (d.get("ancien_statut") or "ingere_non_digere", job_id, d.get("statut")))
    conn.commit()
    f.replace(f.with_name(f"{job_id}.rouverte_{int(time.time())}.json"))
    return {"statut": "ROUVERTE", "job_id": job_id, "status": d.get("ancien_statut")}


# 06/12 (critique ChatGPT P2 ; NR test_calibration_tri_nr) : on ne savait pas combien de veilles utiles le tri ecarte.
CALIBRATION_CIBLE = 20  # echantillon borne : au-dela, la mesure est faite, le grand modele n'est plus sollicite
_JOURNAL_CALIBRATION = "calibration_tri.jsonl"


def _juge_calibration_defaut(prompt: str) -> str:
    return _llm_grand_modele(prompt, fournisseurs=_GRANDS_REDACTION, timeout=240, num_predict=600,
                             valide=lambda t: bool(_extraire_json_liste(t)))


def _juges_calibration_defaut() -> list:
    """Deux juges INDEPENDANTS (critique externe 06/12, P1) : les chaines du JURY (_JURY_GRANDS : Claude puis
    repli / Gemini puis repli, familles disjointes), jamais deux fois le meme modele. 07/12 (NR
    test_calibration_instrument_nr) : _GRANDS_REDACTION servait de PETITS modeles -> 11/20 calibrations ILLISIBLE."""
    try:
        _reveiller_relais_jures()  # claude_cli / gemini_cli servis hors session owner par le relais :8770
    except Exception as exc:  # noqa: BLE001 - relais injoignable : les chaines retombent sur leurs replis
        logging.getLogger(__name__).warning("calibration : relais des jures injoignable (%s: %s), replis gratuits",
                                            type(exc).__name__, exc)

    def _juge(fournisseurs):
        return lambda prompt: _llm_grand_modele(prompt, fournisseurs=fournisseurs, timeout=240, num_predict=600,
                                                valide=lambda t: bool(_extraire_json_liste(t)))
    return [_juge(list(f)) for f in _JURY_GRANDS]


def _strate_calibration(motif) -> str:
    """Strate d'echantillonnage : bande de score (pas de 20) / triage, lus dans le motif REEL de disposition."""
    # 07/12 (NR test_calibration_instrument_nr) : le motif REEL s'ecrit « tri deterministe : score 85/100, triage X »
    # (ou sans score : « triage sans escalade ») ; l'ancienne regex (« score deterministe ») rendait ?/? partout.
    m = re.search(r"score (?:deterministe )?(\d+)/100\b.*?triage (\w+)", str(motif or ""))
    if not m:
        t = re.search(r"triage (\w+)", str(motif or ""))
        return "?/%s" % t.group(1) if t else "?/?"
    b = min(int(m.group(1)) // 20, 4) * 20
    return "%d-%d/%s" % (b, b + 19 if b < 80 else 100, m.group(2))


def _borne_sup_wilson(k: int, n: int, z: float = 1.96) -> Optional[float]:
    """Borne haute (95 %) de Wilson d'une proportion k/n : 0 faux negatif sur 20 n'est pas un taux nul."""
    if n <= 0:
        return None
    p = k / n
    centre = p + z * z / (2 * n)
    marge = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return round((centre + marge) / (1 + z * z / n), 3)


def calibrer_tri(conn=None, *, racine=None, n: int = 1, juge_fn=None, juges=None,
                 cible: int = CALIBRATION_CIBLE) -> dict:
    """Protocole d'evaluation du tri (critique externe 06/12, P1 ; NR test_calibration_tri_nr). Relit `n` veilles
    ecartee_par_tri non calibrees, choisies dans la STRATE (bande de score, triage) la moins representee. DEUX juges
    independants, a l'AVEUGLE du motif et du verdict du tri, sur LEURS fragments E<n> ; chaque verdict, dans les DEUX
    sens, cite des fragments reels. 2 x APPORTE = FAUX_NEGATIF (veille rouverte) ; 2 x N_APPORTE_PAS = ECART_CONFIRME ;
    desaccord = FAUX_NEGATIF_SUSPECTE (arbitrage, pas de reouverture) ; sinon ILLISIBLE. Un juge muet : rien n'est
    ecrit. Une veille sur cinq est marquee `controle` (jamais pour ajuster les seuils). Le taux porte sa borne haute de
    Wilson ; sous la cible, la mesure est un PILOTE."""
    racine = Path(racine) if racine is not None else _racine_depot()
    if juges is None:
        juges = [juge_fn, juge_fn] if juge_fn is not None else _juges_calibration_defaut()
    d = racine / "docs" / "veilles" / ZONE_CANDIDATS / _REP_DISPOSITIONS
    journal = d / _JOURNAL_CALIBRATION

    def _bilan(etat, faits):
        lignes = []
        try:
            lignes = [json.loads(l) for l in journal.read_text(encoding="utf-8").splitlines() if l.strip()]
        except (OSError, ValueError):  # muet-ok : journal absent = aucune calibration encore
            pass
        fn = sum(1 for e in lignes if e.get("verdict") == "FAUX_NEGATIF")
        ok = sum(1 for e in lignes if e.get("verdict") == "ECART_CONFIRME")
        dz = sum(1 for e in lignes if e.get("verdict") == "FAUX_NEGATIF_SUSPECTE")
        return {"etat": etat, "faits": faits, "calibrees": len(lignes), "faux_negatifs": fn, "confirmes": ok,
                "desaccords": dz, "illisibles": len(lignes) - fn - ok - dz,
                "taux_faux_negatifs": round(fn / (fn + ok), 3) if fn + ok else None,
                "borne_sup_95": _borne_sup_wilson(fn + dz, fn + ok + dz),
                "statut_mesure": "PILOTE" if len(lignes) < int(cible) else "ECHANTILLON_ATTEINT"}

    try:
        anciennes = [json.loads(l) for l in journal.read_text(encoding="utf-8").splitlines() if l.strip()]
    except (OSError, ValueError):  # muet-ok : journal absent = aucune calibration encore
        anciennes = []
    deja = {e.get("job_id") for e in anciennes}
    par_strate: dict = {}
    for e in anciennes:
        par_strate[e.get("strate")] = par_strate.get(e.get("strate"), 0) + 1
    if len(deja) >= int(cible):
        return _bilan("ECHANTILLON_ATTEINT", 0)
    dispo = []
    vus_dispo = set()  # 07/12 (NR test_archiver_calibration_nr) : wj_X.rouverte_*.json, une veille = un jugement
    for f in sorted(d.glob("wj_*.json")) if d.is_dir() else []:
        try:
            x = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):  # muet-ok : disposition illisible = non calibrable, jamais inventee
            continue
        if x.get("statut") == DISPOSITIONS_TERMINALES["ECARTE_PAR_TRI"] and x.get("job_id") not in deja \
                and x.get("job_id") not in vus_dispo:
            vus_dispo.add(x.get("job_id"))
            dispo.append(x)
    propre = conn is None
    if propre and dispo:
        conn = _get_conn()
    faits = 0
    try:
        restant = sorted(dispo, key=lambda e: str(e.get("ts")))
        choisis = []
        for _ in range(max(0, int(n))):
            if not restant:
                break
            x = min(restant, key=lambda e: par_strate.get(_strate_calibration(e.get("motif")), 0))  # stable : anciennete
            restant.remove(x)
            par_strate[_strate_calibration(x.get("motif"))] = par_strate.get(_strate_calibration(x.get("motif")), 0) + 1
            choisis.append(x)
        for x in choisis:
            jid = x["job_id"]
            brs = sorted((racine / "docs" / "veilles" / "brouillons").glob(f"brouillon_{jid}_*.md"),
                         key=lambda p: p.stat().st_mtime)
            txt = brs[-1].read_text(encoding="utf-8", errors="replace") if brs else ""
            mat = _matiere_brouillon(txt)[:_CAP_BROUILLON_PROMPT]
            frag = set(_RE_TAG_PREUVE.findall(mat))
            titre = next((l.lstrip("# ").strip() for l in txt.splitlines() if l.startswith("#")), jid)
            entree = {"job_id": jid, "motif_tri": x.get("motif"), "strate": _strate_calibration(x.get("motif")),
                      "controle": len(deja) % 5 == 4, "ts": datetime.now(tz=timezone.utc).isoformat()}
            deja.add(jid)
            if not frag:
                entree.update(verdict="ILLISIBLE", raison="brouillon sans preuves numerotees E<n>")
            else:
                # A L'AVEUGLE : ni le motif, ni le verdict du tri, ni le score
                prompt = (
                    "Nokido est un systeme multi-agents local : hub MCP, RAG, organes biomimetiques de regulation, "
                    "veille, gardes de securite. Examine les fragments de veille ci-dessous. Apportent-ils a Nokido au "
                    "moins une idee, technique ou mesure actionnable ? Reponds UNIQUEMENT par une liste JSON d'un "
                    "element : [{\"verdict\": \"APPORTE\" ou \"N_APPORTE_PAS\", \"raison\": \"une phrase\", "
                    "\"preuves\": [\"E1\"]}]. Dans les DEUX cas, cite les fragments qui fondent ton verdict (pour "
                    "N_APPORTE_PAS : les plus prometteurs, et pourquoi ils n'apportent rien).\n\nTHEME : %s\n\n%s"
                    % (titre, mat))
                avis = []
                for juge in juges:
                    sortie = juge(prompt) or ""
                    if not str(sortie).strip():
                        return _bilan("JUGE_MUET", faits)
                    items = _extraire_json_liste(sortie) or []
                    it = items[0] if items and isinstance(items[0], dict) else {}
                    v = str(it.get("verdict") or "").upper()
                    preuves = [p for p in it.get("preuves") or [] if isinstance(p, str) and p in frag]
                    avis.append({"verdict": v if v in ("APPORTE", "N_APPORTE_PAS") and preuves else "ILLISIBLE",
                                 "raison": str(it.get("raison") or "")[:400], "preuves": preuves})
                entree["juges"] = avis
                vs = [a["verdict"] for a in avis]
                if "ILLISIBLE" in vs:
                    entree["verdict"] = "ILLISIBLE"
                elif all(v == "APPORTE" for v in vs):
                    entree["verdict"] = "FAUX_NEGATIF"
                    entree["reouverture"] = rouvrir_veille(conn, jid, racine=racine).get("statut")
                elif all(v == "N_APPORTE_PAS" for v in vs):
                    entree["verdict"] = "ECART_CONFIRME"
                else:
                    entree["verdict"] = "FAUX_NEGATIF_SUSPECTE"  # desaccord : arbitrage, jamais une reouverture
            d.mkdir(parents=True, exist_ok=True)
            with journal.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entree, ensure_ascii=False) + "\n")
            faits += 1
    finally:
        if propre and conn is not None:
            conn.close()
    return _bilan("FAIT" if faits else "RIEN_A_CALIBRER", faits)


def archiver_calibration(*, racine=None, motif: str = "rejuge") -> dict:
    """07/12 owner (« refaire les 20 » avec les grands jures, b62ef4a3d ; NR test_archiver_calibration_nr) : le journal
    de calibration est ARCHIVE, jamais supprime, sous calibration_tri.<motif>_<horodatage>.jsonl ; la calibration
    repart de zero au cycle suivant de l'organe. Journal absent : ABSENT, rien n'est invente."""
    racine = Path(racine) if racine is not None else _racine_depot()
    j = racine / "docs" / "veilles" / ZONE_CANDIDATS / _REP_DISPOSITIONS / _JOURNAL_CALIBRATION
    if not j.exists():
        return {"statut": "ABSENT", "journal": j.name}
    n = sum(1 for l in j.read_text(encoding="utf-8").splitlines() if l.strip())
    dest = j.with_name("%s.%s_%s.jsonl" % (j.stem, re.sub(r"[^\w-]", "_", str(motif))[:40],
                                           datetime.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")))
    j.rename(dest)
    return {"statut": "ARCHIVE", "lignes": n, "archive": dest.name}


def vague_candidats(conn=None, *, racine=None, limite: Optional[int] = None, candidat_fn=None,
                    timeout: int = 300, escalade_fn=None, depuis: Optional[str] = None,
                    regenerer_fn=None, voie2_fn=None) -> dict:
    """Vague 1 (voie AUTONOME) : dernier brouillon de chaque veille `ingere_non_digere` -> candidat par le LLM local.

    Geste de l'ORGANE (le candidat s'ecrit en zone candidats : un bac a sable n'y ecrit pas). Ecarte, en le DISANT :
    voie 2 (take-home/complexe), sans brouillon, brouillon vide (chunks_lus=0). Aucune promotion ici."""
    racine = Path(racine) if racine is not None else _racine_depot()
    rep = racine / "docs" / "veilles" / "brouillons"
    propre = conn is None
    if propre:
        conn = _get_conn()
    fn = candidat_fn or candidat_depuis_brouillon
    try:
        jobs = (veilles_rattrapables(conn, depuis, racine=racine) if depuis else
                conn.execute("SELECT id, theme FROM watch_jobs WHERE status='ingere_non_digere' "
                             "ORDER BY created_at").fetchall())
        resultats, ecartes = [], []
        for jid, theme in jobs:
            if limite is not None and len(resultats) >= int(limite):
                break
            # 07/12 owner « il faut que les veilles take home aboutissent » : la voie 2 n'ecarte plus. Son executant
            # (AGY-GCP) est coupe depuis le 05/12 -> 73/83 veilles ecartees sans fin. Elle passe par l'ORGANE : candidat
            # deterministe (jamais la voie 1 LLM locale) puis analyse au palier L quel que soit le tri.
            voie2 = bool(_RE_VOIE2.search(theme or ""))
            fichiers = sorted(rep.glob(f"brouillon_{jid}_*.md"), key=lambda p: p.stat().st_mtime) if rep.is_dir() else []
            if not fichiers:
                ecartes.append({"job_id": jid, "motif": "SANS_BROUILLON"})
                continue
            br = fichiers[-1]
            # 06/12 (rattrapage lot 1, job_0d8545a5164a ; NR test_vague_regenere_brouillon_perime_nr) : un brouillon
            # anterieur a la lecture integrale (0e3dd473e, sans `chunks_disponibles=`) est regenere par l'organe AVANT
            # sa redaction -- la vague redigeait sur 120 fragments. Echec de regeneration : DIT, redaction sur l'ancien.
            perime = None
            if "chunks_disponibles=" not in br.read_text(encoding="utf-8", errors="replace")[:1500]:
                try:
                    regen = regenerer_fn or (lambda c, ids: redigerer_ingeres(c, ids=ids))
                    rg = regen(conn, [jid]) or {}
                    neufs = [Path(x["draft_path"]) for x in rg.get("regeneres") or [] if x.get("draft_path")]
                    if neufs and neufs[0].is_file():
                        br = neufs[0]
                    else:
                        perime = "regeneration sans brouillon : %s" % (rg.get("refus") or rg.get("echecs"))
                except Exception as exc:  # noqa: BLE001 - echec DIT, la redaction se fait sur l'ancien brouillon
                    perime = "%s: %s" % (type(exc).__name__, exc)
            # 02/12 : idempotence -- un candidat deja ecrit APRES ce brouillon n'est pas refait (sans cela, chaque lot
            # repartait de la plus ancienne veille et le rattrapage ne depassait jamais le plafond de trusted_script).
            # Brouillon regenere apres son candidat = retraite. NR test_vague_candidats_idempotente_nr.
            rep_cand = racine / "docs" / "veilles" / "candidats"
            # 05/12 soir (critique ChatGPT P0, NR test_rattrapage_cycle_de_vie_nr) : un __deterministe seul ne vaut PAS
            # « deja fait » -- l'escalade echouee n'etait plus jamais retentee. Clos : analyse faite ou tri terminal.
            etat = _etat_analyse(rep_cand, br)
            if etat in ("ANALYSE_FAITE", "ECARTE_PAR_TRI", "REFUS_REPETE"):
                e = {"job_id": jid, "motif": "CANDIDAT_DEJA_FAIT" if etat == "ANALYSE_FAITE" else etat}
                if etat in DISPOSITIONS_TERMINALES:  # decision ecrite, sortie de la file (revisable : rouvrir_veille)
                    e["disposition"] = disposer_veille(conn, jid, etat, _motif_disposition(rep_cand, br, etat),
                                                       racine=racine).get("statut")
                ecartes.append(e)
                continue
            if _incomplet_recent(rep_cand, br):
                ecartes.append({"job_id": jid, "motif": "INCOMPLET_RECENT"})
                continue
            if etat == "ANALYSE_ATTENDUE":  # reprise : seule l'analyse manque, le tri n'est pas refait
                esc = escalade_fn or _escalade_llm_defaut
                try:
                    e = esc(br, racine=racine, timeout=timeout) or {}
                except Exception as exc:  # noqa: BLE001 - escalade impossible : DITE, retentee apres recul
                    e = {"statut": "INCOMPLET", "raison": "%s: %s" % (type(exc).__name__, exc)}
                if e.get("statut") != "CANDIDAT":
                    _marquer_incomplet(rep_cand, br, e.get("raison") or (
                        "RAISON_ABSENTE : reprise d'analyse, escalade statut=%r sans raison" % e.get("statut")))
                resultats.append({"job_id": jid, "brouillon": br.name, "statut": e.get("statut"), "reprise": True,
                                  "escalade": {"statut": e.get("statut"), "raison": e.get("raison"),
                                               "candidat": e.get("candidat")}})
                continue
            if re.search(r"chunks_lus=0\b", br.read_text(encoding="utf-8", errors="replace")[:800]):
                ecartes.append({"job_id": jid, "motif": "BROUILLON_VIDE"})
                continue
            if voie2:  # NR test_dernier_brouillon_et_exclusion_takehome (07/12)
                try:
                    r = (voie2_fn or candidat_deterministe)(br, racine=racine, timeout=timeout)
                except Exception as exc:  # noqa: BLE001 - incapacite = INCOMPLET, jamais une fiche inventee
                    r = {"statut": "INCOMPLET", "raison": "%s: %s" % (type(exc).__name__, exc)}
                entree = {"job_id": jid, "brouillon": br.name, "statut": r.get("statut"), "voie": 2,
                          "raison": r.get("raison"), "candidat": r.get("candidat"), "triage": r.get("triage")}
                if perime:
                    entree["brouillon_perime"] = perime
                if r.get("statut") == "CANDIDAT":
                    esc = escalade_fn or _escalade_llm_defaut
                    try:
                        e = esc(br, racine=racine, timeout=timeout) or {}
                    except Exception as exc:  # noqa: BLE001 - escalade impossible : DITE, retentee apres recul
                        e = {"statut": "INCOMPLET", "raison": "%s: %s" % (type(exc).__name__, exc)}
                    if e.get("statut") != "CANDIDAT":
                        _marquer_incomplet(rep_cand, br, e.get("raison"))
                    entree["escalade"] = {"statut": e.get("statut"), "raison": e.get("raison"),
                                          "candidat": e.get("candidat")}
                else:
                    _marquer_incomplet(rep_cand, br, r.get("raison"))
                resultats.append(entree)
                continue
            try:
                r = fn(br, racine=racine, timeout=timeout)
            except Exception as exc:  # noqa: BLE001 - incapacite = INCOMPLET, jamais une fiche inventee
                r = {"statut": "INCOMPLET", "raison": "%s: %s" % (type(exc).__name__, exc)}
            if r.get("statut") == "INCOMPLET":
                _marquer_incomplet(rep_cand, br, r.get("raison"))
            entree = {"job_id": jid, "brouillon": br.name, "statut": r.get("statut"),
                      "raison": r.get("raison"), "candidat": r.get("candidat")}
            if perime:
                entree["brouillon_perime"] = perime
            # 04/12 (NR test_vague_escalade_llm_nr) : triage et score remontent ; un candidat deterministe trie
            # `escalade_llm` (score >= _DET_SEUIL_ESCALADE) passe a la voie LLM bornee -- avant, PERSONNE ne l'executait.
            if r.get("triage"):
                entree["triage"] = r["triage"]
            if isinstance(r.get("score"), dict):
                entree["score"] = r["score"].get("total")
            # 04/12 P0 moelle : fiche_validee (35-69) passe aussi a l'analyse -- un candidat mecanique n'est plus
            # jamais promu seul (REFUSE_MECANIQUE), il faut donc qu'une analyse le reprenne.
            if r.get("statut") == "CANDIDAT" and r.get("triage") in _TRIAGES_A_ANALYSER:
                esc = escalade_fn or _escalade_llm_defaut
                try:
                    e = esc(br, racine=racine, timeout=timeout) or {}
                except Exception as exc:  # noqa: BLE001 - escalade impossible : DITE, le candidat deterministe reste
                    e = {"statut": "INCOMPLET", "raison": "%s: %s" % (type(exc).__name__, exc)}
                if e.get("statut") != "CANDIDAT":  # 05/12 soir : recul avant reprise (pas de quota brule a chaque lot)
                    _marquer_incomplet(rep_cand, br, e.get("raison"))
                entree["escalade"] = {"statut": e.get("statut"), "raison": e.get("raison"),
                                      "candidat": e.get("candidat")}
            resultats.append(entree)
        return {"resultats": resultats, "ecartes": ecartes}
    finally:
        if propre:
            conn.close()


def _brouillon_avec_matiere(rep_br: Path, job_id: str) -> bool:
    """Le brouillon le plus recent de la veille porte-t-il des preuves numerotees E<n> ? (False : absent ou ancien)"""
    if not rep_br.is_dir():
        return False
    fichiers = sorted(rep_br.glob(f"brouillon_{job_id}_*.md"), key=lambda p: p.stat().st_mtime)
    if not fichiers:
        return False
    try:
        return bool(preuves_de_matiere(fichiers[-1].read_text(encoding="utf-8", errors="replace")))
    except OSError:
        return False


def redigerer_ingeres(conn=None, *, docs_dir: Optional[Path] = None, limite: Optional[int] = None,
                      depuis: Optional[str] = None, apres_chacun=None, ids=None) -> dict:
    """Regenere par l'ORGANE les brouillons des veilles `ingere_non_digere` (NR test_redigerer_ingeres_nr, 01/12).

    Geste de l'organe : un run_job bac a sable n'ecrit pas dans docs/veilles (PermissionError 41/41). Garde RAG :
    EXPLAIN de la lecture ciblee de _step_digest AVANT tout ; SCAN rag_chunks sans index = refus, rien n'est lu.
    Aucune promotion, aucun changement de verdict (le brouillon reste un brouillon)."""
    propre = conn is None
    if propre:
        conn = _get_conn()
    try:
        plan = [str(r[-1]) for r in conn.execute("EXPLAIN QUERY PLAN " + _SQL_DIGEST_ROLE, ("veille:x",))]
        plan += [str(r[-1]) for r in conn.execute(
            "EXPLAIN QUERY PLAN " + _SQL_DIGEST_SOURCES.format(ph="?"), ("https://x",))]
        plan += [str(r[-1]) for r in conn.execute(
            "EXPLAIN QUERY PLAN " + _SQL_DIGEST_COMPTE.format(ph="?"), ("https://x",))]
        plan += [str(r[-1]) for r in conn.execute("EXPLAIN QUERY PLAN " + _SQL_DIGEST_UNE_SOURCE, ("https://x", 1))]
        if _plan_lecture_refuse(plan):
            return {"refus": "plan non selectif (SCAN ou idx_domain) : %s" % plan, "regeneres": [], "echecs": []}
        inconnus: list = []
        if ids:
            # 06/12 (rejeu LEGACY lot 1, NR test_ids_explicites_regeneres_quel_que_soit_le_statut) : veilles SOLDEES
            # dont le brouillon n'a pas de E<n> -> regenerees par l'organe, quel que soit leur statut
            ids = [str(i) for i in ids]
            lus = dict(conn.execute("SELECT id, theme FROM watch_jobs WHERE id IN (%s)" % ",".join("?" * len(ids)),
                                    ids).fetchall())
            jobs = [(i, lus[i]) for i in ids if i in lus]
            inconnus = [i for i in ids if i not in lus]
        elif depuis:
            # rattrapage : une veille qui a deja un brouillon n'est pas reredigee a chaque lot
            rep_br = _racine_depot() / "docs" / "veilles" / "brouillons"
            # 06/12 (NR test_promotion_sans_matiere_nr) : un brouillon SANS matiere numerotee est regenere -- sa seule
            # presence le sautait, et la promotion ne peut rien juger sur lui (SANS_MATIERE)
            jobs = [(j, t) for j, t in veilles_rattrapables(conn, depuis) if not _brouillon_avec_matiere(rep_br, j)]
        else:
            jobs = conn.execute("SELECT id, theme FROM watch_jobs WHERE status='ingere_non_digere' "
                                "ORDER BY created_at").fetchall()
        if limite is not None:
            jobs = jobs[:max(0, int(limite))]
        regeneres, echecs = [], []
        for jid, theme in jobs:
            if apres_chacun is not None:  # 05/12 soir : le worker renouvelle son intention a chaque veille
                apres_chacun()
            try:
                r = _step_digest(conn, jid, theme or "", docs_dir=docs_dir)
            except Exception as exc:  # noqa: BLE001 - un echec par veille est DIT, la suite continue
                echecs.append({"job_id": jid, "raison": "%s: %s" % (type(exc).__name__, exc)})
                continue
            if r.get("ok"):
                regeneres.append({"job_id": jid, "draft_path": r.get("draft_path"), "n_chunks": r.get("n_chunks")})
            else:
                echecs.append({"job_id": jid, "raison": r.get("reason")})
        return {"refus": None, "regeneres": regeneres, "echecs": echecs, "inconnus": inconnus}
    finally:
        if propre:
            conn.close()


def _nodes_du_job(conn, job_id: str):
    """(step_name, status) des etapes d'une chaine, ou None si ILLISIBLE.

    TROIS retours, jamais deux :
      [(...)]  les etapes, lues
      []       aucune etape — chemin DIRECT, il n'y a rien a contredire
      None     la lecture a echoue — on ne sait pas, et on refuse de conclure

    Rendre `[]` dans le dernier cas etait le defaut : il faisait passer une base
    inaccessible pour une veille sans etapes, et le verdict retombait sur la
    retention seule. Un echec de lecture n'empeche toujours pas la cloture du
    job — il la rend simplement INDETERMINEE plutot que faussement bonne.
    """
    try:
        return [(r[0], r[1]) for r in conn.execute(
            "SELECT step_name, status FROM agent_chain_nodes WHERE chain_id=?",
            (job_id,)).fetchall()]
    except Exception as exc:  # noqa: BLE001
        logger.warning("verdict %s : etapes ILLISIBLES (%s) — verdict indetermine, "
                       "surtout pas rendu sur la retention seule", job_id,
                       type(exc).__name__)
        return None


_WATCH_JOBS_COLS: frozenset[str] = frozenset({
    "theme",
    "idea_id",
    "keywords_json",
    "search_results_json",
    "refined_json",
    "n_ingested",
    "n_stored",
    "agent",
    "error",
})


def _update_job(conn, job_id: str, step: str, status: str, **kwargs) -> None:
    """Met à jour l'état d'un job + broadcast SSE."""
    for k in kwargs:
        if k not in _WATCH_JOBS_COLS:
            raise ValueError(f"[watch] colonne watch_jobs non autorisee : {k!r}")
    now = datetime.now(tz=timezone.utc).isoformat()
    sets = ["step=?", "status=?", "updated_at=?"]
    vals = [step, status, now]
    for k, v in kwargs.items():
        sets.append(f"{k}=?")
        vals.append(v if not isinstance(v, (dict, list)) else json.dumps(v, ensure_ascii=False))
    vals.append(job_id)
    conn.execute(f"UPDATE watch_jobs SET {','.join(sets)} WHERE id=?", vals)
    conn.commit()
    row = conn.execute("SELECT * FROM watch_jobs WHERE id=?", (job_id,)).fetchone()
    if row:
        cols = [d[0] for d in conn.execute("SELECT * FROM watch_jobs LIMIT 0").description or []]
        evt = dict(zip(cols, row)) if cols else {}
        evt["type"] = "watch_step"
        _broadcast(evt)


# ── LLM swarm helper ─────────────────────────────────────────────────────────


def _llm_call_openai_compat(
    url: str, model: str, key: str, prompt: str, timeout: int = 30, max_tokens: int = 600
) -> str:
    """OpenAI-compatible chat completion (Groq, Cerebras, OpenRouter, etc)."""
    body = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.3,
        }
    ).encode()
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"].strip()


def _llm_local(prompt: str, timeout: int = 180) -> str:
    """LLM swarm cloud-first, Ollama fallback. APU Ryzen + iGPU Radeon trop lent
    pour les volumes (60+ jobs veille). Ordre : Cerebras (free, ultra-fast 50k tok/min)
    -> Groq (free, 30 req/min) -> Mistral (free) -> Ollama (fallback local).

    Si env LAFORGE_USE_FRUGAL=1, route via forge_frugal_cascade
    (FrugalGPT small->large escalation, confidence gate ~70% economie tokens)."""
    import sys as _s, os as _o

    _s.path.insert(0, str(ROOT / "app"))
    # Opt-in cascade FrugalGPT via env flag
    if _o.environ.get("LAFORGE_USE_FRUGAL") == "1":
        try:
            from nokido_agent.app.forge_llm_router import router_call
            from nokido_agent.app.forge_share_policy import SwarmRequestContext

            r = router_call(
                prompt,
                "general",
                600,
                context=SwarmRequestContext(provenance="forge_watch_agent:_llm_local"),
            )
            if r.get("text"):
                return r["text"]
        except Exception as e:
            logger.debug(f"router_call KO: {e}, fallback legacy chain")
    try:
        from nokido_agent.app.forge_secrets import get_secret  # type: ignore
    except Exception:
        get_secret = lambda k: os.environ.get(k, "")  # noqa: E731

    # REPONSE VIDE = ECHEC, fournisseur suivant (15/10). Mesure : la curiosite du 14/10 a recu une chaine VIDE
    # (« char 0 ») et rendu 0 theme sur 50 lacunes, trois cycles de suite -- un `return` sur la reponse brute
    # acceptait le vide comme succes (un modele qui RAISONNE, gpt-oss, peut epuiser max_tokens en reflexion et
    # rendre un contenu vide). Le vide ne s'accepte plus : il se DIT et la cascade continue.
    for _nom, _url, _modele, _env, _delai in (
            ("cerebras", "https://api.cerebras.ai/v1/chat/completions", "gpt-oss-120b", "CEREBRAS_API_KEY", 20),
            ("groq", "https://api.groq.com/openai/v1/chat/completions", "llama-3.3-70b-versatile",
             "GROQ_API_KEY", 20),
            ("mistral", "https://api.mistral.ai/v1/chat/completions", "mistral-small-latest", "MISTRAL_API_KEY", 25)):
        try:
            k = get_secret(_env) or ""
            if not k:
                continue
            _rep = _llm_call_openai_compat(_url, _modele, k, prompt, timeout=_delai, max_tokens=600)
            if _rep and _rep.strip():
                return _rep
            logger.warning("[llm_local] %s/%s : reponse VIDE -> fournisseur suivant", _nom, _modele)
        except Exception as e:
            logger.debug(f"{_nom} KO: {e}")

    # Fallback Ollama local (lent sur APU mais fonctionne hors-ligne).
    # INTENTION D'ABORD (owner 26/11 « a la demande et a l'intention ») : Ollama est rechargeable a la demande
    # (chantier C) ; sans intention declaree, un serveur endormi rendait ce repli mort en silence et le gardien
    # (forge_llama_keeper, lecteur de llama.wanted) ne voyait aucune demande. NR test_veille_repli_ollama_declare_intention_nr.
    _modele_local = "qwen2.5-coder:latest"
    try:
        from nokido_agent.app.forge_resource_manager import declare_ollama_intent

        declare_ollama_intent(_modele_local, "WATCH_AGENT", "veille:repli_local", keep_alive_s=900.0)
    except Exception as e:  # noqa: BLE001 - l'intention perdue se DIT
        logger.warning("[llm_local] intention Ollama NON declaree (%s) : le serveur endormi ne sera pas releve",
                       type(e).__name__)
    try:
        body = json.dumps(
            {
                "model": _modele_local,
                "prompt": prompt,
                "stream": False,
                "keep_alive": "15m",
                "options": {"temperature": 0.3},
            }
        ).encode()
        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/generate", data=body, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            resp = json.loads(r.read()).get("response", "").strip()
            if resp and not resp.startswith("ERR"):
                return resp
    except Exception as e:
        logger.warning("[llm_local] repli Ollama KO (%s) : intention declaree, le gardien relevera le serveur",
                       type(e).__name__)

    return "ERR:no_llm"


# ── SearXNG helper ────────────────────────────────────────────────────────────

def _urls_deja_possedees() -> frozenset:
    """URL POSSEDEES = en biblio_raw ET contenu present dans rag_chunks.

    Le filtre historique skippait le crawl sur la seule presence en biblio_raw.
    Or une URL peut y vivre en METADONNEE sans que son contenu soit jamais entre
    dans rag_chunks (crawl rate, purge, ou promue en biblio avant vectorisation).
    Elle etait alors ecartee du crawl et rejetee `duplicate_hash` — le contenu
    utile n'entrait JAMAIS. Mesure 2026-08-16 : 15 sources neuves perdues ainsi.
    « Posseder » une source, c'est en avoir le CONTENU, pas la fiche.

    On ne declare donc possedee qu'une URL dont le contenu est reellement en RAG
    (source de chunk = l'URL crawlee). Une URL biblio sans chunk est RE-CRAWLEE.

    Fail-safe : en cas d'erreur on rend un ensemble VIDE — re-crawler est benin
    (le crawl deduplique au niveau chunk) ; croire a tort qu'on possede ferait
    rater du savoir neuf. L'erreur couteuse n'est pas symetrique.
    """
    import sqlite3 as _sq

    def _norm(u: str) -> str:
        return str(u).strip().lower().rstrip("/")

    try:
        from nokido_agent.app.forge_db_path import db_path

        con = _sq.connect(f"file:{db_path()}?mode=ro", uri=True, timeout=15)
        try:
            # sources dont le CONTENU est reellement indexe (URL crawlee)
            rag = set()
            for (src,) in con.execute(
                    # GLOB : indexable la ou LIKE ne l'est pas. Verifie 2026-09-04 :
                    # 3427 sources des deux cotes, aucune perte.
                    "SELECT DISTINCT source FROM rag_chunks WHERE source GLOB 'http*'"):
                if src:
                    rag.add(_norm(src))
            out = set()
            for (u,) in con.execute(
                    "SELECT url FROM biblio_raw WHERE url IS NOT NULL AND url != ''"):
                if u and _norm(u) in rag:
                    out.add(str(u).strip().lower())
            return frozenset(out)
        finally:
            con.close()
    except Exception:  # noqa: BLE001
        return frozenset()


# Domaines paywall/anti-bot connus = skip upstream (eviter 403 systematique au crawl)
PAYWALL_DOMAINS = frozenset(
    {
        "sciencedirect.com",
        "springer.com",
        "link.springer.com",
        "link.elsevier.com",
        "elsevier.com",
        "wiley.com",
        "researchgate.net",
        "academia.edu",
        "cell.com",
        "nature.com",
        "science.org",
        "pnas.org",
        "jstor.org",
        "tandfonline.com",
        "ieee.org",  # IEEE Xplore paywall (sauf certains arxiv-cross)
        "dl.acm.org",
        "mitpressjournals.org",
        "preprints.org",  # paywall meme si appele "preprint"
        "scispace.com",
    }
)

# Sources ouvertes a booster (preprints + dev + blogs perso)
OPEN_ACCESS_DOMAINS = frozenset(
    {
        "arxiv.org",
        "openreview.net",
        "biorxiv.org",
        "ssrn.com",
        "github.com",
        "github.io",
        "gist.github.com",
        "openalex.org",
        "semanticscholar.org",
        "huggingface.co",
        "papers.nips.cc",
        "proceedings.mlr.press",
        "aclanthology.org",
        "ar5iv.labs.arxiv.org",
        "en.wikipedia.org",
        "wikipedia.org",
        "stackoverflow.com",
        "stackexchange.com",
        "freecodecamp.org",
        "dev.to",
    }
)


def _filter_paywall(results: list[dict]) -> list[dict]:
    """Skip paywall domains + boost open access first."""
    open_acc, others = [], []
    _connues = _urls_deja_possedees()
    _n_deja = 0
    for r in results:
        url = (r.get("url") or "").lower()
        # Skip paywalls explicites
        if any(dom in url for dom in PAYWALL_DOMAINS):
            continue
        # DEDUP AMONT (2026-07-27) : deja en biblio_raw -> ne PAS re-telecharger.
        # Mesure : sur 12 veilles dites « vides », 22 refus sur 28 etaient des
        # duplicate_hash, et 18 des 21 URL concernees etaient DEJA dans
        # biblio_raw.url en correspondance exacte. On payait donc crawl + chunk +
        # embed pour un contenu possede, avant de le rejeter a l'insert. Le hash
        # reste le filet pour les 3 restantes (meme contenu, URL differente) :
        # ici on economise le transfert, on ne remplace pas le controle.
        if url and url in _connues:
            _n_deja += 1
            continue
        # Boost open access
        if any(dom in url for dom in OPEN_ACCESS_DOMAINS):
            open_acc.append(r)
        else:
            others.append(r)
    if _n_deja:
        logger.info(f"[veille] dedup amont : {_n_deja} URL deja en biblio_raw, non re-telechargees")
    return open_acc + others


def _openalex_search(query: str, n: int = 8) -> list[dict]:
    """OpenAlex API direct (api.openalex.org). 240M+ works DB, JSON, fast.
    Free, no key required, no rate-limit IP issues."""
    params = urllib.parse.urlencode(
        {
            "search": query,
            "per-page": min(n, 25),
            "select": "id,title,abstract_inverted_index,doi,primary_location,authorships",
        }
    )
    url = f"https://api.openalex.org/works?{params}"
    req = urllib.request.Request(
        url,
        headers={
            # Contact du robot = URL du projet, plus l'adresse personnelle (owner 2026-09-30).
            "User-Agent": "Mozilla/5.0 LaForge-WatchAgent (+https://github.com/Nokido-labs)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read())
        results = data.get("results", [])
        out = []
        for w in results[:n]:
            title = (w.get("title") or "")[:300]
            # OpenAlex stocke abstract inversement indexe -> reconstruct
            abstract = ""
            inv = w.get("abstract_inverted_index") or {}
            if inv:
                # Reconstitution position->word
                positions = {}
                for word, idxs in inv.items():
                    for i in idxs:
                        positions[i] = word
                # Plus de coupe a 1500 (owner 2026-10-13 : « toute la substantifique moelle ») :
                # l'ingestion decoupe deja en morceaux, et un plafond eventuel s'y DIT.
                abstract = " ".join(positions[i] for i in sorted(positions))
            # URL : primary_location.landing_page > DOI > openalex id
            url_work = ""
            pl = w.get("primary_location") or {}
            url_work = pl.get("landing_page_url") or ""
            if not url_work and w.get("doi"):
                url_work = f"https://doi.org/{w['doi'].replace('https://doi.org/', '')}"
            if not url_work:
                url_work = w.get("id", "")
            if title and url_work:
                out.append(
                    {
                        "title": title,
                        "url": url_work,
                        "content": abstract or title,
                        "engine": "openalex",
                    }
                )
        return out
    except Exception as e:
        logger.warning(f"OpenAlex KO: {e}")
        return []


def _arxiv_search(query: str, n: int = 8) -> list[dict]:
    """arxiv.org direct (https + timeout 30). Fallback si OpenAlex KO."""
    import xml.etree.ElementTree as ET

    params = urllib.parse.urlencode(
        {
            "search_query": f"all:{query}",
            "start": 0,
            "max_results": n,
            "sortBy": "relevance",
        }
    )
    url = f"https://export.arxiv.org/api/query?{params}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 LaForge-WatchAgent (+https://github.com/Nokido-labs)",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            xml = r.read()
        ns = {"a": "http://www.w3.org/2005/Atom"}
        root = ET.fromstring(xml)
        out = []
        for entry in root.findall("a:entry", ns):
            title = (entry.findtext("a:title", "", ns) or "").strip().replace("\n", " ")
            summary = (entry.findtext("a:summary", "", ns) or "").strip().replace("\n", " ")
            link = ""
            for l in entry.findall("a:link", ns):
                if l.get("type") == "text/html" or l.get("rel") == "alternate":
                    link = l.get("href", "")
                    break
            if title and link:
                out.append(
                    {
                        "title": title[:300],
                        "url": link,
                        "content": summary,
                        "engine": "arxiv_direct",
                    }
                )
        return out[:n]
    except Exception as e:
        logger.warning(f"arxiv direct KO: {e}")
        return []


def _gh_get(path: str, accept: str = "application/vnd.github+json"):
    """Appel API GitHub. Jeton du coffre, absent = anonyme (quota reduit, pas KO)."""
    tok = None
    try:
        from nokido_agent.app.forge_secrets import get_secret

        tok = get_secret("GITHUB_TOKEN")
    except Exception:  # noqa: BLE001
        tok = None
    hdr = {"Accept": accept, "User-Agent": "Nokido-WatchAgent"}
    if tok:
        hdr["Authorization"] = "Bearer %s" % tok
    req = urllib.request.Request("https://api.github.com" + path, headers=hdr)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def _github_search(query: str, n: int = 4, leve: bool = False) -> list[dict]:
    """GitHub par API, JAMAIS par crawl : la page rendue est de la chrome.

    Mesure 2026-07-28 (wj_2636bad295) : 41 candidats ingeres -> 2 retenus. Crawler
    github.com rend 21,9 liens/1k (cf. seuil L90) — des menus, pas du savoir. L'API
    rend la description et le README BRUT, c'est-a-dire la matiere. Exactement la
    lecon deja tiree pour arxiv (API directe ~16x le crawl-HTML, 2026-06-24), jamais
    transposee ici : le code savait que le crawl GitHub etait mauvais et s'en
    defendait par un filtre, au lieu d'eviter le crawl.
    """
    try:
        params = urllib.parse.urlencode({"q": query, "sort": "stars", "per_page": n})
        data = json.loads(_gh_get("/search/repositories?" + params).decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"github api KO: {e}")
        # `leve=True` (chaine de veille, 2026-10-13) : une API injoignable est une NON-MESURE, pas « GitHub n'a
        # rien » -- rendre [] la faisait compter comme une source qui a repondu.
        if leve:
            raise
        return []
    out = []
    for it in (data.get("items") or [])[:n]:
        full = it.get("full_name") or ""
        body = it.get("description") or ""
        try:
            raw = _gh_get("/repos/%s/readme" % full, "application/vnd.github.raw")
            # README ENTIER (owner 2026-10-13) : il EST la matiere ingeree d'un depot, et l'ancienne coupe a
            # 4000 caracteres le tronquait en silence -- l'ingestion le decoupe en morceaux. Et un vrai saut de
            # ligne : "\\n\\n" inserait un antislash-n litteral entre la description et le README.
            body = body + "\n\n" + raw.decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001 - pas de README OU README illisible : on garde la description
            # « pas de README » (404) et « README illisible » (limite de debit, reseau) ne sont pas le meme etat.
            logger.info("veille github : README de %s non lu (%s) -- description seule", full, type(exc).__name__)
        out.append({"title": full[:300], "url": it.get("html_url") or "",
                    "content": body, "engine": "github_api"})
    return [r for r in out if r["url"]]


def _academic_search(query: str, n: int = 8) -> list[dict]:
    """Cascade OpenAlex -> arxiv : 1st provider qui retourne resultats wins."""
    res = _openalex_search(query, n)
    if res:
        return res
    return _arxiv_search(query, n)


# Circuit breaker per-engine : track fails et skip engine X minutes apres N fails
_ENGINE_CB: dict = {}  # engine_name -> {fails, opened_until_ts}
_ENGINE_CB_THRESHOLD = 3
_ENGINE_CB_COOLDOWN_S = 900  # 15 min


def _engine_open(name: str) -> bool:
    """True si engine en cooldown (skip)."""
    st = _ENGINE_CB.get(name)
    if not st:
        return False
    return st.get("opened_until_ts", 0) > time.time()


def _engine_record(name: str, ok: bool):
    st = _ENGINE_CB.setdefault(name, {"fails": 0, "opened_until_ts": 0})
    if ok:
        # 2/11 : un succes REFERME aussi le circuit. Avant, seul `fails` retombait a 0 : un circuit ouvert pendant le
        # boot restait ouvert 15 min apres une preuve de vie -- veilles du 2/11 toutes en academic seul.
        # NR : tests/nr/test_searxng_disjoncteur_referme_sur_preuve_nr.py
        st["fails"] = 0
        st["opened_until_ts"] = 0
    else:
        st["fails"] += 1
        if st["fails"] >= _ENGINE_CB_THRESHOLD:
            st["opened_until_ts"] = time.time() + _ENGINE_CB_COOLDOWN_S
            logger.warning(f"engine circuit OPEN {name} for {_ENGINE_CB_COOLDOWN_S}s")


# Anti-rafale partagee entre nodes concurrents (voir _ensure_searxng).
_SEARX_LAST_ENSURE_TS = 0.0
_ENSURE_COOLDOWN_S = 30.0


def _relacher_docker(chain_id: str) -> "dict | None":
    """FIN = SIGNAL : une chaine au verdict terminal relache SA reclamation Docker.
    La derniere retire docker.wanted et arrete les conteneurs sans attendre le TTL.
    Jamais fatal : un echec est journalise, pas avale."""
    try:
        from nokido_agent.tools.forge_docker_keeper import release_claim

        return release_claim(chain_id, immediat=True)   # owner 3/11 : fin de chaine sans intention = coupure
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[watch] relache Docker de {chain_id} KO: {e}")
        return None


def _portproxy_masque(port: int, _netsh=None) -> "str | None":
    """Cible « adresse:port » d'un portproxy Windows qui ecoute 127.0.0.1:<port>, None sinon, "ILLISIBLE" si netsh
    ne repond pas (UNKNOWN n'est pas NO).

    Mesure 20/11 : une relique du pivot dockerd-WSL (127.0.0.1:8080 -> IP WSL, svchost/iphlpsvc), plus precise que la
    liaison 0.0.0.0 de Docker, interceptait SEARXNG_URL : le conteneur servait (IP de la machine = HTTP 200), la veille
    le lisait muet, degradait en academic et reveillait Docker pour rien. La cause se NOMME desormais."""
    try:
        if _netsh is not None:
            table = _netsh()
        else:
            import subprocess as _sp

            table = _sp.run(["netsh", "interface", "portproxy", "show", "v4tov4"], capture_output=True,
                            text=True, errors="replace", timeout=10).stdout
    except Exception:  # noqa: BLE001 - netsh absent ou bloque : on le DIT, on ne conclut pas
        return "ILLISIBLE"
    for ligne in (table or "").splitlines():
        champs = ligne.split()
        if len(champs) >= 4 and champs[0] == "127.0.0.1" and champs[1] == str(port):
            return "%s:%s" % (champs[2], champs[3])
    return None


def _ensure_searxng(wait_s: "int | None" = None, owner: "str | None" = None) -> bool:
    """Réveil ON-DEMAND de SearXNG via le seam central (superviseur =
    propriétaire du lifecycle), puis attente readiness sur :8080.

    Idempotent & non-fatal : si déjà up -> True immédiat ; si superviseur ou
    daemon Docker injoignable -> log + False, _searxng dégradera en fallback
    academic. Évite d'avoir à lancer SearXNG à la main (le service NokidoSearxng
    est `disabled=true` = on-demand, personne ne le réveillait avant ce hook)."""
    import sys as _sys
    import time as _t
    from pathlib import Path as _Path

    probe = f"{SEARXNG_URL}/search?q=ping&format=json"

    # Anti-rafale : au demarrage d'un job multi-chaines, N nodes appellent
    # _ensure_searxng quasi simultanement. Sans coordination, tous voient SearXNG
    # pas-encore-pret et sollicitent TOUS Docker+superviseur -> rafale de logs
    # docker_keeper pour un reveil deja en cours (mesure 2026-08-28, spam owner).
    # On reserve le reveil au premier node ; les voisins sautent a la readiness.
    global _SEARX_LAST_ENSURE_TS
    _recent_ensure = (_t.time() - _SEARX_LAST_ENSURE_TS) < _ENSURE_COOLDOWN_S
    if not _recent_ensure:
        _SEARX_LAST_ENSURE_TS = _t.time()

    def _up() -> bool:
        try:
            req = urllib.request.Request(probe, headers={"User-Agent": "LaForge-WatchAgent"})
            with urllib.request.urlopen(req, timeout=4) as r:
                return r.status == 200
        except Exception:
            return False

    # HYGIENE (owner 30/10 « c'est de l'hygiene systematique ») : un appel PONCTUEL (sans owner -- recherche web,
    # sonde) posait docker.wanted et ne le rendait JAMAIS ; reveil rate a 17:27, Docker est reste allume. Il prend
    # desormais la reclamation nommee `searxng_ponctuel` et la RELACHE a toute sortie (le delai de grace du keeper
    # garde Docker pour les recherches qui suivent). Un appel AVEC owner garde son contrat : la chaine relache.
    _ponctuel = not owner
    _reclamant = owner or "searxng_ponctuel"

    def _fin(resultat: bool) -> bool:
        if _ponctuel:
            try:
                from nokido_agent.tools.forge_docker_keeper import release_claim

                release_claim(_reclamant)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"[watch] release Docker (ponctuel) KO: {e}")
        return resultat

    # Reclamation NOMMEE, posee meme si SearXNG repond deja : c'est elle que
    # le verdict terminal relache (compteur : la derniere seule coupe).
    try:
        from nokido_agent.tools.forge_docker_keeper import claim_docker

        claim_docker(_reclamant)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[watch] claim Docker KO: {e}")

    if _up():
        # Preuve de vie APPLICATIVE (requete JSON, HTTP 200) : elle referme le disjoncteur global, sinon la recherche
        # qui suit saute SearXNG sur la foi d'echecs anterieurs a son reveil (2/11).
        _engine_record("searxng", ok=True)
        return _fin(True)

    tools_dir =str(_Path(__file__).resolve().parent.parent / "tools")
    if tools_dir not in _sys.path:
        _sys.path.insert(0, tools_dir)
    if not _recent_ensure:
        # Niveau daemon (best-effort) : signale docker.wanted -> forge_docker_keeper.
        try:
            from nokido_agent.tools.forge_docker_keeper import ensure_docker

            ensure_docker()
        except Exception as e:
            # MUET jusqu'au 2026-08-12, et c'est ce silence qui a masque la panne :
            # le keeper reste en monitor_only tant que personne ne pose docker.wanted
            # (il regarde alors le daemon mourir sans droit d'agir). Si la demande
            # echoue ici, plus rien au monde ne reveillera Docker -> veille a sec.
            logger.warning(f"[watch] ensure_docker KO -> keeper non sollicite: {e}")
        # Niveau service, CAPACITE SERVIE d'abord (10/11 soir, Gordon job_5f24411eeb1e : searxng-laforge Exited
        # 42 min sous les reveils du superviseur, qui lance le PROCESSUS keeper sans relever le conteneur) :
        # forge_ensure_service.ensure = _ensure_docker + forge_searxng_keeper._ensure_running, voie prouvee.
        servi = False
        try:
            from nokido_agent.tools.forge_ensure_service import ensure as _ensure_servi

            r = _ensure_servi("searxng", "running") or {}
            servi = bool(r.get("success"))
            logger.info(f"[watch] SearXNG ensure servi -> success={servi} ({str(r.get('detail', ''))[:100]})")
        except Exception as e:  # noqa: BLE001 - nomme ; le superviseur prend le relais
            logger.warning(f"[watch] SearXNG ensure servi KO ({type(e).__name__}: {e}) -> superviseur")
        if not servi:
            # Repli : réveil on-demand idempotent via le superviseur (:8765).
            try:
                from nokido_agent.tools.forge_supervisor_ctl import _call as _sup_call

                st, _ = _sup_call("/supervisor/service/start/NokidoSearxng", method="POST")
                logger.info(f"[watch] SearXNG ensure via superviseur -> HTTP {st}")
            except Exception as e:
                logger.warning(f"[watch] SearXNG ensure KO (superviseur injoignable): {e}")
                return _fin(False)
    else:
        logger.debug(
            "[watch] SearXNG ensure deja sollicite <%.0fs -> attente readiness",
            _ENSURE_COOLDOWN_S,
        )
    # Attente readiness : budget DERIVE du keeper, pas un nombre fixe. Le boot de
    # Docker s'allonge avec la pression memoire, et le keeper l'APPREND deja
    # (_boot_timeout_for_load : regression duration ~ a*ram + b sur echantillons).
    # Mesure 2026-08-12 : boot a froid = ~375 s a RAM 85 % ; la veille abandonnait
    # a 90 s -> degradait en academic -> 30/98 jobs `completed_empty`. Deux organes
    # qui modelisent le MEME delai differemment : le plus lent doit decider.
    if wait_s is None:
        wait_s = 90
        try:
            from nokido_agent.tools.forge_docker_keeper import _boot_timeout_for_load, _docker_info_ok

            budget, pourquoi = _boot_timeout_for_load()
            daemon_up, _ = _docker_info_ok()
            # DEUX populations dans les echantillons du keeper, et sa regression
            # unique sur la RAM les melange : redemarrage a CHAUD (mediane 15,2 s,
            # p90 20,1 s, Docker Desktop deja la) et boot a FROID (processus
            # absent -> 227,5 s mesures le 2026-08-12). Elle predit donc 17 s,
            # soit 13x trop peu pour le SEUL cas ou la veille a besoin d'attendre.
            # On discrimine sur l'etat du daemon plutot que d'allonger le cas
            # courant : conteneur seul a relancer -> 90 s ; Docker a booter -> 240 s.
            plancher = 90 if daemon_up else 240
            wait_s = max(plancher, int(budget))
            logger.info(
                f"[watch] budget boot searxng={wait_s}s "
                f"(daemon_up={daemon_up}, {pourquoi})"
            )
        except Exception as e:
            logger.warning(f"[watch] budget keeper indisponible -> 90s fixe ({e})")
    deadline = _t.time() + wait_s
    while _t.time() < deadline:
        if _up():
            logger.info("[watch] SearXNG prêt")
            _engine_record("searxng", ok=True)
            return _fin(True)
        _t.sleep(3)
    try:
        from urllib.parse import urlparse as _urlparse

        _masque = _portproxy_masque(_urlparse(SEARXNG_URL).port or 8080)
    except Exception:  # noqa: BLE001 - le diagnostic ne doit jamais casser la degradation
        _masque = "ILLISIBLE"
    if _masque and _masque != "ILLISIBLE":
        logger.warning(f"[watch] SearXNG MASQUE : portproxy 127.0.0.1 -> {_masque} intercepte {SEARXNG_URL} "
                       "(relique WSL ; ni Docker ni le conteneur en cause ; retrait = netsh admin, geste owner)")
    logger.warning(f"[watch] SearXNG pas prêt après {wait_s}s -> dégrade academic (portproxy: {_masque or 'aucun'})")
    return _fin(False)


# Moteurs SearXNG ACTIFS dans les categories de la veille, lus sur /config (cache 1 h). Voir _moteurs_searxng.
_MOTEURS_SEARXNG: dict = {"ts": 0.0, "noms": []}
_MOTEURS_TTL_S = 3600
_CATEGORIES_VEILLE = ("general", "it", "science")


def _moteurs_searxng() -> list[str]:
    """Moteurs ACTIFS de SearXNG dans les categories de la veille, lus sur /config (cache 1 h).

    Sans cette liste, le coupe-circuit par moteur ENREGISTRAIT les moteurs a CAPTCHA (brave, duckduckgo,
    startpage, karmasearch) sans jamais les ECARTER : chaque requete repartait vers les memes, rendait 0
    resultat, et le circuit GLOBAL s'ouvrait -- la veille Hamilton du 2026-10-13 n'a vu que de l'OpenAlex
    (29/29 resultats). Les categories it et science ouvrent en plus les moteurs sans CAPTCHA (depots, Q&R,
    publications).
    [] = liste ILLISIBLE (/config injoignable), jamais « aucun moteur » : l'appelant retombe alors sur
    categories=general, le comportement d'avant, et le journal le dit.
    """
    now = time.time()
    if _MOTEURS_SEARXNG["noms"] and now - _MOTEURS_SEARXNG["ts"] < _MOTEURS_TTL_S:
        return list(_MOTEURS_SEARXNG["noms"])
    try:
        req = urllib.request.Request(f"{SEARXNG_URL}/config", headers={"User-Agent": "Mozilla/5.0 (LaForge-WatchAgent)"})
        with urllib.request.urlopen(req, timeout=15) as r:
            conf = json.loads(r.read())
        noms = sorted({e["name"] for e in conf.get("engines", [])
                       if e.get("enabled") and set(e.get("categories") or []) & set(_CATEGORIES_VEILLE)})
    except Exception as e:  # noqa: BLE001 -- dit ici, jamais lu comme « aucun moteur »
        logger.warning(f"SearXNG /config ILLISIBLE ({type(e).__name__}) : moteurs inconnus, categories=general")
        return []
    _MOTEURS_SEARXNG.update(ts=now, noms=noms)
    logger.info(f"SearXNG : {len(noms)} moteur(s) actif(s) dans {list(_CATEGORIES_VEILLE)}")
    return noms


def _searxng(query: str, n: int = 8) -> list[dict]:
    """Query SearXNG + filtre paywalls + boost open access (arxiv/github/etc).
    Fallback academic cascade si SearXNG 0 results OU engine CB OPEN.
    Circuit breaker per-engine tracking : tag fails par moteur unresponsive."""
    if _engine_open("searxng"):
        logger.info("searxng CB open, skip direct fallback academic")
        return _academic_search(query, n)

    # COUPE-CIRCUIT PAR MOTEUR, EFFECTIF (2026-10-13) : un moteur en circuit ouvert est ECARTE de la requete,
    # les autres continuent de servir. Avant, il etait seulement compte -- voir _moteurs_searxng.
    moteurs = _moteurs_searxng()
    ecartes = [m for m in moteurs if _engine_open(f"searxng:{m}")]
    interroges = [m for m in moteurs if m not in ecartes]
    if moteurs and not interroges:
        logger.warning(f"SearXNG : les {len(moteurs)} moteurs sont en circuit ouvert, fallback academic")
        return _academic_search(query, n)
    if ecartes:
        logger.info(f"SearXNG : {len(interroges)} moteur(s) interroge(s), {len(ecartes)} ecarte(s) "
                    f"(circuit ouvert) : {ecartes}")
    choix = {"engines": ",".join(interroges)} if interroges else {"categories": "general"}
    params = urllib.parse.urlencode({"q": query, "format": "json", "language": "en", **choix})
    req = urllib.request.Request(
        f"{SEARXNG_URL}/search?{params}",
        headers={
            "X-Forwarded-For": "127.0.0.1",
            "X-Real-IP": "127.0.0.1",
            "User-Agent": "Mozilla/5.0 (LaForge-WatchAgent)",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read())
            raw = data.get("results", [])
            # Tag engines unresponsive (anti rate-limit cycles)
            unresp = data.get("unresponsive_engines", [])
            for ue in unresp:
                eng = ue[0] if isinstance(ue, (list, tuple)) and ue else str(ue)
                _engine_record(f"searxng:{eng}", ok=False)

            filtered = _filter_paywall(raw)
            if filtered:
                _engine_record("searxng", ok=True)
                return filtered[:n]
            # 0 resultat n'est une PANNE de SearXNG que si AUCUN moteur interroge n'a repondu. Des moteurs qui
            # repondent « rien » disent seulement que le web n'a rien sur cette requete : le compter en echec
            # ouvrait le circuit GLOBAL apres trois requetes pointues (UNKNOWN n'est pas NO, dans les deux sens).
            muets = {ue[0] if isinstance(ue, (list, tuple)) and ue else str(ue) for ue in unresp}
            if not interroges or set(interroges) <= muets:
                _engine_record("searxng", ok=False)
            logger.info(f"SearXNG 0 results for '{query[:40]}' ({len(muets)} moteur(s) muet(s)), fallback academic")
            return _academic_search(query, n)
    except Exception as e:
        _engine_record("searxng", ok=False)
        logger.warning(f"SearXNG KO: {e}, fallback academic")
        return _academic_search(query, n)


# ── PIPELINE STEPS ────────────────────────────────────────────────────────────


_KW_STOP = {"the", "and", "for", "with", "from", "into", "その", "2024", "2025", "2026",
            "using", "based", "toward", "towards", "about", "over", "under"}


def _anchor_terms(theme: str, strong_only: bool = False) -> list[str]:
    """Termes qui ANCRENT le theme dans son domaine.

    Un mot isole peut appartenir a deux mondes : « homeostasis » designe aussi bien
    la regulation d'un organisme logiciel qu'un mecanisme cellulaire. Sans ancre, la
    requete part dans le mauvais. On garde donc les termes porteurs du theme, en
    privilegiant la sequence capitalisee de tete (« Viable System Model »), qui est
    presque toujours le SUJET.
    """
    mots = re.findall(r"[A-Za-z][\w-]{1,}", theme)
    sig = [m for m in mots if m.lower() not in _KW_STOP and not m.isdigit()]
    if not sig:
        return [theme[:40]]

    # 1. ACRONYMES d'abord — LIDA, ECAN, VSM, RAG : ce sont les termes les PLUS
    #    discriminants d'un domaine, et les plus courts. Un seuil de longueur les
    #    eliminait justement tous (mesure : « LIDA » perdu, alors que c'est le seul
    #    mot qui distingue cette architecture de n'importe quelle autre).
    acronymes = [m for m in sig if m.isupper() and 3 <= len(m) <= 8]
    # 2. Sequence capitalisee de tete = nom propre du sujet (« Viable System Model »).
    tete: list[str] = []
    for m in sig:
        if m[0].isupper() and len(tete) < 3:
            tete.append(m)
        else:
            break
    # 3. Mots longs, en dernier recours. On ECARTE ceux qui vivent dans plusieurs
    #    domaines : ancrer sur « homeostasis » ne desambigue rien, c'est precisement
    #    le mot qui a fait basculer une veille cybernetique vers la biologie.
    ambigus = {"homeostasis", "regulation", "memory", "attention", "network", "agent",
               "system", "model", "energy", "signal", "control", "adaptation"}
    longs = [m for m in sig[:6] if len(m) >= 5 and m.lower() not in ambigus]

    # Ancres FORTES = ce qui identifie le sujet a lui seul (acronyme, nom propre).
    # Les mots longs ordinaires n'en sont PAS : exiger seulement « un mot long du
    # theme » laissait passer la requete fautive, puisqu'elle contenait deja
    # « recursion » et « audit ». Le garde ne doit se satisfaire que du sujet.
    fortes: list[str] = list(acronymes)
    if len(tete) >= 2:
        fortes.append(" ".join(tete))
    elif len(tete) == 1 and tete[0] not in acronymes and len(tete[0]) >= 4:
        fortes.append(tete[0])
    if strong_only:
        # Repli : sans acronyme ni nom propre, le sujet est porte par les mots longs
        # non ambigus — mieux vaut une ancre imparfaite qu'aucune.
        out = [a for a in dict.fromkeys(fortes) if a] or longs[:2]
        return out or [theme[:40]]
    out = [a for a in dict.fromkeys(fortes + longs) if a]
    return out or [theme[:40]]


def _step_keywords(conn, job_id: str, theme: str) -> list[str]:
    """LLM génère 4 mots-clés raffinés depuis le thème, ANCRES dans son domaine."""
    anchors = _anchor_terms(theme, strong_only=True)
    principal = anchors[0] if anchors else theme[:40]
    prompt = (
        f"Thème de veille scientifique : {theme}\n"
        f"Génère exactement 4 requêtes de recherche web optimisées, "
        f"une par ligne, en anglais, 4-8 mots chacune, très spécifiques.\n"
        f"CONTRAINTE : chaque requête DOIT garder le sujet « {principal} » ou un terme "
        f"qui le désambiguïse, sinon la recherche part dans un autre domaine.\n"
        f"Pas d'explication, juste les 4 requêtes."
    )
    raw = _llm_local(prompt)
    kws = [l.strip().strip("•-1234567890.").strip() for l in raw.splitlines() if len(l.strip()) > 5][:4]
    if not kws:
        kws = [theme[:60]]

    # GARDE D'ANCRAGE — le prompt ne suffit pas : mesure 2026-07-25, le thème
    # « Viable System Model Beer recursion audit channel homeostasis » a produit
    # « Beer recursion audit channel homeostasis », requête où « Beer » (nom propre)
    # et « homeostasis » isolés ont ramené un article sur la ferroptose et le cancer
    # ovarien, scoré 7/10 par le LLM. On re-ancre plutôt que de jeter : la requête
    # reste celle du modèle, on lui rend seulement son sujet.
    ancres_bas = [a.lower() for a in anchors]
    recadres = 0
    for i, kw in enumerate(kws):
        if not any(a in kw.lower() for a in ancres_bas):
            kws[i] = f"{principal} {kw}"
            recadres += 1
    if recadres:
        logger.info(f"[watch] {recadres}/{len(kws)} requete(s) re-ancrees sur « {principal} »")

    _update_job(conn, job_id, "verify_kw", "running", keywords_json=kws)
    return kws


def _step_verify_kw(conn, job_id: str, theme: str, kws: list[str]) -> list[str]:
    """LLM vérifie la pertinence des mots-clés."""
    prompt = (
        f"Thème : {theme}\nMots-clés proposés :\n"
        + "\n".join(f"{i + 1}. {k}" for i, k in enumerate(kws))
        + "\nGarde uniquement les 3 plus pertinents. "
        "Réponds avec leurs numéros séparés par des virgules. Ex: 1,3,4"
    )
    raw = _llm_local(prompt)
    import re

    idxs = [int(x) - 1 for x in re.findall(r"\d+", raw) if 0 <= int(x) - 1 < len(kws)]
    verified = [kws[i] for i in idxs[:3]] if idxs else kws[:3]
    _update_job(conn, job_id, "search", "running", keywords_json=verified)
    return verified


# ---------------------------------------------------------------------------
# ZONE MORTE : _step_keywords / _step_verify_kw / _step_search / _step_refine
# ---------------------------------------------------------------------------
# Ces 4 fonctions n'ont AUCUN appelant. Le pipeline de veille VIVANT est le
# ChainExecutor : `create_job` ecrit des `agent_chain_nodes`, que l'executor
# dispatche vers `_call_llm_step` (keywords / verify_kw / refine) et
# `_call_search`. `run_watch_job` n'est plus qu'un stub qui delegue.
#
# De CE module, le ChainExecutor ne reutilise QUE : _llm_local, _academic_search,
# _searxng, _ensure_searxng, _is_binary_payload, _is_boilerplate, _get_conn,
# _step_ingest, _audit_chunks_quality, _step_store. Le reste est inerte.
#
# Conserve (doctrine : on garde le legacy), mais NE PAS corriger un bug de veille
# ICI : le correctif n'aurait aucun effet. Piege verifie le 2026-07-16 -- un fix
# multi-source academique a ete livre dans `_step_search` (commit 454251d2) alors
# que le vrai site etait `_call_search`. Corriger dans app/forge_chain_executor.py.
# ---------------------------------------------------------------------------
def _step_search(conn, job_id: str, kws: list[str]) -> list[dict]:
    """Multi-source par mot-cle : academique (OpenAlex -> arxiv) PUIS SearXNG.

    `_academic_search` rend l'ABSTRACT directement par API : ni crawl, ni chrome
    de nav, ni PDF a extraire, et un corpus relu par les pairs. Il etait ecrit
    mais JAMAIS appele -- le pipeline ne tapait que SearXNG, d'ou la moisson de
    journaux predateurs et de snippets de 400 chars (veilles du 2026-07-16).
    L'academique passe en premier : a URL egale, son abstract prime (dedup).
    """
    all_results = []
    seen_urls = set()
    # BYPASS URLS-DONNEES (2026-07-22, cas ExploitGym wj_fe5f00dd0c) : un theme
    # qui CONTIENT des URLs a des cibles connues — les moteurs (CAPTCHA DDG/
    # Brave, requete longue) rendaient 0 candidat alors que les cibles etaient
    # DONNEES. Injection en tete comme candidats directs : refine les score,
    # store les insere (avec normalisation https). La recherche ne sert plus
    # que pour le contexte autour des cibles.
    try:
        import re as _re

        _theme = (conn.execute("SELECT theme FROM watch_jobs WHERE id=?",
                               (job_id,)).fetchone() or [""])[0]
        for _u in _re.findall(r"https?://[^\s\"'\)\]]+", _theme or ""):
            if _u in seen_urls:
                continue
            seen_urls.add(_u)
            all_results.append({"title": _u[:120], "url": _u,
                                "content": ("cible donnee dans le theme: "
                                            + (_theme or ""))[:400],
                                "keyword": "theme-url", "score": 1.0})
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[veille] bypass theme-urls KO: {e}")
    for kw in kws:
        # cap 4000 pour GitHub : c'est du README, donc de la matiere a chunker,
        # pas un snippet. Les 400 de SearXNG etaient calibres pour des extraits.
        for src, n, cap in ((_academic_search, 4, 1500), (_github_search, 3, 4000),
                            (_searxng, 6, 400)):
            try:
                hits = src(kw, n)
            except Exception as e:
                logger.warning(f"[veille] source {src.__name__} KO sur '{kw}': {e}")
                continue
            for r in hits:
                url = r.get("url", "")
                if not url or url in seen_urls:
                    continue
                seen_urls.add(url)
                all_results.append(
                    {
                        "title": r.get("title", "")[:120],
                        "url": url,
                        "content": (r.get("content") or "")[:cap],
                        "keyword": kw,
                        "score": r.get("score", 0.0),
                    }
                )
    _update_job(conn, job_id, "refine", "running", search_results_json=all_results, n_ingested=len(all_results))
    return all_results


# ZONE MORTE (cf banniere ci-dessus). Le refine VIVANT est
# `forge_chain_executor._call_llm_step(step_type="refine")` : heuristique offline
# 3 axes (overlap / freshness / source trust) + veto de source. Celui-ci note sur
# 80 chars de contenu et retient toujours 5 resultats, sans seuil absolu.
def _step_refine(conn, job_id: str, theme: str, results: list[dict]) -> list[dict]:
    """LLM sélectionne et note les résultats par pertinence. NON APPELE."""
    if not results:
        _update_job(conn, job_id, "ingest", "running", refined_json=[])
        return []
    summary = "\n".join(f"{i + 1}. {r['title']} — {r['content'][:80]}" for i, r in enumerate(results[:15]))
    prompt = (
        f"Thème : {theme}\nRésultats de recherche :\n{summary}\n"
        f"Sélectionne les 5 plus pertinents et note leur pertinence (1-10). "
        f"Format: numéro:score ex: 1:9,3:7,5:8,7:6,10:5"
    )
    raw = _llm_local(prompt)
    import re

    pairs = re.findall(r"(\d+):(\d+)", raw)
    refined = []
    for num_s, score_s in pairs[:5]:
        idx = int(num_s) - 1
        if 0 <= idx < len(results):
            r = dict(results[idx])
            r["relevance"] = min(10, int(score_s))
            refined.append(r)
    if not refined:
        # NOTATION INDISPONIBLE != NOTE MEDIOCRE (mesure 2026-07-31). Ce repli
        # posait `relevance = 5`, soit exactement UN POINT sous le seuil de
        # retention (>=6) : tout candidat d'une veille dont la notation avait
        # echoue etait donc rejete, en silence, avec un score qui avait l'air
        # d'un jugement. Mesure : la veille `crawlforge` sortait cinq candidats
        # notes 5,5,5,5,5 — la signature exacte de ce repli, lue a tort comme
        # « le LLM les a juges mediocres ».
        # On distingue desormais les trois etats : note / non note / rejete.
        # `relevance = None` ne franchit aucun seuil par accident et se LIT dans
        # la trace, la ou un 5 se confondait avec une opinion.
        refined = results[:5]
        for r in refined:
            r["relevance"] = None
            r["relevance_indisponible"] = "notation LLM absente ou illisible"
    refined.sort(key=lambda x: x.get("relevance", 0), reverse=True)
    _update_job(conn, job_id, "ingest", "running", refined_json=refined)
    return refined


_INGEST_CHUNK_CHARS = 2000
_INGEST_OVERLAP = 200
# Cap anti-noyade CALIBRE sur la mesure du 2026-07-25 : deux surveys arxiv reels
# rendent 96 k et 119 k caracteres de texte integral, soit 53 et 64 morceaux de 2 k.
# Un cap a 40 les aurait coupes en silence (c'est ce que faisait `text[:3000]`, en
# pire). 80 couvre un survey long tout en restant borne -- un livre entier n'ensevelit
# pas le RAG, et le depassement est journalise, jamais tu.
# CAP RELEVE de 80 a 400 (mesure 2026-09-05). A 80 x 2000 caracteres, un document
# etait ecrete a 160 000 caracteres : le PDF arxiv 2401.05566v3 rendait 135 morceaux
# et n'en gardait que 80, soit 41 % du papier JETES apres avoir ete crawles, extraits
# et payes. La distribution le confirme -- sur 3 429 documents web, le p99 tombe PILE
# sur 80, signature de l'ecretage, et 53 documents sont a 80 ou plus.
# 400 = trois fois le plus gros document reellement mesure (135). La borne reste,
# parce qu'un dump aberrant doit toujours etre arrete ; elle DIT ce qu'elle ecarte
# (cf. le warning ci-dessous), pour qu'un rattrapage reste possible.
_INGEST_MAX_CHUNKS = int(os.environ.get("LAFORGE_VEILLE_MAX_CHUNKS", "400"))
# FILTRE HORS-SUJET : mesure NEGATIVE du 2026-07-25, consignee pour que personne ne
# reperde la journee a la refaire. Un garde LEXICAL (recouvrement de termes du theme
# dans titre+url+corps) a ete ecrit, puis calibre sur les 22 dernieres sources
# reelles AVANT commit. Verdict : faux dans les DEUX sens, donc retire.
#   - il REJETAIT « Retrieval-Augmented Generation: A Comprehensive Survey » (0 terme
#     commun) pour la veille RAG/hybrid-search : les themes portent des mots de META
#     (« manning », « publications », « book », « 2025 ») qui n'apparaissent JAMAIS
#     dans les bonnes sources ;
#   - il GARDAIT « stock price crash risk » pour la veille Docker : « crash » dans le
#     titre + « regression » present dans le corps de n'importe quel papier de ML.
# Le cout des deux erreurs n'est pas symetrique : laisser passer du bruit salit le
# corpus, jeter une source pertinente detruit de l'intelligence. Donc en cas de doute,
# NE PAS filtrer -- et l'incident inverse est deja documente plus bas dans ce fichier
# (des relevance 7-8 rejetes).
# La voie correcte est SEMANTIQUE, pas lexicale : cosinus entre le vecteur du theme et
# celui du chunk (l'embedder :8099 est deja appele ici pour chaque morceau, le vecteur
# du theme coute UN embed par job). A livrer avec son seuil MESURE sur ces memes
# sources, jamais pose a l'aveugle.


def _extract_entities(url: str, content: str) -> dict:
    """Entites TYPEES du document, mais SEULEMENT celles qui sont VERIFIABLES
    (chantier ontologies, owner 2026-07-25).

    On extrait ce qui est deterministe -- identifiants et annee derivee de l'id -- et
    PAS ce qui demande du NLP (methode, dataset, metrique, auteurs). Raison : une
    extraction fragile remplirait `meta` d'entites fausses qu'AUCUN consommateur ne
    pourrait distinguer des vraies. Mieux vaut trois champs surs qu'une ontologie
    plausible : le typage semantique demande un LLM et son propre calibrage, il se
    posera par-dessus celui-ci quand il existera.
    """
    import re as _re

    ent: dict = {}
    m = _re.search(r"arxiv\.org/(?:abs|pdf|html)/(\d{4}\.\d{4,5})", url or "", _re.I)
    if m:
        ent["arxiv_id"] = m.group(1)
        # L'identifiant arxiv moderne encode AAMM (format en vigueur depuis 04/2007) :
        # « 2504 » = avril 2025. L'annee est donc DERIVEE, pas devinee. Les identifiants
        # anciens (« hep-th/9901001ustring ») n'ont pas ce format et ne matchent pas --
        # on prefere ne rien dire plutot que de produire une annee fausse.
        ent["year"] = 2000 + int(m.group(1)[:2])
    m = _re.search(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+", (content or "")[:4000])
    if m:
        ent["doi"] = m.group(0).rstrip(".,;)")
    return ent


# Aligne sur le seuil de retention de `_step_store` (>=6). Voir la note dans la boucle
# de `_step_ingest` : ingerer sous ce seuil revient a vectoriser du rebut.
_MIN_RELEVANCE_INGEST = int(os.environ.get("LAFORGE_VEILLE_MIN_RELEVANCE", "6"))

# Densite de motifs « [n] » au-dela de laquelle un corps de texte est une
# BIBLIOGRAPHIE et non du contenu. CALIBRE SUR LES CHUNKS REELS (2026-07-27), pas
# choisi a vue : sur 60 chunks de veille conserves la densite vaut 0,00 PARTOUT
# (max 0,00) ; sur les 40 chunks pollues du survey arXiv 2306.10125 la mediane est
# 2,87 et le max 39,5. A 1,0 pour 1000 caracteres : 28 pollues sur 40 attrapes,
# ZERO faux positif. Les 12 restants sont du texte normal du meme papier — non
# detectables par la FORME, c'est au seuil de pertinence de les ecarter.
# SEUILS DE DETECTION D'UNE BIBLIOGRAPHIE — les deux sont exiges (cf.
# `_is_reference_list`). Mesures du 2026-09-05 sur 38 213 chunks web.
#
# ⚠️ LA DENSITE NE SEPARE PAS, et c'est le point qu'il ne faut pas re-perdre.
# J'avais d'abord annonce un temoin bibliographique a 160,5 pour 1000 caracteres :
# c'etait un ARTEFACT DE CALCUL. Une vraie bibliographie porte une reference par
# 100 a 150 caracteres, soit une densite de 7 a 10 -- tandis que les corps
# d'articles montent a 11,2 au p99. Les deux populations se CHEVAUCHENT. Caler un
# seuil de densite dessus reviendrait a trancher dans le bruit.
#
# Le discriminant reel est STRUCTUREL : le ratio de lignes OUVERTES par `[N]`.
# Corps mesures 0,00 a 0,31 ; une bibliographie tient entre 0,33 (references sur
# trois lignes, cas des PDF) et 1,00 (une ligne par reference).
#
# ⚠️ CALIBRAGE PROVISOIRE, ET IL FAUT LE SAVOIR : le corpus ne contient AUCUNE
# bibliographie que ce garde sache reconnaitre, donc mes seuls temoins positifs
# sont FABRIQUES -- et un materiau fabrique ne mesure pas le monde. Ces seuils
# sont donc volontairement conservateurs : mieux vaut ingerer une page de
# references que jeter un article. A recalibrer le jour ou une vraie page de
# bibliographie sera disponible dans le corpus.
#
# L'ancien reglage (densite SEULE, seuil 1,0) rejetait 4 533 chunks sur 38 213 --
# un sur huit, tous legitimes -- et n'attrapait aucune vraie bibliographie.
_REFLIST_DENSITY_MAX = float(os.environ.get("LAFORGE_VEILLE_REFLIST_MAX", "5.0"))
_REFLIST_LINE_RATIO_MIN = float(os.environ.get("LAFORGE_VEILLE_REFLIST_RATIO", "0.30"))


def _is_captcha_page(content: str) -> bool:
    """Vrai si le contenu est une page de verification anti-robot.

    Signature detectee : « Performing security verification » -- cette page s'affiche
    lorsque qu'un robot tente d'acceder a doi.org, royal-society.org, ou d'autres
    editeurs proteges. Le contenu est vide ou quasi-vide, pas d'article scientifique.
    """
    low = (content or "").lower()
    return "performing security verification" in low or "security verification" in low


def _is_reference_list(content: str) -> bool:
    """Vrai si le texte EST une liste de references, pas s'il en CITE.

    DEFAUT MESURE le 2026-09-05. Le critere etait la seule densite de `[N]`, seuil
    1,0 pour 1000 caracteres. Or un corps de papier scientifique cite en permanence :
    mesure sur 38 213 chunks web, **4 533 depassaient ce seuil** (un sur huit), avec
    une distribution p50=2,9 / p90=5,9 / p99=11,2 -- c'est-a-dire que la quasi-
    totalite des corps d'articles etait classee « bibliographie » et JETEE. Et le
    rejet ne portait pas sur un chunk : `_step_ingest` ecarte la SOURCE ENTIERE.

    Ce que la mesure a aussi montre : les 17 chunks a densite >= 20 ont un ratio
    debut-de-ligne MEDIAN DE 0,00 -- ce ne sont pas des bibliographies non plus.
    Le corpus n'en contenait donc aucune que ce garde savait reconnaitre : il ne
    rejetait que du legitime.

    LE BON DISCRIMINANT EST STRUCTUREL. Dans une bibliographie, les `[N]` OUVRENT
    la ligne et chaque ligne EST une reference ; dans un corps ils sont au milieu
    du texte. Mesure comparee : temoin bibliographique 160,5 de densite et ratio
    1,00 ; corps reels 1,4 a 4,9 de densite et ratio 0,00 a 0,31.

    On exige donc les DEUX, et le seuil de densite est place a 15 -- au-dessus du
    p99 mesure (11,2) et bien en dessous du temoin (160). Consequence assumee : sur
    le corpus actuel ce garde ne rejette plus rien, ce qui est le comportement
    JUSTE puisqu'il n'y avait rien de legitime a rejeter. Il reste arme pour une
    vraie page de references.
    """
    import re as _re

    if not content or len(content) < 200:
        return False
    densite = 1000.0 * len(_re.findall(r"\[\d{1,3}\]", content)) / len(content)
    if densite < _REFLIST_DENSITY_MAX:
        return False
    lignes = [ligne.strip() for ligne in content.split("\n") if ligne.strip()]
    if not lignes:
        return False
    ouvrent = sum(1 for ligne in lignes if _re.match(r"^\[\d{1,3}\]", ligne))
    return (ouvrent / len(lignes)) >= _REFLIST_LINE_RATIO_MIN


# 06/12 (5e critique ChatGPT, ordre 1 ; NR tests/nr/test_veille_filtre_critere_lacune_nr.py) : zone « titre + resume »
# lue par le filtre de critere de lacune. Canari torpeur job_d8cc59caad11 : PMC pleine conscience (375 morceaux) et
# thyroide (394) ingeres par la chaine courte create_job(urls=), qui saute `refine` et ne lisait ni titre ni resume.
_CRITERE_FENETRE = 4000


def _dans_critere_lacune(titre: str, contenu: str, critere: dict | None) -> bool:
    """True si TOUS les termes du critere figurent dans le titre + le debut du texte (zone du resume). Sans critere,
    ou critere sans terme : True (comportement inchange). Memes termes que l'instrument aval de la lacune."""
    termes = [str(t).strip().lower() for t in ((critere or {}).get("termes") or []) if str(t).strip()]
    if not termes:
        return True
    try:
        fenetre = int((critere or {}).get("fenetre") or _CRITERE_FENETRE)
    except (TypeError, ValueError):
        fenetre = _CRITERE_FENETRE
    titre_r, resume = _zone_titre_resume(titre, contenu, fenetre)
    zone = ("%s\n%s" % (titre_r, resume)).lower()
    return all(t in zone for t in termes)


# 06/12 : ecarts d'ingestion par motif, par chaine (job_id) -- remplis par _step_ingest, retires par l'executeur.
_ECARTS_INGEST: dict[str, dict[str, int]] = {}

_RX_TITRE_H1 = re.compile(r"(?m)^#\s+(.+)$")
_RX_SECTION_RESUME = re.compile(r"(?im)^#+\s*(?:abstract|summary|r[ée]sum[ée])\b.*$")
_RX_ENTETE_MD = re.compile(r"(?m)^#+\s")


def _ligne_de_prose(ligne: str) -> bool:
    s = ligne.strip()
    return len(s) >= 60 and "](" not in s and not s.startswith(("[", "![", "*", "-", "|", "#"))


def _zone_titre_resume(titre: str, contenu: str, fenetre: int) -> tuple[str, str]:
    """06/12 (NR tests/nr/test_filtre_critere_titre_resume_reels_nr.py) : le VRAI titre et le VRAI resume d'une page
    crawlee. Le crawl transmet l'URL pour titre et la page commence par le bandeau (PMC : 28 lignes de navigation
    avant le resume, mesure job_bdfa15a15a15). Titre = 1er en-tete `# ` si le titre transmis est vide ou une URL ;
    resume = section Abstract/Summary/Resume, sinon 1er bloc de prose apres la navigation, borne a `fenetre`."""
    contenu = contenu or ""
    t = (titre or "").strip()
    if not t or re.match(r"^https?://", t):
        m = _RX_TITRE_H1.search(contenu)
        t = m.group(1).strip() if m else t
    m = _RX_SECTION_RESUME.search(contenu)
    if m:
        fin = _RX_ENTETE_MD.search(contenu, m.end())
        return t, contenu[m.end(): fin.start() if fin else m.end() + fenetre][:fenetre]
    lignes = contenu.splitlines()
    i = next((k for k, l in enumerate(lignes) if _ligne_de_prose(l)), 0)
    return t, "\n".join(lignes[i:])[:fenetre]


def _step_ingest(conn, job_id: str, theme: str, refined: list[dict], critere: dict | None = None) -> int:
    """Vectorise dans rag_chunks les résultats retenus. Embed inline via
    forge_embed_router cascade (brain_worker > HF > Jina > Modal) pour eviter
    le gap NULL embedding qui necessite re-vectorisation differee.
    `critere` (critere_lacune du contexte de chaine) : un document hors critere (titre + resume) n'est pas ingere."""
    try:
        _cols = {r[1] for r in conn.execute("PRAGMA table_info(rag_chunks)").fetchall()}
        _missing = {"id", "text", "source", "domain", "role_hint"} - _cols
        if _missing:
            logger.warning(f"[veille] rag_chunks schema missing columns: {_missing}")
            raise RuntimeError(f"rag_chunks schema missing columns: {_missing}")
    except Exception as e:
        if isinstance(e, RuntimeError):
            raise
        logger.debug(f"[veille] schema check skipped: {e}")

    now = datetime.now(tz=timezone.utc).isoformat()
    # Lazy import du router (evite cycle import)
    try:
        import sys as _s

        _s.path.insert(0, str(ROOT / "app"))
        from nokido_agent.app.forge_embed_router import embed as _embed, encode_blob as _encode_blob
    except Exception:
        _embed = None
        _encode_blob = None

    n = 0
    n_skipped = 0
    # 06/12 (NR tests/nr/test_ingest_ecarts_par_motif_nr.py) : ecarts PAR MOTIF pour la chaine, relus par l'executeur
    # (canari torpeur : 0 ingere, aucun motif, deux mesures pour trancher filtre / doublon / crawl).
    ecarts: dict[str, int] = {}
    _ECARTS_INGEST[job_id] = ecarts
    # rag_fts : indexe par les triggers rag_fts_* (docs/PLAN_MIGRATION_RAG_FTS_CONTENU_EXTERNE.md) --
    # plus aucune synchro lexicale manuelle ici, donc ce compteur d'echecs reste a 0.
    n_fts_ko, fts_exemple = 0, None
    seen_bodies: dict[str, str] = {}
    for r in refined:
        # SEUIL ALIGNE SUR CELUI DE LA RETENTION (2026-07-27, diagnostic AGY verifie).
        # L'ingest acceptait >=4 pendant que le store exige >=6 : on vectorisait donc
        # ce qu'on avait DEJA decide de ne jamais retenir. Ce n'est pas un accident,
        # c'est un ecart de seuils inscrit dans le pipeline — et c'est mecaniquement
        # la source des 82 chunks hors sujet du job wj_ea26989e95 (survey arXiv sur les
        # GAN + apoptose), dont les 3 candidats etaient tous sous 6.
        # Cout paye pour rien a chaque veille : crawl, chunking, embeddings locaux,
        # puis dilution de la recherche hybride par des vecteurs qu'on a juges non
        # pertinents. Surchargeable si l'on veut retrouver du signal faible.
        if r.get("relevance", 0) < _MIN_RELEVANCE_INGEST:
            n_skipped += 1
            ecarts["pertinence"] = ecarts.get("pertinence", 0) + 1
            continue

        # Garde 1 : pas de corps, pas de chunk (cf _MIN_CONTENT_CHARS).
        content = (r.get("content") or "").strip()
        # 04/12 (revue owner n°4, provenance remontable) : un PDF crawle porte ses pages en marqueurs « <!-- page N --> »
        # (forge_crawl_tool) ; ils sortent du texte AVANT toute garde et tout decoupage et deviennent des intervalles,
        # puis chaque fragment recoit ses pages et sa position (meta). Sans marqueur : _pages vide, rien ne change.
        try:
            from nokido_agent.app.forge_rag_store import MarkerConverter as _MC
        except ImportError:  # lance hors paquet
            from app.forge_rag_store import MarkerConverter as _MC
        content, _pages = _MC.extraire_pages(content)
        if len(content) < _MIN_CONTENT_CHARS:
            logger.warning(f"[veille] skip sans corps: {r['url']} (len={len(content)})")
            n_skipped += 1
            ecarts["sans_corps"] = ecarts.get("sans_corps", 0) + 1
            continue

        # Garde 7 (06/12) : critere de lacune -- titre + resume doivent porter TOUS les termes du besoin.
        if critere and not _dans_critere_lacune(r.get("title") or "", content, critere):
            logger.warning(f"[veille] skip hors critere de lacune {critere.get('termes')}: {r['url']}")
            n_skipped += 1
            ecarts["hors_critere_lacune"] = ecarts.get("hors_critere_lacune", 0) + 1
            continue

        # Garde 2 : un meme corps sur plusieurs URLs = paraphrase du theme, pas
        # une lecture des pages. Signature de la fabrication : on garde la 1ere
        # occurrence, on jette les suivantes.
        body_key = hashlib.md5(content.encode()).hexdigest()
        if body_key in seen_bodies:
            logger.warning(f"[veille] skip corps duplique: {r['url']} == {seen_bodies[body_key]}")
            n_skipped += 1
            ecarts["corps_duplique"] = ecarts.get("corps_duplique", 0) + 1
            continue
        seen_bodies[body_key] = r["url"]

        # Garde 3 : chrome de nav != contenu (cf _is_boilerplate). Sans ca, un
        # crawl de page JS vectorise un menu et empoisonne le retrieval.
        if _is_boilerplate(content):
            logger.warning(f"[veille] skip chrome de nav: {r['url']}")
            n_skipped += 1
            ecarts["chrome_de_nav"] = ecarts.get("chrome_de_nav", 0) + 1
            continue

        # Garde 4 : un DOI qui sert le PDF direct rend des octets, pas du texte.
        if _is_binary_payload(content):
            logger.warning(f"[veille] skip payload binaire: {r['url']}")
            n_skipped += 1
            ecarts["payload_binaire"] = ecarts.get("payload_binaire", 0) + 1
            continue

        # Garde 5 : une LISTE DE REFERENCES n'est pas du savoir (2026-07-27).
        # Mesure : les 82 chunks du job wj_ea26989e95 etaient en bonne part des
        # bibliographies arXiv brutes — « [162] X. Miao, Y. Wu, J. Wang, ... » — donc
        # non seulement hors sujet, mais structurellement inexploitables : que des
        # noms propres et des titres tronques, aucune proposition. Vectorises, ils
        # diluent le retrieval sans jamais rien pouvoir repondre.
        if _is_reference_list(content):
            logger.warning(f"[veille] skip liste de references: {r['url']}")
            n_skipped += 1
            ecarts["liste_references"] = ecarts.get("liste_references", 0) + 1
            continue

        # Garde 6 : page de verification anti-robot (captcha) -- ne pas ingerer
        # ces pages qui n'ont aucun contenu scientifique. Signature detectee :
        # "Performing security verification" sur doi.org, royal-society.org, etc.
        if _is_captcha_page(content):
            logger.warning(f"[veille] skip page captcha: {r['url']}")
            n_skipped += 1
            ecarts["captcha"] = ecarts.get("captcha", 0) + 1
            continue

        base_id = "watch_" + hashlib.md5(r["url"].encode()).hexdigest()[:10]
        # LE THEME NE POLLUE PLUS LE CONTENANT (owner 2026-07-25). L'ancien code
        # prefixait CHAQUE chunk de « [VEILLE] Theme: <theme> / Keyword / Source /
        # URL / Pertinence », donc :
        #   - le vecteur du chunk melangeait la REQUETE (le theme) et le CONTENU, et
        #     toute requete proche du theme remontait l'integralite de la veille ;
        #   - `_audit_chunks_quality` comparait le theme a un texte qui CONTENAIT le
        #     theme -> mesure : similarite 0,61-0,78 sur les chunks entetes contre
        #     0,457-0,728 sur les corps seuls ; c'est ce biais qui a laisse passer
        #     « stock price crash risk » dans une veille Docker.
        # La provenance n'est pas perdue : elle vit dans les COLONNES (`source` =
        # URL, `role_hint` = veille:<theme>, `author`), que le retrieval renvoie
        # deja. La dupliquer dans le texte etait redondant ET nuisible.

        # CHUNKING (owner 2026-07-25 : « les veilles doivent servir l'intelligence »).
        # Avant : `text[:3000]` = UN chunk tronque par source. Un PDF arxiv extrait a
        # 55 000 caracteres par le tier PDF (MarkerConverter, prouve le 16/07) perdait
        # 52 000 caracteres, et son UNIQUE vecteur moyennait l'article entier -> la
        # veille servait a decouvrir des references, jamais a raisonner sur le fond.
        # On decoupe avec le chunker DEJA la (forge_rag_store.MarkdownChunker : headers
        # + overlap) et on embed chaque morceau. Chaque chunk reste auto-porteur grace
        # a l'en-tete recopie (theme/source/URL), sinon un morceau du milieu d'article
        # remonte au retrieval sans dire d'ou il vient.
        # On conserve les DICTS du chunker, pas seulement leur texte : il calcule
        # deja `header_path` (« ## Section > ### Sous-section ») et le jeter privait
        # le retrieval de la position du passage dans le document.
        pieces: list[dict] = []
        if len(content) > _INGEST_CHUNK_CHARS:
            try:
                from nokido_agent.app.forge_rag_store import MarkdownChunker

                pieces = [{"text": c["text"], "header_path": c.get("header_path"),
                           "level": c.get("level")}
                          for c in MarkdownChunker.chunk(
                              content, max_chunk_chars=_INGEST_CHUNK_CHARS,
                              overlap_chars=_INGEST_OVERLAP)
                          if (c.get("text") or "").strip()]
            except Exception as e:  # noqa: BLE001
                logger.debug(f"[veille] chunker indisponible ({e}) -> tranches fixes")
        if not pieces:
            pieces = [{"text": content[i:i + _INGEST_CHUNK_CHARS]}
                      for i in range(0, len(content), _INGEST_CHUNK_CHARS)] or [{"text": content}]
        if len(pieces) > _INGEST_MAX_CHUNKS:
            logger.warning(f"[veille] {r['url']}: {len(pieces)} morceaux -> cap a "
                           f"{_INGEST_MAX_CHUNKS} (le reste n'est PAS ingere)")
            pieces = pieces[:_INGEST_MAX_CHUNKS]

        # URL CANONIQUE : le meme papier arrivait deux fois, en http:// par le chemin
        # academique et en https:// par le chemin biblio -> deux id md5 distincts, donc
        # un doublon invisible (mesure 2026-07-25 sur arxiv 2504.15965). La colonne
        # `canonical_id` existait et n'etait pas remplie ; un GROUP BY dessus suffit
        # desormais a voir les doublons. On normalise le protocole et le slash final,
        # PAS le numero de version (v1 != v2 : deux revisions differentes du papier).
        _canon = (r["url"] or "").strip()
        if _canon.startswith("http://"):
            _canon = "https://" + _canon[len("http://"):]
        _canon = _canon.rstrip("/")
        # Calcule UNE fois par source (identique pour tous ses morceaux).
        _MC.pages_des_fragments(content, pieces, _pages)
        _entities = _extract_entities(r["url"], content)

        for _i, piece_d in enumerate(pieces):
            piece = piece_d["text"]
            # Un seul morceau -> id historique, pour ne pas dupliquer l'existant.
            cid = base_id if len(pieces) == 1 else f"{base_id}_{_i:02d}"
            text_chunk = piece

            # LE LEXICAL PRIME, LE VECTORIEL RAFFINE ENSUITE (doctrine owner 2026-07-25).
            # L'embed etait fait INLINE ici, un appel bloquant par morceau. Mesure du
            # jour : sous rattrapage, :8099 sature, les echecs retombaient en NULL sans
            # bruit et 2008 chunks du tier chaud se sont retrouves sans vecteur -- le
            # corpus etait cherchable en lexical mais aveugle au dense, sans que rien
            # ne le signale. L'ingestion doit donc GARANTIR le lexical (texte + rag_fts,
            # qui ne dependent de personne) et LAISSER la vectorisation a l'organe qui
            # sait la faire par lots : `tools/forge_embed_auto_trigger.py` draine
            # `embedding IS NULL AND HOT_TIER_SQL` via embed_batch_fast (les chunks de
            # veille sont `web-crawl`, donc dans HOT_ORIGINS -> bien repris).
            # Inline reste disponible en OPT-IN pour un ingest unitaire qu'on veut
            # immediatement dense : LAFORGE_VEILLE_EMBED_INLINE=1.
            emb_blob = None
            if _embed and _encode_blob and os.environ.get(
                    "LAFORGE_VEILLE_EMBED_INLINE", "0") == "1":
                for _try in range(2):
                    try:
                        vec = _embed(text_chunk)
                        if vec and len(vec) >= 256:
                            emb_blob = _encode_blob(vec)
                            break
                    except Exception as e:  # noqa: BLE001
                        logger.debug(f"inline embed KO chunk={cid} essai {_try + 1}: {e}")
                    if _try == 0:
                        time.sleep(1.5)
                if not emb_blob:
                    logger.warning(f"[veille] chunk sans vecteur apres 2 essais: {cid}"
                                   f" -- le daemon d'embedding le reprendra")

            # created_at renseigne (mesure 2026-07-25 : 97 % des chunks l'avaient NULL,
            # ce qui rend `forge_log_retention` aveugle et interdit toute mesure du
            # rendement d'une veille par date). Le decay du RAG lit ingested_at.
            # La table porte 26 colonnes pensees pour un retrieval structure ; l'ingest
            # n'en remplissait que 9 et laissait vides celles qui donnent du SENS au
            # vectoriel. On renseigne desormais :
            #   sequence_id     -> l'ORDRE du passage (avant : devine en parsant l'id)
            #   meta            -> titre, position i/n, header_path, mot-cle, pertinence
            #   hash            -> empreinte du corps (deduplication de contenu)
            #   canonical_id    -> URL normalisee (deduplication http/https)
            #   embedding_model -> toutes les routes du router servent BAAI/bge-m3 1024D ;
            #                      sans cette trace, un futur changement de modele rendrait
            #                      les anciens vecteurs incomparables SANS qu'on le sache
            _meta = json.dumps({
                "title": (r.get("title") or "")[:300],
                "chunk_index": _i,
                "n_chunks": len(pieces),
                "header_path": piece_d.get("header_path"),
                # 04/12 (revue owner n°4) : pages couvertes et position [debut, fin) dans le texte extrait du PDF.
                **({"pages": piece_d["pages"], "position": piece_d.get("position")} if piece_d.get("pages") else {}),
                "keyword": r.get("keyword"),
                "relevance": r.get("relevance"),
                # Entites typees VERIFIABLES (cf. _extract_entities) : elles rendent
                # interrogeable « tous les chunks de tel papier », « ceux de telle
                # annee », sans dependre du texte du chunk.
                "entities": _entities,
            }, ensure_ascii=False)
            from nokido_agent.app.forge_prompt_guard import admis_a_l_ingestion
            if not admis_a_l_ingestion(r["url"], text_chunk):
                continue
            conn.execute(
                "INSERT OR REPLACE INTO rag_chunks(id,text,source,domain,role_hint,author,"
                "ingested_at,created_at,embedding,sequence_id,meta,hash,canonical_id,"
                "embedding_model) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (cid, text_chunk, r["url"], "watch_veille", f"veille:{theme[:30]}",
                 "WatchAgent", now, now, emb_blob, _i, _meta,
                 hashlib.md5(piece.encode()).hexdigest(), _canon,
                 "bge-m3" if emb_blob else None),
            )
            # rag_fts : indexe par les triggers (docs/PLAN_MIGRATION_RAG_FTS_CONTENU_EXTERNE.md)

            n += 1   # NB : n compte desormais des CHUNKS, plus des sources.
    # Contenu externe : sans le trigger rag_fts_ai, AUCUN chunk de ce lot n'entre dans le lexical.
    # L'ecart doit se VOIR (doctrine owner 25/07, NR test_veille_fts_ko_signale_nr).
    if n:
        try:
            _trig = conn.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='rag_fts_ai'").fetchone()
        except Exception as e:  # noqa: BLE001 -- base illisible : on le dit, sans conclure
            _trig = True
            logger.warning(f"[veille] presence du trigger rag_fts_ai ILLISIBLE ({type(e).__name__})")
        if not _trig:
            n_fts_ko, fts_exemple = n, "trigger rag_fts_ai absent (forge_rag_fts_migration non appliquee)"
    if n_skipped:
        logger.warning(f"[veille] job={job_id}: {n_skipped} resultat(s) rejete(s), par motif {ecarts}")
    if n_fts_ko:
        logger.warning(f"[veille] job={job_id}: {n_fts_ko}/{n} chunk(s) SANS ligne rag_fts -- "
                       "trouvables en dense seulement")
        try:  # l'ecart doit se VOIR : l'axone critique est remonte a chaque tour par le hook de sens
            from nokido_agent.app.forge_critical_events import persist as _crit

            _crit("fts_desync:watch_veille", "warn",
                  {"job_id": job_id, "chunks_sans_fts": n_fts_ko, "chunks": n, "exemple": fts_exemple,
                   "remede": "reindexer en lexical les chunks watch_veille sans ligne rag_fts"})
        except Exception as e:  # noqa: BLE001 - le warning ci-dessus reste, et on dit que l'alerte n'est pas partie
            logger.warning(f"[veille] alerte fts_desync NON emise ({type(e).__name__})")
    conn.commit()
    # Fix counter bug : COUNT(*) DB query plutot que increment local.
    # Evite ecrasement n_ingested=0 si re-run d'un job qui avait deja chunks.
    # Compte TOUS chunks de ce job via author='WatchAgent' + role_hint match theme.
    try:
        real_count = conn.execute(
            "SELECT COUNT(*) FROM rag_chunks WHERE domain='watch_veille' AND role_hint=?", (f"veille:{theme[:30]}",)
        ).fetchone()[0]
    except Exception:
        real_count = n
    _update_job(conn, job_id, "store", "running", n_ingested=max(n, real_count))
    return n


def _audit_chunks_quality(conn, theme: str, threshold: float = 0.55,
                          k_mad: float = 3.0) -> dict:
    """Audit post-ingest : oubli SEMANTIQUE des chunks etrangers au theme.

    Un seuil ABSOLU seul ne marche pas -- mesure 2026-07-25. Calibre sur un survey
    ou le fosse etait net (3 pages de bibliographie a 0,21-0,23 contre 0,61-0,85 pour
    le corps), il a ensuite supprime 35 chunks sur 67 d'une source dont TOUTE la
    qualite tournait autour de 0,54 : la source etait homogene et modestement proche
    du theme, pas mauvaise. Le seuil n'est pas transposable d'un theme a l'autre,
    parce qu'il melange deux questions : « ce passage est-il hors-sujet ? » et « ce
    theme est-il lexicalement proche de son corpus ? ».

    D'ou une CONJONCTION : on n'oublie un chunk que s'il est a la fois
      (a) sous le plancher absolu `threshold`, et
      (b) un OUTLIER BAS de sa propre source : sous mediane - k_mad x MAD.
    Sur le survey, (a) et (b) ne retiennent que les 3 bibliographies. Sur la source
    homogene a 0,54, (b) descend le vrai seuil vers 0,30 et epargne le corps.
    Le cout des deux erreurs n'est pas symetrique : garder du bruit salit, amputer
    une source detruit.

    Returns {checked, dropped, kept, avg_quality, cut}.
    """
    try:
        import sys as _s, math

        _s.path.insert(0, str(ROOT / "app"))
        from nokido_agent.app.forge_embed_router import embed as _emb, decode_blob as _dec
    except Exception:
        return {"skip": "embed_router unavailable"}

    theme_vec = _emb(theme[:1000])
    if not theme_vec:
        return {"skip": "theme embed fail"}

    role_hint = f"veille:{theme[:30]}"
    rows = conn.execute(
        "SELECT id, source, embedding FROM rag_chunks "
        "WHERE domain='watch_veille' AND role_hint=? AND embedding IS NOT NULL",
        (role_hint,),
    ).fetchall()
    if not rows:
        return {"checked": 0, "dropped": 0, "kept": 0}

    TRUST = {
        "doi.org/": 0.2,
        "arxiv.org/": 0.2,
        "openalex.org/": 0.2,
        "semanticscholar.org/": 0.2,
        "github.com/": 0.1,
        "reddit.com/": -0.15,
        "youtube.com/": -0.15,
        "google.com/ads": -0.3,
        "linkedin.com/": -0.1,
    }

    def _cos(a, b):
        if not a or not b or len(a) != len(b):
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(x * x for x in b))
        return dot / (na * nb) if na * nb else 0.0

    # 1re passe : on MESURE avant de supprimer (on ne peut pas juger un outlier sans
    # connaitre la distribution de sa source).
    scored: list[tuple[float, str]] = []
    for cid, src, blob in rows:
        vec = _dec(blob)
        if not vec:
            continue
        sim = _cos(theme_vec, vec)
        src_low = (src or "").lower()
        trust_bonus = 0.0
        for needle, w in TRUST.items():
            if needle in src_low:
                trust_bonus = w
                break
        scored.append((sim + trust_bonus, cid))
    if not scored:
        return {"checked": len(rows), "dropped": 0, "kept": len(rows)}

    qualities = sorted(q for q, _ in scored)
    _n = len(qualities)
    median = qualities[_n // 2] if _n % 2 else (qualities[_n // 2 - 1] + qualities[_n // 2]) / 2
    mad = sorted(abs(q - median) for q in qualities)[_n // 2] or 0.0
    # Seuil effectif = le PLUS BAS des deux (conjonction (a) et (b) ci-dessus).
    cut = min(threshold, median - k_mad * mad) if mad else threshold
    dropped = 0
    for q, cid in scored:
        if q < cut:
            # rag_fts : indexe par les triggers (docs/PLAN_MIGRATION_RAG_FTS_CONTENU_EXTERNE.md)
            conn.execute("DELETE FROM rag_chunks WHERE id=?", (cid,))
            dropped += 1
    conn.commit()
    return {
        "checked": len(rows),
        "dropped": dropped,
        "kept": len(scored) - dropped,
        "avg_quality": round(sum(qualities) / _n, 3),
        "median": round(median, 3),
        "mad": round(mad, 3),
        "cut": round(cut, 3),
        "threshold": threshold,
    }


def _entree_biblio(r: dict, idea_id: str) -> dict:
    """Entree biblio_raw d'un candidat retenu. 27/11 (wj_712ffe464d, « 2 refus dur [EXC KeyError: 'content'] ») : un
    candidat non crawle (PDF local) n'a ni `content` ni toujours `title` -- lecture avec repli, jamais d'acces direct.
    CAUSE RACINE 2026-07-22 conservee : l'API arxiv rend des URL http:// alors que EntrySchema exige https://."""
    _url = str(r.get("url") or "")
    if _url.startswith("http://"):
        _url = "https://" + _url[len("http://"):]
    desc = r.get("content") or r.get("snippet") or r.get("text") or ""
    entree = {
        "type": "url",
        "title": str(r.get("title") or _url),
        "url": _url,
        "description": str(desc)[:300],
        "triggered_by_idea_id": idea_id,
        "source_kind": "agent_research",
        "authors": None,
        "year": None,
        "doi": None,
        "pdf_url": None,
    }
    # Owner 30/11 : une URL fournie EXPRES (`create_job(urls=...)`, marquee source=owner) passe la liste blanche du
    # sanitizer (liste noire et https maintenues). Pose seulement dans ce cas : l'empreinte des autres est inchangee.
    if r.get("source") == "owner":
        entree["url_explicite"] = True
    return entree


def _step_store(conn, job_id: str, theme: str, refined: list[dict], idea_id: str) -> int:
    """Insère dans biblio_raw les résultats de qualité >= 6."""
    n = 0
    # Pourquoi un candidat n'est PAS retenu : mesure 2026-07-22 — 3 articles arxiv
    # pertinents (relevance 8) refuses sans laisser la moindre trace, l'echec etant
    # avale par le logger.debug ci-dessous. Un refus muet est indiscernable d'une
    # veille a sec ; on enregistre donc le motif par candidat.
    _why: list[dict] = []
    for r in refined:
        _rel = r.get("relevance")
        if _rel is None:
            # NON NOTE : la notation a echoue, on ne SAIT pas si c'est pertinent.
            # Ce n'est ni un rejet de qualite ni une retention : c'est une piece a
            # PARQUER, dont le motif est nommable. `None` ne se compare pas a un
            # seuil (TypeError en Python 3) et ne doit surtout pas etre coerce en 0,
            # ce qui le ferait passer pour un jugement negatif.
            _why.append({"u": r.get("url"), "skip": "PARQUE: notation indisponible",
                         "parked": True})
            continue
        if _rel < 6:
            _why.append({"u": r.get("url"), "skip": "relevance<6"})
            continue
        try:
            import sys as _s

            _s.path.insert(0, str(ROOT / "app"))
            from nokido_agent.app.forge_biblio_core import insert_biblio_raw  # type: ignore

            # CAUSE RACINE des veilles sans retention (diagnostic 2026-07-22) :
            # l'API arxiv renvoie des URL en http:// alors que EntrySchema exige
            # https:// -> insert_biblio_raw rejette en schema_invalid, et le rejet
            # etait muet. Consequence : TOUT resultat du chemin academique etait
            # perdu, quelle que soit sa pertinence (mesure : relevance 7-8 rejetes).
            # Normalisation au point d'entree unique, tous chemins de recherche.
            res = insert_biblio_raw(_entree_biblio(r, idea_id))
            if res.get("ok"):
                n += 1
            else:
                _why.append({"u": r.get("url"),
                             "skip": str(res.get("reason") or res.get("error") or res)[:100]})
        except Exception as e:
            _why.append({"u": r.get("url"), "skip": "EXC %s: %s" % (type(e).__name__, str(e)[:70])})
            logger.debug(f"store skip: {e}")
    # INVARIANT DE RETENTION (audit 2026-07-22) — rapatrier puis ne RIEN garder n'est
    # pas un succes. Mesure : 16 veilles sur 69 rendaient status=completed avec
    # n_stored=0, sans aucune erreur pour le signaler ; le lot AI-safety du 24/06 est
    # ainsi perdu en silence. Un echec qui se declare reussi est pire qu'un echec.
    # Le statut distinct rend les 23 % visibles A L'INSTANT ou ils se produisent.
    _n_cand = len(refined or [])
    _empty = n == 0
    # DEJA-CONNU != A SEC (mesure 2026-07-22) : un rejeu dont tous les candidats
    # au-dessus du seuil sont refuses en duplicate_hash n'a pas echoue — la base
    # possede deja ces documents. completed_empty le comptait en faux rouge
    # (6 rejeux du 22/07 lus comme echecs alors que la retention etait acquise).
    _dups = [w for w in _why if "duplicate_hash" in str(w.get("skip", ""))]
    _hard = [w for w in _why
             if w.get("skip") != "relevance<6"
             and "duplicate_hash" not in str(w.get("skip", ""))]
    def _hard_reason(w) -> str:
        """Raison lisible d'un refus dur : `rejection_reason` plutot que le dict brut.

        Sans ca le message rendait « [{'id': 'blr_95e6bee', 'ok': False, » — tronque
        au milieu d'un repr, illisible et non regroupable. La seule chose qui compte
        au diagnostic est le MOTIF (mesure du jour : `url_blacklist`).
        """
        import re as _re
        sk = str(w.get("skip", ""))
        m = _re.search(r"'rejection_reason':\s*'([^']+)'", sk)
        return m.group(1) if m else sk[:40]

    _dedup = _empty and bool(_dups) and not _hard
    # n_ingested du job : il DEMENT souvent le mot « vide ». Lecture best-effort,
    # un compteur d'affichage ne doit jamais faire echouer la cloture du job.
    try:
        _row = conn.execute("SELECT n_ingested FROM watch_jobs WHERE id=?", (job_id,)).fetchone()
        _n_ing_trace = int(_row[0]) if _row and _row[0] is not None else 0
    except Exception:  # noqa: BLE001
        _n_ing_trace = -1
    # AUDITABILITE : le chemin ChainExecutor ne persistait aucun intermediaire
    # (keywords/search/refined NULL sur 100 % des jobs) -> provenance invérifiable
    # a posteriori. On gate une trace COMPACTE (titre/url/score, 20 max) : assez
    # pour rejouer et pour distinguer une veille a sec d'un filtrage legitime.
    _trace = json.dumps(
        {"candidats": [{"t": (r.get("title") or "")[:120], "u": r.get("url"),
                        "rel": r.get("relevance")} for r in (refined or [])][:20],
         "refus": _why[:20]},
        ensure_ascii=False,
    )
    # L'etape `store` est CELLE qui s'execute : en base elle est encore `running`, et run_node ne la marquera
    # terminee (completed, ou degraded si rien n'est retenu -- deux etats TERMINAUX) qu'APRES ce retour. La lire
    # telle quelle rendait `en_cours`, et plus rien ne recalculait le verdict : 7 veilles bloquees, dont 594, 351
    # et 89 fragments ingeres le 13/10 (diagnostic du 14/10, simulation C:/tmp/veille/reverdict_jobs_bloques.py).
    _etapes = _nodes_du_job(conn, job_id)
    if _etapes is not None:
        _etapes = [(s, "completed" if s == "store" and st == "running" else st) for s, st in _etapes]
    _digest_en_attente = bool(_etapes) and any(s == "digest" and st in _NODE_EN_COURS for s, st in _etapes)
    _prochaine_etape = "digest" if _digest_en_attente else "done"
    _statut_store = "running" if _digest_en_attente else verdict_chaine(
        _etapes, n, dedup=_dedup, n_ingested=(_n_ing_trace if _n_ing_trace >= 0 else None)
    )
    _update_job(
        conn, job_id, _prochaine_etape,
        _statut_store,
        n_stored=n,
        refined_json=_trace,
        # Le message d'origine ecrasait TROIS situations sous un « seuil OU insert
        # refuse » : deja-possede, sous-seuil, et refus dur. Mesure 2026-07-27 sur
        # 12 veilles dites vides : 22 duplicate_hash, 4 relevance<6, 2 url_blacklist
        # — soit 79 % de doublons. Le lecteur concluait « le seuil est trop haut »
        # (moi le premier) alors que les candidats notaient 10, 9, 8, 9, 6. On ne
        # pilote pas un tri dont on ignore le motif : on compte, et on le dit.
        # n_ingested est rappele car il DEMENT souvent le mot « vide » : le job
        # wj_df44dcf99f porte n_stored=0 et n_ingested=706.
        error=("RETENTION_ZERO: %d candidats refines, 0 retenu — "
               "%d deja possede(duplicate_hash), %d sous seuil(<6), %d refus dur%s"
               " ; %d chunks ingeres malgre tout"
               % (_n_cand, len(_dups), len(_why) - len(_dups) - len(_hard), len(_hard),
                  (" [" + ", ".join(sorted({_hard_reason(w) for w in _hard})) + "]")
                  if _hard else "",
                  _n_ing_trace))
        if _empty else None,
    )
    return n


# ── PIPELINE PRINCIPAL ─────────────────────────────────────────────────────────


def run_watch_job(job_id: str) -> dict:
    """
    OBSOLETE: La logique est maintenant dans ChainExecutor.
    Maintenu uniquement pour éviter des erreurs d'import si appelé ailleurs.
    """
    print(f"[WATCH] Job {job_id} délégué au ChainExecutor (agent_chain_nodes)")
    return {"ok": True, "job_id": job_id, "status": "delegated"}


_SERVICES_TOML = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "proxy_deno", "core", "services.toml")


def _dependances_a_la_demande(service: str, chemin=None) -> list[str] | None:
    """Services `disabled` (on-demand) qui portent un port des `deps` de `service`, lus dans le SSoT des services
    (meme lecture bornee que test_deps_on_demand_ont_un_rallumeur_vivant_nr). None = SSoT ILLISIBLE, jamais
    « aucune dep ». 27/11 : NokidoWatchAgent deps [8766, 8080], :8080 = NokidoSearxng disabled -> le superviseur
    gardait le worker en attente de :8080 que personne ne demandait (NR test_veille_reveille_ses_deps_nr)."""
    import re as _re

    try:
        brut = open(chemin or _SERVICES_TOML, encoding="utf-8", errors="replace").read()
    except OSError:
        return None
    blocs = {}
    for bloc in brut.split("[[service]]")[1:]:
        m = _re.search(r'^name\s*=\s*"([^"]+)"', bloc, _re.M)
        if not m:
            continue
        dis = _re.search(r"^disabled\s*=\s*(true|false)", bloc, _re.M)
        deps = _re.search(r"^deps\s*=\s*\[([^\]]*)\]", bloc, _re.M)
        port = _re.search(r"^port\s*=\s*(\d+)", bloc, _re.M)
        blocs[m.group(1)] = {"disabled": bool(dis and dis.group(1) == "true"),
                             "deps": [int(x) for x in _re.findall(r"\d+", deps.group(1))] if deps else [],
                             "port": int(port.group(1)) if port else None}
    if service not in blocs:
        return None
    return [nom for p in blocs[service]["deps"] for nom, b in blocs.items()
            if b["port"] == p and b["disabled"]]


def _reveiller_consommateur() -> str:
    """Reveille NokidoWatchAgent (service on-demand) par la route de la regulation (/service/start). 28/10 : 6 veilles
    restaient `pending keywords`, le consommateur absent du superviseur depuis un redemarrage complet -- create_job ne
    reveillait personne. Sous pytest : jamais le vrai superviseur."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return "SAUTE_SOUS_TEST"
    import urllib.request as _ur

    from nokido_agent.app import forge_resource_manager as _rm

    # Ses deps on-demand d'abord : sinon le superviseur le garde « waiting for deps » (27/11, :8080 searxng).
    for dep in _dependances_a_la_demande("NokidoWatchAgent") or []:
        try:
            with _ur.urlopen(_ur.Request(_rm._url_reveil(dep), method="POST",
                                         headers=_rm._supervisor_auth_headers("WATCH_AGENT")), timeout=4):
                pass
        except Exception as e:  # noqa: BLE001 - le consommateur est reveille quand meme, l'echec est dit
            logger.warning(f"[watch] reveil de la dep {dep} KO: {e}")
    req = _ur.Request(_rm._url_reveil("NokidoWatchAgent"), method="POST",
                      headers=_rm._supervisor_auth_headers("WATCH_AGENT"))
    with _ur.urlopen(req, timeout=4):
        pass
    return "DEMANDE"


def _reclamer_docker_chaine(chain_id: str) -> None:
    """Intention de la dependance Docker (:8080 SearXNG) posee par le TRAVAIL en attente, via la fonction EXISTANTE
    du worker (claim_docker, nom = chain_id ; relachee en fin de chaine par _relacher_docker). Jamais fatale.
    Sous pytest : jamais de reclamation reelle (meme patron que _reveiller_consommateur ; revue 26/11 : 2 NR appelaient
    la fonction sans `reclamer=` et auraient ecrit le vrai sandbox/docker.claims.json)."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return None
    try:
        from nokido_agent.tools.forge_docker_keeper import claim_docker

        claim_docker(chain_id)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[watch] claim Docker de {chain_id} (veille en attente) KO: {e}")


_VERDICTS_TERMINAUX_DOCKER = frozenset({
    "completed",
    "completed_partial",
    "completed_empty",
    "completed_dedup",
    "ingere_non_digere",
    "failed",
    "bloque_par_dependance",
    "stalled",
    "cancelled",
})
_NOEUDS_ACTIFS_DOCKER = frozenset({"pending", "retry_pending", "running", "queued"})


def relacher_claims_veilles_soldees(conn=None, relacher=None) -> list[str]:
    """Reconcilie sandbox/docker.claims.json avec l'etat reel des veilles wj_* :
    relache tout claim dont la chaine est soldee (verdict terminal dont completed_partial,
    ou step='done') sans noeud actif, ou orpheline (absente des deux tables lisibles).
    Fail-closed si la base ou les tables sont illisibles."""
    try:
        from nokido_agent.tools.forge_docker_keeper import _lire_claims
    except Exception:  # noqa: BLE001
        return []
    claims = _lire_claims()
    if not claims:
        return []
    claims_wj = [c for c in claims if str(c).startswith("wj_")]
    claims_set = {str(c) for c in claims}
    propre = conn is None
    if propre:
        conn = _get_conn_ro()
        if conn is None:
            return []
    a_relacher: list[str] = []
    try:
        for cid in claims_wj:
            try:
                nodes = [
                    str(r[0] or "").lower()
                    for r in conn.execute(
                        "SELECT status FROM agent_chain_nodes WHERE chain_id=?",
                        (cid,),
                    ).fetchall()
                ]
                job_row = conn.execute(
                    "SELECT status, step FROM watch_jobs WHERE id=?",
                    (cid,),
                ).fetchone()
            except Exception as exc:  # noqa: BLE001 - base/tables illisibles : fail-closed
                logger.warning(f"[watch] reconciliation claims Docker suspendue ({type(exc).__name__}): {exc}")
                return []
            if any(st in _NOEUDS_ACTIFS_DOCKER for st in nodes):
                continue
            if job_row is not None:
                statut = str(job_row[0] or "").lower()
                step = str(job_row[1] or "").lower()
                if statut in _VERDICTS_TERMINAUX_DOCKER or step == "done":
                    a_relacher.append(cid)
            elif not nodes:
                a_relacher.append(cid)
        try:
            rows_pending = conn.execute(
                "SELECT chain_id FROM docker_releases WHERE status='pending'"
            ).fetchall()
            for (cid_p,) in rows_pending:
                cid_s = str(cid_p)
                if cid_s in claims_set and cid_s not in a_relacher:
                    a_relacher.append(cid_s)
        except Exception as e:  # noqa: BLE001 - table absente sur bases de test minimales : seul cas tolere
            if "no such table" not in str(e):
                logger.warning(f"[watch] lecture docker_releases KO ({type(e).__name__}: {e}) : relaches en attente ignorees")
    finally:
        if propre and conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001 - muet-ok : fermeture connexion RO
                pass
    fn = relacher or _relacher_docker
    for cid in a_relacher:
        fn(cid)
    return a_relacher


def reveiller_si_travail_en_attente(conn=None, reveil=None, reclamer=None) -> dict:
    """INTENTION PORTEE PAR LE TRAVAIL (owner 26/11 « cable ca ») : des chaines de veille `pending` reveillent leur
    consommateur, quel que soit leur chemin d'entree. Appelee a chaque cycle d'homeostasie.

    Mesure 26/11 : 3 veilles reprises par un passage direct `suspendu_owner -> pending` (hors create_job) sont restees
    `pending keywords` 2 h 15, NokidoWatchAgent ne tournant pas ; seul create_job le reveillait (cf2c53cdf).
    Lecture BORNEE de la seule table agent_chain_nodes (jamais rag_chunks). Le reveil est idempotent cote superviseur
    (deja en marche = sans effet). Constitution : file illisible = ILLISIBLE, AUCUN reveil (ni « vide » ni « pleine ») ;
    reveil en echec = REVEIL_ECHOUE nomme. NR : tests/nr/test_veille_en_attente_reveille_consommateur_nr.py."""
    propre = conn is None
    try:
        if propre:
            conn = _get_conn()
        lignes = conn.execute(
            "SELECT chain_id FROM agent_chain_nodes WHERE status = 'pending' LIMIT 500").fetchall()
        try:
            relacher_claims_veilles_soldees(conn=conn)
        except Exception as _e:  # noqa: BLE001 - hygiene non fatale
            logger.warning(f"[watch] purge claims soldes KO: {_e}")
    except Exception as e:  # noqa: BLE001 - l'illisible se DIT, il ne se lit ni vide ni plein
        return {"etat": "ILLISIBLE", "chaines_en_attente": None, "motif": "%s: %s" % (type(e).__name__, str(e)[:160])}
    finally:
        if propre and conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001 - muet-ok : fermeture d'une connexion en lecture, le verdict est deja rendu
                pass
    n = len({r[0] for r in lignes})
    if not n:
        return {"etat": "RIEN_EN_ATTENTE", "chaines_en_attente": 0}
    # Interblocage :8080 (26/11) : le superviseur ne leve la dependance que sur docker.wanted frais, que seul le
    # worker posait. L'intention de la dependance precede donc le reveil.
    for cid in sorted({r[0] for r in lignes}):
        (reclamer or _reclamer_docker_chaine)(cid)
    try:
        etat = (reveil or _reveiller_consommateur)()
    except Exception as e:  # noqa: BLE001 - REQUESTED != ACHIEVED : l'echec du reveil est nomme
        return {"etat": "REVEIL_ECHOUE", "chaines_en_attente": n, "motif": "%s: %s" % (type(e).__name__, str(e)[:160])}
    return {"etat": etat, "chaines_en_attente": n}


def adopter_ingere(theme: str, prefixes, termes=None, agent: str = "SYSTEM", conn=None) -> str:
    """Veille ADOPTEE (owner 04/12) : pointe vers des prefixes de source deja ingeres, sans relecture ni copie ; nait
    `ingere_non_digere` a l'etape `digest`, que l'organe traite comme toute veille (brouillon, puis promotion par
    lui seul). Meme garde que create_job. Prefixe sans terminaison `/` ou `:` refuse : « github:n8n-io/nod »
    attraperait « github:n8n-io/nodx/ »."""
    import secrets

    ok_gate, motif_gate = verifier_gate_digestion("create_job", {"theme": theme, "idea_id": "adoption"}, agent=agent)
    if not ok_gate:
        raise ValueError(motif_gate)
    prefixes = [str(p).strip() for p in (prefixes or [])]
    mauvais = [p for p in prefixes if not _RX_PREFIXE_ADOPTABLE.match(p)]
    if not prefixes or mauvais:
        raise ValueError("adoption : prefixes de source termines par '/' ou ':' exiges (refuses : %r)" % mauvais)
    termes = [str(t).strip().lower() for t in (termes or []) if str(t).strip()]
    jid = "wj_" + secrets.token_hex(5)
    now = datetime.now(tz=timezone.utc).isoformat()
    ref = json.dumps({"candidats": [], "adopte": {"prefixes": prefixes, "termes": termes}}, ensure_ascii=False)

    def _tx(c):
        cols = {r[1] for r in c.execute("PRAGMA table_info(watch_jobs)")}
        val = {"id": jid, "theme": theme, "idea_id": "adoption", "step": "digest", "status": "ingere_non_digere",
               "agent": agent, "created_at": now, "updated_at": now, "refined_json": ref}
        noms = [k for k in val if k in cols]
        c.execute("INSERT INTO watch_jobs(%s) VALUES (%s)" % (",".join(noms), ",".join("?" * len(noms))),
                  [val[k] for k in noms])
        c.commit()

    if conn is not None:
        _tx(conn)
    else:
        from nokido_agent.app.forge_db_path import write_retry

        write_retry(_tx)
    return jid


def _base_vivante_defaut() -> str:
    """Chemin reel de la base VIVANTE par defaut (sans LAFORGE_DB) -- la cible que pytest ne doit jamais ecrire."""
    from nokido_agent.app.forge_db_path import racine_donnees

    return os.path.realpath(str(racine_donnees() / "RAG" / "embeddings.db"))


def _refuser_base_vivante_sous_pytest(conn) -> None:
    """06/12 (NR tests/nr/test_create_job_refuse_base_vivante_sous_pytest_nr.py) : des tests creaient de VRAIES
    veilles (20 le 06/12, job_c9b84ed6997e). Meme patron que _reveiller_consommateur (sous pytest, aucun geste reel),
    lu a CHAQUE ecriture : le fichier effectivement ouvert ne peut pas etre la base vivante ; une base redirigee
    (LAFORGE_DB) reste admise."""
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        return
    try:
        fichier = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    except Exception:  # noqa: BLE001 - muet-ok : connexion factice d'un test, pas de fichier a comparer
        return
    if fichier and os.path.normcase(os.path.realpath(fichier)) == os.path.normcase(_base_vivante_defaut()):
        raise RuntimeError("create_job sous pytest vers la base vivante refuse (%s) : rediriger LAFORGE_DB "
                           "vers une base de test" % fichier)


def create_job(theme: str, idea_id: str = "veille_active", agent: str = "SYSTEM", urls=None, termes=None,
               critere=None, besoin_ref=None) -> str:
    """Crée un nouveau job via agent_chain_nodes (8 étapes, dont `digest` / DigestAgent).

    Gate de digestion BLOQUANT (owner 25/11) : filtre obligatoire au point d'entrée unique :
    toute surface non répertoriée ou tentative T10 ("ne pas refaire") est refusée (`ingere_non_digere`).

    `urls` (owner 2/11) : veille sur des URL CONNUES par le workflow officiel -- les URL sont semees dans le contexte
    (cle « refined », lue par l'etape crawl) et la chaine se reduit a crawl -> ingest -> store -> digest (crawl4ai +
    ingestion + stockage + brouillon Pipeline B). Seules des URL http(s) sont admises : le crawler ne lit jamais un
    fichier local."""
    import secrets

    ok_gate, motif_gate = verifier_gate_digestion(
        "create_job", {"theme": theme, "idea_id": idea_id}, agent=agent
    )
    if not ok_gate:
        raise ValueError(motif_gate)

    chain_id = "wj_" + secrets.token_hex(5)
    now = datetime.now(tz=timezone.utc).isoformat()

    from nokido_agent.app.forge_db_path import write_retry

    nodes = [
        ("keywords", "KeywordAgent", "ollama", "keywords"),
        ("verify_kw", "VerifyAgent", "groq/llama-8b", "keywords_verified"),
        ("search", "SearchAgent", "native", "search_results"),
        ("refine", "RefineAgent", "groq/llama-70b", "refined"),
        ("crawl", "CrawlAgent", "native", "crawled_results"),
        ("ingest", "IngestAgent", "native", "n_ingested"),
        ("store", "StoreAgent", "native", "n_stored"),
        ("digest", "DigestAgent", "ollama", "digest_draft"),
    ]
    contexte = {"theme": theme, "idea_id": idea_id}
    if besoin_ref:
        # 06/12 (NR test_besoin_ref_durable_nr, 5e critique ChatGPT item 4) : le BESOIN qui a demande la veille voyage
        # avec la chaine que le worker execute, pas seulement dans le journal de la soif ou l'historique de la lacune.
        contexte["besoin_ref"] = str(besoin_ref)
    if critere is not None:
        # 06/12 (NR test_veille_filtre_critere_lacune_nr) : le critere de la lacune voyage avec la chaine et filtre
        # l'ingestion (titre + resume) ; memes termes que l'instrument aval qui jugera la lacune fermee ou non.
        termes_c = [str(t).strip() for t in ((critere or {}).get("termes") or []) if str(t).strip()]
        if not termes_c:
            raise ValueError("critere de lacune sans terme : refuse (recu : %r)" % (critere,))
        contexte["critere_lacune"] = {"termes": termes_c, "source": (critere or {}).get("source"),
                                      **({"fenetre": critere["fenetre"]} if critere.get("fenetre") else {})}
    if urls is not None:
        urls = [str(u).strip() for u in urls]
        mauvaises = [u for u in urls if not re.match(r"^https?://[^\s/]+", u)]
        if mauvaises or not urls:
            raise ValueError("veille par URL : seules des URL http(s) sont admises (refusees : %r)" % mauvaises)
        nodes = [n for n in nodes if n[0] in ("crawl", "ingest", "store", "digest")]
        # 2/11 : la chaine courte saute `refine`, qui note la pertinence ; sans note, l'ingestion ecarte tout
        # (relevance 0 < _MIN_RELEVANCE_INGEST : 7 URL crawlees, 0 ingeree). Une URL designee est pertinente.
        contexte["refined"] = [{"url": u, "title": u, "source": "owner", "relevance": 10} for u in urls]
    if termes is not None:
        # 6/11 : termes experts donnes, sans etape LLM. Banc : le LLM local les rend vagues, les bons termes trouvent.
        termes = [str(t).strip() for t in termes]
        if not termes or not all(termes):
            raise ValueError("veille par termes : au moins un terme non vide (recus : %r)" % termes)
        nodes = [n for n in nodes if n[0] not in ("keywords", "verify_kw")]
        contexte["keywords"] = contexte["keywords_verified"] = termes

    def _tx(conn):
        # Transaction EXPLICITE sur la connexion AUTOCOMMIT d'open_writer : l'atomicite
        # compte (une chaine a moitie creee serait reprise comme valide par l'executor).
        # Mais BEGIN IMMEDIATE + busy_timeout NE SUFFIT PAS quand un voisin (ingestion
        # RAG) tient une transaction plus longue -> « database is locked » et la veille
        # etait PERDUE (mesure 2026-07-28, curiosity_driver bloque au push). write_retry
        # REPREND tout le bloc sur verrou (backoff + jitter), fix prouve
        # forge_swarm_blackboard / RULES_SHARED. Seul un verrou est repris ; une
        # contrainte violee remonte tout de suite.
        _refuser_base_vivante_sous_pytest(conn)
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT INTO watch_jobs(id,theme,idea_id,step,status,agent,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
            (chain_id, theme, idea_id, nodes[0][0], "pending", agent, now, now),
        )
        conn.execute(
            "INSERT INTO agent_chain_context (chain_id, global_vars, updated_at) VALUES (?, ?, ?)",
            (chain_id, json.dumps(contexte, ensure_ascii=False), now),
        )
        for i, (name, role, llm, out_key) in enumerate(nodes):
            node_id = f"node_{chain_id[:8]}_{name}"
            conn.execute(
                "INSERT INTO agent_chain_nodes (id, chain_id, step_index, step_name, agent_role, llm_preferred, output_key, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (node_id, chain_id, i, name, role, llm, out_key, "pending", now),
            )
        conn.execute("COMMIT")

    write_retry(_tx)

    print(f"[WATCH] Chain lancée: {chain_id} — {theme[:50]} ({len(nodes)} nodes créés)", flush=True)
    if urls:
        _vitalite_pipeline("veille_url_create_job", True)
    try:
        _reveiller_consommateur()
    except Exception as e:  # noqa: BLE001 - la chaine est ecrite ; seul le reveil a echoue, et on le DIT
        logger.warning(f"[watch] NokidoWatchAgent non reveille ({type(e).__name__}) : {chain_id} attend son consommateur")
    return chain_id


def list_jobs(limit: int = 20) -> list[dict]:
    """Liste les jobs récents avec leur état."""
    conn = _get_conn()
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT id,theme,step,status,n_ingested,n_stored,agent,created_at,updated_at,error "
        "FROM watch_jobs ORDER BY created_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def resume_pending() -> list[str]:
    """
    OBSOLETE: Géré par la boucle autonome de ChainExecutor.
    """
    print("[WATCH] Reprise automatique gérée par ChainExecutor.")
    return []
# NOTE (organe web) : forge_web_fallback (app/forge_web_fallback.py, lignes 1-384) n'expose
# AUCUNE fonction de recuperation d'URL (pas de fetch_url / fetch_page / get_page) — verifie par grep
# sur le module : seuls web_search_with_fallback / web_search_diag / _cascade y vivent. Repli nomme
# conserve : web_search_with_fallback (recherche), appele ci-dessous via fetch_fn.

_MOTIFS_OUVERT = re.compile(
    r"\b(?:unproven|not\s+proven|unsolved|open\s+problem|non\s+prouv[eé]|ouvert)\b",
    re.IGNORECASE,
)
_MOTIFS_REVENDIQUE = re.compile(
    r"\b(?:proven|claimed|resolved|prouv[eé]|revendiqu[eé]|r[eé]solu)\b",
    re.IGNORECASE,
)


def _texte_revendique_riemann(texte: str) -> bool:
    """Retourne True si le texte indique une revendication de preuve (hors negation)."""
    if not texte:
        return False
    nettoye = _MOTIFS_OUVERT.sub("", texte)
    return bool(_MOTIFS_REVENDIQUE.search(nettoye))


def verifier_revendication_riemann(
    conn: sqlite3.Connection,
    sources: list[str] | tuple[str, ...] | None = None,
    query: str = "State of Proof Riemann Hypothesis",
    max_results: int = 5,
    fetch_fn=None,
) -> dict:
    """Veille Riemann via l'organe web unique (forge_web_fallback.web_search_with_fallback).

    Marque les fragments RAG des sources cibles avec retraction_status='REVENDIQUE'
    lorsque la page indique une revendication de preuve.
    """
    import asyncio
    import inspect
    import concurrent.futures

    if fetch_fn is None:
        from nokido_agent.app.forge_web_fallback import web_search_with_fallback
        fetch_fn = web_search_with_fallback

    def _appel_organe():
        # Appel a l'organe web unique (recherche ; pas de fetch_url expose par
        # forge_web_fallback — voir note ci-dessus). Retourne le resultat brut.
        r = fetch_fn(query, max_results)
        if inspect.isawaitable(r):
            return asyncio.run(r)
        return r

    try:
        # Detection de boucle active (consigne : asyncio.get_running_loop), comme
        # forge_goap.drain_queue (app/forge_goap.py:901) : si une boucle tourne
        # deja, on n'appelle jamais asyncio.run sur le thread courant (RuntimeError),
        # on execute l'appel dans un fil dedie.
        try:
            _boucle_active = asyncio.get_running_loop()
        except RuntimeError:
            _boucle_active = None

        if _boucle_active is not None:
            pool = concurrent.futures.ThreadPoolExecutor(
                max_workers=1, thread_name_prefix="riemann_veille"
            )
            try:
                res = pool.submit(_appel_organe).result()
            finally:
                pool.shutdown(wait=False, cancel_futures=True)
        else:
            res = _appel_organe()
    except Exception as exc:
        return {"statut": "ILLISIBLE", "raison": f"erreur organe web: {exc}", "fragments_marques": 0}

    if not res:
        return {"statut": "ILLISIBLE", "raison": "page muette (aucun resultat)", "fragments_marques": 0}

    textes = [
        f"{item.get('title', '')} {item.get('content', '') or item.get('snippet', '')}".strip()
        for item in res
        if isinstance(item, dict)
    ]
    corps = "\n".join(t for t in textes if t)
    if not corps:
        return {"statut": "ILLISIBLE", "raison": "page muette (contenu vide)", "fragments_marques": 0}

    if not _texte_revendique_riemann(corps):
        return {"statut": "OUVERT", "fragments_marques": 0}

    cibles = list(sources) if sources else []
    if not cibles:
        return {"statut": "REVENDIQUE", "fragments_marques": 0}

    placeholders = ",".join("?" * len(cibles))
    ids = [
        r[0]
        for r in conn.execute(
            f"SELECT id FROM rag_chunks WHERE source IN ({placeholders}) AND +active=1",
            cibles,
        ).fetchall()
    ]
    for cid in ids:
        conn.execute(
            "UPDATE rag_chunks SET active=0, retraction_status='REVENDIQUE' WHERE id=? AND +active=1",
            (cid,),
        )
    conn.commit()
    return {"statut": "REVENDIQUE", "fragments_marques": len(ids)}


if __name__ == "__main__":  # point d'entree de l'organe (trusted_script) : --redigerer-ingeres [--limite N]
    import argparse as _ap

    import sys as _sys_cal  # 07/12 owner « refaire les 20 » : geste lu avant le parser commun
    if "--archiver-calibration" in _sys_cal.argv:
        print(json.dumps(archiver_calibration(motif="petits_modeles"), ensure_ascii=False))
        raise SystemExit(0)
    _p = _ap.ArgumentParser(description="forge_watch_agent : gestes de l'organe de veille")
    _p.add_argument("--redigerer-ingeres", action="store_true")
    _p.add_argument("--limite", type=int, default=None)
    # 04/12 adoption de l'ingere : --adopter --theme T --prefixe P [--prefixe P2] [--terme X ...] -> veille + brouillon
    _p.add_argument("--adopter", action="store_true")
    _p.add_argument("--theme", default="")
    _p.add_argument("--prefixe", action="append", default=[])
    _p.add_argument("--terme", action="append", default=[])
    _p.add_argument("--agent", default="SYSTEM")
    # 04/12 : regenerer le brouillon d'UNE veille (adoptee ou non) sans en creer une seconde ni toucher les autres
    _p.add_argument("--job", default="")
    # 04/12 : recalculer le verdict d'une veille apres promotion de sa fiche (geste organe, revalider_verdict_veille)
    _p.add_argument("--revalider", default="")
    # 05/12 (NR test_promouvoir_cli_nr) : promouvoir un candidat de la zone candidats = geste ORGANE, jury compris
    _p.add_argument("--promouvoir", default="")
    _p.add_argument("--fiche", default="")
    # 05/12 soir (choix owner « run_job + publication gouvernee ») : jury long en run_job, fiche ecrite dans une zone
    # du bac, veille NON revalidee ; publication dans docs/veilles par governed_edit, puis --revalider.
    _p.add_argument("--docs-dir", default="")
    # 05/12 soir (NR test_candidat_une_veille_cli_nr) : candidat d'UN brouillon, redige par grand modele, non promu
    _p.add_argument("--candidat", default="")
    _p.add_argument("--redacteurs", default="")  # ex. claude_cli,gemini_cli : redaction au palier L (defaut : gratuits)
    # 06/12 (choix owner « LEGACY_UNVERIFIED », NR test_fiches_legacy_unverified_nr) : marquer les fiches sans jury
    _p.add_argument("--marquer-legacy", action="store_true")
    # 06/12 (NR test_rejeu_jury_legacy_nr) : rejeu du jury de fiches LEGACY (noms separes par des virgules)
    _p.add_argument("--rejouer-legacy", default="")
    _p.add_argument("--rejeu-publier", action="store_true")
    # 06/12 (NR test_cli_publie_le_candidat_montre) : candidat redige (zone candidats) a rejuger/publier
    _p.add_argument("--rejeu-candidat", default="")
    _p.add_argument("--rediger-ids", default="")  # brouillons regeneres par l'organe (wj_ separes par des virgules)
    _a = _p.parse_args()
    if _a.marquer_legacy:
        _ml = marquer_legacy()
        print("LEGACY", _ml.get("etat"), "marquees=%s" % _ml.get("marquees"), "sans_jury=%s" % _ml.get("sans_jury"),
              _ml.get("raison") or "")
    if _a.rediger_ids:
        _rg = redigerer_ingeres(ids=[i.strip() for i in _a.rediger_ids.split(",") if i.strip()])
        print("REDIGE refus=%s regeneres=%s echecs=%s inconnus=%s" % (
            _rg.get("refus"), [x["job_id"] for x in _rg.get("regeneres") or []],
            [(x["job_id"], str(x.get("raison"))[:120]) for x in _rg.get("echecs") or []], _rg.get("inconnus")))
    for _nom in [n.strip() for n in _a.rejouer_legacy.split(",") if n.strip()]:
        _rj = rejouer_jury_legacy(_racine_depot(), _nom, publier=_a.rejeu_publier,
                                  candidat=_a.rejeu_candidat or None)
        print("REJEU", _nom, _rj.get("etat"), _rj.get("statut") or "", "|", str(_rj.get("raison") or "")[:300])
    if _a.candidat:
        _rc = candidat_cli(_a.candidat, fiche=_a.fiche or None,
                           redacteurs=[x.strip() for x in _a.redacteurs.split(",") if x.strip()] or None)
        print("CANDIDAT", _rc.get("statut"), "|", _rc.get("raison") or "", "|", _rc.get("candidat") or "")
    if _a.promouvoir:
        _rp = promouvoir_candidat(_a.promouvoir, surface=SURFACE_ORGANE_VEILLE, fiche=_a.fiche or None,
                                  docs_dir=_a.docs_dir or None, revalider=not _a.docs_dir)
        print("PROMOTION", _rp.get("statut"), "|", _rp.get("raison"), "|", _rp.get("fiche") or "")
    if _a.revalider:
        _v = revalider_verdict_veille(_a.revalider)
        print("VERDICT", _a.revalider, _v.get("status"), _v.get("fiche") or "", _v.get("reason") or "")
    if _a.job and not _a.adopter:
        _c = _get_conn()
        try:
            _row = _c.execute("SELECT theme FROM watch_jobs WHERE id=?", (_a.job,)).fetchone()
            _r = _step_digest(_c, _a.job, (_row[0] if _row else "") or "") if _row else {"ok": False,
                                                                                        "reason": "veille inconnue"}
        finally:
            _c.close()
        print("REDIGE", _a.job, "ok=%s" % _r.get("ok"), "chunks=%s" % _r.get("n_chunks"), _r.get("draft_path"),
              _r.get("reason") or "")
    if _a.adopter:
        _jid = adopter_ingere(_a.theme, _a.prefixe, termes=_a.terme, agent=_a.agent)
        _c = _get_conn()
        try:
            _r = _step_digest(_c, _jid, _a.theme)
        finally:
            _c.close()
        print("ADOPTE", _jid, "ok=%s" % _r.get("ok"), "chunks=%s" % _r.get("n_chunks"), _r.get("draft_path"),
              _r.get("reason") or "")
    if _a.redigerer_ingeres:
        _r = redigerer_ingeres(limite=_a.limite)
        for _x in _r["regeneres"]:
            print("OK", _x["job_id"], "chunks=%s" % _x["n_chunks"], _x["draft_path"])
        for _x in _r["echecs"]:
            print("ECHEC", _x["job_id"], _x["raison"])
        print("BILAN redigerer_ingeres : refus=%s regeneres=%d echecs=%d"
              % (_r["refus"], len(_r["regeneres"]), len(_r["echecs"])))

