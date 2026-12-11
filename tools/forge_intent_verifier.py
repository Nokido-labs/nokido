#!/usr/bin/env python3
"""forge_intent_verifier.py — chaque demande owner est-elle DANS LE CODE ?

`forge_intent_miner` repond « le mot-clef apparait-il dans un MESSAGE DE COMMIT ».
Ce n'est pas la question. Un commit raconte une intention ; seul le code dit si
elle a pris. Mesure 2026-08-12 : 485 intentions distinctes sur 24 210 tours owner,
dont 57 sans aucune trace git — mais AUCUNE n'avait ete confrontee au depot.

METHODE (deterministe, zero quota, zero cloud)
==============================================
1. Reutilise `extraire()` du mineur : meme corpus, memes filtres de parole.
2. Construit UN index inverse du code (une seule passe) : terme -> fichiers.
   app/, tools/, tests/, docs/ + sous-dossiers de premier niveau.
3. Pour chaque intention, prend les termes DISCRIMINANTS de ses exemples et
   demande a l'index qui les porte.

Verdict, volontairement prudent :
  ANCRE   >= 2 termes discriminants presents ET un identifiant de code parmi eux
  PRESENT >= 2 termes discriminants presents
  PARTIEL  1 terme
  ABSENT   0 -> la demande n'a laisse AUCUNE trace dans le depot

Un terme discriminant est un token >= 5 caracteres, hors mots outils francais et
hors vocabulaire ubiquitaire du projet (`nokido`, `forge`, `hub`...) : ces mots-la
matchent partout et feraient passer n'importe quoi pour livre. La lecon des 99
faux positifs de la journee est ecrite ici : ne jamais conclure sur un terme
generique.

MODE MEMOIRE (owner 21/10) : `--memoire --dist <clone du dist public>`
--------------------------------------------------------------------
Les regles de la MEMOIRE de session (feedback, decisions, gotchas) ne sont ni
suivies dans alpha ni livrees dans le dist : elles ne vivent que dans le RAG
local (sources `memory:<fiche>`). Ce mode leslit (RAG en LECTURE SEULE, plan
verifie) et les confronte au CORPS DISTRIBUE — pas au depot de travail : la
question est « la regle est-elle LIVREE ? ». Meme moteur de verdict que le
reste du module, jamais un second.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "sandbox" / "intentions_verifiees.json"
# Registre des demandes owner (owner 17/10 : « a l'avenir aucune demande ne doit se perdre ») : zone PERENNE du
# tableau noir (forge_swarm_blackboard._ZONES_PERENNES, jamais elaguee) + copie locale du dernier passage.
REGISTRE = ROOT / "sandbox" / "demandes_owner_registre.json"
ZONE_DEMANDES = "demandes_owner"

# Mots outils + vocabulaire ubiquitaire : presents partout, donc sans valeur de preuve.
_BANNIS = {
    "alors", "apres", "avant", "avoir", "beaucoup", "cela", "cette", "chaque",
    "comme", "comment", "dans", "depuis", "donc", "elle", "encore", "entre",
    "etre", "faire", "fait", "faut", "hors", "jamais", "leur", "mais", "meme",
    "moins", "notre", "nous", "parce", "pareil", "plus", "pour", "pourquoi",
    "quand", "quoi", "sans", "sera", "seulement", "sous", "sur", "toujours",
    "tous", "tout", "toute", "toutes", "tres", "veux", "voir", "vraiment",
    "avec", "cest", "peut", "bien", "aussi", "deja", "faudrait", "merci",
    # ubiquitaire projet
    "nokido", "laforge", "forge", "code", "fichier", "fichiers", "python",
    "session", "sessions", "agent", "agents", "outil", "outils", "tool",
    "tools", "system", "systeme", "projet", "test", "tests", "error", "erreur",
    "self", "return", "import", "print", "true", "false", "none", "data",
}
_RE_TOK = re.compile(r"[a-z_][a-z0-9_]{4,}")
# Un identifiant de code vaut plus qu'un mot de prose : snake_case ou .py
_RE_IDENT = re.compile(r"^[a-z]+_[a-z0-9_]+$")

_ZONES = ("app", "tools", "tests", "docs", "proxy_deno")
_EXT = {".py", ".ts", ".md", ".toml", ".json", ".ps1", ".bat"}
# AUTO-CONTAMINATION, mesuree le 2026-08-12 : mes propres sorties
# (`docs/demandes_graph*.json`, `sandbox/demandes_verifiees.json`) contiennent le
# TEXTE des demandes. Une fois ecrites, elles sont reindexees au passage suivant,
# chaque demande y retrouve tous ses mots rares, la co-occurrence est garantie et
# tout bascule en PRESENT. Effet mesure : ABSENT 28 -> 25 et PARTIEL 69 -> 45
# sans qu'une ligne de code applicatif n'ait bouge, et les deux exports arrivaient
# EN TETE du PPR. Un outil qui se lit lui-meme se donne raison.
_SKIP = ("__pycache__", "node_modules", ".git", "_attic", "cutover_",
         "RAG_plain_bak", "sandbox/workspace",
         "demandes_graph", "demandes_verifiees", "intentions_verifiees",
         "triage_regressions", "intentions.json")

# L3 roadmap v2 : les lignes des fichiers d'instructions du depot (et des
# collages de specs) sont du CONTEXTE d'agent, pas de la parole owner. On en
# tire les clefs _norme pour les ecarter des enonces ; un compteur module rend
# le nombre d'ecartees.
ECARTES_INSTRUCTIONS = 0
_FICHIERS_INSTRUCTIONS_RACINE = ("CLAUDE.md", "RULES_SHARED.md", "AGENTS.md", "GEMINI.md")
_LIGNES_INSTRUCTIONS_CACHE = None  # (set, nb_illisibles) — calcule une fois par passe


def _est_ligne_tableau_markdown(phrase: str) -> bool:
    """Une ligne de tableau markdown : commence par '|' et comporte au moins 2 '|'."""
    return phrase.startswith("|") and phrase.count("|") >= 2


def _lignes_instructions(racines=None) -> set:
    """Cles _norme(ligne) de chaque ligne non vide des fichiers d'instructions.

    racines : repertoire(x) a explorer (defaut [ROOT]). Le depot parent apporte
    en outre son CLAUDE.md (../CLAUDE.md) s'il est lisible. Un fichier illisible
    est compte et dit a l'ecran, jamais avale silencieusement. Resultat mis en
    cache : calcule une fois par passe.
    """
    global _LIGNES_INSTRUCTIONS_CACHE
    if _LIGNES_INSTRUCTIONS_CACHE is not None:
        return _LIGNES_INSTRUCTIONS_CACHE[0]
    if racines is None:
        racines = [ROOT]
    lignes: set = set()
    illisibles = 0

    def _ajouter(p: Path) -> None:
        nonlocal illisibles
        if not p.is_file():
            return
        try:
            for ligne in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if ligne.strip():
                    lignes.add(_norme(ligne))
        except OSError as e:
            illisibles += 1
            print("[verif] instruction illisible : %s (%s: %s)" % (p, type(e).__name__, e), flush=True)

    for racine in racines:
        racine = Path(racine)
        for nom in _FICHIERS_INSTRUCTIONS_RACINE:
            _ajouter(racine / nom)
        skills = racine / "docs" / "skills"
        if skills.is_dir():
            for p in sorted(skills.rglob("SKILL.md")):
                _ajouter(p)
    # Depot parent : son CLAUDE.md (../CLAUDE.md) s'il est lisible.
    _ajouter(ROOT.parent / "CLAUDE.md")

    _LIGNES_INSTRUCTIONS_CACHE = (lignes, illisibles)
    return lignes


def _fichiers():
    # La RACINE d'abord : CLAUDE.md, GEMINI.md, INFRA.md, README... c'est la que
    # vivent les REGLES. Sans elle, une consigne parfaitement ecrite passait pour
    # un manque — « anti-dup strict : savoir si ca existe AVANT d'en coder un »
    # est la section 3 de CLAUDE.md, et sortait pourtant en ABSENT. Une demande
    # satisfaite par une regle est satisfaite.
    for f in sorted(ROOT.iterdir()):
        if f.is_file() and f.suffix.lower() in _EXT:
            yield f, f.name
    for z in _ZONES:
        base = ROOT / z
        if not base.is_dir():
            continue
        for f in base.rglob("*"):
            rel = f.relative_to(ROOT).as_posix()
            if not f.is_file() or f.suffix.lower() not in _EXT:
                continue
            if any(s in rel for s in _SKIP):
                continue
            yield f, rel


def _indexe(paires) -> tuple:
    """terme -> set(chemins), UNE seule passe. Moteur PARTAGE : `_index()` (le depot)
    et `index_de()` (une liste donnee) ne peuvent pas diverger — deux indexeurs
    finiraient par donner deux verdicts au meme enonce, et personne ne saurait
    lequel croire."""
    idx: dict = {}
    n = 0
    for rel, txt in paires:
        n += 1
        for t in set(_RE_TOK.findall(str(txt or "").lower())):
            if t in _BANNIS:
                continue
            idx.setdefault(t, set()).add(rel)
    return idx, n


def _index():
    """terme -> set(chemins). Une seule passe sur le depot."""
    paires = []
    for f, rel in _fichiers():
        try:
            txt = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/forge_intent_verifier.py', 105, exc_info=True)
            continue
        paires.append((rel, txt))
    return _indexe(paires)


def index_de(fichiers: dict) -> tuple:
    """Le MEME index que `_index()`, mais sur une liste DONNEE : {chemin: texte}.

    C'est ce qui permet de juger une regle contre le CORPS DISTRIBUE (un clone
    public) sans reecrire la mecanique d'indexation."""
    return _indexe((str(c), str(t or "")) for c, t in (fichiers or {}).items())


# PONTS DE VOCABULAIRE. L'owner demande en francais courant, le code s'ecrit en
# anglais technique : sans passerelle, une demande PARFAITEMENT satisfaite sort
# en ABSENT. Mesure 2026-08-12, quatre faux manques verifies a la main :
#   « mode dev a acces libre »        -> tools/forge_dev_mode.py (arm/disarm de
#                                        l'escape hatch privileged=true)
#   « une autre VM ... serveur dns »  -> tools/forge_vm_dns.py (VM StackDNS
#                                        AdGuardHome, localhost)
#   « lancement auto brain_worker/Llama » -> forge_llm_ondemand + llama_keeper vivant
#   « couche de droits pour un llm admin » -> app/forge_access_switches.py (ReBAC)
# Envoyer rebatir ces quatre-la aurait produit exactement le doublon que la regle
# anti-duplication interdit. Le pont est DETERMINISTE et court : pas de LLM, pas
# de synonymie devinee — seulement des correspondances constatees.
_PONTS = {
    "dev": ["dev_mode", "privileged", "escape"],
    "libre": ["dev_mode", "privileged"],
    "dns": ["vm_dns", "adguard", "netcfg", "resolver"],
    "doh": ["vm_dns", "adguard", "dnsovertls", "dnscrypt"],
    "dot": ["vm_dns", "adguard", "dnsovertls"],
    "autonome": ["ondemand", "keeper", "autonomous", "wanted"],
    "lancement": ["ondemand", "keeper", "spawn", "launcher"],
    "automatique": ["ondemand", "keeper", "autostart", "wanted"],
    "droit": ["rbac", "access_switches", "ring", "acl"],
    "droits": ["rbac", "access_switches", "ring", "acl"],
    "admin": ["rbac", "privileged", "access_switches"],
    "logger": ["network_logger", "trace_sidecar", "audit"],
    "log": ["network_logger", "trace_sidecar", "audit"],
    "stdio": ["stdio_bridge", "mcp_stdio"],
    "interface": ["web_hub", "dashboard", "widget"],
    "monitoring": ["vitals", "health_diagnostic", "inspector"],
    "notification": ["notify", "postal", "inbox"],
    "token": ["bearer", "vault", "dpapi", "capability"],
    "certificat": ["cert", "tls", "x509"],
    "backend": ["settings", "config", "toml"],
    "emuler": ["mock", "fixture", "simul"],
    "parc": ["netcfg", "equipment", "topology"],
}


def _elargis(termes: list) -> list:
    """Ajoute les identifiants de code correspondant au vocabulaire owner."""
    out = list(termes)
    for t in termes:
        out.extend(_PONTS.get(t, ()))
    vus, res = set(), []
    for t in out:
        if t not in vus:
            vus.add(t)
            res.append(t)
    return res


def _termes(intent: dict) -> list:
    """Termes discriminants d'une intention, tires de ses exemples reels."""
    txt = " ".join(intent.get("exemples") or [])[:4000].lower()
    vus, out = set(), []
    for t in _RE_TOK.findall(txt):
        if t in _BANNIS or t in vus:
            continue
        vus.add(t)
        out.append(t)
    return out[:40]


# Marqueurs d'une DEMANDE. Deux registres, parce que l'owner commande de deux
# facons : de sa propre voix, et en COLLANT une spec (« coller = endosser »,
# regle du 2026-08-12). Une spec collee ne dit pas « je veux » : elle dit
# « doit », « exigence », « objectif », ou pose une puce markdown. Ne chercher
# que le premier registre revenait a ignorer la moitie des commandes.
_RE_IMPERATIF = re.compile(
    r"\b(il faut|faudrait|je veux|j'aimerais|tu dois|n'oublie|noublie|"
    r"corrige|corriges|ajoute|ajoutes|mets|met en|fais|refais|arrete|arrête|"
    r"verifie|vérifie|assure-toi|assure toi|pense a|pense à|attention|"
    r"surtout pas|jamais|toujours|je veu|je vx|remets|repare|répare|"
    r"implemente|implémente|cable|câble|branche|supprime|nettoie|"
    # registre SPEC (copier-coller endosse)
    r"doit|doivent|devra|devront|necessaire|nécessaire|exigence|requis|"
    r"obligatoire|objectif|garantir|assurer|permettre|eviter|éviter|"
    r"interdire|empecher|empêcher|a implementer|à implémenter|a cabler|"
    r"à câbler|todo|on veut|il nous faut|prevoir|prévoir|mettre en place)\b"
    # 22/11 : l'owner ecrit souvent ses consignes a l'INFINITIF (« Optimiser le cache RAM du daemon. ») : verbe
    # d'action EN TETE de ligne seulement -- au milieu (« je vais tester ») ce n'est pas une consigne.
    r"|^\s*(?:optimiser|mettre [aà] jour|corriger|ajouter|d[eé]boguer|impl[eé]menter|v[eé]rifier|r[eé]parer|"
    r"supprimer|nettoyer|cr[eé]er|int[eé]grer|brancher|c[aâ]bler|tester|mesurer|documenter|configurer|migrer|"
    r"r[eé]duire|acc[eé]l[eé]rer|am[eé]liorer|relancer|installer|activer|d[eé]sactiver|ing[eé]rer|indexer|"
    r"d[eé]l[eé]guer|auditer|refactorer)\b",
    re.IGNORECASE | re.MULTILINE)

# CONTAMINATIONS. Tout ce qui traverse un tour owner n'est pas sa parole : il y
# passe aussi mes comptes rendus, des messages de service, des fragments de
# tableaux et des extraits de code numerotes. Mesure 2026-08-12 : la liste des
# manques etait polluee par « SSH_HOST obligatoire » (132 fois — un message de
# service), « py  3121 chars -> disque TODO » (une cellule de tableau) et
# « 2c382 toujours present) » (un bout de hash). Chacun de ces faux manques
# aurait envoye travailler sur du vide.
_RE_MA_VOIX = re.compile(
    r"^\s*(py:|\d+:|\[|--- )|gate (vert|rouge)|reste non verifie|"
    r"\brc=\d|\bok\b.*\bcommit\b|^\s*[A-Za-z_/\\.]+\.py:\d+", re.IGNORECASE)
_RE_CONTAMINE = re.compile(
    r"\s{4,}"                       # alignement de tableau / colonnes
    r"|\bchars\b\s*->"              # « 3121 chars -> disque »
    r"|^\s*(py|rst|md|json|toml|txt|yml|yaml|log)\b\s"   # cellule = extension seule
    r"|^\s*\\n\s*\d+:"              # extrait de source numerote
    r"|\bobligatoire\b.*⚠|⚠.*\bobligatoire\b"           # message de service
    r"|^[0-9a-f]{4,}\b"             # fragment de hash
    r"|\bTODO\s*$"                  # cellule TODO
    r"|done_when:|^\s*toml\s*\(",
    re.IGNORECASE)


def _instant(quand):
    """Un instant comparable quelle que soit la surface : le RAG date en epoch (entier, rendu tel quel), la capture en
    ISO (converti en epoch, UTC si sans fuseau). Illisible -> None : jamais une date inventee."""
    if quand is None or isinstance(quand, (int, float)):
        return quand
    try:
        from datetime import datetime, timezone
        d = datetime.fromisoformat(str(quand).replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()
    except ValueError:  # muet-ok : une date illisible vaut None, que _date affiche « ? » -- jamais une date inventee
        return None


def _strf_utc(quand, fmt: str, absent: str) -> str:
    """Formate un instant (epoch ou ISO) en UTC, `absent` si illisible (une definition, cliquet clones 08/12)."""
    import time
    q = _instant(quand)
    return time.strftime(fmt, time.gmtime(q)) if q is not None else absent


def _date(quand) -> str:
    return _strf_utc(quand, "%Y-%m-%d", "?")


def _norme(phrase: str) -> str:
    """Cle de deduplication d'une demande : la meme pour toutes les surfaces et pour le registre."""
    return re.sub(r"[^a-z0-9]+", " ", str(phrase).lower()).strip()[:110]


def _enregistrer_entree(vus: dict, ph: str, quand, surface: str = "", nature: str = "demande",
                       origine: str = "", session: str = "", extrait: str = "") -> None:
    """Enregistre une entree (demande ou piste) dans `vus` en gardant `demande` et `piste` distincts."""
    cle_norme = _norme(ph)
    if not cle_norme:
        return
    cle = (nature, cle_norme)
    e = vus.setdefault(cle, {"texte": ph, "occurrences": 0, "vu_le": None, "revu_le": None, "nature": nature})
    e["occurrences"] += 1
    # 06/12 (NR tests/nr/test_intent_verifier_provenance_par_occurrence_nr.py) : CHAQUE occurrence garde sa provenance.
    # Avant, seules la 1re origine/session/extrait survivaient : impossible de prouver qu'une veille vient d'une
    # demande precise d'une conversation precise. Les champs historiques ci-dessous restent ceux de la 1re.
    e.setdefault("provenances", []).append({
        "origine": origine, "session": session, "surface": surface,
        "horodatage": _horodatage_iso(quand) if quand is not None else None, "extrait": (extrait or "")[:200]})
    if surface:
        e.setdefault("surfaces", set()).add(surface)
    if origine and not e.get("origine"):
        e["origine"] = origine
    if session and not e.get("session"):
        e["session"] = session
    if extrait and not e.get("extrait"):
        e["extrait"] = extrait
    if quand is not None:
        e["vu_le"] = quand if e["vu_le"] is None else min(e["vu_le"], quand)
        e["revu_le"] = quand if e["revu_le"] is None else max(e["revu_le"], quand)
        if not e.get("horodatage"):
            e["horodatage"] = _horodatage_iso(quand)


def _horodatage_iso(quand) -> str:
    """Horodatage ISO UTC lisible depuis epoch ou chaine ISO, ou chaine vide si absent."""
    return _strf_utc(quand, "%Y-%m-%dT%H:%M:%SZ", "")


def _extraire_extrait(texte: str, limite: int = 160) -> str:
    """Court extrait sur une ligne pour la provenance (jamais un dump complet)."""
    return re.sub(r"\s+", " ", (texte or "").strip())[:limite]


def exclure_brut(bloc: str) -> str:
    """Elimine deterministement les blocs harness et bannieres avant tout LLM."""
    sans_harness = re.sub(
        r"<(?:event|task-notification|system-reminder)>[\s\S]*?</(?:event|task-notification|system-reminder)>",
        " ",
        bloc,
        flags=re.IGNORECASE,
    )
    lignes = []
    for ligne in sans_harness.splitlines():
        if "[SYSTEM NOTIFICATION" in ligne:
            continue
        if re.match(r"^\s*(?:===|---|\*\*\*)", ligne):
            continue
        lignes.append(ligne)
    return "\n".join(lignes)


def _nettoyer_bloc_owner(bloc: str) -> str:
    """Retire blocs harness, bannieres, blocs de code, sorties shell/outils, traces et JSON brut d'un bloc owner."""
    sans_brut = exclure_brut(bloc[:6000])
    sans_code = re.sub(r"```[\s\S]*?```", " ", sans_brut)
    lignes = []
    for ligne in sans_code.splitlines():
        if _RE_LIGNE_BRUIT_OUTIL.match(ligne):
            continue
        lignes.append(ligne)
    return "\n".join(lignes)


def _accumuler(vus: dict, bloc: str, quand, re_machine, surface: str = "", session: str = "") -> None:
    """Ajoute a `vus` les phrases-demandes d'UN tour owner, quelle que soit la surface qui l'a recu (conversation
    ingeree au RAG ou tour capture en direct) : meme decoupe, memes filtres, meme cle de deduplication."""
    global ECARTES_INSTRUCTIONS
    quand = _instant(quand)
    propre = _nettoyer_bloc_owner(bloc)
    # Decoupe aussi sur les puces et numerotations : dans une spec collee,
    # une exigence tient sur une puce, pas sur une phrase ponctuee.
    for ph in re.split(r"(?<=[.!?])\s+|\n+|(?:^|\s)[-*•]\s+|(?:^|\s)\d+[.)]\s+", propre):
        if not ph:
            continue
        ph = ph.strip()
        est_question = ph.endswith("?")
        ph = ph.rstrip(".!").strip()
        if est_question:
            continue
        if not (20 <= len(ph) <= 600) or not _RE_IMPERATIF.search(ph):
            continue
        if _RE_MA_VOIX.search(ph) or _RE_CONTAMINE.search(ph):
            continue
        # PREMIER JET : on rappelait ici `_est_parole_owner`. Double filtre
        # redondant — la phrase vient DEJA d'un tour owner — et il coupait
        # tout : 96 demandes retenues sur 24 210 tours, toutes a 1
        # occurrence (donc la deduplication ne fusionnait rien : il n'y
        # avait presque rien a fusionner). Seul le rejet de la matiere
        # MACHINE (logs, JSON, diffs colles) reste justifie.
        if re_machine.search(ph):
            continue
        if _norme(ph) in _lignes_instructions() or _est_ligne_tableau_markdown(ph):
            ECARTES_INSTRUCTIONS += 1
            continue
        _enregistrer_entree(vus, ph, quand, surface=surface, nature="demande", session=session)


_RE_ROLE_LIGNE = re.compile(
    r"^(?:#{1,6}\s*)?\[(user|human|humain|user_explicit|assistant|model|system|gemini|agy|tool|resume)\][ \t]*",
    re.IGNORECASE | re.MULTILINE)  # re.M : M2, le tour owner peut ouvrir n'importe quelle ligne du chunk
_ROLES_OWNER = {"user", "human", "humain", "user_explicit"}

_RE_PASTED = re.compile(r"<pasted_content\b[^>]*>(.*?)(?:</pasted_content\b[^>]*>|$)", re.IGNORECASE | re.DOTALL)
_RE_EXCL_TECH = re.compile(
    r"(?:^|\n)\s*(?:PS [A-Z]:\\|PS \[PATH|PowerShell \d|Traceback \(most recent|=== short test|"
    r"diff --git|--- a/|\+\+\+ b/|Claude Code v\d|Opus \d|Cogitated for |● Reading |⎿\s+|"
    r"Hooks\n\s+\d+ hooks|MCP Servers|MCP client for `|CONSIGNE_\w*_POUR_AGY|VERDICT_VALIDITE_RECORD_AGY|"
    r"quota Argon|RESTE = OWNER|Reconnexion MCP|={10,})|"
    r"^\s*---\s*\ntitle:|^\s*[\{\[]\s*(?:\"|[\{\[]|\n\s*\")|"
    r"^\s*(?:def |class |import |from \w+ import )",
    re.IGNORECASE,
)
_RE_AUTRE_LLM = re.compile(r"\b(gemini\s*web|claude\s*desktop|grok|deepseek|perplexity)\b", re.IGNORECASE)
_RE_CHATGPT_EXPLICIT = re.compile(r"\bchatgpt\b", re.IGNORECASE)
_RE_CHATGPT_STRUCT = re.compile(
    r"(?m)^(?:#{1,4}\s+\S|\*\*[^*\n]{4,90}\*\*\s*:?\s*$|\d+\.\s+\*\*|[-*•]\s+\*\*)")
_RE_CHATGPT_TON = re.compile(
    r"(?:^(?:oui|non)[.,!]\s+|c['’]est une (?:excellente|tr[eè]s bonne|bonne)|ton diagnostic|"
    r"l['’]analyse de claude|le travail d['’]investigation|bravo pour|"
    r"voici (?:l['’]analyse|une architecture|le plan|ce que|comment|la s[eé]quence)|"
    r"ce que je ferais|je partirais sur|ma recommandation|recommandation d['’]architecture|"
    r"je recommande|je sugg[eè]re|je t['’]autorise|feu vert|en r[eé]sum[eé]|verdict|"
    r"prochaine [eé]tape|[aà] ce stade|accord sur les|\*\(note\s*:|"
    r"il serait (?:pertinent|pr[eé]f[eé]rable|utile|judicieux)|option\s+[a-z0-9]\b)",
    re.IGNORECASE,
)
_RE_PISTE_SIGNAL = re.compile(
    r"\b(recommandation|je recommande|ma recommandation|ce que je ferais|je partirais sur|"
    r"je sugg[eè]re|je suggere|piste[s]?|prochaine[s]? [eé]tape[s]?|[aà] envisager|on pourrait|"
    r"il serait (?:pertinent|pr[eé]f[eé]rable|preferable|utile|judicieux)|option\s+[a-z0-9]+|"
    r"conclusion architecturale|verdict|proposition)\b",
    re.IGNORECASE,
)
_RE_DIRECTIVE_ENTETE = re.compile(
    r"\b(ce qui doit|exigence[s]?|obligatoire|correction[s]? urgente[s]?|blocage[s]?)\b",
    re.IGNORECASE,
)
_RE_ENTETE_MD = re.compile(r"^\s*(?:#{1,4}\s+(.+?)|\*\*([^*\n]{3,90})\*\*\s*:?)\s*$")
_RE_PREFIXE_LISTE = re.compile(r"^\s*(?:[-*•]\s+|\d+[.)]\s+|\*\*[^*\n]{2,50}\*\*\s*:?\s*)")
_RE_DATE_LIGNE = re.compile(r"^(?:.*?\s—\s*)?(\d{4}-\d{2}-\d{2})\s*$")
_RE_LIGNE_BRUIT_OUTIL = re.compile(
    r"^\s*(?:==|[$>](?:\s|$)|PS\s*>|PS\s+[A-Z]:\\|>>>|\.\.\.\s|Traceback\b|File\s+\"|[\{\[]\s*[\"\{\[]|\}\s*,?\s*$)"
)
_RE_RECO_COND = re.compile(
    r"\b(?:il\s+faudrait|il\s+serait\s+(?:pertinent|pr[eé]f[eé]rable|preferable|utile|judicieux)\s+de|"
    r"on\s+devrait|tu\s+devrais|vous\s+devriez|il\s+conviendrait\s+de|"
    r"je\s+recommande\s+de|je\s+sugg[eè]re\s+de)\b",
    re.IGNORECASE,
)
_RE_OBJET_TECH = re.compile(
    r"(?:[a-z]+_[a-z0-9_]+|\b\w+\.(?:py|ts|js|json|md|sql|db|toml|yaml|yml|ps1|sh)\b|"
    r"\b(?:cache|ram|vram|base|sch[eé]ma|schema|sql|sqlite|index|table|colonne|api|hub|mcp|rag|ssot|"
    r"daemon|worker|route|proxy|service|module|fonction|classe|test|tests|nr|git|commit|branche|"
    r"worktree|config|env|port|socket|token|secret|auth|ring|firewall|gpu|cpu|ollama|llm|prompt|"
    r"json|yaml|toml|script|pipeline|job|queue|lock|mutex|thread|async|log|quota|budget|regex|"
    r"endpoint|cli|http|ssh|docker|pytest|tampon|verrou|flux|cron)\b)",
    re.IGNORECASE,
)


def est_collage_chatgpt_web(texte: str, commentaire_owner: str = "") -> bool:
    """Reconnait un collage venu de ChatGPT web (et ecarte bruit technique, code, UI et autres LLM)."""
    t = (texte or "").strip()
    if len(t) < (40 if _RE_CHATGPT_EXPLICIT.search(commentaire_owner) else 80):
        return False
    if _RE_AUTRE_LLM.search(commentaire_owner) and not _RE_CHATGPT_EXPLICIT.search(commentaire_owner):
        return False
    if _RE_EXCL_TECH.search(t[:1200]):
        return False
    if _RE_CHATGPT_EXPLICIT.search(commentaire_owner):
        return True
    has_struct = bool(_RE_CHATGPT_STRUCT.search(t))
    tons = _RE_CHATGPT_TON.findall(t)
    if has_struct and tons:
        return True
    return len({x.lower()[:12] for x in tons}) >= 2


def _segmenter_tour_owner(bloc: str) -> tuple[str, list[str]]:
    """Separe dans un tour owner le texte tape par l'owner et les collages ChatGPT web reconnus."""
    pastes = list(_RE_PASTED.finditer(bloc))
    if pastes:
        commentaire = _RE_PASTED.sub(" ", bloc).strip()
        collages = [m.group(1).strip() for m in pastes if est_collage_chatgpt_web(m.group(1), commentaire)]
        return commentaire, collages
    if est_collage_chatgpt_web(bloc, ""):
        return "", [bloc.strip()]
    lignes = bloc.splitlines()
    if len(lignes) >= 2 and _RE_CHATGPT_EXPLICIT.search(lignes[0]):
        reste = "\n".join(lignes[1:]).strip()
        if est_collage_chatgpt_web(reste, lignes[0]):
            return lignes[0].strip(), [reste]
    return bloc, []


def _extraire_collage_chatgpt(vus: dict, collage: str, commentaire_owner: str, quand,
                              re_machine, surface: str = "", session: str = "") -> None:
    """Extrait demandes et pistes d'un collage ChatGPT web avec provenance et distinction PISTE/demande."""
    quand = _instant(quand)
    owner_endosse = bool(commentaire_owner.strip() and _RE_IMPERATIF.search(commentaire_owner))
    extrait = _extraire_extrait(collage)
    en_piste_section = False
    for ligne in collage[:8000].splitlines():
        s = ligne.strip()
        if not s:
            continue
        m_ent = _RE_ENTETE_MD.match(s)
        if m_ent:
            titre = (m_ent.group(1) or m_ent.group(2) or "").strip()
            if _RE_PISTE_SIGNAL.search(titre):
                en_piste_section = True
            elif _RE_DIRECTIVE_ENTETE.search(titre):
                en_piste_section = False
            continue
        propre = _RE_PREFIXE_LISTE.sub("", s).replace("**", "").strip()
        for ph in re.split(r"(?<=[.!?])\s+", propre):
            ph = ph.strip()
            if not (20 <= len(ph) <= 600):
                continue
            if _RE_MA_VOIX.search(ph) or _RE_CONTAMINE.search(ph) or re_machine.search(ph):
                continue
            est_actionnable = bool(_RE_IMPERATIF.search(ph) or _RE_RECO_COND.search(ph))
            if not est_actionnable or not _RE_OBJET_TECH.search(ph):
                continue
            _enregistrer_entree(vus, ph, quand, surface=surface, nature="piste",
                                origine="collage_chatgpt_web", session=session, extrait=extrait)


# L2-quater (23/11) : un tour `[user]` n'est pas forcement de la parole owner -- rappels systeme, notifications de
# taches, sorties de hooks, recap automatique du CLI, resume de compaction et reponses a un choix multiple entrent
# avec ce role. Exclusion par STRUCTURE (balise, prefixe de bloc), jamais par mots-cles de prose.
_BALISES_NON_OWNER = ("system-reminder", "task-notification", "user-prompt-submit-hook", "local-command-stdout",
                      "local-command-stderr", "local-command-caveat", "command-name", "command-message",
                      "command-args", "bash-input", "bash-stdout", "bash-stderr")
_RE_BALISE_NON_OWNER = re.compile(
    r"<(%s)\b[^>]*>.*?(?:</\1\s*>|\Z)" % "|".join(_BALISES_NON_OWNER), re.IGNORECASE | re.DOTALL)
_RE_RECAP_CLI = re.compile(r"\A\s*※\s*recap\b", re.IGNORECASE)
_RE_COMPACTION = re.compile(r"\A\s*This session is being continued\b", re.IGNORECASE)
_RE_QUESTIONS_REPONDUES = re.compile(r"\A\s*Your questions have been answered\s*:", re.IGNORECASE)
_RE_PAIRE_QR = re.compile(r'"(?:[^"\\]|\\.)*"\s*=\s*"((?:[^"\\]|\\.)*)"')


def _epurer_tour_owner(bloc: str) -> str:
    """Ne garde du tour que ce que l'owner a tape ('' si rien). Balises machine retirees (phrase autour gardee) ;
    recap / compaction exclus ; 'Your questions have been answered' -> seules les REPONSES, jamais les questions."""
    texte = _RE_BALISE_NON_OWNER.sub(" ", bloc or "").strip()
    if _RE_RECAP_CLI.match(texte) or _RE_COMPACTION.match(texte):
        return ""
    if _RE_QUESTIONS_REPONDUES.match(texte):
        return "\n".join(r.strip() for r in _RE_PAIRE_QR.findall(texte) if r.strip())
    return texte


def _traiter_tour_owner(vus: dict, bloc: str, quand, re_machine, surface: str = "", session: str = "") -> None:
    """Traite un tour owner complet : texte tape -> demandes ; collages ChatGPT web -> demandes + pistes."""
    bloc = _epurer_tour_owner(bloc)
    if not bloc:
        return
    lignes = bloc.split("\n", 1)
    if len(lignes) == 2:
        m_date = _RE_DATE_LIGNE.match(lignes[0].strip())
        if m_date:
            if quand is None:
                quand = m_date.group(1)
            bloc = lignes[1]
    texte_tape, collages = _segmenter_tour_owner(bloc)
    if texte_tape.strip():
        _accumuler(vus, texte_tape, quand, re_machine, surface=surface, session=session)
    for col in collages:
        _extraire_collage_chatgpt(vus, col, texte_tape, quand, re_machine, surface=surface, session=session)


def _assembler_messages(rows: list) -> list:
    """Reassemble les fragments decoupes `.../<id>.0`, `.1` d'un meme message pour preserver les collages."""
    groupes: dict = {}
    ordre: list = []
    for src, txt, quand in rows:
        if not txt:
            continue
        m = re.match(r"^(.*/[^/.]+)\.(\d+)$", str(src))
        base, part = (m.group(1), int(m.group(2))) if m else (str(src), 0)
        if base not in groupes:
            groupes[base] = {"ts": quand, "parts": []}
            ordre.append(base)
        elif groupes[base]["ts"] is None and quand is not None:
            groupes[base]["ts"] = quand
        groupes[base]["parts"].append((part, txt))
    sortie = []
    for base in ordre:
        parts = sorted(groupes[base]["parts"])
        complet = parts[0][1]
        for _, pt in parts[1:]:
            corps = pt.split("\n", 1)[1] if "\n" in pt and _RE_ROLE_LIGNE.match(pt) else pt
            complet += "\n" + corps
        sortie.append((base, complet, groupes[base]["ts"]))
    return sortie


def _tours_owner(txt: str) -> list:
    """Blocs de texte des tours owner d'un chunk ; un autre role ferme le bloc en cours."""
    marques = list(_RE_ROLE_LIGNE.finditer(txt))
    blocs = []
    for i, m in enumerate(marques):
        if m.group(1).lower() not in _ROLES_OWNER:
            continue
        fin = marques[i + 1].start() if i + 1 < len(marques) else len(txt)
        blocs.append(txt[m.end():fin])
    return blocs


# Marqueurs que tools/forge_task_executor.py insere dans le prompt d'une tache deleguee (22/11, L3-bis).
_MARQUEURS_DELEGATION = (
    "[LIVRABLE_CONTRAT]",                       # _RE_LIVRABLE_CONTRAT / _MARQUEUR_CONTRAT
    "--- CONSIGNE RESOLUE (consigne:",          # resolution de la consigne par pointeur (~l.6130)
    "[CONTEXTE SERVI par Nokido]",              # enrichissement de contexte (~l.6094)
    "[PRECHARGEMENT corps de code",             # precharger les corps de code (~l.5833)
    "[Executeur Nokido]",                       # consignes de l'executeur (prompt systeme ~l.6806-6914)
    "[CRITICAL_FILE]",                          # garde fichier critique (~l.6806)
    "[CARTE D'ATTENTION",                       # carte des fichiers chauds
)
SESSIONS_DELEGATION = 0


def _enonces() -> list:
    """Les DEMANDES (et pistes de collages ChatGPT web) owner, une par une, dedupliquees.

    L'unite d'analyse du mineur est la signature `verbe:objet` : elle fond
    24 210 tours en 485 etiquettes (`executer:ci` en agrege 440 a lui seul). Une
    etiquette pareille trouve TOUJOURS un ancrage dans le depot — la verification
    ne veut alors plus rien dire. On redescend donc au grain de la phrase
    reellement prononcee, seule unite ou « cette demande a-t-elle pris ? » a un sens.
    """
    import sqlite3

    from nokido_agent.tools.forge_intent_miner import RAG_DB, _RE_MACHINE

    # F1 (21/11) : lecture par PLAGES de idx_rag_source (jamais LIKE), une requete par famille.
    # 'conv_' <= source < 'conv`' ; 'agy' <= source < 'agz'. Les fiches `agy_veille:*` (M12) ne sont pas des demandes.
    plages = (("conv_", "conv`"), ("agy", "agz"))
    rows: list = []
    con = sqlite3.connect(f"file:{RAG_DB}?mode=ro", uri=True)
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(rag_chunks)")}
        filtre_actif = " AND +active = 1" if "active" in cols else ""
        _sql = ("SELECT source, text, created_at FROM rag_chunks WHERE source >= ? AND source < ? "
                "AND source NOT LIKE 'agy_veille:%'" + filtre_actif)
        # Garde (NR test_verificateur_intentions_jamais_scan_rag_nr) : plan verifie AVANT l'execution ;
        # un SCAN est REFUSE et DIT -- jamais une liste vide (« 0 demande » serait une fausse absence).
        for (lo, hi) in plages:
            plan = " | ".join(r[3] for r in con.execute("EXPLAIN QUERY PLAN " + _sql, (lo, hi)))
            if "SCAN rag_chunks" in plan or "USING INDEX" not in plan:
                raise RuntimeError("lecture des conversations REFUSEE : plan non indexe (%s) -- balayage de "
                                   "rag_chunks interdit" % plan)
            rows.extend(con.execute(_sql, (lo, hi)).fetchall())
    finally:
        con.close()
    vus: dict = {}
    global SESSIONS_DELEGATION
    messages = _assembler_messages(rows)
    # 22/11 (L3-bis) : une session dont un tour « owner » porte un marqueur de delegation est une session lancee
    # par l'executeur de taches : aucun de ses tours n'est de la parole owner.
    delegation = set()
    for (src, txt, _q) in messages:
        if any(mq in bloc for bloc in _tours_owner(txt) for mq in _MARQUEURS_DELEGATION):
            delegation.add("/".join(src.split("/")[:2]))
    SESSIONS_DELEGATION = len(delegation)
    for (src, txt, quand) in messages:
        if "/".join(src.split("/")[:2]) in delegation:
            continue
        session = src.split("/")[1] if "/" in src else src
        # 22/11 : la FAMILLE (conv_claude_m, conv_agy, conv_chatgpt...) suit l'enonce -- sans elle, impossible de
        # croiser les historiques par surface (NR test_enonces_portent_leur_surface).
        surface = src.split("/", 1)[0]
        for bloc in _tours_owner(txt):
            _traiter_tour_owner(vus, bloc, quand, _RE_MACHINE, surface=surface, session=session)
    return sorted(vus.values(), key=lambda x: -x["occurrences"])


def _capture_db():
    """Base qui porte `agent_messages` (tours captures EN DIRECT par les clients), ou None si illisible.

    22/10 : la table vit dans la base M2M (interrupteur global sandbox/m2m.switch) -- on la resout par
    `forge_db_path.m2m_path()`, jamais par un chemin propre a un module (cliquet test_m2m_hors_embeddings_nr)."""
    try:
        from nokido_agent.app.forge_db_path import m2m_path
        return m2m_path()
    except Exception as e:
        print("[registre] base M2M introuvable (%s %s)" % (type(e).__name__, e), flush=True)
        return None


def _capture_spool():
    """Spool des tours que la base de capture a REFUSES (cli_capture_lib, 17/10) : ils comptent comme les autres."""
    return ROOT / "sandbox" / "cli_capture_spool.jsonl"


def _enonces_du_spool(vus: dict, re_machine) -> int:
    """Ajoute a `vus` les tours owner du spool ; rend le nombre de lignes illisibles (DITES par l'appelant)."""
    p = Path(_capture_spool())
    if not p.exists():
        return 0
    n = 0
    for ligne in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            t = json.loads(ligne)
        except ValueError:
            n += 1
            continue
        if t.get("role") == "user":
            surface = "cli_%s" % t.get("surface")
            _traiter_tour_owner(vus, str(t.get("content") or ""), t.get("ts"), re_machine,
                                surface=surface, session=str(t.get("session_id") or surface))
    return n


def _enonces_captures() -> list:
    """Demandes owner des tours CAPTURES EN DIRECT par n'importe quel client (cli_capture_lib -> agent_messages,
    from_agent `cli_<surface>`) : une demande compte sans attendre l'ingestion de sa conversation au RAG.
    Owner 17/10 : « ces outils doivent pouvoir en entree fonctionner sur d'autres cli aussi, tu n'es qu'un client
    parmi d'autres ». Seuls les tours `role=user` comptent : la voix d'un agent n'est jamais une demande."""
    import sqlite3

    from nokido_agent.tools.forge_intent_miner import _RE_MACHINE

    db = _capture_db()
    rows = []
    if db is None or not Path(db).exists():
        print("[registre] base de capture ILLISIBLE (%s) : seuls le spool et les conversations ingerees comptent" % db,
              flush=True)
    else:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
        try:
            cols = {r[1] for r in con.execute("PRAGMA table_info(agent_messages)")}
            if "correlation_id" in cols:
                rows = con.execute("SELECT from_agent, payload, created_at, correlation_id FROM agent_messages "
                                   "WHERE method = 'conversation.turn' AND substr(from_agent, 1, 4) = 'cli_'").fetchall()
            else:
                rows = [(s, p, q, "") for s, p, q in con.execute(
                    "SELECT from_agent, payload, created_at FROM agent_messages "
                    "WHERE method = 'conversation.turn' AND substr(from_agent, 1, 4) = 'cli_'").fetchall()]
        finally:
            con.close()
    vus: dict = {}
    illisibles = 0
    for surface, payload, quand, corr in rows:
        try:
            p = json.loads(payload or "{}")
        except ValueError:
            illisibles += 1
            continue
        if p.get("role") != "user":
            continue
        session = str(p.get("session_id") or corr or surface)
        _traiter_tour_owner(vus, str(p.get("content") or ""), quand, _RE_MACHINE, surface=surface, session=session)
    illisibles += _enonces_du_spool(vus, _RE_MACHINE)
    if illisibles:
        print("[registre] %d tour(s) capture(s) ECARTE(S) : JSON illisible (base ou spool)" % illisibles, flush=True)
    for e in vus.values():
        e["surfaces"] = sorted(e.get("surfaces") or ())
    return sorted(vus.values(), key=lambda x: -x["occurrences"])


def _ecrire_sortie(nom: str, ecrire) -> Path:
    """Ecrit une sortie dans ROOT/docs ; si le compte n'y a pas droit (run_job = compte bac), se replie sur
    ROOT/sandbox et le DIT. 22/11 job_265c3df7c6a4 : PermissionError sur docs/demandes_graph.mmd tuait le job,
    `_graphe_universel` n'etait jamais joue (NR test_ecriture_docs_refusee_replie_sur_sandbox)."""
    cible = ROOT / "docs" / nom
    try:
        cible.parent.mkdir(parents=True, exist_ok=True)
        ecrire(cible)
        return cible
    except PermissionError as e:
        repli = ROOT / "sandbox" / nom
        repli.parent.mkdir(parents=True, exist_ok=True)
        ecrire(repli)
        print("[verif] %s refuse (%s) : ecrit en repli %s" % (cible, type(e).__name__, repli), flush=True)
        return repli


def _supersessions(res: list) -> None:
    """Marque les demandes qu'une formulation PLUS RECENTE recouvre.

    Deux demandes qui partagent >= 2 termes rares parlent du meme sujet. Si l'une
    a ete reprise plus tard que l'autre, l'ancienne est `recouverte_par` la
    recente. Sans cela on traite 235 demandes comme simultanees, et l'on risque
    de « satisfaire » une consigne que l'owner a lui-meme remplacee depuis — plus
    nuisible que de ne rien faire. Le schema rag_chunks prevoit d'ailleurs
    `superseded_by` / `active` : le concept existe, il n'etait pas alimente.
    """
    for a in res:
        a["recouverte_par"] = None
        if not a.get("revu_le"):
            continue
        sa = set(a.get("termes_rares") or [])
        if len(sa) < 2:
            continue
        for b in res:
            if b is a or not b.get("revu_le") or b["revu_le"] <= a["revu_le"]:
                continue
            if len(sa & set(b.get("termes_rares") or [])) >= 2:
                a["recouverte_par"] = b["texte"][:70]
                break


FILIATION_PART_MIN = 0.5


FILIATION_DF_MAX_RATIO = 0.005
FILIATION_COS_SEUIL = 0.80


def _idf_enonces(res: list) -> dict[str, float]:
    """Calcule l'IDF de chaque terme sur le corpus des enonces."""
    import math
    n = len(res)
    if n == 0:
        return {}
    df: dict[str, int] = {}
    for r in res:
        for t in set(r.get("termes_rares") or []):
            df[t] = df.get(t, 0) + 1
    return {t: math.log((1.0 + n) / (1.0 + c)) + 1.0 for t, c in df.items()}


IDF_MIN_CORPUS = 200


def _termes_idf_eleve(res: list, df_max_ratio: float = FILIATION_DF_MAX_RATIO, idf: bool = False) -> list[set[str]]:
    """Filtre les termes_rares pour ne garder que ceux d'IDF eleve (df <= ratio * N)."""
    n = len(res)
    if n == 0:
        return []
    if not idf and n < IDF_MIN_CORPUS:
        return [set(r.get("termes_rares") or []) for r in res]
    df: dict[str, int] = {}
    for r in res:
        for t in set(r.get("termes_rares") or []):
            df[t] = df.get(t, 0) + 1
    df_max = max(2, int(df_max_ratio * n))
    rares = {t for t, c in df.items() if c <= df_max}
    return [set(r.get("termes_rares") or []) & rares for r in res]


def _cosinus(a: list[float], b: list[float]) -> float:
    """Similarite cosinus entre deux vecteurs."""
    import math
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _embed_local_8099(textes: list[str], timeout: float = 30.0) -> list[list[float]]:
    """Appelle l'embedder local HTTP POST http://127.0.0.1:8099/v1/embeddings."""
    import urllib.request
    vecteurs: list[list[float]] = []
    batch_size = 32
    for start in range(0, len(textes), batch_size):
        lot = textes[start:start + batch_size]
        req = urllib.request.Request(
            "http://127.0.0.1:8099/v1/embeddings",
            data=json.dumps({"input": lot}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        items = sorted(data.get("data", []), key=lambda x: x.get("index", 0))
        if len(items) != len(lot):
            raise RuntimeError(f"embedder 8099: {len(items)} vecteurs recus pour {len(lot)} textes")
        for item in items:
            vecteurs.append(item["embedding"])
    return vecteurs


def _charger_ou_calculer_vecteurs(
    res: list,
    embed_fn,
    cache_npy: Path | None = None,
) -> list[list[float]]:
    """Retourne les vecteurs des enonces avec cache disque optionnel (.npy + _keys.json)."""
    textes = [r.get("texte") or "" for r in res]
    if cache_npy is None:
        return embed_fn(textes)

    import numpy as np
    keys_path = cache_npy.with_name(cache_npy.stem + "_keys.json")
    cache_map: dict[str, int] = {}
    cached_vecs = None
    if cache_npy.exists() and keys_path.exists():
        try:
            keys_list = json.loads(keys_path.read_text(encoding="utf-8"))
            cached_vecs = np.load(cache_npy)
            if len(keys_list) == len(cached_vecs):
                cache_map = {k: idx for idx, k in enumerate(keys_list)}
        except Exception:
            cache_map = {}
            cached_vecs = None

    manquants_idx = [i for i, t in enumerate(textes) if t not in cache_map]
    if manquants_idx:
        nouveaux_textes = [textes[i] for i in manquants_idx]
        nouveaux_vecs = embed_fn(nouveaux_textes)
        if cached_vecs is not None and len(cache_map) > 0:
            all_keys = list(cache_map.keys())
            all_vecs = list(cached_vecs)
        else:
            all_keys = []
            all_vecs = []
        for t, v in zip(nouveaux_textes, nouveaux_vecs):
            if t not in cache_map:
                cache_map[t] = len(all_keys)
                all_keys.append(t)
                all_vecs.append(v)
        cache_npy.parent.mkdir(parents=True, exist_ok=True)
        np.save(cache_npy, np.asarray(all_vecs, dtype=np.float32))
        keys_path.write_text(json.dumps(all_keys, ensure_ascii=False), encoding="utf-8")
        cached_vecs = np.asarray(all_vecs, dtype=np.float32)

    return [cached_vecs[cache_map[t]].tolist() for t in textes]


def _filiation(
    res: list,
    mode: str = "lexical",
    embed_fn=None,
    seuil: float = FILIATION_COS_SEUIL,
    cache_npy: Path | None = None,
    idf: bool = False,
) -> str:
    """Relie chaque enonce date a l'enonce anterieur le plus proche (lexical ou semantique)."""
    for r in res:
        r["parent"] = None
        r["recouvrement"] = 0

    dated = [i for i, r in enumerate(res) if r.get("vu_le") is not None]
    dated.sort(key=lambda i: res[i]["vu_le"])
    termes_sets = _termes_idf_eleve(res, idf=idf)

    if mode == "semantique":
        fn = embed_fn if embed_fn is not None else _embed_local_8099
        c_path = cache_npy if embed_fn is not None else (ROOT / "sandbox" / "enonces_vecteurs.npy")
        try:
            vecteurs = _charger_ou_calculer_vecteurs(res, fn, cache_npy=c_path)
        except Exception as exc:
            print(f"[filiation] ILLISIBLE: embedder local injoignable ({exc}) -> repli lexical", flush=True)
            mode = "lexical"

    if mode == "semantique":
        root_of: dict[int, int] = {}
        inv: dict[str, list[int]] = {}
        batch: list[int] = []
        prev_vu = None
        for i in dated:
            vu = res[i]["vu_le"]
            if prev_vu is not None and vu != prev_vu:
                for b in batch:
                    for t in termes_sets[b]:
                        inv.setdefault(t, []).append(b)
                batch.clear()
            prev_vu = vu
            batch.append(i)

            termes = termes_sets[i]
            if not termes:
                root_of[i] = i
                continue
            candidats = {j for t in termes for j in inv.get(t, ())}
            best_j = None
            best_cos = seuil - 1e-9
            vi = vecteurs[i]
            for j in candidats:
                cos = _cosinus(vi, vecteurs[j])
                if cos < seuil:
                    continue
                root_j = root_of.get(j, j)
                if root_j != j and _cosinus(vi, vecteurs[root_j]) < (seuil - 0.1):
                    continue
                if cos > best_cos or (cos == best_cos and best_j is not None and res[j]["vu_le"] > res[best_j]["vu_le"]):
                    best_cos = cos
                    best_j = j
            if best_j is not None:
                res[i]["parent"] = best_j
                res[i]["recouvrement"] = round(best_cos, 4)
                root_of[i] = root_of.get(best_j, best_j)
            else:
                root_of[i] = i
        return "semantique"

    root_of: dict[int, int] = {}
    inv: dict[str, list[int]] = {}
    batch: list[int] = []
    prev_vu = None
    for i in dated:
        vu = res[i]["vu_le"]
        if prev_vu is not None and vu != prev_vu:
            for b in batch:
                for t in termes_sets[b]:
                    inv.setdefault(t, []).append(b)
            batch.clear()
        prev_vu = vu
        batch.append(i)

        termes = termes_sets[i]
        if len(termes) < 2:
            root_of[i] = i
            continue
        counts: dict[int, int] = {}
        for t in termes:
            for j in inv.get(t, ()):
                counts[j] = counts.get(j, 0) + 1
        best_j = None
        best_key = (1, float("-inf"))
        for j, c in counts.items():
            if c < 2:
                continue
            min_len = min(len(termes), len(termes_sets[j]))
            if c < FILIATION_PART_MIN * min_len:
                continue
            root_j = root_of.get(j, j)
            if root_j != j and len(termes & termes_sets[root_j]) < 2:
                continue
            key = (c, res[j]["vu_le"])
            if key > best_key:
                best_key = key
                best_j = j
        if best_j is not None:
            res[i]["parent"] = best_j
            res[i]["recouvrement"] = best_key[0]
            root_of[i] = root_of.get(best_j, best_j)
        else:
            root_of[i] = i
    return "lexical"


def _fils_de_reflexion(res: list) -> list:
    """Regroupe les enonces en fils de reflexion (composantes par liens parent)."""
    if not res:
        return []
    roots: dict[int, list[int]] = {}
    for i in range(len(res)):
        cur = i
        seen = {cur}
        while res[cur].get("parent") is not None:
            p = res[cur]["parent"]
            if p in seen or not (0 <= p < len(res)):
                break
            seen.add(p)
            cur = p
        roots.setdefault(cur, []).append(i)

    fils = []
    for root_idx, idxs in roots.items():
        dated_idxs = [k for k in idxs if res[k].get("vu_le") is not None]
        if dated_idxs:
            oldest = min(dated_idxs, key=lambda k: res[k]["vu_le"])
            newest = max(dated_idxs, key=lambda k: res[k]["vu_le"])
            premier_le = _date(res[oldest]["vu_le"])
            dernier_le = _date(res[newest]["vu_le"])
        else:
            oldest = root_idx
            premier_le = "?"
            dernier_le = "?"

        surfaces = sorted({s for k in idxs for s in (res[k].get("surfaces") or [])})
        verdicts: dict[str, int] = {}
        recouvertes = 0
        for k in idxs:
            v = res[k].get("verdict")
            if v:
                verdicts[v] = verdicts.get(v, 0) + 1
            if res[k].get("recouverte_par"):
                recouvertes += 1

        fils.append({
            "racine": (res[oldest].get("texte") or "")[:120],
            "n": len(idxs),
            "surfaces": surfaces,
            "premier_le": premier_le,
            "dernier_le": dernier_le,
            "verdicts": verdicts,
            "recouvertes": recouvertes,
            "indices": idxs,
        })

    fils.sort(key=lambda f: (f["dernier_le"] != "?", f["dernier_le"]), reverse=True)
    return fils


def _graphe_universel(res: list) -> dict:
    """Branche les demandes sur `UniversalGraph` (app/forge_graph_universal.py).

    Pourquoi ce moteur plutot qu'un export maison : il porte deja
    `personalized_pagerank`, `communities`, `top_central_nodes`, `to_cytoscape`,
    `to_json` et `to_mermaid`. Reecrire un graphe a cote aurait ete le duplicata
    que la regle anti-duplication interdit.

    Ce que le graphe rend visible, qu'une liste ne peut pas :
      - le PPR pondere par le nombre d'occurrences ET la fraicheur -> quelles
        demandes irriguent le plus le reste, au lieu du simple compte de repetitions ;
      - les communautes -> les demandes qui parlent du meme sujet sans partager
        de mot-clef, donc les chantiers reels derriere des phrases eparses ;
      - les fichiers-carrefour, cites par plusieurs demandes non satisfaites.

    Rend {} si le moteur ou networkx manque : le rapport texte reste produit.
    """
    try:
        sys.path.insert(0, str(ROOT))
        from nokido_agent.app.forge_graph_universal import GraphEdge, GraphNode, UniversalGraph
    except Exception as e:  # noqa: BLE001
        print("[verif] UniversalGraph indisponible (%s) — graphe non construit"
              % type(e).__name__, flush=True)
        return {}

    g = UniversalGraph(name="demandes_owner", directed=True)
    perso, vus_f = {}, set()
    for i, r in enumerate(res):
        nid = "D%d" % i
        g.add_node(GraphNode(id=nid, label=r["texte"][:80], domain="demande",
                             meta={"verdict": r["verdict"],
                                   "occurrences": r["occurrences"],
                                   "revu_le": r.get("revu_le"),
                                   "recouverte_par": r.get("recouverte_par")}))
        # Personnalisation du PPR : une demande NON satisfaite et RECENTE pese
        # plus. Un poids uniforme dirait seulement « qui est cite souvent ».
        poids = {"ABSENT": 4.0, "PARTIEL": 2.0, "PRESENT": 0.5, "ANCRE": 0.2}[r["verdict"]]
        if r.get("recouverte_par"):
            poids *= 0.25          # deja remplacee : elle ne commande plus
        perso[nid] = poids * (1 + min(r["occurrences"], 10) / 10)

        for f in (r.get("fichiers_ancrage") or [])[:4]:
            fid = "F:" + f
            if fid not in vus_f:
                g.add_node(GraphNode(id=fid, label=f, domain="fichier", meta={}))
                vus_f.add(fid)
            g.add_edge(GraphEdge(src=nid, dst=fid, weight=1.0, relation="trace_dans"))
        # Arete de SUPERSESSION : l'ancienne pointe vers celle qui la remplace.
        for j, autre in enumerate(res):
            if r.get("recouverte_par") and autre["texte"][:70] == r["recouverte_par"]:
                g.add_edge(GraphEdge(src=nid, dst="D%d" % j, weight=2.0,
                                     relation="remplacee_par"))
                break
        if r.get("parent") is not None:
            g.add_edge(GraphEdge(src="D%d" % r["parent"], dst=nid, weight=1.5,
                                 relation="raffine"))

    out: dict = {"stats": g.stats()}
    try:
        # `personalized_pagerank` rend une LISTE de tuples deja triee (pas un
        # dict), et `G` est une @property (pas une methode) : deux erreurs
        # d'appel de ma part, corrigees en lisant la source du moteur plutot
        # qu'en supposant son API.
        ppr = g.personalized_pagerank(perso)
        noeuds = g.G.nodes
        out["ppr_top"] = [{"id": n, "score": s,
                           "label": str(noeuds[n].get("label", n))[:90]}
                          for n, s in ppr[:15] if n in noeuds]
    except Exception as e:  # noqa: BLE001
        out["ppr_erreur"] = "%s: %s" % (type(e).__name__, str(e)[:90])
    try:
        # `communities()` du moteur s'appuie sur label_propagation, qui exige un
        # graphe NON dirige. Le notre l'est (l'arete `remplacee_par` a un sens).
        # On calcule donc sur la vue non dirigee, sans toucher au graphe.
        import networkx as _nx

        comms = list(_nx.community.label_propagation_communities(g.G.to_undirected()))
        out["communautes"] = len(comms)
        out["communautes_taille"] = sorted((len(c) for c in comms), reverse=True)[:8]
    except Exception as e:  # noqa: BLE001
        out["communautes_erreur"] = "%s: %s" % (type(e).__name__, str(e)[:70])
    for nom, fn in (("demandes_graph.json", g.to_json),
                    ("demandes_graph.cyto.json", g.to_cytoscape)):
        try:
            out[nom] = str(_ecrire_sortie(nom, lambda p, _fn=fn: _fn(str(p))))
        except Exception as e:  # noqa: BLE001
            out[nom] = "KO %s" % type(e).__name__
    return out


def _mermaid(res: list, limite: int = 26) -> str:
    """Vue mermaid des demandes NON satisfaites (lecture humaine directe)."""
    import datetime as _d

    def _n(s: str) -> str:
        return re.sub(r"[^A-Za-z0-9]", "", s)[:26] or "x"

    lignes = ["graph LR",
              "  classDef absent fill:#3a1414,stroke:#F24F4F,color:#EDEBF4;",
              "  classDef partiel fill:#3a2f14,stroke:#FFC22D,color:#EDEBF4;",
              "  classDef fichier fill:#1C1928,stroke:#3BB2D0,color:#B2AEC4;",
              "  classDef vieux fill:#1C1928,stroke:#6E6A82,color:#6E6A82;"]
    vus_f = set()
    for i, r in enumerate(res):
        if r["verdict"] not in ("ABSENT", "PARTIEL") or i > limite:
            continue
        nid = "D%d" % i
        quand = ""
        if r.get("revu_le"):
            quand = _d.datetime.fromtimestamp(r["revu_le"]).strftime("%d/%m")
        txt = r["texte"][:58].replace('"', "'").replace("\n", " ")
        lignes.append('  %s["%s<br/><i>%s</i>"]' % (nid, txt, quand))
        lignes.append("  class %s %s;" % (
            nid, "vieux" if r.get("recouverte_par") else r["verdict"].lower()))
        for f in (r.get("fichiers_ancrage") or [])[:2]:
            fid = "F" + _n(f)
            if fid not in vus_f:
                lignes.append('  %s["%s"]' % (fid, f))
                lignes.append("  class %s fichier;" % fid)
                vus_f.add(fid)
            lignes.append("  %s -.->|trace| %s" % (nid, fid))
        if r.get("recouverte_par"):
            lignes.append('  %s -->|remplacee par| R%d["%s"]' % (
                nid, i, r["recouverte_par"][:52].replace('"', "'")))
    return "\n".join(lignes)


def main() -> int:
    # Le grain PAR DEFAUT est la demande owner prise une par une : c'est la seule
    # unite ou « cette demande a-t-elle pris ? » a un sens. Le mode agrege par
    # signature reste accessible via --signatures, mais il ne repond pas a la
    # question posee. (Accessoirement, `run_job` ne transmet pas script_args :
    # un mode utile qui depend d'un drapeau ne serait jamais joue en detache.)
    if "--memoire" in sys.argv:
        return _main_memoire()
    if "--registre" in sys.argv:
        return _main_registre()
    if "--signatures" not in sys.argv:
        return _main_enonces()

    from nokido_agent.tools.forge_intent_miner import extraire

    print("[verif] extraction des intentions...", flush=True)
    intents = extraire()
    if isinstance(intents, dict):
        intents = intents.get("intentions") or list(intents.values())[0]
    print("[verif] %d intentions" % len(intents), flush=True)

    print("[verif] indexation du code...", flush=True)
    idx, nfic = _index()
    print("[verif] %d fichiers, %d termes indexes" % (nfic, len(idx)), flush=True)

    # PREMIER JET FAUX, corrige ici : « >= 2 termes presents quelque part » donnait
    # ANCRE 144 / PRESENT 340 / ABSENT 0 sur 485. Zero demande sans trace, le
    # lendemain d'une journee a en corriger 30 : invraisemblable. Sur 3 071 fichiers
    # et 69 254 termes, deux mots de prose francaise se trouvent TOUJOURS. Deux
    # garde-fous, tires des 99 faux positifs de la journee :
    #   1. RARETE — un terme porte par plus de _DF_MAX % des fichiers ne prouve
    #      rien (il est du decor, pas une empreinte de la demande) ;
    #   2. CO-OCCURRENCE — les termes doivent se rencontrer dans un MEME fichier.
    #      Deux mots dans deux coins opposes du depot ne temoignent d'aucun lien.
    _DF_MAX = max(8, int(nfic * 0.02))
    res, compte = [], {"ANCRE": 0, "PRESENT": 0, "PARTIEL": 0, "ABSENT": 0}
    for it in intents:
        termes = _termes(it)
        trouves, preuves, ens = [], {}, []
        for t in termes:
            f = idx.get(t)
            if not f or len(f) > _DF_MAX:      # absent, ou trop banal pour prouver
                continue
            trouves.append(t)
            ens.append(f)
            preuves[t] = sorted(f)[:3]
        # Un fichier qui porte AU MOINS deux termes rares de la meme demande.
        porteurs: dict = {}
        for f in ens:
            for chemin in f:
                porteurs[chemin] = porteurs.get(chemin, 0) + 1
        ancrage = sorted([c for c, n in porteurs.items() if n >= 2])
        ident = [t for t in trouves if _RE_IDENT.match(t)]
        if ancrage and ident:
            v = "ANCRE"
        elif ancrage:
            v = "PRESENT"
        elif trouves:
            v = "PARTIEL"
        else:
            v = "ABSENT"
        compte[v] += 1
        res.append({
            "signature": it.get("signature"),
            "occurrences": it.get("occurrences"),
            "portee": it.get("portee"),
            "jamais_dans_git": it.get("jamais_dans_git"),
            "verdict": v,
            "termes_rares_trouves": trouves[:12],
            "identifiants": ident[:6],
            "fichiers_ancrage": ancrage[:5],
            "preuves": {k: preuves[k] for k in list(preuves)[:6]},
            "exemple": (it.get("exemples") or [""])[0][:300],
        })

    res.sort(key=lambda r: (r["verdict"] != "ABSENT", -(r["occurrences"] or 0)))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"compte": compte, "intentions": res},
                              ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n" + "=" * 70)
    print("  DEMANDES OWNER CONFRONTEES AU CODE")
    print("=" * 70)
    for k in ("ANCRE", "PRESENT", "PARTIEL", "ABSENT"):
        print("  %-8s %4d" % (k, compte[k]))
    orphelines = [r for r in res if r["verdict"] == "ABSENT"]
    jamais = [r for r in orphelines if r.get("jamais_dans_git")]
    print("\n  ABSENTES du code ET du git : %d" % len(jamais))
    print("\n--- les 30 plus reclamees SANS trace dans le code ---")
    for r in orphelines[:30]:
        print("  [%4dx] %-22s %s" % (r["occurrences"], r["signature"] or "?",
                                     r["exemple"][:88].replace("\n", " ")))
    print("\n  ecrit : %s" % OUT)
    return 0


def _verdicts(ens: list, idx: dict, nfic: int, non_preuve=None) -> tuple:
    """Verdict CODE de chaque enonce (ANCRE / PRESENT / PARTIEL / ABSENT) : un seul calcul, lu par le point des
    enonces et par le registre des demandes."""
    df_max = max(8, int(nfic * 0.02))
    res, compte = [], {"ANCRE": 0, "PRESENT": 0, "PARTIEL": 0, "ABSENT": 0}
    for e in ens:
        termes = _elargis([t for t in dict.fromkeys(_RE_TOK.findall(e["texte"].lower()))
                           if t not in _BANNIS][:25])
        porteurs: dict = {}
        rares = []
        for t in termes:
            f = idx.get(t)
            if not f or len(f) > df_max:
                continue
            rares.append(t)
            for c in f:
                porteurs[c] = porteurs.get(c, 0) + 1
        # 30/10 : « 2 termes rares dans un meme fichier » ancrait TOUT (750/750 regles memoire sur 6 452 fichiers :
        # CHANGELOG.md, app/Nokido.py portent deux termes rares de n'importe quelle fiche). Un fichier n'ancre qu'en
        # portant une PART du vocabulaire de l'enonce (30 %, au moins 2) -- un terme ABSENT du corps compte contre
        # l'ancrage, il n'est pas ignore ; les enonces courts (<= 6 termes) gardent le seuil 2.
        seuil = max(2, -(-len(termes) * 3 // 10))
        ancrage = sorted([c for c, n in porteurs.items()
                          if n >= seuil and not (non_preuve and non_preuve(c))])
        # P0-L2 : l'identifiant doit etre porte PAR UN FICHIER ANCRANT (pas ailleurs dans le corps), sinon l'ancrage
        # est de la prose et l'identifiant un figurant.
        ident = [t for t in rares if _RE_IDENT.match(t)]
        ident_ancre = any(c in idx[t] for t in ident for c in ancrage)
        v = ("ANCRE" if ident_ancre else "PRESENT" if ancrage
             else "PARTIEL" if rares else "ABSENT")
        compte[v] += 1
        r = {"texte": e["texte"], "occurrences": e["occurrences"],
             "verdict": v, "termes_rares": rares[:10],
             "fichiers_ancrage": ancrage[:4],
             "vu_le": e.get("vu_le"), "revu_le": e.get("revu_le")}
        if e.get("surfaces"):
            r["surfaces"] = list(e["surfaces"])
        for champ in ("nature", "origine", "session", "horodatage", "extrait"):
            if e.get(champ):
                r[champ] = e[champ]
        res.append(r)
    return res, compte


# ---------------------------------------------------------------------------------------------------------------
# ANCRAGE DES REGLES DE LA MEMOIRE DANS LE CORPS DISTRIBUE (owner 21/10)
# Mesure du 21/10 : la memoire de session (feedback, decisions, gotchas, references) n'est NI suivie dans alpha
# NI livree dans le dist ; elle n'est versee qu'au RAG LOCAL (783 sources `memory:<fiche>`, domaine
# episodic_memory). Exemple paye : la route du tray (commande_faite) n'etait connue que d'elle (corrige 0d72726c1).
# Owner : « plein de regles de fonctionnement vont echapper a un CLI agnostique ? il faut combler absolument ce
# manque ». Question posee ici : cette regle est-elle LAISSEE dans le corps distribue ?
#
# Meme moteur que le reste du module (verdicts ANCRE/PRESENT/PARTIEL/ABSENT de `_verdicts`) : un second moteur
# divergerait, et la divergence des 99 faux positifs du 12/08 a deja ete payee.
# ---------------------------------------------------------------------------------------------------------------

# Ce qui n'est PAS une regle : l'index lui-meme (MEMORY et son archive MEMORY_*), les index thematiques
# (index_*) et les journaux de reprise (reprise_*). Ecarter sans DIRE faussifierait la couverture : le nombre
# de sources ecartees est rendu. Sur les 1 199 fiches du corpus reel : 3 index, 36 index_*, 57 reprise_*.
_MEMOIRE_ECARTEE = ("MEMORY", "index_", "reprise_")

# La fiche qui porte la regle ne peut PAS etre sa propre preuve : on retire du corpus de preuve tout fichier
# sous un dossier `memory/`, sinon une regle se prouverait en existant (le piege du _SKIP, encore).
_DOSSIER_MEMOIRE = "memory"


def _nom_fiche(source: str) -> str:
    s = str(source or "")
    return s[len("memory:"):] if s.startswith("memory:") else s


def _est_ecartee(source: str) -> bool:
    nom = _nom_fiche(source)
    return any(nom == pref or nom.startswith(pref) for pref in _MEMOIRE_ECARTEE)


def regles_de_la_memoire(lignes: list) -> tuple:
    """Les REGLES de la memoire : UNE par fiche `memory:<nom>`, textes concatenes dans l'ordre.

    `lignes` : [(source, texte)] — les chunks RAG des fiches.
    Rend (regles, ecartees) : regles = [{source, texte}], ecartees = nombre de SOURCES ecartees
    (l'index MEMORY, les index_*, les reprise_* : ce sont des sommaires et des journaux, pas des regles)."""
    vues: dict = {}
    for source, texte in lignes or []:
        s = str(source or "")
        if not s.startswith("memory:") or _est_ecartee(s):
            continue
        vues.setdefault(s, []).append(str(texte or ""))
    regles = [{"source": s, "texte": "\n".join(t for t in textes if t)}
              for s, textes in vues.items()]
    ecartees = len({str(s) for s, _ in (lignes or []) if s and _est_ecartee(s)})
    return regles, ecartees


def _est_fiche_memoire(chemin: str) -> bool:
    """Le chemin est-il SOUS un dossier `memory/` ? Une fiche n'est jamais sa propre preuve."""
    parts = str(chemin or "").replace("\\", "/").split("/")
    return _DOSSIER_MEMOIRE in parts[:-1]


# P0-L2 : jetons de structure du RAG (pas du metier) et fichiers qui ne PROUVENT pas une regle active : journal
# (CHANGELOG*) et archives figees. Un terme qui n'y vit que ne vaut pas ancrage.
_RE_META_RAG = re.compile(r"\b(?:episodic_memory|node_type|modified)\b", re.IGNORECASE)


# P0-L4 : catalogues GENERES qui ne font que lister les modules (docstrings / resumes) : ils citent un identifiant
# sans l'implementer ni l'appliquer. Liste explicite, volontairement etroite.
_CATALOGUES_GENERES = frozenset({
    "docs/wiki/20-modules-reference.md",
    "docs/wiki/20-modules-reference.fr.md",
    "tools/forge_card_summaries.json",
})


def _est_preuve_morte(chemin: str) -> bool:
    norm = str(chemin or "").replace("\\", "/").lower()
    parts = norm.split("/")
    return (parts[-1].startswith("changelog") or any(p in ("archive", "archives", "_attic") for p in parts[:-1])
            or norm in _CATALOGUES_GENERES)


def ancrage_memoire(regles: list, fichiers_distribues: dict) -> dict:
    """Chaque regle de la memoire, confrontée au CORPS DISTRIBUE (pas au depot de travail).

    Les fichiers sous `memory/` sont retires DU PREMIER COUP : une fiche memoire prouverait qu'elle existe,
    pas qu'elle est respectee. Le verdict est celui de `_verdicts` — un seul moteur.

    Rend {"verdicts": [{source, verdict, termes_rares, fichiers_ancrage}], "compte": {...}, "ecartees"} ;
    `ecartees` = nombre de fichiers retires parce qu'ils sont sous `memory/`."""
    retenus: dict = {}
    ecartees = 0
    for chemin, texte in (fichiers_distribues or {}).items():
        if _est_fiche_memoire(chemin):
            ecartees += 1
            continue
        retenus[str(chemin)] = str(texte or "")
    idx, nfic = index_de(retenus)
    ens = [{"texte": _RE_META_RAG.sub(" ", r.get("texte") or ""), "occurrences": 1} for r in (regles or [])]
    res, compte = _verdicts(ens, idx, nfic, non_preuve=_est_preuve_morte)
    verdicts = [{"source": r.get("source"), "verdict": v["verdict"],
                 "termes_rares": v["termes_rares"], "fichiers_ancrage": v["fichiers_ancrage"]}
                for r, v in zip(regles or [], res)]
    return {"verdicts": verdicts, "compte": compte, "ecartees": ecartees}


# ---------------------------------------------------------------------------------------------------------------
# CLI : --memoire --dist <chemin du clone du dist public>
# ---------------------------------------------------------------------------------------------------------------
_SQL_MEMOIRE = ("SELECT source, text FROM rag_chunks "
                "WHERE source >= 'memory:' AND source < 'memory;'")
ANCRAGE_OUT = ROOT / "sandbox" / "workspace" / "ancrage_memoire.json"


def _arg(nom: str) -> str:
    """Valeur d'un drapeau : `--nom valeur` ou `--nom=valeur`."""
    argv = sys.argv
    for i, a in enumerate(argv):
        if a == nom and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(nom + "="):
            return a.split("=", 1)[1]
    return ""


def _uri_ro(chemin: str) -> str:
    """URI SQLite de LECTURE SEULE, percée pour un chemin qui contient des espaces."""
    p = Path(str(chemin))
    try:
        return p.as_uri() + "?mode=ro"
    except ValueError:
        return "file:%s?mode=ro" % p.as_posix().replace(" ", "%20")


def _lignes_memoire() -> tuple:
    """(lignes, refus) — les chunks `memory:` du RAG, en LECTURE SEULE.

    Le PLAN est verifie AVANT l'execution : la lecture doit passer par l'index sur
    `source` (SEARCH ... USING INDEX idx_rag_source). Un plan qui balayerait la
    table serait refuse et DIT — pas execute en silence sur 50 Go.

    La base est celle du CORPS (`forge_db_path.db_path()`), jamais la copie du
    depot de travail : un worktree sans redirection porte un stub de 64 Ko, et
    mesurer dessus rendrait « aucune regle » la. Un stub est donc REFUSE et
    nomme (pointeur : LAFORGE_DB)."""
    import sqlite3
    try:
        from nokido_agent.app.forge_db_path import db_path
    except Exception as exc:
        return None, "forge_db_path indisponible (%s)" % type(exc).__name__
    chemin = db_path()
    try:
        con = sqlite3.connect(_uri_ro(chemin), uri=True, timeout=30)
    except Exception as exc:
        return None, "base RAG ILLISIBLE (%s : %s) — %s" % (type(exc).__name__, exc, chemin)
    try:
        plan = " | ".join(r[3] for r in con.execute("EXPLAIN QUERY PLAN " + _SQL_MEMOIRE))
        if "USING INDEX" not in plan or "SCAN rag_chunks" in plan:
            return None, "plan non indexe sur source (%s) — lecture refusee sur %s" % (plan, chemin)
        if con.execute("SELECT 1 FROM rag_chunks LIMIT 1").fetchone() is None:
            return None, "base RAG SANS CHUNK (%s) — stub de worktree ? pointez LAFORGE_DB" % chemin
        lignes = con.execute(_SQL_MEMOIRE).fetchall()
    except Exception as exc:
        return None, "lecture RAG impossible sur %s (%s : %s)" % (chemin, type(exc).__name__, exc)
    finally:
        con.close()
    return [(str(s), str(t or "")) for s, t in lignes], None


def _fichiers_distribues(dist: str) -> dict:
    """Les fichiers du CORPS DISTRIBUE (clone public), lus depuis HEAD.

    Le corpus de preuve est ce que le public TELECHARGE, pas le depot de travail :
    c'est precisement la question posee — « la regle est-elle livree ? »."""
    import subprocess

    def _git(args):
        try:
            p = subprocess.run(["git", "-c", "safe.directory=*", "-C", dist] + args,
                               capture_output=True, timeout=120)
        except Exception as exc:
            return 1, "", "%s: %s" % (type(exc).__name__, exc)
        return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")

    rc, out, err = _git(["ls-tree", "-r", "--name-only", "HEAD"])
    if rc != 0:
        print("[memoire] ls-tree ECHEC (rc=%s) : %s" % (rc, (err or "").strip()[:160]), flush=True)
        return None
    fichiers: dict = {}
    for ligne in out.splitlines():
        chemin = ligne.strip()
        if not chemin or Path(chemin).suffix.lower() not in _EXT:
            continue
        rc2, txt, _ = _git(["show", "HEAD:%s" % chemin])
        if rc2 != 0:
            continue
        fichiers[chemin] = txt
        if len(fichiers) % 500 == 0:
            print("[memoire] %d fichier(s) distribue(s) lus..." % len(fichiers), flush=True)
    return fichiers


def _main_memoire() -> int:
    """Les regles de la memoire, confrontées au corps distribue (mode --memoire)."""
    import time
    dist = _arg("--dist")
    if not dist:
        print("[memoire] REFUS : --dist <chemin du clone du dist public> est obligatoire", flush=True)
        return 2
    lignes, refus = _lignes_memoire()
    if lignes is None:
        print("[memoire] REFUS : %s — aucune mesure rendue" % refus, flush=True)
        return 3
    regles, ecartees = regles_de_la_memoire(lignes)
    print("[memoire] %d ligne(s) RAG, %d regle(s), %d source(s) ecartee(s)"
          % (len(lignes), len(regles), ecartees), flush=True)
    print("[memoire] lecture du corps distribue : %s" % dist, flush=True)
    fichiers = _fichiers_distribues(dist)
    if fichiers is None:
        print("[memoire] REFUS : clone distribue illisible (%s) — aucune mesure rendue" % dist, flush=True)
        return 3
    print("[memoire] %d fichier(s) distribue(s) lus" % len(fichiers), flush=True)
    r = ancrage_memoire(regles, fichiers)

    textes = {x["source"]: x["texte"] for x in regles}
    print("\n" + "=" * 70)
    print("  REGLES DE LA MEMOIRE CONFRONTEES AU CORPS DISTRIBUE")
    print("=" * 70)
    for k in ("ANCRE", "PRESENT", "PARTIEL", "ABSENT"):
        print("  %-8s %5d" % (k, r["compte"].get(k, 0)))
    print("  %-8s %5d  (fichiers sous memory/ retires : une fiche n'est jamais sa propre preuve)"
          % ("ecartees", r["ecartees"]))
    print("  %-8s %5d  (sources memoire ecartees : index et journaux)" % ("hors.regles", ecartees))
    cibles = [v for v in r["verdicts"] if v["verdict"] in ("ABSENT", "PARTIEL")]
    cibles.sort(key=lambda v: -len(textes.get(v["source"], "")))
    print("\n--- ABSENT / PARTIEL : les 30 regles les plus longues ---")
    for v in cibles[:30]:
        print("  %-7s %-46s %s" % (v["verdict"], v["source"][:46],
                                   (textes.get(v["source"], "")[:70] or "").replace("\n", " ")))

    # L'ecriture vient EN DERNIER : une mesure non persistee se dit, elle ne se
    # cache pas derriere un rapport affiche comme ecrit.
    try:
        ANCRAGE_OUT.parent.mkdir(parents=True, exist_ok=True)
        ANCRAGE_OUT.write_text(json.dumps(
            {"compte": r["compte"], "ecartees": r["ecartees"], "sources_ecartees": ecartees,
             "dist": dist, "fichiers_distribues": len(fichiers), "regles": len(regles),
             "genere_le": time.strftime("%Y-%m-%d %H:%M"),
             "verdicts": r["verdicts"]}, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as exc:
        print("\n  ECRITURE IMPOSSIBLE (%s : %s) — %s" % (type(exc).__name__, exc, ANCRAGE_OUT))
        return 1
    print("\n  ecrit : %s" % ANCRAGE_OUT)
    return 0


# ---------------------------------------------------------------------------------------------------------------
# REGISTRE DES DEMANDES OWNER (owner 17/10 : « a l'avenir aucune demande ne doit se perdre, ancre le ! »)
# Mesure du jour : des demandes sans trace dans le code NI suivi au SSoT (la passe native decidee le 16/10, jamais
# profilee). Le point des enonces confronte au CODE ; le registre confronte AUSSI au SSoT et INSCRIT chaque orpheline
# dans la zone PERENNE demandes_owner, cle = empreinte de la phrase : une demande redite reste UNE entree ; elle se
# ferme par un marqueur ([CLOS] ...), jamais par effacement. Entree = TOUTES les surfaces (conversations ingerees et
# tours captures en direct par n'importe quel client) : Claude Code n'est qu'un client parmi d'autres.
# ---------------------------------------------------------------------------------------------------------------
_RE_CLOS = re.compile(r"^\s*(?:(?:P\d|BLOCKER|NEXT|CURRENT)\s*[:\-]\s*)?\[\s*(CLOS|RESOLU|RÉSOLU|FAIT|LIVRE|LIVRÉ|"
                      r"RETRACTE|PERIME|PÉRIMÉ)", re.I)


def _cle_prefixee(prefixe: str, texte: str) -> str:
    """Empreinte courte du texte normalise sous un prefixe (une definition, cliquet clones 08/12)."""
    import hashlib
    return prefixe + hashlib.sha256(_norme(texte).encode("utf-8")).hexdigest()[:12]


def cle_demande(texte: str) -> str:
    return _cle_prefixee("demande_", texte)


def cle_piste(texte: str) -> str:
    return _cle_prefixee("piste_", texte)


def cle_entree(entree: dict) -> str:
    """Cle distincte pour une piste vs une demande : les deux ne doivent jamais se recouvrir."""
    return cle_piste(entree["texte"]) if entree.get("nature") == "piste" else cle_demande(entree["texte"])


def _termes_demande(texte: str) -> set:
    return {t for t in _RE_TOK.findall(str(texte).lower().replace("_", " ")) if t not in _BANNIS}


SEUIL_ECHO = 0.7
ECHOS_ILLISIBLE = ""


def _fusionner_echos(entrees: list, seuil: float = SEUIL_ECHO) -> list:
    """G5 (audit Option 4, NR test_intent_echos_inter_modeles_nr) : un bloc recopie d'un modele a l'autre est UN
    arbitrage, pas une insistance. Quasi-doublons (MinHash 2-shingles de forge_watch_agent, candidats par bandes LSH,
    jamais une comparaison de toutes les paires) de surfaces DIFFERENTES et de meme nature : fusionnes, occurrences =
    max, surfaces unies, `echos` compte. Meme surface : jamais fusionnes ici. MinHash indisponible : rendu inchange,
    et DIT dans ECHOS_ILLISIBLE."""
    global ECHOS_ILLISIBLE
    try:
        try:
            from nokido_agent.app.forge_watch_agent import bandes_lsh, jaccard_estime, minhash_signature
        except ImportError:
            from app.forge_watch_agent import bandes_lsh, jaccard_estime, minhash_signature
    except Exception as e:  # noqa: BLE001 - dit, jamais tu
        ECHOS_ILLISIBLE = "dedup des echos ILLISIBLE (%s)" % type(e).__name__
        return entrees
    sigs = [minhash_signature(e.get("texte") or "", k=2) for e in entrees]
    par_bande: dict = {}
    absorbe: set = set()
    for i, e in enumerate(entrees):
        if i in absorbe:
            continue
        cands = set()
        for b in bandes_lsh(sigs[i]):
            cands |= par_bande.setdefault(b, set())
        for j in sorted(cands):
            c = entrees[j]
            if j in absorbe or (c.get("nature") or "demande") != (e.get("nature") or "demande"):
                continue
            if set(c.get("surfaces") or []) & set(e.get("surfaces") or []):
                continue
            if jaccard_estime(sigs[i], sigs[j]) >= seuil:
                c["occurrences"] = max(c.get("occurrences") or 0, e.get("occurrences") or 0)
                c["surfaces"] = sorted(set(c.get("surfaces") or []) | set(e.get("surfaces") or []))
                c["echos"] = (c.get("echos") or 0) + 1 + (e.get("echos") or 0)
                for champ, choix in (("vu_le", min), ("revu_le", max)):
                    if e.get(champ) is not None:
                        c[champ] = e[champ] if c.get(champ) is None else choix(c[champ], e[champ])
                absorbe.add(i)
                break
        if i not in absorbe:
            for b in bandes_lsh(sigs[i]):
                par_bande[b].add(i)
    return [e for i, e in enumerate(entrees) if i not in absorbe]


def _fusionner(*listes) -> list:
    """Une demande (ou piste) dite sur plusieurs surfaces reste UNE entree : occurrences et surfaces cumulees."""
    vus: dict = {}
    for liste in listes:
        for e in liste:
            k = (e.get("nature") or "demande", _norme(e["texte"]))
            if k not in vus:
                vus[k] = dict(e, surfaces=list(e.get("surfaces") or []),
                              vu_le=_instant(e.get("vu_le")), revu_le=_instant(e.get("revu_le")))
                continue
            a = vus[k]
            a["occurrences"] += e.get("occurrences") or 0
            a["surfaces"] = sorted(set(a["surfaces"]) | set(e.get("surfaces") or []))
            for champ in ("origine", "session", "horodatage", "extrait"):
                if e.get(champ) and not a.get(champ):
                    a[champ] = e[champ]
            for champ, choix in (("vu_le", min), ("revu_le", max)):
                q = _instant(e.get(champ))
                if q is not None:
                    a[champ] = q if a.get(champ) is None else choix(a[champ], q)
    return sorted(_fusionner_echos(sorted(vus.values(), key=lambda x: -x["occurrences"])),
                  key=lambda x: -x["occurrences"])


def demandes_sans_suivi(res: list, suivis: list, seuil: float = 0.5) -> list:
    """Demandes SANS trace dans le code (ABSENT, PARTIEL) ET sans suivi au SSoT. Un fait du registre lui-meme ne vaut
    suivi que par sa CLE : apparier par les mots le texte d'une demande inscrite ferait passer pour suivie toute
    demande voisine -- un registre qui se lit lui-meme se donne raison (meme piege que _SKIP)."""
    cles = {s.get("cle") for s in suivis}
    index: dict = {}
    for i, s in enumerate(suivis):
        if s.get("registre"):
            continue
        for t in _termes_demande("%s %s" % (s.get("cle", ""), s.get("titre", ""))):
            index.setdefault(t, set()).add(i)
    orph = []
    for r in res:
        if r.get("recouverte_par") or r.get("verdict") in ("ANCRE", "PRESENT"):
            continue
        if cle_entree(r) in cles:
            continue
        t = _termes_demande(r["texte"])
        meilleur = 0
        if len(t) >= 2:
            par_suivi: dict = {}
            for w in t:
                for i in index.get(w, ()):
                    par_suivi[i] = par_suivi.get(i, 0) + 1
            meilleur = max(par_suivi.values(), default=0)
        if meilleur >= 2 and meilleur / len(t) >= seuil:
            continue
        orph.append(r)
    return orph


def _suivis_ssot() -> list:
    """Tous les suivis lisibles du tableau noir. LEVE si le registre lui-meme est illisible : inscrire sans l'avoir lu
    ecraserait les marqueurs de tri ([CLOS] -> [A TRIER])."""
    from nokido_agent.app import forge_swarm_blackboard as B
    out = []
    for zone in ("architecture_rules", "active_bugs", "discovered_facts", "mission", ZONE_DEMANDES):
        try:
            r = B.read_zone(zone, limit=20000)
        except Exception as e:
            if zone == ZONE_DEMANDES:
                raise
            print("[registre] zone %s ILLISIBLE (%s) : ses suivis ne comptent pas" % (zone, type(e).__name__), flush=True)
            continue
        for f in (r.get("facts", r) if isinstance(r, dict) else r) or []:
            v = str(f.get("value", ""))
            if v.startswith("[PASSE BRUITEE 22/11"):
                continue
            out.append({"cle": str(f.get("key", "")), "titre": v[:400], "registre": zone == ZONE_DEMANDES,
                        "statut": "clos" if _RE_CLOS.match(v) else "ouvert"})
    return out


def _ecrire_fait(zone: str, fact: str, **kw) -> dict:
    from nokido_agent.app import forge_swarm_blackboard as B
    return B.apply_fact_sync(zone, fact, **kw)


_PROMPT_PORTE_LLM = (
    "Classe ce texte comme DEMANDE, PISTE ou BRUIT. "
    'Reponds strictement JSON:\n{"classe":"DEMANDE|PISTE|BRUIT","raison":"<=10 mots"}\n\nTexte: '
)
_CLASSES_VALIDES = {"DEMANDE", "PISTE", "BRUIT"}
_LOT_TAILLE_MAX = 20
# 22/11 (revue de c31406879) : 2,0 s par lot de 20 pour un appel ollama de ~1 a 3 s chacun -> quasi tout NON_CLASSE,
# rien d'inscrit (sur, mais inutile). Borne par lot realiste ; le depassement reste NON_CLASSE (jamais inscrit).
_LOT_DELAI_MAX_S = 180.0


def _appeler_llm_local(prompt: str) -> str:
    """Appelle le modele local laforge-qwen via la primitive existante app.forge_ollama.ollama_call."""
    import asyncio
    from app.forge_ollama import ollama_call

    return asyncio.run(
        ollama_call(
            "laforge-qwen",
            [{"role": "user", "content": prompt}],
            max_tokens=128,
            timeout=15.0,
        )
    )


def classer_candidat_llm(texte: str, appeler=None) -> tuple[str, str]:
    """Classe un candidat via le LLM local. Retourne (classe, raison) ou ('NON_CLASSE', raison) si panne/illisible."""
    appeler = appeler or _appeler_llm_local
    try:
        brut = appeler(_PROMPT_PORTE_LLM + texte[:600])
    except Exception as e:
        return "NON_CLASSE", f"llm_indisponible:{type(e).__name__}"
    if not brut or not isinstance(brut, str):
        return "NON_CLASSE", "reponse_vide"
    m = re.search(r"\{[\s\S]*?\}", brut)
    if not m:
        return "NON_CLASSE", "json_absent"
    try:
        data = json.loads(m.group(0))
    except Exception:
        return "NON_CLASSE", "json_invalide"
    classe = str(data.get("classe", "")).strip().upper()
    if classe not in _CLASSES_VALIDES:
        return "NON_CLASSE", "classe_inconnue"
    raison = str(data.get("raison", "")).strip()[:120]
    return classe, raison


def classer_lots_llm(candidats: list, appeler=None, taille_lot: int = _LOT_TAILLE_MAX, delai_lot_s: float = _LOT_DELAI_MAX_S) -> dict:
    """Classe les candidats par lots bornes en taille et en delai."""
    import time
    resultats = {}
    for i in range(0, len(candidats), taille_lot):
        lot = candidats[i:i + taille_lot]
        t0 = time.monotonic()
        for r in lot:
            if time.monotonic() - t0 > delai_lot_s:
                break
            cle = cle_entree(r)
            classe, raison = classer_candidat_llm(r.get("texte", ""), appeler=appeler)
            resultats[cle] = (classe, raison)
    for r in candidats:
        cle = cle_entree(r)
        if cle not in resultats:
            resultats[cle] = ("NON_CLASSE", "lot_delai_depasse")
    return resultats


def inscrire_demandes(orph: list, ecrire=None, appeler_llm=None) -> dict:
    """Une entree par demande ou piste, filtree par la porte LLM locale. cle = empreinte de la phrase (idempotent)."""
    import time
    ecrire = ecrire or _ecrire_fait
    jour = time.strftime("%Y-%m-%d")
    compte = {"ok": 0, "refus": 0, "bruit": 0, "non_classe": 0}
    classifications = classer_lots_llm(orph, appeler=appeler_llm)
    for r in orph:
        cle = cle_entree(r)
        classe, raison = classifications.get(cle, ("NON_CLASSE", "absent"))
        if classe == "BRUIT":
            compte["bruit"] += 1
            print("[registre] BRUIT ecarte (%s) : %s" % (raison, r.get("texte", "")[:120]), flush=True)
            continue
        if classe == "NON_CLASSE":
            compte["non_classe"] += 1
            r["etat"] = "NON_CLASSE"
            print("[registre] NON_CLASSE (%s) : %s" % (raison, r.get("texte", "")[:120]), flush=True)
            continue
        est_piste = (classe == "PISTE") or (r.get("nature") == "piste")
        etiquette = " [PISTE]" if est_piste else ""
        prov = ""
        if r.get("origine"):
            horod = r.get("horodatage") or _date(r.get("revu_le") or r.get("vu_le"))
            extrait = _extraire_extrait(r.get("extrait") or r["texte"])
            prov = " ; origine=%s ; session=%s ; horodatage=%s ; extrait=%s" % (
                r["origine"], r.get("session") or "?", horod, extrait)
        fait = "[A TRIER %s]%s « %s » (x%d ; dite du %s au %s ; trace code %s ; surfaces %s%s)" % (
            jour, etiquette, r["texte"][:600], r.get("occurrences") or 1, _date(r.get("vu_le")),
            _date(r.get("revu_le")), r.get("verdict"), ",".join(r.get("surfaces") or []) or "conversations", prov)
        res = ecrire(ZONE_DEMANDES, fait, key=cle,
                     category="piste_owner" if est_piste else "demande_owner",
                     ring=2, source="forge_intent_verifier")
        if (res or {}).get("error"):
            compte["refus"] += 1
            print("[registre] REFUS d'inscription : %s" % res.get("error"), flush=True)
        else:
            compte["ok"] += 1
    return compte


def _main_enonces() -> int:
    print("[verif] extraction des ENONCES owner...", flush=True)
    ens = _enonces()
    print("[verif] %d demandes distinctes" % len(ens), flush=True)
    print("[verif] %d sessions de delegation ecartees" % SESSIONS_DELEGATION, flush=True)
    idx, nfic = _index()
    print("[verif] %d fichiers indexes" % nfic, flush=True)
    res, compte = _verdicts(ens, idx, nfic)

    res.sort(key=lambda r: ({"ABSENT": 0, "PARTIEL": 1, "PRESENT": 2, "ANCRE": 3}[r["verdict"]],
                            -r["occurrences"]))
    _supersessions(res)
    mode_filiation = _filiation(res, mode="semantique", idf=True)
    recouvertes = sum(1 for r in res if r.get("recouverte_par"))
    out = ROOT / "sandbox" / "demandes_verifiees.json"
    out.write_text(json.dumps({"compte": compte, "recouvertes": recouvertes,
                               "demandes": res},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    fils = _fils_de_reflexion(res)
    arbre_out = ROOT / "sandbox" / "arbre_reflexions.json"
    arbre_out.write_text(json.dumps({"fils": fils}, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    _texte_mmd = _mermaid(res)
    mmd = _ecrire_sortie("demandes_graph.mmd", lambda p: p.write_text(_texte_mmd, encoding="utf-8"))
    infos = _graphe_universel(res)
    print("\n" + "=" * 70)
    print("  DEMANDES OWNER, UNE PAR UNE, CONFRONTEES AU CODE")
    print("=" * 70)
    for k in ("ABSENT", "PARTIEL", "PRESENT", "ANCRE"):
        print("  %-8s %5d" % (k, compte[k]))
    dates = [r for r in res if r.get("revu_le")]
    print("  %-8s %5d  (dont %d recouvertes par une formulation plus recente)"
          % ("datees", len(dates), recouvertes))
    print("  %-8s %5d  (lignes d'instructions et tableaux MD ecartes en amont)"
          % ("ecartees", ECARTES_INSTRUCTIONS), flush=True)
    print("  graphe  : %s" % mmd)
    if infos:
        print("  UniversalGraph : %s | communautes=%s"
              % (infos.get("stats"), infos.get("communautes", "?")))
        for e in infos.get("ppr_top", [])[:10]:
            print("     PPR %.5f  %s" % (e["score"], e["label"][:78]))
        if infos.get("ppr_erreur"):
            print("     PPR indisponible : %s" % infos["ppr_erreur"])
    print("\n--- SANS AUCUNE TRACE dans le code (les 40 plus repetees) ---")
    for r in [x for x in res if x["verdict"] == "ABSENT"][:40]:
        print("  [%3dx] %s" % (r["occurrences"], r["texte"][:104].replace("\n", " ")))
    print("\n--- TRACE FAIBLE : un seul terme rare (les 25 plus repetees) ---")
    for r in [x for x in res if x["verdict"] == "PARTIEL"][:25]:
        print("  [%3dx] %-78s | %s" % (r["occurrences"], r["texte"][:78].replace("\n", " "),
                                       ",".join(r["termes_rares"][:3])))
    nb_avec_parent = sum(1 for r in res if r.get("parent") is not None)
    nb_fils_2plus = sum(1 for f in fils if f["n"] >= 2)
    taille_max_fil = max((f["n"] for f in fils), default=0)
    print("\n--- FILS DE REFLEXION (30 premiers) ---")
    print("  filiation (%s): %d avec parent | %d fils >= 2 | taille max=%d"
          % (mode_filiation, nb_avec_parent, nb_fils_2plus, taille_max_fil))
    for f in fils[:30]:
        print("  [%s -> %s] n=%d (%s) %s"
              % (f["premier_le"], f["dernier_le"], f["n"],
                 ",".join(f["surfaces"]), f["racine"][:80].replace("\n", " ")))
    print("\n  ecrit : %s" % out)
    return 0


def _main_registre() -> int:
    """Passe du registre (declenchee chaque nuit en NREM1 par le superviseur) : toutes surfaces -> verdict code ->
    croisement SSoT -> inscription des orphelines -> resume. Rend 2 si le registre est illisible (rien ecrit)."""
    import time
    ens = _fusionner(_enonces(), _enonces_captures())
    print("[registre] %d demandes owner distinctes (toutes surfaces)" % len(ens), flush=True)
    idx, nfic = _index()
    res, compte = _verdicts(ens, idx, nfic)
    try:
        _supersessions(res)
    except Exception as e:
        print("[registre] supersessions ILLISIBLES (%s) : aucune demande ecartee comme recouverte" % type(e).__name__)
    try:
        suivis = _suivis_ssot()
    except Exception as e:
        print("[registre] ARRET : registre %s illisible (%s %s) -- rien n'est inscrit" % (ZONE_DEMANDES, type(e).__name__, e),
              flush=True)
        return 2
    orph = demandes_sans_suivi(res, suivis)
    nouvelles = [r for r in orph if cle_entree(r) not in {s["cle"] for s in suivis}]
    echantillon_arg = _arg("--echantillon")
    if echantillon_arg:
        n_ech = max(1, int(echantillon_arg))
        # 22/11 : `nouvelles[:n]` rendait n=0 des que toutes les orphelines etaient deja inscrites (job_859d646a24a4) :
        # la mesure ne mesurait rien. Tirage REPARTI et deterministe sur TOUTES les orphelines (representatif).
        _base = nouvelles or orph or res   # 22/11 : 0 orpheline quand tout est deja suivi -> echantillon sur toutes
        _pas = max(1, len(_base) // n_ech)
        ech = _base[::_pas][:n_ech]
        print("[registre:echantillon] tirage sur %d orpheline(s) (%s), pas %d" % (
            len(_base), "nouvelles" if nouvelles else ("orphelines" if orph else "toutes demandes"), _pas), flush=True)
        classifications = classer_lots_llm(ech)
        matrice = {"DEMANDE": [], "PISTE": [], "BRUIT": [], "NON_CLASSE": []}
        for r in ech:
            cl, raison = classifications.get(cle_entree(r), ("NON_CLASSE", "absent"))
            matrice.setdefault(cl, []).append((r.get("texte", "")[:120], raison))
        print(
            "[registre:echantillon] n=%d DEMANDE=%d PISTE=%d BRUIT=%d NON_CLASSE=%d"
            % (len(ech), len(matrice["DEMANDE"]), len(matrice["PISTE"]), len(matrice["BRUIT"]), len(matrice["NON_CLASSE"])),
            flush=True,
        )
        for cat in ("DEMANDE", "PISTE", "BRUIT", "NON_CLASSE"):
            for txt, raison in matrice[cat][:10]:
                print("  [%s] (%s) %s" % (cat, raison, txt), flush=True)
        return 0
    ins = inscrire_demandes(nouvelles)
    surfaces = sorted({s for r in res for s in (r.get("surfaces") or [])})
    resume = ("[REGISTRE %s] %d demandes owner distinctes ; code %s ; %d sans trace ni suivi, %d inscrites ce passage "
              "(refus %d) ; surfaces capturees en direct : %s ; conversations ingerees : conv_* et agy*. Fermer une "
              "demande = marqueur [CLOS] sur son fait, jamais un effacement." % (
                  time.strftime("%Y-%m-%d %H:%M"), len(res), json.dumps(compte), len(orph), ins["ok"], ins["refus"],
                  ",".join(surfaces) or "aucune"))
    _ecrire_fait(ZONE_DEMANDES, resume, key="resume_registre", category="resume", ring=2, source="forge_intent_verifier")
    REGISTRE.parent.mkdir(parents=True, exist_ok=True)
    REGISTRE.write_text(json.dumps({"resume": resume, "orphelines": orph}, ensure_ascii=False, indent=1, default=list),
                        encoding="utf-8")
    print("BILAN registre demandes=%d orphelines=%d inscrites=%d refus=%d" % (len(res), len(orph), ins["ok"], ins["refus"]),
          flush=True)
    return 0 if not ins["refus"] else 1


if __name__ == "__main__":
    sys.exit(main())
