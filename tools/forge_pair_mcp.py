"""forge_pair_mcp.py - connecteur MCP des PAIRS cloud (claude.ai, ChatGPT) : lecture + quarantaine.

POURQUOI CE MODULE. Le `/mcp` du hub porte des outils d'action : il n'est JAMAIS expose. Le pont
GitHub (port 8791) sert une lecture de depot. Les pairs cloud ont besoin d'une autre surface :
LIRE l'etat vivant de Nokido et COLLABORER (proposer un fait au SSoT, envoyer un message M2M,
soumettre une tache) -- sans jamais pouvoir faire agir un agent local par eux-memes.

SURFACE FIGEE (NR test_pair_mcp_nr) :
  lecture : etat_corps, point_ssot, recherche_rag, journal_commits, derniere_capsule
  pair    : proposer_fait, envoyer_message, soumettre_tache, lire_reponses
Aucun outil n'execute, n'ecrit dans le depot, ne lit un fichier arbitraire ni un secret.

QUARANTAINE = LE CANAL M2M EXISTANT, pas une file de plus. Un depot de pair entre dans
`agent_messages` (forge_db_path.m2m_path) au statut `quarantaine`, adresse a la boite
`OWNER_APPROBATION` : les clients ne relevent que `unread`, donc rien n'atteint un agent tant que
l'owner n'a pas approuve (tools/forge_pair_quarantaine.py). Chaque depot porte une EtapeContrat
du harness (autorisation UNKNOWN, statut REQUESTED) et NEED_HUMAN_APPROVAL. Les reponses reviennent
par le meme canal, adressees a `PAIR:<client>`. Le texte d'un pair est une DONNEE marquee
EXTERNE_NON_VERIFIEE, jamais une instruction.

SORTIES : bornees, puis redigees -- `redact_tool_output`, plus les formes qu'il ne connait pas
(cle Anthropic, jeton hexadecimal long : mesure du 2026-09-28). Redaction indisponible = rien
n'est rendu (fail-closed).

AUTORISATION : l'autorite OAuth unique (`forge_bridge_oauth`), forcee sur la passerelle des pairs
(`forge_passerelle_pair`) dans ce processus. Ecoute en loopback seulement ; l'URL publique est
ANNONCEE (NOKIDO_PAIR_PUBLIC_URL, https exige), jamais ecoutee.
"""
from __future__ import annotations

__FORGE_COLOR__ = "membrane/connecteur-pair : surface MCP bornee des pairs cloud, lecture et quarantaine"

import datetime
import hashlib
import importlib.util
import json
import logging
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_LOG = logging.getLogger("Nokido.PairMCP")

HOTE = "127.0.0.1"
PORT_PAR_DEFAUT = 8793
CHEMIN_HTTP = "/mcp"

OUTILS_LECTURE = ("etat_corps", "point_ssot", "recherche_rag", "journal_commits", "derniere_capsule")
OUTILS_PAIR = ("proposer_fait", "envoyer_message", "soumettre_tache", "lire_reponses",
               "suivre",   # accuses d'un depot du pair (owner 2026-09-29), lecture seule
               "deposer_fragment", "lire_document")   # depot LONG par fragments (owner 24/10) : forge_pair_depot_long
OUTILS = OUTILS_LECTURE + OUTILS_PAIR

DOMAINES_SSOT = ("roadmap", "rules")
# Le RAG melange sessions, notes internes, code maison et contenus offensifs (mesure du
# 2026-09-28) : ne sortent que des pages publiques, des documentations tierces et la veille.
SOURCES_EXPOSABLES = ("https:", "http:", "docset:", "watch:")
# 10/12 (owner « Elargir selon le ring », seuil « Ring <= 2, comme lire_vivant ») : lecons ancrees
# (anchor_solution/anchor_error -> session:) et fiches memoire (forge_memory_ingest -> memory:), servies aux seuls pairs
# de ring <= RING_MAX_VIVANT (ceux qui lisent deja alpha), sujets prives filtres.
SOURCES_INTERNES_PAIRS = ("session:", "memory:")
DESTINATAIRES = ("OWNER", "CLAUDE", "ANTIGRAVITY", "GEMINI")
GENRES_TACHE = ("deliberer", "executer")
# Intents qu'un pair cloud peut PORTER -- liste BLANCHE (2026-09-28). Aucun intent qui clot, autorise,
# libere, valide ou reclame un geste : ni OK_DONE, ni LOCK_*, AUTHZ_*, SCOPE_*, NEED_HUMAN_APPROVAL,
# BUDGET_EXCEEDED, REVIEW_OK, PLAN_READY, ERR_*, TRANSIENT_*. Une valeur inattendue tombe dans le REFUS.
INTENTS_MESSAGE_PAIR = ("COLLAB_PING", "NEED_CLARIFY", "REVIEW_FINDING", "REVIEW_UNKNOWN", "FACT_PROPOSED")
INTENTS_PAIR = INTENTS_MESSAGE_PAIR + ("HANDOFF_NEXT",)   # HANDOFF_NEXT : pose par soumettre_tache seul
BOITE_APPROBATION = "OWNER_APPROBATION"
STATUT_QUARANTAINE = "quarantaine"
MAX_SORTIE = 6000
MAX_TEXTE = 4000
DEBIT_PAR_HEURE = 30

_RE_CLE_SHA = re.compile(r'("(?:sha|sha_lu)"\s*:\s*")([0-9a-fA-F]{40})"')
_EN_PLUS_DU_PARE_FEU = (re.compile(r"sk-ant-[A-Za-z0-9_\-]{16,}"),
                        re.compile(r"\b[0-9a-fA-F]{40,}\b"))


def dossier_sandbox() -> Path:
    return ROOT / "sandbox"


def dossier_capsules() -> Path:
    """Capsules PUBLIEES pour les pairs -- jamais C:/tmp, modifiable par tous les comptes."""
    return dossier_sandbox() / "capsules_pair"


def chemin_rag() -> Path:
    return ROOT / "RAG" / "embeddings.db"


def chemin_politique_rings() -> Path:
    """Politique versionnee des rings des pairs (decision owner 17/10) : config/pairs_rings.json.

    Cle = nom de client OAuth (client_name) -> ring ; sans secret, versionnee avec le depot.
    """
    return ROOT / "config" / "pairs_rings.json"


def chemin_m2m() -> str:
    from nokido_agent.app.forge_db_path import m2m_path
    return m2m_path()


def _maintenant() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def rediger(resultat: dict, outil: str) -> dict:
    """Borne, puis redige. Sans redaction disponible, RIEN n'est rendu (fail-closed)."""
    texte = json.dumps(resultat, ensure_ascii=False, default=str)
    tronque = len(texte) > MAX_SORTIE
    texte = texte[:MAX_SORTIE]
    # 18/11 (appel reel journal_commits) : un SHA git complet (40 hex) tombait sous le filtre hex ci-dessous -> le pair
    # ne pouvait verifier aucun commit. Sous une cle `sha`/`sha_lu` seulement, il sort ABREGE (12) ; tout autre hex
    # long reste caviarde. NR tests/nr/test_pair_sha_non_caviarde_nr.py
    texte = _RE_CLE_SHA.sub(lambda m: m.group(1) + m.group(2)[:12] + '"', texte)
    for motif in _EN_PLUS_DU_PARE_FEU:
        texte = motif.sub("<redige>", texte)
    try:
        from nokido_agent.app.forge_semantic_firewall import redact_tool_output
        texte, _info = redact_tool_output(texte, "pair:" + outil)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "erreur": "redaction indisponible (%s) : rien n'est rendu" % type(e).__name__}
    return {"ok": bool(resultat.get("ok", True)), "contenu": texte, "tronque": tronque}


# ── Lecture (liste blanche) ─────────────────────────────────────────────────

def _releve_hormones() -> dict:
    """18/11 (B1a, owner « mesurer d'abord ») : niveau, source et age des hormones VIVANTES, lus par l'organe
    (forge_endocrine.releve_lecture_seule, mode=ro), et ce qui est emis sans etre declare ni recu. Illisible =
    ILLISIBLE, jamais une liste vide. Compact : la sortie redigee est bornee a MAX_SORTIE."""
    try:
        from nokido_agent.app import forge_endocrine
        r = forge_endocrine.releve_lecture_seule(limite=15)
    except Exception as e:  # noqa: BLE001
        return {"etat": "ILLISIBLE", "motif": type(e).__name__}
    if not r.get("ok"):
        return {"etat": "ILLISIBLE", "motif": r.get("motif")}
    garder = ("hormone", "niveau", "age_s", "source", "chronique", "declaree", "recepteurs")
    return {"actives": [{k: h.get(k) for k in garder} for h in r["hormones"]], "expirees": len(r["expirees"]),
            "emises_non_declarees": r["emises_non_declarees"][:20],
            "emises_sans_recepteur": r["emises_sans_recepteur"][:20]}


def lire_etat_corps() -> dict:
    p = dossier_sandbox() / "health_diagnostic.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        age = time.time() - p.stat().st_mtime
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "etat": "ILLISIBLE", "motif": type(e).__name__, "hormones": _releve_hormones()}
    manques = [str(g)[:200] for g in (d.get("gaps") or []) if str(g).startswith("❌")][:8]
    return {"ok": True, "score": d.get("score"), "confiance": d.get("confiance"),
            "manques": manques, "age_s": round(age), "hormones": _releve_hormones()}


def lire_point_ssot(domaine: str) -> dict:
    if domaine not in DOMAINES_SSOT:
        return {"ok": False, "erreur": "domaine hors liste blanche", "domaines": list(DOMAINES_SSOT)}
    try:
        from nokido_agent.app import forge_ssot
        c = forge_ssot.consult_ssot(domaine)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "etat": "ILLISIBLE", "motif": type(e).__name__}
    return {"ok": c.get("kind") != "absent", "domaine": domaine, "genre": c.get("kind"),
            "age_s": c.get("stale_s"), "artefact": c.get("artifact")}


def _requete_fts(q: str):
    termes = re.findall(r"\w{2,}", q or "")[:8]
    return " ".join('"%s"' % t for t in termes) if termes else None


def sources_du_ring(ring_pair: int | None) -> tuple:
    """Sources RAG servies a un pair. Decision owner 10/12 : un pair de ring <= RING_MAX_VIVANT recoit aussi les
    lecons ancrees et les fiches memoire ; ring inconnu ou superieur : les seules sources publiques. Fail-closed :
    None ou valeur inattendue -> publiques."""
    if isinstance(ring_pair, int) and not isinstance(ring_pair, bool) and 0 <= ring_pair <= RING_MAX_VIVANT:
        return SOURCES_EXPOSABLES + SOURCES_INTERNES_PAIRS
    return SOURCES_EXPOSABLES


def rechercher_rag(q: str, limite: int = 5, client: str | None = None) -> dict:
    fts = _requete_fts(q)
    if not fts:
        return {"ok": False, "erreur": "requete vide"}
    limite = max(1, min(10, int(limite or 5)))
    sources = sources_du_ring(_ring_du_pair(client) if client else None)
    clause = " OR ".join("source GLOB ?" for _ in sources)
    params = [fts, *[p + "*" for p in sources], limite * 3]
    try:
        con = sqlite3.connect("file:%s?mode=ro" % Path(chemin_rag()).as_posix(), uri=True, timeout=5)
        try:
            # ORDER BY bm25 (17/12) : sans lui, LIMIT rendait les N premiers INSERES, pas les N meilleurs.
            # FTS seul (index inverse), jamais de lecture de rag_chunks.
            lignes = con.execute(
                "SELECT chunk_id, source, snippet(rag_fts, 1, '', '', ' ... ', 24) FROM rag_fts "
                "WHERE rag_fts MATCH ? AND (%s) ORDER BY bm25(rag_fts) LIMIT ?" % clause, params).fetchall()
        finally:
            con.close()
    except sqlite3.Error as e:
        return {"ok": False, "etat": "ILLISIBLE", "motif": type(e).__name__}
    # Defense en profondeur : le filtre SQL est RE-verifie ici, ligne par ligne.
    res, retires = [], 0
    for (cid, s, x) in lignes:
        if not (isinstance(s, str) and s.startswith(sources)):
            continue
        # Source interne : le garde des sujets prives juge chaque extrait AVANT l'envoi externe (incident 20/11).
        if s.startswith(SOURCES_INTERNES_PAIRS) and _refus_sujet_prive(s, x or "", client=client,
                                                                       outil="recherche_rag"):
            retires += 1
            continue
        # chunk_id = pointeur de la preuve : le pair peut relire ou citer l'extrait exact (avant : lu, jamais rendu).
        res.append({"source": s, "extrait": x, "chunk_id": cid})
        if len(res) >= limite:
            break
    out = {"ok": True, "resultats": res, "sources_exposables": list(sources)}
    if retires:
        out["retires_sujet_prive"] = retires
    return out


def _sujet_commit_prive(sujets: dict, sujet: str) -> bool:
    """Vrai si le sujet d'un commit porte un mot prive (meme primitive que _refus_sujet_prive)."""
    for mot in sujets.get("mots") or []:
        try:
            if re.search(str(mot), str(sujet), re.I):
                return True
        except re.error:
            raise
    return False


def _chemin_prive(sujets: dict, chemin: str) -> bool:
    """Vrai si un chemin touche un sujet prive (chemins glob ou mots)."""
    from fnmatch import fnmatch
    bas = str(chemin).replace("\\", "/").casefold()
    for g in sujets.get("chemins") or []:
        if fnmatch(bas, str(g).replace("\\", "/").casefold()):
            return True
    for mot in sujets.get("mots") or []:
        if re.search(str(mot), str(chemin), re.I):
            return True
    return False


def _git_pair(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(ROOT), *args],
        capture_output=True, text=True, errors="replace", timeout=15,
    )


def lire_journal_commits(n: int = 10, branche: str = "alpha") -> dict:
    """Journal des commits pour un pair : alpha LOCAL (defaut) ou origin/alpha (publie).

    Chaque entree est un dict {sha, sujet, statut ("publie"|"local"), provenance, provenance_note, fichiers}.
    `provenance_note` = "note git laforge-agent brute" (telle qu'ecrite au commit).
    Les commits dont le sujet est prive sont retires (`commits_retires`) et les chemins
    prives sont filtres (`fichiers_retires`). Liste illisible ou invalide = refus fail-closed.
    """
    n = max(1, min(20, int(n or 10)))
    if branche == "publie":
        cible, libelle = "origin/alpha", "origin/alpha (publie)"
    else:
        cible, libelle = "alpha", "alpha (local)"
    sujets, motif = _sujets_ou_refus()
    if sujets is None:
        return {"ok": False, "etat": "ILLISIBLE", "motif": motif}
    try:
        p_sha = _git_pair(["rev-parse", cible])
        p_log = _git_pair(["log", cible, "-n", str(n), "--format=%H%x00%s"])
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"ok": False, "etat": "ILLISIBLE", "motif": type(e).__name__}
    if p_sha.returncode != 0:
        return {"ok": False, "etat": "ILLISIBLE", "motif": "git rc=%d" % p_sha.returncode}
    if p_log.returncode != 0:
        return {"ok": False, "etat": "ILLISIBLE", "motif": "git rc=%d" % p_log.returncode}
    sha_lu = p_sha.stdout.strip()
    commits, commits_retires, fichiers_retires = [], 0, 0
    try:
        for ligne in p_log.stdout.splitlines():
            if "\x00" not in ligne:
                continue
            sha, sujet = ligne.split("\x00", 1)
            if _sujet_commit_prive(sujets, sujet):
                commits_retires += 1
                continue
            p_anc = _git_pair(["merge-base", "--is-ancestor", sha, "origin/alpha"])
            statut = "publie" if p_anc.returncode == 0 else "local"
            p_parents = _git_pair(["show", "-s", "--format=%P", sha])
            parents = p_parents.stdout.strip().split() if p_parents.returncode == 0 else []
            p_note = _git_pair(["notes", "--ref=laforge-agent", "show", sha])
            note_brute = p_note.stdout.strip() if p_note.returncode == 0 and p_note.stdout.strip() else ""
            if note_brute:
                # GRC-004 : la session (|session=...) reste LOCALE, jamais servie a un pair externe.
                provenance = note_brute.split("|session=")[0]
            elif len(parents) > 1:
                sha2 = parents[1]
                p_note2 = _git_pair(["notes", "--ref=laforge-agent", "show", sha2])
                note2 = p_note2.stdout.strip() if p_note2.returncode == 0 and p_note2.stdout.strip() else "ILLISIBLE"
                provenance = f"MERGE de {sha2[:7]} : {note2.split('|session=')[0]}"
            else:
                provenance = "ILLISIBLE"
            if len(parents) > 1:
                p_files = _git_pair(["diff", "--name-only", f"{sha}^1", sha])
            else:
                p_files = _git_pair(["log", "-1", "--name-only", "--format=", sha])
            fichiers = []
            if p_files.returncode == 0:
                for f in p_files.stdout.splitlines():
                    f = f.strip()
                    if not f:
                        continue
                    if _chemin_prive(sujets, f):
                        fichiers_retires += 1
                    else:
                        fichiers.append(f)
            commits.append({
                "sha": sha,
                "sujet": sujet,
                "statut": statut,
                "provenance": provenance,
                # La note BRUTE telle qu'ecrite au commit, jamais la provenance deduite (relecture 18/11).
                "provenance_note": note_brute or "ILLISIBLE",
                "fichiers": fichiers,
            })
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"ok": False, "etat": "ILLISIBLE", "motif": type(e).__name__}
    except (re.error, TypeError, ValueError):
        return {"ok": False, "etat": "ILLISIBLE", "motif": "sujets prives invalides : refus (fail-closed)"}
    return {
        "ok": True,
        "sha_lu": sha_lu,
        "branche": libelle,
        "commits": commits,
        "commits_retires": commits_retires,
        "fichiers_retires": fichiers_retires,
    }


# Regle de depot JOINTE a chaque capsule (owner 2026-10-06, apres le passage public de Nokido-labs/nokido) :
# les capsules ne nommaient pas de depot, et claude.ai poussait ses branches `claude/*` -- commits signes
# Claude, un trailer Co-Authored-By malgre la consigne -- sur le depot de DISTRIBUTION, devenu public.
# La consigne voyage desormais avec CHAQUE capsule, quelle que soit la mission ; et le ruleset
# « aucune autre branche » du depot public refuse de toute facon une branche poussee par l'app.
REGLE_DE_DEPOT = {
    "depot_de_travail": "Nokido-labs/nokido-private",
    "interdit": "Nokido-labs/nokido (public, distribution) : aucune branche, aucun push ; seule la "
                "promotion de l'owner y ecrit",
    "commits": "aucun trailer Co-Authored-By, d'aucun auteur ; un commit qui en porte est refuse a la relecture",
}


def lire_derniere_capsule() -> dict:
    try:
        fichiers = sorted(dossier_capsules().glob("*.capsule.json"),
                          key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError as e:
        return {"ok": False, "etat": "ILLISIBLE", "motif": type(e).__name__}
    if not fichiers:
        return {"ok": True, "capsule": None, "note": "aucune capsule publiee pour les pairs"}
    try:
        capsule = json.loads(fichiers[0].read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "etat": "ILLISIBLE", "motif": type(e).__name__}
    return {"ok": True, "capsule": capsule, "fichier": fichiers[0].name, "regle_de_depot": REGLE_DE_DEPOT}


MOTIF_PAIR_HORS_POLITIQUE = "pair hors politique : ring inconnu, acces refuse (config/pairs_rings.json)"
MOTIF_OUTIL_HORS_LISTE = "outil hors liste blanche de ce pair : acces refuse (config/pairs_rings.json)"


def _nom_du_client(client: str) -> str | None:
    """client_name de CET identifiant OAuth au registre, sinon None (fail-closed).

    Registre absent, illisible, client inconnu ou sans nom : None. Le nom est la cle de
    config/pairs_rings.json (claude.ai s'inscrit sous un nouvel identifiant a chaque
    autorisation, mais toujours sous le meme nom).
    """
    if not _client_valide(client):
        return None
    chemin = (os.environ.get("NOKIDO_BRIDGE_OAUTH_CLIENTS") or "").strip()
    if not chemin:
        return None
    try:
        inscrits = json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(inscrits, list):
        return None
    for c in inscrits:
        if isinstance(c, dict) and c.get("client_id") == client:
            nom = str(c.get("client_name") or "").strip()
            return nom or None
    return None


def _politique_rings() -> dict | None:
    """config/pairs_rings.json lu en dict, sinon None -- illisible = ferme, et le DIRE."""
    try:
        politique = json.loads(Path(chemin_politique_rings()).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        _LOG.warning("[pair] politique des rings ILLISIBLE (%s) : tout reste ferme", type(e).__name__)
        return None
    if not isinstance(politique, dict):
        _LOG.warning("[pair] politique des rings MAL FORMEE (pas un objet) : tout reste ferme")
        return None
    return politique


def _paire_listee(politique: dict | None, nom: str) -> bool:
    """Ce NOM figure-t-il dans la section `pairs` ? Egalite stricte, insensible a la casse.

    Jamais une sous-chaine : « ClaudeX » ne correspond pas a « claude ».
    """
    if not isinstance(politique, dict):
        return False
    pairs = politique.get("pairs")
    if not isinstance(pairs, dict):
        return False
    cible = nom.casefold()
    return any(isinstance(cle, str) and cible == cle.casefold() for cle in pairs)


def _ring_du_pair(client: str) -> int | None:
    """Ring du PAIR dans la politique versionnee (config/pairs_rings.json), sinon None.

    Decision owner 17/10 : les pairs cloud (claude.ai, ChatGPT web) sont ring 2 -- la source
    est la politique, plus le registre OAuth (qui ne porte aucun ring). Cle = client_name,
    compare a l'egalite INSensible a la casse (jamais une sous-chaine). Politique absente ou
    illisible, client sans nom, nom absent de `pairs`, valeur non entiere : None (ferme,
    fail-closed) et le refus est DIT dans le journal.
    """
    if not _client_valide(client):
        return None
    nom = _nom_du_client(client)
    if not nom:
        _LOG.warning("[pair] ring INCONNU : client '%s' sans nom lisible au registre OAuth", client)
        return None
    politique = _politique_rings()
    if politique is None:
        return None          # deja DIT par _politique_rings()
    pairs = politique.get("pairs")
    if not isinstance(pairs, dict):
        _LOG.warning("[pair] politique des rings sans section 'pairs' : '%s' reste ferme", nom)
        return None
    cible = nom.casefold()
    for cle, ring in pairs.items():
        if isinstance(cle, str) and cible == cle.casefold():
            if isinstance(ring, int) and not isinstance(ring, bool):
                return ring
            _LOG.warning("[pair] ring NON ENTIER pour '%s' : ferme", nom)
            return None
    _LOG.warning("[pair] '%s' absent de config/pairs_rings.json : ferme (ring INCONNU)", nom)
    return None


def _outils_permis(client: str):
    """Liste blanche d'outils du PAIR (config/pairs_rings.json, cle `outils_par_pair`).

    Rend None si le pair n'a PAS de liste (comportement historique : claude.ai, ChatGPT) ;
    sinon un frozenset (vide = tout refuse). ECHEC FERME : politique illisible, section ou
    liste mal formee, nom illisible -> frozenset() (aucun outil), jamais None.
    """
    nom = _nom_du_client(client) if _client_valide(client) else None
    politique = _politique_rings()
    if not nom or politique is None:
        return frozenset()
    if "outils_par_pair" not in politique:
        return None
    section = politique["outils_par_pair"]
    if not isinstance(section, dict):
        _LOG.warning("[pair] outils_par_pair MAL FORME : tout refuse")
        return frozenset()
    cible = nom.casefold()
    trouves = [v for k, v in section.items() if isinstance(k, str) and k.casefold() == cible]
    if not trouves:
        return None
    liste = trouves[0]
    if not isinstance(liste, list) or not all(isinstance(o, str) for o in liste):
        _LOG.warning("[pair] liste d'outils MAL FORMEE pour '%s' : tout refuse", nom)
        return frozenset()
    return frozenset(liste)


def _outil_autorise(client: str, outil: str) -> bool:
    permis = _outils_permis(client)
    return permis is None or outil in permis


def _filtrer_liste_outils(serveur, module_oauth) -> None:
    """tools/list : un pair a liste blanche ne voit QUE ses outils (le refus a l'appel reste le verrou)."""
    from mcp import types

    gestionnaires = serveur._mcp_server.request_handlers
    d_origine = gestionnaires.get(types.ListToolsRequest)
    if d_origine is None:
        return

    async def filtre(req):
        rep = await d_origine(req)
        client = client_courant(module_oauth)
        permis = _outils_permis(client) if client else None
        if permis is not None:
            rep.root.tools = [t for t in rep.root.tools if t.name in permis]
        # 18/11 : ChatGPT ne voyait pas carte_organes/chercher_code -- savoir s'il RELIT la liste, et combien il en
        # recoit, etait ILLISIBLE (aucune trace de tools/list). Gabarit C6 inchange : le compte va dans `outil`.
        if client:
            _ecrire_acces(client, "tools/list:%d" % len(rep.root.tools), "allow", 200)
        return rep
    gestionnaires[types.ListToolsRequest] = filtre


def _decouper_en_pages(texte: str, max_sortie: int = MAX_SORTIE) -> list[str]:
    """Decoupe un texte pour que chaque page, enveloppee dans sa reponse JSON, passe sous max_sortie."""
    if not texte:
        return [""]
    pages = []
    debut = 0
    n = len(texte)
    while debut < n:
        fin = min(n, debut + 4000)
        while fin > debut:
            morceau = texte[debut:fin]
            charge_test = {
                "ok": True,
                "page": len(pages),
                "pages": 9999,
                "sha256": "0" * 64,
                "contenu": morceau,
            }
            if len(json.dumps(charge_test, ensure_ascii=False)) <= max_sortie:
                break
            fin -= 200
        if fin <= debut:
            fin = debut + 1
        pages.append(texte[debut:fin])
        debut = fin
    return pages


def lire_annexe(client: str, pointeur: str, page: int = 0) -> dict:
    """Lit une annexe de capsule confirmee par pointeur 'annexe:<capsule>/<nom>', page par page.

    Fail-closed partout : pointeur confine, ring du pair verifie face a ring_annexes de la
    capsule, et un pair de config/pairs_rings.json ne lit que les capsules de relecture
    (usage_annexes = "relecture").
    """
    if not isinstance(pointeur, str) or not pointeur.startswith("annexe:"):
        return {"ok": False, "erreur": "format de pointeur invalide (doit commencer par 'annexe:')"}
    corps = pointeur[len("annexe:"):]
    if "/" not in corps or "\\" in corps:
        return {"ok": False, "erreur": "format de pointeur invalide (attendu: annexe:<capsule>/<nom>)"}
    parties = corps.split("/")
    if len(parties) != 2:
        return {"ok": False, "erreur": "format de pointeur invalide (un seul separateur autorise)"}
    capsule, nom = parties
    motif = re.compile(r"^[A-Za-z0-9_.-]+$")
    if not motif.fullmatch(capsule) or not motif.fullmatch(nom):
        return {"ok": False, "erreur": "caracteres invalides dans le pointeur"}
    if ".." in capsule or ".." in nom or capsule in (".", "..") or nom in (".", ".."):
        return {"ok": False, "erreur": "pointeur invalide (traversee .. interdite)"}

    dossier_base = dossier_capsules().resolve()
    fichier_capsule = (dossier_base / f"{capsule}.capsule.json").resolve()
    dossier_annexes = (dossier_base / capsule / "annexes").resolve()
    fichier_annexe = (dossier_annexes / nom).resolve()

    try:
        fichier_capsule.relative_to(dossier_base)
        dossier_annexes.relative_to(dossier_base)
        fichier_annexe.relative_to(dossier_annexes)
    except ValueError:
        return {"ok": False, "erreur": "chemin hors du dossier des capsules"}

    if not fichier_capsule.is_file():
        return {"ok": False, "erreur": "capsule introuvable"}
    if not fichier_annexe.is_file():
        return {"ok": False, "erreur": "annexe introuvable"}

    try:
        meta = json.loads(fichier_capsule.read_text(encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "erreur": "capsule illisible (%s)" % type(e).__name__}

    ring_annexes = meta.get("ring_annexes")
    if ring_annexes is None or not isinstance(ring_annexes, int):
        return {"ok": False, "erreur": "ring_annexes absent de la capsule"}

    ring_pair = _ring_du_pair(client)
    if ring_pair is None:
        return {"ok": False, "erreur": "ring INCONNU : client non autorise"}
    if ring_pair > ring_annexes:
        return {"ok": False, "erreur": "ring insuffisant (pair %d > requis %d)" % (ring_pair, ring_annexes)}

    # Decision owner 17/10 : « ring 2, et seulement pour les annexes de relecture ». Le ring
    # d'un pair de la politique n'ouvre QUE les capsules qui declarerent usage_annexes
    # = "relecture" ; tout le reste (absent, "mission", casse, ...) reste FERME, refus DIT.
    if _paire_listee(_politique_rings(), _nom_du_client(client) or ""):
        if meta.get("usage_annexes") != "relecture":
            return {"ok": False,
                    "erreur": "annexes fermees : seules les capsules de relecture s'ouvrent aux "
                              "pairs (il faut usage_annexes='relecture'), ici usage_annexes=%s"
                              % json.dumps(meta.get("usage_annexes"))}

    try:
        contenu_total = fichier_annexe.read_text(encoding="utf-8")
    except Exception as e:
        return {"ok": False, "erreur": "annexe illisible (%s)" % type(e).__name__}

    sha256_total = hashlib.sha256(contenu_total.encode("utf-8")).hexdigest()
    pages = _decouper_en_pages(contenu_total)
    total_pages = len(pages)

    try:
        p = int(page)
    except (TypeError, ValueError):
        return {"ok": False, "erreur": "page invalide (doit etre un entier)", "pages": total_pages}

    if p < 0 or p >= total_pages:
        return {"ok": False, "erreur": "page hors borne (%d hors de [0, %d])" % (p, total_pages - 1),
                "page": p, "pages": total_pages}

    return {
        "ok": True,
        "page": p,
        "pages": total_pages,
        "sha256": sha256_total,
        "contenu": pages[p],
    }


_lire_annexe_impl = lire_annexe


# ---------------------------------------------------------------------------------------------------------------
# Lecture du VIVANT (owner 17/10 : « tout »). Mesure : la relecture claude.ai des clotures R7/R8 avait ete faite sur le
# dist PUBLIC 0.20.12 et 12 objections ont du etre contre-verifiees sur alpha. Portee : tout fichier SUIVI d'alpha,
# hors exclusions ; ring <= 2 ; pages ; lecture git seule, aucune ecriture ; sortie redigee par `rediger`.
# ---------------------------------------------------------------------------------------------------------------
RING_MAX_VIVANT = 2
TAILLE_MAX_VIVANT = 1_000_000
_CHEMIN_VIVANT = re.compile(r"[\w.\- /]+")
# Exclus MEME suivis : coffre, .env, secrets, cles, RAG, configuration des clients (MCP, settings).
_EXCLUS_VIVANT = (
    re.compile(r"(^|/)[^/]*\.env(\.[^/]*)?$", re.I),                     # .env, Nokido.env, .env.local
    re.compile(r"\.(pem|key|p12|pfx|crt|cer|der|jks|keystore|kdbx|gpg|asc|ppk)$", re.I),
    re.compile(r"(^|/)(id_rsa|id_dsa|id_ecdsa|id_ed25519)[^/]*$", re.I),
    re.compile(r"(^|/)\.mcp\.json", re.I),
    re.compile(r"(^|/)\.claude(/|$)", re.I),
    re.compile(r"(^|/)settings(\.local)?\.json$", re.I),
    re.compile(r"(^|/)RAG(/|$)", re.I),
)
# Un nom de secret exclut tout fichier de DONNEES ; le code (.py) reste lisible, redige comme toute sortie.
_EXCLUS_DONNEES_VIVANT = re.compile(r"secret|coffre|vault|credential|passw", re.I)


def _refus_chemin_vivant(chemin) -> str | None:
    """Motif du refus, ou None si le chemin est confine au depot. Verifie AVANT toute lecture git."""
    if not isinstance(chemin, str) or not chemin.strip():
        return "chemin vide"
    if "\\" in chemin or "\x00" in chemin or chemin.startswith("/") or re.match(r"^[A-Za-z]:", chemin):
        return "chemin absolu ou separateur invalide (attendu : chemin relatif au depot, separateur /)"
    if any(p in ("", ".", "..") for p in chemin.split("/")):
        return "chemin invalide (traversee ou segment vide interdits)"
    if not _CHEMIN_VIVANT.fullmatch(chemin):
        return "caracteres invalides dans le chemin"
    if any(m.search(chemin) for m in _EXCLUS_VIVANT) or (
            not chemin.endswith(".py") and _EXCLUS_DONNEES_VIVANT.search(chemin)):
        return "chemin exclu de la lecture du vivant (coffre, .env, secrets, cles, RAG, configuration client)"
    return None


_LISTE_SUJETS_PRIVES = "config/sujets_prives.txt"


def _sujets() -> dict:
    """Primitive des sujets d'exposition (forge_git_egress.sujets_exposition).

    On privilegie un module deja importe (pour respecter les monkeypatchs des tests, qui patchent
    l'attribut `sujets_exposition` du module importe), puis l'import canonique.
    """
    for _modname in ("nokido_agent.app.forge_git_egress", "app.forge_git_egress"):
        _mod = sys.modules.get(_modname)
        if _mod is not None and callable(getattr(_mod, "sujets_exposition", None)):
            return _mod.sujets_exposition()
    from nokido_agent.app.forge_git_egress import sujets_exposition
    return sujets_exposition()


def _chemin_sujets_ouverts() -> Path:
    """Chemin du fichier declarant les ouvertures temporaires de sujets prives aux pairs."""
    return Path(__file__).resolve().parents[1] / "config" / "sujets_ouverts_pairs.json"


def _ouverture_couvre_chemin(entree: dict, chemin: str | None) -> bool:
    """Vrai si l'entree s'applique a ce chemin. 24/11 (choix owner) : une entree qui porte `fichiers` n'ouvre ses
    tags QUE pour ces chemins (un tag ouvre trop large : 15 bancs, 46 NR). `fichiers` non-liste, liste vide ou
    chemin inconnu -> False (fail-closed). Sans `fichiers` : entree globale (retrocompatible)."""
    if "fichiers" not in entree:
        return True
    fichiers = entree.get("fichiers")
    if not isinstance(fichiers, list) or not fichiers or not chemin:
        return False
    from fnmatch import fnmatch
    bas = str(chemin).replace("\\", "/").strip().casefold()
    return any(isinstance(f, str) and f.strip() and fnmatch(bas, f.replace("\\", "/").strip().casefold())
               for f in fichiers)


def _entrees_ouvertes_pour_pair(pair_nom: str | None, chemin: str | None = None) -> set[str]:
    """Retourne l'ensemble des entrees ('mot #n', 'chemin #n') ouvertes en lecture pour ce pair, sinon vide.

    Fail-closed : fichier absent, illisible, JSON invalide, mode != 'lecture', ou date depassee -> ensemble vide.
    `chemin` : une entree portant `fichiers` ne compte que si elle couvre ce chemin (_ouverture_couvre_chemin).
    """
    if not pair_nom:
        return set()
    cible = pair_nom.strip().casefold()
    if not cible:
        return set()
    try:
        brut = json.loads(_chemin_sujets_ouverts().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    except (OSError, ValueError) as e:
        _LOG.warning("[pair] ouvertures de sujets illisibles (%s) : aucune ouverture (fail-closed)", type(e).__name__)
        return set()
    if not isinstance(brut, dict):
        return set()
    ouvertures = brut.get("ouvertures")
    if not isinstance(ouvertures, list):
        return set()
    autorisees: set[str] = set()
    for entree in ouvertures:
        if not isinstance(entree, dict):
            continue
        if str(entree.get("pair") or "").strip().casefold() != cible:
            continue
        if str(entree.get("mode") or "").strip().casefold() != "lecture":
            continue
        jusqu_a_brut = entree.get("jusqu_a") or entree.get("jusqua")
        if not jusqu_a_brut:
            continue
        try:
            limite = datetime.datetime.fromisoformat(str(jusqu_a_brut))
        except (TypeError, ValueError):
            _LOG.warning("[pair] ouverture ignoree pour %s : echeance illisible (fail-closed)", cible)
            continue
        maintenant = datetime.datetime.now(limite.tzinfo) if limite.tzinfo is not None else datetime.datetime.now()
        if maintenant > limite:
            continue
        if not _ouverture_couvre_chemin(entree, chemin):
            continue
        items = entree.get("entrees")
        if isinstance(items, list):
            for item in items:
                if isinstance(item, str) and item.strip():
                    autorisees.add(item.strip().casefold())
    return autorisees


def _journaliser_lecture_ouverte(pair_nom: str, outil: str, chemin: str, entree: str, suivi: bool | None = None) -> None:
    """Journalise une lecture autorisee d'un sujet prive ouvert dans sandbox/logs/pair_sujets_ouverts.jsonl."""
    try:
        journal = dossier_sandbox() / "logs" / "pair_sujets_ouverts.jsonl"
        journal.parent.mkdir(parents=True, exist_ok=True)
        ligne = {
            "ts": datetime.datetime.now().isoformat(timespec="seconds"),
            "pair": pair_nom,
            "outil": outil,
            "chemin": str(chemin)[:300],
            "entree": entree,
        }
        if suivi is not None:
            ligne["suivi"] = bool(suivi)
        with open(journal, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001
        _LOG.warning("[pair] journal des sujets ouverts non ecrit", exc_info=True)


def _refus_sujet_prive(chemin: str, texte: str, client: str | None = None, outil: str = "lire_vivant") -> str | None:
    """Motif du refus si le fichier touche un sujet prive, sinon None. 18/11 : config/sujets_prives.txt est SUIVI et
    _refus_chemin_vivant ne l'excluait pas -> le ring 2 pouvait lire la liste elle-meme. Fail-closed : liste
    illisible ou invalide = refus. Le motif NOMME le declencheur (« mot #1 »), jamais la valeur privee.
    24/11 : une ouverture valide dans config/sujets_ouverts_pairs.json autorise la lecture pour le pair designe."""
    if chemin.casefold() == _LISTE_SUJETS_PRIVES:
        return "chemin exclu de la lecture du vivant (liste des sujets prives)"
    try:
        from fnmatch import fnmatch
        sp = _sujets()
        if sp.get("erreurs"):
            return "sujets prives invalides : lecture refusee (fail-closed)"
        pair_nom = _nom_du_client(client) if client else None
        ouvertes = _entrees_ouvertes_pour_pair(pair_nom, chemin)
        declencheurs: list[str] = []
        bas = chemin.casefold()
        for i, g in enumerate(sp.get("chemins") or [], 1):
            if fnmatch(bas, str(g).replace("\\", "/").casefold()):
                tag = "chemin #%d" % i
                if tag not in ouvertes:
                    return "chemin exclu : sujet prive (%s)" % tag
                declencheurs.append(tag)
        for i, mot in enumerate(sp.get("mots") or [], 1):
            if re.search(mot, chemin, re.I) or re.search(mot, texte, re.I):
                tag = "mot #%d" % i
                if tag not in ouvertes:
                    return "contenu exclu : sujet prive (%s)" % tag
                declencheurs.append(tag)
        if declencheurs and pair_nom:
            for tag in declencheurs:
                _journaliser_lecture_ouverte(pair_nom, outil, chemin, tag)
    except Exception as e:  # noqa: BLE001 - liste illisible : rien ne sort
        return "sujets prives illisibles (%s) : lecture refusee (fail-closed)" % type(e).__name__
    return None


def _contenu_suivi(chemin: str):
    """(sha COURT d'alpha, texte) du fichier SUIVI sur alpha ; None s'il n'y est pas suivi ou si git est illisible.
    Sha court : un sha de 40 hex serait redige par _EN_PLUS_DU_PARE_FEU."""
    base = ["git", "-c", "safe.directory=*", "-C", str(ROOT)]
    try:
        sha = subprocess.run(base + ["rev-parse", "--short=12", "alpha"], capture_output=True, text=True,
                             errors="replace", timeout=15)
        genre = subprocess.run(base + ["cat-file", "-t", "alpha:" + chemin], capture_output=True, text=True,
                               errors="replace", timeout=15)
        if sha.returncode != 0 or genre.returncode != 0 or genre.stdout.strip() != "blob":
            return None
        brut = subprocess.run(base + ["show", "alpha:" + chemin], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if brut.returncode != 0:
        return None
    return sha.stdout.strip(), brut.stdout.decode("utf-8", "replace")


def _fichier_nomme_explicitement(pair_nom: str | None, chemin: str | None) -> bool:
    """Le chemin figure-t-il MOT POUR MOT (jamais par motif) dans les `fichiers` d'une ouverture VALIDE de ce pair ?

    30/11 (owner, NR test_pair_fichier_nomme_hors_arbre_nr) : une soumission take-home nettoyée de tout marqueur prive
    ne declenche aucun sujet ; l'owner l'a nommee explicitement, c'est l'autorisation. Meme fail-closed que
    `_entrees_ouvertes_pour_pair` : config illisible, autre pair, mode != lecture, echeance absente ou passee -> False."""
    if not pair_nom or not chemin:
        return False
    cible_pair = pair_nom.strip().casefold()
    cible = str(chemin).replace("\\", "/").strip().casefold()
    try:
        brut = json.loads(_chemin_sujets_ouverts().read_text(encoding="utf-8"))
    except (OSError, ValueError):  # muet-ok : config illisible = aucune autorisation (fail-closed), dite par le refus
        return False
    ouvertures = brut.get("ouvertures") if isinstance(brut, dict) else None
    for e in ouvertures if isinstance(ouvertures, list) else []:
        if not isinstance(e, dict) or str(e.get("pair") or "").strip().casefold() != cible_pair:
            continue
        if str(e.get("mode") or "").strip().casefold() != "lecture":
            continue
        try:
            limite = datetime.datetime.fromisoformat(str(e.get("jusqu_a") or e.get("jusqua") or ""))
        except (TypeError, ValueError):
            _LOG.warning("[pair] fichier nomme ignore pour %s : echeance illisible (fail-closed)", cible_pair)
            continue
        maintenant = datetime.datetime.now(limite.tzinfo) if limite.tzinfo is not None else datetime.datetime.now()
        if maintenant > limite:
            continue
        fichiers = e.get("fichiers")
        if not isinstance(fichiers, list):
            continue
        noms = {str(f).replace("\\", "/").strip().casefold() for f in fichiers
                if isinstance(f, str) and f.strip() and not any(c in f for c in "*?[")}
        if cible in noms:
            return True
    return False


def _contenu_hors_arbre(client: str, chemin: str) -> tuple[str, str] | dict:
    """Lit un fichier NON SUIVI sur disque pour le pair chatgpt seul, si une entree ouverte le couvre.

    Garde-fous : realpath confine au depot et correspondant encore a l'entree ouverte, scan secrets avant de servir,
    taille <= 256 Ko, binaire refuse, sujets_prives.txt exclu, journalise avec suivi=False.
    """
    pair_nom = _nom_du_client(client) if client else None
    if not pair_nom or pair_nom.strip().casefold() != "chatgpt":
        return {"ok": False, "erreur": "fichier non suivi sur alpha (ou git illisible) : %s" % chemin}
    ouvertes = _entrees_ouvertes_pour_pair(pair_nom, chemin)
    if not ouvertes:
        return {"ok": False, "erreur": "fichier non suivi sur alpha (ou git illisible) : %s" % chemin}
    if chemin.casefold() == _LISTE_SUJETS_PRIVES:
        return {"ok": False, "erreur": "chemin exclu de la lecture du vivant (liste des sujets prives)"}

    root_real = os.path.realpath(str(ROOT))
    cible_real = os.path.realpath(str(ROOT / chemin))
    if cible_real != root_real and not cible_real.startswith(root_real + os.sep):
        return {"ok": False, "erreur": "chemin hors depot apres resolution du lien"}
    chemin_reel = os.path.relpath(cible_real, root_real).replace("\\", "/")
    if chemin_reel.casefold() == _LISTE_SUJETS_PRIVES:
        return {"ok": False, "erreur": "chemin exclu de la lecture du vivant (liste des sujets prives)"}
    if not os.path.isfile(cible_real):
        return {"ok": False, "erreur": "fichier non suivi introuvable : %s" % chemin}

    if os.path.getsize(cible_real) > 256 * 1024:
        return {"ok": False, "erreur": "fichier trop gros hors arbre (> 256 Ko)"}

    import mimetypes
    mime, _enc = mimetypes.guess_type(cible_real)
    if mime and mime.startswith("application/"):
        return {"ok": False, "erreur": "fichier binaire refuse hors arbre (%s)" % mime}

    try:
        brut = Path(cible_real).read_bytes()
    except OSError as e:
        return {"ok": False, "erreur": "lecture hors arbre impossible (%s)" % type(e).__name__}
    if b"\x00" in brut:
        return {"ok": False, "erreur": "fichier binaire refuse hors arbre"}
    texte = brut.decode("utf-8", "replace")

    try:
        from nokido_agent.app.forge_semantic_firewall import redact_tool_output
        texte_redige, _info = redact_tool_output(texte, "pair:lire_vivant")
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "erreur": "scan de secrets indisponible (%s) : lecture refusee" % type(e).__name__}
    if texte_redige != texte:
        return {"ok": False, "erreur": "secret detecte : lecture refusee"}

    from fnmatch import fnmatch
    sp = _sujets()
    if sp.get("erreurs"):
        return {"ok": False, "erreur": "sujets prives invalides : lecture refusee (fail-closed)"}
    declencheurs: list[str] = []
    bas_reel = chemin_reel.casefold()
    for i, g in enumerate(sp.get("chemins") or [], 1):
        if fnmatch(bas_reel, str(g).replace("\\", "/").casefold()):
            tag = "chemin #%d" % i
            if tag not in ouvertes:
                return {"ok": False, "erreur": "chemin exclu : sujet prive (%s)" % tag}
            declencheurs.append(tag)
    for i, mot in enumerate(sp.get("mots") or [], 1):
        if re.search(mot, chemin_reel, re.I) or re.search(mot, texte, re.I):
            tag = "mot #%d" % i
            if tag not in ouvertes:
                return {"ok": False, "erreur": "contenu exclu : sujet prive (%s)" % tag}
            declencheurs.append(tag)
    if not declencheurs:
        if not _fichier_nomme_explicitement(pair_nom, chemin_reel):
            return {"ok": False, "erreur": "fichier non suivi hors entrees ouvertes : lecture refusee"}
        declencheurs.append("fichier nomme par l'owner")

    for tag in declencheurs:
        _journaliser_lecture_ouverte(pair_nom, "lire_vivant", chemin_reel, tag, suivi=False)
    return hashlib.sha256(brut).hexdigest()[:12], texte


def lire_vivant(client: str, chemin: str, page: int = 0) -> dict:
    """Lit un fichier SUIVI d'alpha, page par page, pour un pair de ring <= 2. Fail-closed : ring inconnu, chemin
    hors depot ou exclu, fichier non suivi, page hors borne -> refus DIT. Lecture seule."""
    ring_pair = _ring_du_pair(client)
    if ring_pair is None:
        return {"ok": False, "erreur": "ring INCONNU : client non autorise"}
    if ring_pair > RING_MAX_VIVANT:
        return {"ok": False, "erreur": "ring insuffisant (pair %d > requis %d)" % (ring_pair, RING_MAX_VIVANT)}
    motif = _refus_chemin_vivant(chemin)
    if motif:
        return {"ok": False, "erreur": motif}
    res = _contenu_suivi(chemin)
    if res is None:
        hors = _contenu_hors_arbre(client, chemin)
        if isinstance(hors, dict):
            return hors
        sha, texte = hors
    else:
        sha, texte = res
        motif = _refus_sujet_prive(chemin, texte, client=client, outil="lire_vivant")
        if motif:
            return {"ok": False, "erreur": motif}
    if len(texte) > TAILLE_MAX_VIVANT:
        return {"ok": False, "erreur": "fichier trop gros pour la lecture paginee (%d > %d caracteres)"
                                       % (len(texte), TAILLE_MAX_VIVANT)}
    pages = _decouper_en_pages(texte, MAX_SORTIE - len(chemin) - 64)
    try:
        p = int(page)
    except (TypeError, ValueError):
        return {"ok": False, "erreur": "page invalide (doit etre un entier)", "pages": len(pages)}
    if p < 0 or p >= len(pages):
        return {"ok": False, "erreur": "page hors borne (%d hors de [0, %d])" % (p, len(pages) - 1),
                "page": p, "pages": len(pages)}
    return {"ok": True, "chemin": chemin, "sha": sha, "page": p, "pages": len(pages), "contenu": pages[p]}


_lire_vivant_impl = lire_vivant

# DECOUVERTE (owner 18/11, « pourquoi ChatGPT en ring 2 n'a pas vu tout cela ? ») : le pair LISAIT deja le code
# (lire_vivant) sans savoir OU chercher ; recherche_rag n'expose que les sources web. Carte module -> organe (census
# d'alpha) + recherche litterale dans le code d'alpha. Memes gardes que lire_vivant, plus les sujets prives, fail-closed.
CARTE_CENSUS = "sandbox/workspace/organ_map_full.json"
CARTE_PAR_PAGE = 60
CODE_GLOBS = ("*.py", "*.md", "*.ts")
CODE_MAX = 20


def _refus_ring_vivant(client) -> str | None:
    ring_pair = _ring_du_pair(client)
    if ring_pair is None:
        return "ring INCONNU : client non autorise"
    if ring_pair > RING_MAX_VIVANT:
        return "ring insuffisant (pair %d > requis %d)" % (ring_pair, RING_MAX_VIVANT)
    return None


def _sujets_ou_refus():
    """(sujets, None) ou (None, motif) : liste illisible ou invalide = refus (fail-closed)."""
    try:
        sp = _sujets()
    except Exception as e:  # noqa: BLE001
        return None, "sujets prives illisibles (%s) : refus (fail-closed)" % type(e).__name__
    if not isinstance(sp, dict):
        return None, "sujets prives invalides : refus (fail-closed)"
    if sp.get("erreurs"):
        return None, "sujets prives invalides : refus (fail-closed)"
    return sp, None


def _nom_prive(nom: str, sp: dict) -> bool:
    """Le chemin ou nom de module touche-t-il un sujet prive (glob de chemin, ou son nom de fichier ; mot) ?"""
    from fnmatch import fnmatch
    bas = nom.replace("\\", "/").casefold()
    feuille = bas.rsplit("/", 1)[-1]
    if feuille == _LISTE_SUJETS_PRIVES.rsplit("/", 1)[-1]:
        return True
    # Un nom de module nu (census) se teste sous ses dossiers reels. JAMAIS la feuille d'un glob de DOSSIER contre une
    # feuille (18/11, job_27de04bf9485 : « x/** » a pour feuille « ** » -> les 1 878 modules masques, 0 resultat reel).
    candidats = (bas,) if "/" in bas else (bas, "app/" + bas, "tools/" + bas)
    for g in sp.get("chemins") or []:
        g = str(g).replace("\\", "/").casefold()
        if any(fnmatch(c, g) for c in candidats) or ("/" not in g and fnmatch(feuille, g)):
            return True
    return any(re.search(m, nom, re.I) for m in sp.get("mots") or [])


def carte_organes(client: str, filtre: str = "", page: int = 0) -> dict:
    """Carte module -> organe du census d'alpha, filtree (sous-chaine du module OU de l'organe, sans casse), paginee."""
    motif = _refus_ring_vivant(client)
    if motif:
        return {"ok": False, "erreur": motif}
    sp, motif = _sujets_ou_refus()
    if motif:
        return {"ok": False, "erreur": motif}
    res = _contenu_suivi(CARTE_CENSUS)
    if res is None:
        return {"ok": False, "etat": "ILLISIBLE", "erreur": "census absent d'alpha"}
    sha, texte = res
    try:
        carte = json.loads(texte).get("module_organ") or {}
    except (ValueError, AttributeError):
        return {"ok": False, "etat": "ILLISIBLE", "erreur": "census illisible"}
    f = str(filtre or "").strip().casefold()
    lignes = sorted((m, o) for m, o in carte.items() if isinstance(m, str) and isinstance(o, str)
                    and (not f or f in m.casefold() or f in o.casefold()) and not _nom_prive(m, sp))
    pages = max(1, -(-len(lignes) // CARTE_PAR_PAGE))
    try:
        p = int(page)
    except (TypeError, ValueError):
        return {"ok": False, "erreur": "page invalide (doit etre un entier)", "pages": pages}
    if p < 0 or p >= pages:
        return {"ok": False, "erreur": "page hors borne (%d hors de [0, %d])" % (p, pages - 1), "pages": pages}
    sortie = {"ok": True, "sha": sha, "filtre": filtre or "", "modules": len(lignes), "page": p, "pages": pages,
              "carte": ["%s -> %s" % ml for ml in lignes[p * CARTE_PAR_PAGE:(p + 1) * CARTE_PAR_PAGE]],
              "suite": "lire_vivant('app/<module>' ou 'tools/<module>') ; chercher_code(requete) pour le situer"}
    if p == 0 and not f:
        compte: dict = {}
        for _m, o in lignes:
            compte[o] = compte.get(o, 0) + 1
        sortie["organes"] = dict(sorted(compte.items(), key=lambda kv: -kv[1]))
    return sortie


def _git_grep(requete: str):
    """Lignes `alpha:chemin:ligne:texte` du code SUIVI d'alpha (litteral, sans casse, 2 par fichier) ; None si illisible."""
    base = ["git", "-c", "safe.directory=*", "-C", str(ROOT)]
    try:
        r = subprocess.run(base + ["grep", "-n", "-I", "-F", "-i", "--max-count=2", "-e", requete, "alpha", "--",
                                   *CODE_GLOBS], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        _LOG.warning("[pair] chercher_code : git grep illisible (%s)", type(e).__name__)
        return None
    if r.returncode not in (0, 1):
        return None
    return r.stdout.decode("utf-8", "replace").splitlines()


def chercher_code(client: str, requete: str, limite: int = CODE_MAX) -> dict:
    """Recherche litterale dans le code et la doctrine d'alpha (*.py, *.md, *.ts) : chemin, ligne, extrait."""
    motif = _refus_ring_vivant(client)
    if motif:
        return {"ok": False, "erreur": motif}
    q = str(requete or "").strip()
    if not 3 <= len(q) <= 80:
        return {"ok": False, "erreur": "requete de 3 a 80 caracteres"}
    sp, motif = _sujets_ou_refus()
    if motif:
        return {"ok": False, "erreur": motif}
    if any(re.search(m, q, re.I) for m in sp.get("mots") or []):
        return {"ok": False, "erreur": "requete refusee : sujet prive"}
    lignes = _git_grep(q)
    if lignes is None:
        return {"ok": False, "etat": "ILLISIBLE", "erreur": "git grep illisible"}
    try:
        limite = max(1, min(CODE_MAX, int(limite or CODE_MAX)))
    except (TypeError, ValueError):
        return {"ok": False, "erreur": "limite invalide (doit etre un entier)"}
    res = []
    for brut in lignes:
        try:
            _ref, chemin, num, texte = brut.split(":", 3)
            num = int(num)
        except ValueError:  # muet-ok : ligne git grep non conforme (chemin a ':'), ignoree, jamais servie
            continue
        extrait = texte.strip()[:140]
        if _refus_chemin_vivant(chemin) or _nom_prive(chemin, sp) \
                or any(re.search(m, extrait, re.I) for m in sp.get("mots") or []):
            continue
        res.append({"chemin": chemin, "ligne": num, "extrait": extrait})
        if len(res) >= limite:
            break
    return {"ok": True, "requete": q, "resultats": res, "suite": "lire_vivant(chemin) pour le fichier entier"}


# ── Collaboration (quarantaine) ─────────────────────────────────────────────

def _nettoyer(texte) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(texte or ""))[:MAX_TEXTE]


def _client_valide(client) -> bool:
    return isinstance(client, str) and bool(re.fullmatch(r"[A-Za-z0-9_.:\-]{1,80}", client))


def deposer(client: str, methode: str, intent: str, objectif: str, texte: str,
            destinataire: str, extra: dict = None) -> dict:
    """Entre un depot de pair en QUARANTAINE. Rien n'agit avant l'approbation de l'owner."""
    if not _client_valide(client):
        return {"ok": False, "erreur": "client non identifie : depot refuse"}
    from nokido_agent.app.forge_harness_contract import EtapeContrat, verdict_etape

    de = "PAIR:" + client
    ident = "pair_" + secrets.token_hex(8)
    etape = EtapeContrat(objectif=_nettoyer(objectif)[:300], capacite="pair." + methode,
                         preconditions=["approbation owner (NEED_HUMAN_APPROVAL)"],
                         action={"intent": intent, "pointer_ref": "pair:" + ident},
                         effet_attendu="aucun avant approbation owner")
    charge = {"intent": intent, "pointer_ref": "pair:" + ident, "approbation": "NEED_HUMAN_APPROVAL",
              "destinataire": destinataire, "texte": _nettoyer(texte),
              "provenance": {"client": client, "recu_a": _maintenant(), "confiance": "EXTERNE_NON_VERIFIEE"},
              "etape": etape.to_dict(), "verdict": verdict_etape(etape)}
    charge.update(extra or {})
    # Une borne DIT combien (19/10 : le plan en 6 vagues de ChatGPT web coupe a MAX_TEXTE en silence, vague 5 perdue).
    recu = len(str(texte or ""))
    tronque = {"recu": recu, "garde": MAX_TEXTE} if recu > MAX_TEXTE else None
    if tronque:
        charge["tronque"] = tronque
    depuis = (datetime.datetime.now(datetime.timezone.utc)
              - datetime.timedelta(hours=1)).isoformat(timespec="seconds")
    try:
        con = sqlite3.connect(chemin_m2m(), timeout=10)
    except sqlite3.Error as e:
        return {"ok": False, "etat": "ILLISIBLE", "motif": type(e).__name__}
    try:
        n = con.execute("SELECT COUNT(*) FROM agent_messages WHERE from_agent=? AND created_at>=?",
                        (de, depuis)).fetchone()[0]
        if n >= DEBIT_PAR_HEURE:
            return {"ok": False, "erreur": "debit depasse (%d depots par heure)" % DEBIT_PAR_HEURE}
        try:  # 18/11 : phase cardiaque de l'emission (synchro entre surfaces), lue en direct, jamais inventee
            from nokido_agent.app.forge_m2m_protocol import estampiller_phase
            charge = estampiller_phase(charge)
        except Exception:  # noqa: BLE001
            pass  # muet-ok : l'estampille ne coute jamais le depot
        from nokido_agent.app import forge_m2m_protocol
        forge_m2m_protocol.ecrire_message(
            con, id=ident, from_agent=de, to_agent=BOITE_APPROBATION, correlation_id=ident,
            method="pair." + methode, payload=json.dumps(charge, ensure_ascii=False),
            status=STATUT_QUARANTAINE, created_at=_maintenant())
    except sqlite3.Error as e:
        return {"ok": False, "etat": "ECRITURE_REFUSEE", "motif": type(e).__name__}
    finally:
        con.close()
    _LOG.info("[pair] depot %s de %s en quarantaine (%s)%s", ident, de, methode,
              " -- TRONQUE %d -> %d" % (tronque["recu"], tronque["garde"]) if tronque else "")
    rep = {"ok": True, "id": ident, "statut": STATUT_QUARANTAINE,
           "note": "en quarantaine : rien n'agit avant l'approbation de l'owner"}
    if tronque:
        rep["tronque"] = tronque
        rep["note"] += (" ; TRONQUE : %d caracteres recus, %d gardes -- renvoie des pointeurs (cles bb exactes, "
                        "ordre = dependance) ou decoupe en depots 1/n citant le precedent"
                        % (tronque["recu"], tronque["garde"]))
    return rep


def deposer_fait(client: str, texte: str, domaine: str = "roadmap") -> dict:
    if domaine not in DOMAINES_SSOT:
        return {"ok": False, "erreur": "domaine hors liste blanche", "domaines": list(DOMAINES_SSOT)}
    return deposer(client, "proposer_fait", "FACT_PROPOSED", "proposition de fait SSoT (%s)" % domaine,
                   texte, "OWNER", {"domaine": domaine})


def deposer_message(client: str, intent: str, texte: str, destinataire: str) -> dict:
    if destinataire not in DESTINATAIRES:
        return {"ok": False, "erreur": "destinataire hors liste", "destinataires": list(DESTINATAIRES)}
    if intent not in INTENTS_MESSAGE_PAIR:
        return {"ok": False, "erreur": "intent non ouvert aux pairs", "intents": list(INTENTS_MESSAGE_PAIR)}
    from nokido_agent.app.forge_m2m_protocol import validate
    verdict = validate("notify", {"intent": intent, "pointer_ref": "pair:depot"})
    if str(verdict.get("code", "")).startswith("M2M_ERR"):
        return {"ok": False, "erreur": "message M2M refuse", "verdict": verdict}
    return deposer(client, "envoyer_message", intent, "message M2M vers %s" % destinataire, texte, destinataire)


def deposer_tache(client: str, objectif: str, destinataire: str = "CLAUDE", genre: str = "deliberer") -> dict:
    if genre not in GENRES_TACHE:
        return {"ok": False, "erreur": "genre de tache hors liste", "genres": list(GENRES_TACHE)}
    if destinataire not in DESTINATAIRES:
        return {"ok": False, "erreur": "destinataire hors liste", "destinataires": list(DESTINATAIRES)}
    return deposer(client, "soumettre_tache", "HANDOFF_NEXT", objectif, objectif, destinataire,
                   {"genre": genre})


def _depot_long():
    """Le module du depot long (fragments), meme dossier : charge a la demande."""
    tools = str(Path(__file__).resolve().parent)
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import forge_pair_depot_long
    return forge_pair_depot_long


def deposer_fragment(client, doc_id, rang, total, texte, sha256_fragment, sha256_document,
                     type_mime="text/markdown", nom="") -> dict:
    return _depot_long().deposer_fragment(client, doc_id, rang, total, texte, sha256_fragment, sha256_document,
                                          type_=type_mime, nom=nom or None, deposer=deposer)


def lire_document(client, pointeur, page=0) -> dict:
    return _depot_long().lire_document(client, pointeur, page)


def clients_du_meme_pair(client: str) -> list:
    """Tous les identifiants inscrits sous le MEME nom que `client`.

    Mesure 2026-09-29 : claude.ai s'inscrit comme un NOUVEAU client OAuth a chaque autorisation
    du connecteur (trois « Claude » au registre) ; une reponse de l'owner adressee a l'identifiant
    d'hier restait invisible a la session du jour -- « limite par conversation » (owner). Regrouper
    par nom est sur : aucun client n'obtient de jeton sans le consentement de l'owner (code
    d'appariement), donc seul un client qu'il a autorise peut lire. Registre illisible, ou client
    sans nom : le seul `client`, jamais davantage.
    """
    chemin = (os.environ.get("NOKIDO_BRIDGE_OAUTH_CLIENTS") or "").strip()
    if not chemin:
        return [client]
    try:
        inscrits = json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [client]
    noms = {str(c.get("client_id")): str(c.get("client_name") or "").strip()
            for c in (inscrits if isinstance(inscrits, list) else []) if isinstance(c, dict)}
    nom = noms.get(client)
    if not nom:
        return [client]
    return sorted({cid for cid, n in noms.items() if n == nom and _client_valide(cid)} | {client})


def _quarantaine():
    """tools/forge_pair_quarantaine.py, charge par chemin (meme motif que forge_ordres_bureau)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("forge_pair_quarantaine_pair",
                                                  Path(__file__).resolve().parent / "forge_pair_quarantaine.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def suivre_depot(client: str, ident: str) -> dict:
    """Les cinq accuses d'un depot DE CE PAIR (envoye, recu, lu, repondu, reponse lue).
    Un pair ne suit que ses propres depots : ceux de ses inscriptions (clients_du_meme_pair)."""
    if not _client_valide(client) or not re.fullmatch(r"pair_[0-9a-f]{16}", str(ident or "")):
        return {"ok": False, "erreur": "client ou identifiant de depot invalide"}
    r = _quarantaine().suivi(ident)
    if not r.get("ok") or r.get("de") not in {"PAIR:" + c for c in clients_du_meme_pair(client)}:
        return {"ok": False, "erreur": "depot inconnu pour ce pair"}      # jamais dire a qui il appartient
    return r


def _accuser_reponse_lue(client: str, reponse: str) -> None:
    """Accuse « reponse lue » : courrier postal M2M vers CLAUDE (pointeur seulement). Echec DIT."""
    try:
        from nokido_agent.app import forge_postal
        corps = json.dumps({"intent": "OK_DONE", "pointer_ref": "pair-reponse:" + reponse, "confidence": 1.0})
        forge_postal.post("PAIR:" + client, "CLAUDE", corps, dedup_key="pair-lu:" + reponse,
                          trace_id="pair-lu:" + reponse)
    except Exception as exc:  # noqa: BLE001
        _LOG.warning("[pair] accuse 'reponse lue' NON poste pour %s (%s)", reponse, type(exc).__name__)


def relever_reponses(client: str, id: str | None = None) -> dict:
    """Les reponses adressees a CE pair -- a tous ses identifiants, cf `clients_du_meme_pair` --
    (statut unread), marquees lues.

    30/11 : `id` (identifiant APR, forme `apr_<16 hex>`) rerend CETTE reponse, lue ou non, SEULEMENT
    si elle est adressee a CE pair : meme filtre de boite que la releve, donc une reponse dormant dans
    la boite d'un AUTRE pair repond « introuvable » comme un id inexistant -- jamais revele qu'elle
    existe (cf. d612b8a3f8e7, 4e7d43d7aeae). Une reponse rendue est marquee lue. Sans `id`, inchange :
    seules les non lues. (Porte depuis la livraison OPENCODE_GLM f5ec1d430, adaptee a la casse.)
    """
    if not _client_valide(client):
        return {"ok": False, "erreur": "client non identifie"}
    if id is not None and not (isinstance(id, str) and re.fullmatch(r"apr_[0-9a-f]{16}", id)):
        return {"ok": False, "erreur": "identifiant mal forme"}
    boites = ["PAIR:" + c for c in clients_du_meme_pair(client)]
    # 19/10 : `pair-repondre` adresse au NOM du pair (comme les rings) ; une nouvelle session OAuth du meme pair ne
    # relevait jamais `PAIR:<nom>` (tache claude.ai apr_1f4408f74c3c9af4 restee unread). Jamais la boite d'un autre pair.
    nom = _nom_du_client(client)
    if nom and "PAIR:" + nom not in boites:
        boites.append("PAIR:" + nom)
    # 30/11 : `--repondre chatgpt` depose dans PAIR:chatgpt, le registre nomme le client `ChatGPT` : la casse
    # perdait TOUTES les reponses (NR test_pair_reponse_casse_du_nom_nr). Releve insensible a la casse, memes boites.
    boites = sorted({b.lower() for b in boites})
    try:
        con = sqlite3.connect(chemin_m2m(), timeout=10)
    except sqlite3.Error as e:
        return {"ok": False, "etat": "ILLISIBLE", "motif": type(e).__name__}
    try:
        if id is None:
            lignes = con.execute("SELECT id, from_agent, method, payload, created_at FROM agent_messages "
                                 "WHERE lower(to_agent) IN (%s) AND status='unread' ORDER BY created_at LIMIT 20"
                                 % ",".join("?" * len(boites)), tuple(boites)).fetchall()
        else:
            # 30/11 : relecture par identifiant -- lue OU non, mais SEULEMENT dans CES boites : `id` seul
            # ne filtre pas le proprietaire. Aucune ligne = « introuvable », strictement identique a un id
            # qui n'existerait pas : jamais dit si l'id vit dans la boite d'un autre pair.
            lignes = con.execute("SELECT id, from_agent, method, payload, created_at FROM agent_messages "
                                 "WHERE id=? AND lower(to_agent) IN (%s)"
                                 % ",".join("?" * len(boites)), (id,) + tuple(boites)).fetchall()
            if not lignes:
                return {"ok": False, "erreur": "introuvable"}
        for (ident, *_r) in lignes:
            con.execute("UPDATE agent_messages SET status='read' WHERE id=?", (ident,))
        con.commit()
    except sqlite3.Error as e:
        return {"ok": False, "etat": "ILLISIBLE", "motif": type(e).__name__}
    finally:
        con.close()
    reponses = []
    for ident, de, methode, charge, recu in lignes:
        try:
            charge = json.loads(charge)
        except (TypeError, ValueError):
            charge = str(charge)[:MAX_TEXTE]
        reponses.append({"id": ident, "de": de, "methode": methode, "charge": charge, "recu_a": recu})
        _accuser_reponse_lue(client, ident)
    return {"ok": True, "reponses": reponses}


# ── Transport ───────────────────────────────────────────────────────────────

def _entete_autorisation():
    """En-tete Authorization de la requete HTTP en cours (None hors HTTP, "" si absent)."""
    try:
        from mcp.server.lowlevel.server import request_ctx
    except Exception:  # noqa: BLE001
        return None
    contexte = request_ctx.get(None)
    requete = getattr(contexte, "request", None) if contexte is not None else None
    if requete is None:
        return None
    try:
        return requete.headers.get("authorization") or ""
    except Exception:  # noqa: BLE001
        return ""


def client_courant(module_oauth):
    """Le client OAuth (`sub`) de la requete, relu a chaque appel -- None s'il n'y en a pas."""
    if module_oauth is None:
        return None
    entete = _entete_autorisation() or ""
    if not entete.lower().startswith("bearer "):
        return None
    charge, _motif = module_oauth.verifier(entete[7:].strip())
    return charge.get("sub") if charge else None


def charger_oauth():
    """L'autorite OAuth unique, FORCEE sur la passerelle des pairs pour CE chargement.

    La variable n'est posee que le temps du chargement (le module lit sa passerelle a l'import),
    puis restauree : laissee en place, elle ferait basculer tout chargement ulterieur de
    l'autorite -- celle du pont GitHub comprise -- sur la passerelle des pairs.
    """
    precedent = os.environ.get("NOKIDO_OAUTH_PASSERELLE")
    os.environ["NOKIDO_OAUTH_PASSERELLE"] = "forge_passerelle_pair.py"
    try:
        chemin = ROOT / "tools" / "forge_bridge_oauth.py"
        spec = importlib.util.spec_from_file_location("forge_bridge_oauth_pair", chemin)
        if spec is None or spec.loader is None:
            raise SystemExit("autorite OAuth illisible : %s" % chemin)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        if precedent is None:
            os.environ.pop("NOKIDO_OAUTH_PASSERELLE", None)
        else:
            os.environ["NOKIDO_OAUTH_PASSERELLE"] = precedent
    return module


def base_publique(port: int) -> str:
    """L'URL ANNONCEE (tunnel), jamais celle d'ecoute. https exige des qu'elle est declaree."""
    declaree = (os.environ.get("NOKIDO_PAIR_PUBLIC_URL") or "").strip().rstrip("/")
    if declaree:
        if not declaree.startswith("https://"):
            raise SystemExit("NOKIDO_PAIR_PUBLIC_URL doit etre en https : %s" % declaree)
        return declaree
    return "http://%s:%d" % (HOTE, port)


def securite_transport(base: str):
    """Protection DNS-rebinding de FastMCP GARDEE, etendue au SEUL hote annonce.

    FastMCP l'active d'office sur 127.0.0.1 avec les seuls hotes loopback (mcp 1.28.1). Derriere
    le tunnel (Tailscale Funnel conserve l'en-tete Host), le Host public serait refuse en 421 --
    et le NR du 401 ne le voit pas : l'authentification repond AVANT le controle du Host. On
    ajoute l'hote de NOKIDO_PAIR_PUBLIC_URL et lui seul ; jamais `*`, jamais la protection coupee.
    """
    from urllib.parse import urlsplit
    from mcp.server.transport_security import TransportSecuritySettings

    hotes = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
    origines = ["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"]
    publique = urlsplit(base)
    if publique.scheme == "https" and publique.hostname:
        hotes += [publique.netloc, publique.hostname + ":*"]
        origines.append("https://" + publique.netloc)
    return TransportSecuritySettings(enable_dns_rebinding_protection=True,
                                     allowed_hosts=hotes, allowed_origins=origines)


def _ecrire_acces(client, outil, decision, code, chemin=None, ok=None) -> None:
    """C6 : une ligne JSONL par acces (ts, client, outil, decision, code HTTP ; `chemin` et `ok` pour la lecture du
    vivant, 18/11 : 200 lectures « allow » sans chemin ni issue = ce qui a ete servi ILLISIBLE). JAMAIS de jeton ni de
    corps. Rotation = le pivot du videur (_pivoter_auth_events, 20 Mo) ; best-effort : n'interrompt jamais l'acces."""
    try:
        journal = dossier_sandbox() / "logs" / "pair_acces.jsonl"
        journal.parent.mkdir(parents=True, exist_ok=True)
        try:
            from app.forge_videur import _pivoter_auth_events
            _pivoter_auth_events(journal)
        except Exception:  # noqa: BLE001
            _LOG.warning("[pair] rotation du journal d'acces indisponible", exc_info=True)
        ligne = {"ts": datetime.datetime.now().isoformat(timespec="seconds"), "client": client or "-",
                 "outil": outil or "-", "decision": decision, "code": code}
        if chemin is not None:
            ligne["chemin"] = str(chemin)[:300]
        if ok is not None:
            ligne["ok"] = bool(ok)
        with open(journal, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001
        _LOG.warning("[pair] journal d'acces non ecrit", exc_info=True)


def _poser_journal_acces(serveur, module_oauth) -> None:
    """C6 : journalise chaque outil (allow, ou deny si client non identifie) ET chaque 401 de l'authentification
    (middleware ASGI sur l'application HTTP : le refus survient avant tout outil)."""
    import functools
    import inspect

    outil_d_origine = serveur.tool

    def tool(*a, **kw):
        decorateur = outil_d_origine(*a, **kw)

        def poser(fn):
            nom = kw.get("name") or fn.__name__

            @functools.wraps(fn)
            async def journalise(*args, **kwargs):
                client = client_courant(module_oauth)
                # Point de controle UNIQUE des 11 outils (decision owner 22/10 : ring inconnu = refus).
                # Liste blanche : seul un pair PROUVE dans config/pairs_rings.json passe ; politique
                # illisible ou nom absent = _ring_du_pair None = refus, avant tout appel d'outil.
                if client and _ring_du_pair(client) is None:
                    _ecrire_acces(client, nom, "deny", 200)
                    return rediger({"ok": False, "erreur": MOTIF_PAIR_HORS_POLITIQUE}, nom)
                if client and not _outil_autorise(client, nom):
                    _ecrire_acces(client, nom, "deny", 200)
                    return rediger({"ok": False, "erreur": MOTIF_OUTIL_HORS_LISTE}, nom)
                res = fn(*args, **kwargs)
                if inspect.isawaitable(res):
                    res = await res
                refus = isinstance(res, dict) and res.get("ok") is False and "non identifie" in str(res.get("erreur", ""))
                # chemin + issue pour la SEULE lecture du vivant : le gabarit C6 des autres outils reste fige.
                vivant = nom == "lire_vivant"
                _ecrire_acces(client, nom, "deny" if refus else "allow", 200,
                              chemin=kwargs.get("chemin") if vivant else None,
                              ok=(res.get("ok") if isinstance(res, dict) else None) if vivant else None)
                return res
            return decorateur(journalise)
        return poser
    serveur.tool = tool

    app_d_origine = serveur.streamable_http_app

    def streamable_http_app(*a, **kw):
        app = app_d_origine(*a, **kw)

        class _Journal401:
            def __init__(self, suite):
                self.suite = suite

            async def __call__(self, scope, receive, send):
                if scope.get("type") != "http":
                    return await self.suite(scope, receive, send)

                async def envoi(msg):
                    if msg.get("type") == "http.response.start" and msg.get("status") in (401, 403):
                        _ecrire_acces(None, "-", "deny", msg["status"])
                    await send(msg)
                return await self.suite(scope, receive, envoi)
        app.add_middleware(_Journal401)
        return app
    serveur.streamable_http_app = streamable_http_app


# Annotations MCP de CHAQUE outil (3/11) : (lecture seule ?, titre). Exigence du repertoire Anthropic
# (review-criteria : « every tool must include a title and the applicable hint ») ; elles pilotent les permissions
# automatiques de Claude. Les depots sont ADDITIFS et en quarantaine : jamais lecture seule, jamais destructifs.
# Un outil absent d'ici casse construire_serveur (KeyError) -- NR tests/nr/test_pair_outils_annotes_nr.py
ANNOTATIONS_OUTILS = {
    "etat_corps": (True, "État de santé de Nokido"),
    "point_ssot": (True, "Point SSoT (roadmap, règles)"),
    "recherche_rag": (True, "Recherche dans le RAG public"),
    "journal_commits": (True, "Derniers commits d'alpha (local) ou publiés, sujets privés retirés"),
    "derniere_capsule": (True, "Dernière capsule cognitive"),
    "lire_document": (True, "Lire un document déposé"),
    "suivre": (True, "Suivre un dépôt"),
    "lire_reponses": (True, "Lire les réponses reçues"),
    "lire_annexe": (True, "Lire une annexe de capsule"),
    "lire_vivant": (True, "Lire le code vivant (alpha)"),
    "carte_organes": (True, "Carte module -> organe (census d'alpha)"),
    "chercher_code": (True, "Chercher dans le code et la doctrine (alpha)"),
    "proposer_fait": (False, "Proposer un fait"),
    "deposer_fragment": (False, "Déposer un fragment de document"),
    "envoyer_message": (False, "Envoyer un message M2M"),
    "soumettre_tache": (False, "Soumettre une tâche"),
}


def _annoter_outils(serveur) -> None:
    """Enrobe `serveur.tool` : chaque enregistrement recoit titre + indications depuis ANNOTATIONS_OUTILS."""
    from mcp.types import ToolAnnotations

    brut = serveur.tool

    def outil(*args, name=None, **kw):
        lecture, titre = ANNOTATIONS_OUTILS[name]
        kw.setdefault("title", titre)
        kw.setdefault("annotations", ToolAnnotations(title=titre, readOnlyHint=lecture,
                                                     destructiveHint=None if lecture else False,
                                                     idempotentHint=True if lecture else False,
                                                     openWorldHint=False))
        return brut(*args, name=name, **kw)

    serveur.tool = outil


def construire_serveur(port: int = PORT_PAR_DEFAUT, oauth: bool = True):
    from mcp.server.fastmcp import FastMCP

    reglages = {"host": HOTE, "port": int(port), "streamable_http_path": CHEMIN_HTTP,
                "stateless_http": True, "json_response": True,
                "transport_security": securite_transport(base_publique(port))}
    module_oauth = autorite = None
    if oauth:
        module_oauth = charger_oauth()
        autorite = module_oauth.AutoriteLocale()
        reglages["auth_server_provider"] = autorite
        reglages["auth"] = module_oauth.reglages(base_publique(port), CHEMIN_HTTP,
                                                 "http://%s:%d" % (HOTE, int(port)))
    serveur = FastMCP("nokido-pair", **reglages)
    _annoter_outils(serveur)
    _poser_journal_acces(serveur, module_oauth)
    _filtrer_liste_outils(serveur, module_oauth)

    def _client():
        return client_courant(module_oauth)

    def _anonyme(outil):
        return rediger({"ok": False, "erreur": "client non identifie : aucune collaboration anonyme"}, outil)

    def _au_nom_du_pair(outil, fonction, *args):
        """Tout outil de pair : client IDENTIFIE ou refus, et sortie toujours redigee."""
        c = _client()
        return rediger(fonction(c, *args), outil) if c else _anonyme(outil)

    @serveur.tool(name="etat_corps", description="Bilan de sante de Nokido (score, confiance, manques).")
    async def etat_corps() -> dict:
        return rediger(lire_etat_corps(), "etat_corps")

    @serveur.tool(name="point_ssot", description="Point SSoT structure : domaine 'roadmap' ou 'rules'.")
    async def point_ssot(domaine: str = "roadmap") -> dict:
        return rediger(lire_point_ssot(domaine), "point_ssot")

    @serveur.tool(name="recherche_rag", description=(
        "Recherche plein texte dans le RAG (limite <= 10). Sources selon le ring du pair : ring <= 2 = sources "
        "publiques + lecons ancrees (session:) + fiches memoire (memory:) ; ring 3, inconnu ou anonyme = sources "
        "publiques seules. Extrait portant un sujet prive : retire (retires_sujet_prive = nombre). Les journaux de "
        "jobs, JUnit et preuves CI ne sont PAS dans le RAG : etat_corps et point_ssot."))
    async def recherche_rag(requete: str, limite: int = 5) -> dict:
        # 10/12 : client identifie -> ses sources selon son ring ; anonyme -> sources publiques seules (inchange).
        return rediger(rechercher_rag(requete, limite, client=_client()), "recherche_rag")

    @serveur.tool(name="journal_commits", description=(
        "Derniers commits de la branche demandee : branche='alpha' (DEFAUT, alpha LOCAL) ou "
        "branche='publie' (origin/alpha) ; n <= 20. Les lignes portant un sujet prive sont RETIREES "
        "(retires = nombre) ; liste des sujets prives illisible = refus fail-closed, aucune ligne servie."))
    async def journal_commits(n: int = 10, branche: str = "alpha") -> dict:
        return rediger(lire_journal_commits(n, branche), "journal_commits")

    @serveur.tool(name="derniere_capsule", description="Derniere capsule cognitive (deliberation RecursiveMAS) publiee pour les pairs.")
    async def derniere_capsule() -> dict:
        return rediger(lire_derniere_capsule(), "derniere_capsule")

    @serveur.tool(name="proposer_fait", description=(
        "Propose un fait au SSoT (roadmap ou rules) : QUARANTAINE, approbation owner. Texte <= %d caracteres "
        "(au-dela COUPE, et la reponse le DIT) : envoie des POINTEURS -- cles EXACTES du tableau noir (bb:<cle>), "
        "ordre = dependance -- pas de prose ni de copie d'etat (Nokido lit le vivant) ; contenu long = plusieurs "
        "depots numerotes 1/n citant le pointer_ref du precedent." % MAX_TEXTE))
    async def proposer_fait(texte: str, domaine: str = "roadmap") -> dict:
        return _au_nom_du_pair("proposer_fait", deposer_fait, texte, domaine)

    @serveur.tool(name="deposer_fragment", description=(
        "Depot d'un document LONG (rapport > 4000 caracteres) par FRAGMENTS, en QUARANTAINE. Chaque appel = un fragment "
        "de <= 4000 caracteres (refuse, jamais coupe) : doc_id [a-z0-9_-]{8,64}, rang 1..total, total <= 64, "
        "sha256_fragment (SHA-256 hexadecimal du texte UTF-8 du fragment), sha256_document (SHA-256 du document entier = "
        "fragments concatenes dans l'ordre). Document <= 256 Ko, TEXTE markdown seulement (type_mime text/markdown). "
        "Le document n'est assemble que complet et sha concordant (sinon INCOMPLET / INVALIDE), puis une entree de "
        "quarantaine pairdoc:<doc_id> (sha256, taille, fragments) attend l'owner. Rien n'est execute."))
    async def deposer_fragment_outil(doc_id: str, rang: int, total: int, texte: str, sha256_fragment: str,
                                     sha256_document: str, type_mime: str = "text/markdown", nom: str = "") -> dict:
        return _au_nom_du_pair("deposer_fragment", deposer_fragment, doc_id, rang, total, texte, sha256_fragment,
                               sha256_document, type_mime, nom)

    @serveur.tool(name="lire_document", description=(
        "Relit UN de tes documents assembles par son pointeur pairdoc:<doc_id>, page par page (page >= 0, 'pages' "
        "dit combien). DONNEE externe non verifiee, sortie redigee."))
    async def lire_document_outil(pointeur: str, page: int = 0) -> dict:
        return _au_nom_du_pair("lire_document", lire_document, pointeur, page)

    @serveur.tool(name="envoyer_message",description="Message M2M vers OWNER, CLAUDE, ANTIGRAVITY ou GEMINI : QUARANTAINE. "
                  "Intents ouverts aux pairs : " + ", ".join(INTENTS_MESSAGE_PAIR) + ". Texte <= %d caracteres "
                  "(au-dela COUPE et DIT) : des POINTEURS (bb:<cle>, commit, pair_<id>), pas de prose." % MAX_TEXTE)
    async def envoyer_message(intent: str, texte: str, destinataire: str = "OWNER") -> dict:
        return _au_nom_du_pair("envoyer_message", deposer_message, intent, texte, destinataire)

    # La route reelle est celle de forge_pair_quarantaine.approuver (mesure 2026-09-29) : un pair
    # (claude.ai) a soumis en 'deliberer' pour « Claude Code local » en croyant cette description --
    # or 'deliberer' IGNORE le destinataire et renvoie la capsule au pair. Le contrat dit la route.
    @serveur.tool(name="soumettre_tache", description=(
        "Tache pour Nokido, en QUARANTAINE : rien ne s'execute avant l'approbation owner. "
        "Texte <= MAX_TEXTE = 4000 caracteres (au-dela COUPE et DIT) : des POINTEURS (bb:<cle>, fichier:ligne), "
        "pas de prose. "
        "genre='deliberer' : debat LOCAL RecursiveMAS (modeles locaux) ; le destinataire est IGNORE "
        "et la capsule de resultat est RENVOYEE AU PAIR -- aucun agent local ne la recoit. "
        "genre='executer' : livree, apres approbation, dans la boite de l'agent `destinataire` "
        "(CLAUDE par defaut), qui decide de la suite."))
    async def soumettre_tache(objectif: str, destinataire: str = "CLAUDE", genre: str = "deliberer") -> dict:
        return _au_nom_du_pair("soumettre_tache", deposer_tache, objectif, destinataire, genre)

    @serveur.tool(name="suivre", description=(
        "Accuses d'un de TES depots (id pair_...) : envoye, recu (approuve et livre), lu, repondu, "
        "reponse lue -- horodatages, None = pas encore. Lecture seule."))
    async def suivre(id: str) -> dict:
        return _au_nom_du_pair("suivre", suivre_depot, id)

    @serveur.tool(name="lire_reponses", description=(
        "Reponses adressees a CE pair (capsules, messages M2M). "
        "id : identifiant APR (« apr_<hex> », 16 chiffres hexadecimaux) -- relecture d'UNE reponse "
        "DEJA LUE, rendue si et seulement si elle est adressee a CE pair, sinon « introuvable » "
        "(aucune autre boite revelee). Sans id : seules les reponses non lues, comme avant."))
    async def lire_reponses(id: str | None = None) -> dict:
        return _au_nom_du_pair("lire_reponses", relever_reponses, id)

    if oauth:
        @serveur.tool(name="lire_annexe", description=(
            "Lit une annexe de capsule cognitive par son pointeur (annexe:<capsule>/<nom>), page par page. "
            "Le pair doit etre identifie, son ring inferieur ou egal a ring_annexes de la capsule, "
            "et la capsule doit declarer usage_annexes = 'relecture' (decision owner 17/10)."))
        async def lire_annexe(pointeur: str, page: int = 0) -> dict:
            return _au_nom_du_pair("lire_annexe", _lire_annexe_impl, pointeur, page)

        @serveur.tool(name="lire_vivant", description=(
            "Lit un fichier SUIVI de la branche alpha de Nokido (le code VIVANT, pas le dist public), page par page. "
            "chemin relatif au depot avec separateur /. Ring <= 2 ; exclus : coffre, .env, secrets, cles, RAG, "
            "configuration client. Lecture seule, sortie redigee. Le sha court d'alpha est rendu."))
        async def lire_vivant(chemin: str, page: int = 0) -> dict:
            return _au_nom_du_pair("lire_vivant", _lire_vivant_impl, chemin, page)

        @serveur.tool(name="carte_organes", description=(
            "Carte de l'architecture de Nokido : module -> organe (census d'alpha), filtre = sous-chaine du module ou "
            "de l'organe, page par page. Sans filtre, la page 0 donne aussi le nombre de modules par organe. Point "
            "d'entree avant de proposer un module : l'existant y est. Doctrine : lire_vivant('RULES_SHARED.md'). Ring <= 2."))
        async def carte_organes_outil(filtre: str = "", page: int = 0) -> dict:
            return _au_nom_du_pair("carte_organes", carte_organes, filtre, page)

        @serveur.tool(name="chercher_code", description=(
            "Recherche litterale (sans casse) dans le code et la doctrine d'alpha (*.py, *.md, *.ts) : chemin, ligne, "
            "extrait (20 au plus). Puis lire_vivant(chemin) pour le fichier entier. Ring <= 2 ; sujets prives exclus."))
        async def chercher_code_outil(requete: str, limite: int = CODE_MAX) -> dict:
            return _au_nom_du_pair("chercher_code", chercher_code, requete, limite)

    if autorite is not None:
        module_oauth.poser_consentement(serveur, autorite)
        serveur._nokido_oauth = module_oauth
    return serveur


def main(argv=None) -> int:
    import argparse

    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=PORT_PAR_DEFAUT)
    args = ap.parse_args(argv)
    serveur = construire_serveur(args.port)
    import uvicorn

    application = serveur.streamable_http_app()
    serveur._nokido_oauth.poser_complements(application)
    _LOG.info("[pair] ecoute %s:%d%s ; annonce %s", HOTE, args.port, CHEMIN_HTTP, base_publique(args.port))
    uvicorn.run(application, host=HOTE, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())