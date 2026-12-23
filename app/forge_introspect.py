#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""app/forge_introspect.py — UN verbe pour interroger le corps avant d'agir.

__FORGE_COLOR__ ci-dessous : SNC, pas qualite. Ce module n'ANALYSE rien de neuf :
il interroge des organes existants et rend une reponse bornee.

LE DEFAUT QU'IL CORRIGE (mesure 2026-08-31)
===========================================
Nokido porte 21 organes d'introspection — capacite, archeologie, atteignabilite,
carte du code, index d'enquetes. La sonde `sandbox/capability_consumers_probe.py`
a montre qu'ils ne sont PAS morts : 17 sur 21 ont un consommateur externe, et la
carte du code en a jusqu'a 11.

Le manque n'est donc ni un registre, ni un cablage module-a-module. C'est qu'il
n'existe AUCUN point d'entree commun : un agent devant un probleme devrait savoir
lequel des 21 appeler. Il n'en appelle donc aucun — mesure du meme jour, les
verbes d'introspection pesent 70 appels sur 16 447 resultats d'outils, soit
0,4 %. Une capacite qu'il faut savoir nommer pour l'atteindre n'est pas atteinte.

CE QU'IL FAIT, ET CE QU'IL NE FAIT PAS
======================================
Il rend, pour une question en langage naturel :
  - les symboles qu'elle nomme et qui EXISTENT vraiment dans le code ;
  - pour chacun : ou il est defini, si l'attribution de ses appelants est SURE
    (RESOLU / AMBIGU / ILLISIBLE, cf. forge_callgraph_jit), et combien
    d'appelants ;
  - si Nokido a DEJA enquete sur ce symptome (index d'enquetes).

Et surtout il DECLARE ce qu'il n'a PAS consulte, avec la raison. Une reponse
d'introspection qui tait ses angles morts se lit comme un panorama complet ;
c'est ainsi qu'on conclut « ca n'existe pas » sur un organe qu'on n'a pas
interroge.

BORNE : au plus 5 symboles, au plus 3 definitions chacun. La memoire totale est
enorme, seuls quelques elements doivent remonter — sinon on recree le probleme
qu'on corrige.
"""
from __future__ import annotations

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

__FORGE_COLOR__ = "SNC/introspection"

import json
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX_ENQUETES = ROOT / "sandbox" / "enquetes_index.json"

MAX_SYMBOLES = 5
MAX_DEFS = 3
MAX_CANDIDATS = 12          # bornes le cout : chaque candidat coute un grep
MAX_LITTERAUX = 5           # un seul git grep pour tous
MAX_OCCURRENCES = 3
MAX_POINTEURS = 3           # par terme et par famille
_FTS_MAX_REQUETES = 6
_FTS_PAR_TERME_S = 0.2      # mesure 5/11 : terme rare 14 a 73 ms, terme courant > 400 ms
_FTS_TOTAL_S = 0.5
_BASES_RAG = (ROOT / "RAG" / "embeddings.db", Path("%NOKIDO_DATA%/embeddings.db"))
# rag_fts, jamais rag_chunks_fts : autonome (texte et source dans l'index, aucune lecture de
# rag_chunks), et seul alimente par l'ingestion de veille (94b56f548e7c). Interdit de balayage :
# MATCH seul, LIMIT, connexion en lecture seule. Le texte n'est PAS rendu : la veille est du
# contenu externe, un pointeur ne peut rien injecter et coute peu ; on lit ensuite par `rag`.
_SQL_POINTEURS = "SELECT source FROM rag_fts WHERE rag_fts MATCH ? ORDER BY rank LIMIT 20"
_PREFIXES_VEILLE = ("github:", "gitingest", "ext_repo", "veille", "crawl")
_MOTIFS_LECONS = ("memory:", "session:", "lesson", "lecon", "rule", "error")
_ORGANE_VEILLE = "rag_fts (veille, lecons, conversations)"
# Les fiches `memory:` ne vivent PAS dans rag_fts (mesure 5/11) : rag_chunks_fts si,
# lues par `forge_keeper_base.find_fiches` — requete INDEXEE (MATCH), jamais un balayage.
_ORGANE_FICHES = "rag_chunks_fts (fiches memory: via find_fiches)"
_BUDGET_MEMOIRE_ACTIVE = 1200  # meme serrement que claude_inbox_tick._memoire : paye a chaque tour

# Mots trop communs pour designer un symbole : les retenir ferait grepper le
# depot entier pour rien.
_VIDES = {
    "pourquoi", "comment", "quand", "quel", "quelle", "quels", "quelles",
    "dans", "avec", "sans", "pour", "cette", "celui", "faire", "fait",
    "probleme", "erreur", "code", "fichier", "module", "nokido", "hub",
    "the", "with", "what", "why", "when", "this", "that", "from",
}
_RE_MOT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{3,}")
# Trois lettres admises et accents compris : RTK, CCR, MCP, « economie » accentue.
_RE_TERME = re.compile(r"[^\W\d]\w{2,}")
_VIDES_COURTS = {
    "les", "des", "une", "est", "sur", "par", "que", "qui", "pas", "aux", "ces", "ses", "son", "mon", "ton",
    "nos", "vos", "ont", "tes", "mes", "and", "for", "not", "are", "was", "you", "mais", "plus", "tout", "tous",
    "aussi", "encore", "etre", "avoir",
}
# Trace de la consultation de l'index d'enquetes (voir `_enquetes`).
_META_ENQUETES: dict = {}


def _candidats(question: str) -> list[str]:
    """Mots de la question qui PEUVENT etre des symboles, les plus specifiques d'abord.

    Un `forge_*` passe devant : c'est le vocabulaire propre du corps, et le
    citer est un signal d'intention bien plus fort qu'un mot courant.
    """
    vus: list[str] = []
    for m in _RE_MOT.findall(question or ""):
        b = m.lower()
        if b in _VIDES or m in vus:
            continue
        vus.append(m)
    vus.sort(key=lambda s: (0 if s.startswith("forge_") else 1,
                            0 if "_" in s else 1, -len(s)))
    return vus[:MAX_CANDIDATS]


def _est_identifiant(mot: str) -> bool:
    """Allure de nom propre au code : `BUDGET_VOLUME`, `OmniRoute`, `RTK`, jamais un mot courant."""
    return "_" in mot or any(c.isdigit() for c in mot) or any(c.isupper() for c in mot[1:])


def _termes(question: str) -> list[str]:
    """Mots a chercher hors des `def`, les plus specifiques d'abord."""
    vus: list[str] = []
    for m in _RE_TERME.findall(question or ""):
        b = m.lower()
        if b in _VIDES or b in _VIDES_COURTS or m in vus:
            continue
        vus.append(m)
    vus.sort(key=lambda s: (0 if _est_identifiant(s) else 1, -len(s)))
    return vus


def _litteraux(question: str, code: list, non_consulte: list, racine: Path | None = None) -> list:
    """Ou vit un nom qui n'est pas un `def` : constante, message de refus, cle de config.

    Mesure 5/11 : `BUDGET_VOLUME` rendait `symboles_trouves: []`, et le garde qui l'emet restait
    invisible. Un seul git grep pour tous les termes. Rend des `fichier:ligne`, jamais la ligne :
    `config/` en fait partie, et un pointeur suffit a la lecture suivante.
    """
    connus = {s.get("symbole") for s in code}
    termes = [t for t in _termes(question) if _est_identifiant(t) and t not in connus][:MAX_LITTERAUX]
    if not termes:
        return []
    motifs = [x for t in termes for x in ("-e", t)]
    try:
        g = subprocess.run(
            ["git", "-c", "safe.directory=*", "-c", "core.quotepath=off", "-C", str(racine or ROOT), "grep", "-n", "-F", "-w",
             "--untracked", *motifs, "--", "app", "tools", "config", ":(exclude)app/forge_introspect.py"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        non_consulte.append({"organe": "litteraux (git grep)", "raison": type(exc).__name__})
        return []
    if g.returncode not in (0, 1):  # 1 = lu, et rien de trouve ; au-dela, git n'a pas lu
        non_consulte.append({"organe": "litteraux (git grep)", "raison": "rc=%d" % g.returncode})
        return []
    par_terme: dict = {t: [] for t in termes}
    for ligne in g.stdout.splitlines():
        rel, _, reste = ligne.partition(":")
        num, _, texte = reste.partition(":")
        for t in termes:
            if t in texte:
                par_terme[t].append("%s:%s" % (rel, num))
    rendu = []
    for t, lieux in par_terme.items():
        if lieux:
            gardes = [x for x in lieux if x.startswith("tools/hook_")]
            ailleurs = [x for x in lieux if not x.startswith("tools/hook_")]
            rendu.append({"terme": t, "occurrences": len(lieux), "gardes": gardes[:MAX_OCCURRENCES],
                          "ailleurs": ailleurs[:MAX_OCCURRENCES]})
    return rendu


def _famille_source(source: str) -> str:
    s = (source or "").lower()
    if s.startswith(_PREFIXES_VEILLE):
        return "veille"
    if s.startswith("conv_"):
        return "conversations"
    return "lecons" if any(m in s for m in _MOTIFS_LECONS) else "autres"


_COMMITS_PAR_FICHIER = 2
_COMMITS_FICHIERS_MAX = 4
_COMMITS_PLAFOND_S = 1.5
_COMMITS_PLAFOND_TOTAL_S = 2.5


def _git_log_chemin(args: list, timeout: float) -> str:
    import subprocess  # noqa: PLC0415
    racine = Path(__file__).resolve().parents[1]
    p = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(racine), *args], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError("git rc=%s %s" % (p.returncode, (p.stderr or "")[:60]))
    return p.stdout or ""


def _commits_recents(chemins: list, non_consulte: list, runner=None,
                     plafond_s: float = _COMMITS_PLAFOND_S) -> dict:
    """GRC-003 (spec grille cognitive) : fichier -> derniers commits. Git EST l'index (aucun journal parallele) ;
    borne : 4 fichiers, 2 commits, plafond par appel. Un delai ou un echec est ILLISIBLE (non_consulte), jamais
    « aucun commit »."""
    import time as _time  # noqa: PLC0415
    reel = runner is None
    runner = runner or _git_log_chemin
    racine = Path(__file__).resolve().parents[1]
    # Mesure 15/12 (job_92fe0a867bdc) : git log sur un chemin ABSENT parcourt tout l'historique (0,57 s contre 0,04 s) :
    # avec le runner reel, seul un fichier present dans l'arbre est interroge.
    if reel:
        chemins = [c for c in chemins if isinstance(c, str) and c and (racine / c).is_file()]
    out: dict = {}
    echecs: list = []
    t0 = _time.monotonic()
    for chemin in [c for c in chemins if isinstance(c, str) and c][:_COMMITS_FICHIERS_MAX]:
        if _time.monotonic() - t0 > _COMMITS_PLAFOND_TOTAL_S:
            non_consulte.append({"organe": "git log (fichier -> commit)",
                                 "raison": "plafond cumule %.1f s atteint avant %s" % (_COMMITS_PLAFOND_TOTAL_S, chemin)})
            break
        try:
            brut = runner(["log", "-n", str(_COMMITS_PAR_FICHIER), "--format=%h|%ad|%s", "--date=short",
                           "--", chemin], timeout=plafond_s)
        except Exception as exc:  # noqa: BLE001
            echecs.append("%s:%s" % (chemin, type(exc).__name__))
            continue
        lignes = [l.split("|", 2) for l in brut.splitlines() if l.count("|") >= 2]
        out[chemin] = [{"sha": s, "date": d, "sujet": t[:100]} for s, d, t in lignes]
    if echecs:
        # UNE entree par appel, jamais une par fichier : sous un compte ou git echoue, 4 entrees evincaient les
        # procedures d'un budget serre (rouge job_acd2726cf4f9).
        non_consulte.append({"organe": "git log (fichier -> commit)",
                             "raison": "illisible : %s" % ", ".join(echecs)[:120]})
    return out


def _tiges_touchees(question: str, graines: list | None) -> list:
    """Derniers segments des chemins cites dans la question (« app/agent_* » -> « agent »), PUIS les modules
    (graines). Mesure 15/12 apres restart : la tige citee arrivait 5e derriere 4 graines sans rapport et la borne
    la coupait -- ce que la question NOMME passe d'abord."""
    tiges = []
    for chemin in re.findall(r"[\w.*-]+(?:/[\w.*-]+)+", question or ""):
        seg = Path(chemin.rstrip("/*")).stem.strip("_*.-")
        if seg:
            tiges.append(seg)
    tiges += [g for g in (graines or []) if isinstance(g, str)]
    vues, out = set(), []
    for t in tiges:
        if len(t) >= 4 and t.lower() not in vues:
            vues.add(t.lower())
            out.append(t)
    return out[:4]


def _fiches_memory(question: str, non_consulte: list, plafond_s: float = _FTS_PAR_TERME_S,
                   graines: list | None = None) -> list:
    """Fiches `memory:*` repondant a la question, via `forge_keeper_base.find_fiches`.

    Mesure 5/11 : `rag_fts` (lu par `_veille`) ne porte PAS les fiches `memory:` ;
    `rag_chunks_fts` si. Import et lecture TOLERANTS : un echec est NOMME dans
    `non_consulte`, jamais une exception ne casse introspect. La requete est une
    expression FTS MATCH sur les memes termes que la veille — jamais un balayage.
    """
    termes = _termes(question)
    # 15/12 (owner, grille cognitive -- arete chemin -> fiche) : la fiche du 01/08 sur app/agent_* n'a pas ete
    # servie, la recherche ne portait que sur les mots de la QUESTION. Les modules touches et les chemins cites
    # interrogent aussi l'index des fiches (une requete FTS de plus, bornee, jamais un balayage).
    tiges = _tiges_touchees(question, graines)
    if not termes and not tiges:
        return []
    try:
        from nokido_agent.app.forge_keeper_base import find_fiches  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001
        non_consulte.append({"organe": _ORGANE_FICHES,
                             "raison": "illisible : %s" % type(exc).__name__})
        return []
    res: list = []
    for mots, limite in ((termes[:4], 4), (tiges, 3)):
        if not mots:
            continue
        pattern = " OR ".join('"%s"' % t.replace('"', '""') for t in mots)
        try:
            trouvees = find_fiches(pattern, limit=limite, plafond_s=plafond_s) or []
        except Exception as exc:  # noqa: BLE001
            non_consulte.append({"organe": _ORGANE_FICHES,
                                 "raison": "illisible : %s" % type(exc).__name__})
            continue
        # Mesure 15/12 (pid 17668) : une recherche interrompue rendait {"error": "...interrupted"}, servi comme
        # FICHE. Une erreur est ILLISIBLE -- nommee dans non_consulte, jamais une donnee de memoire.
        erreurs = [f for f in trouvees if isinstance(f, dict) and f.get("error")]
        for e in erreurs:
            non_consulte.append({"organe": _ORGANE_FICHES, "raison": "illisible : %s" % str(e["error"])[:80]})
        # 16/12 (pid 19616) : find_fiches rend un fragment PAR CHUNK -> la meme fiche servie 2 fois ; le dedoublonnage
        # se fait aussi a l'interieur d'une passe (rouge job_c451a21a6fe1).
        sources = {f.get("source") for f in res if isinstance(f, dict)}
        for f in trouvees:
            if f in erreurs:
                continue
            src = f.get("source") if isinstance(f, dict) else None
            if src is not None and src in sources:
                continue
            sources.add(src)
            res.append(f)
    # GRC-006 (16/12) : une fiche dont le NOM differe de la tige du fichier restait injoignable. Les chemins cites ou
    # vus interrogent l'index inverse chemin -> fiches (cache 300 s, plafond 3 s). Dossier illisible : dit.
    chemins = [c for c in dict.fromkeys(
        [m.group(0) for m in re.finditer(r"(?:app|tools|tests|proxy_deno|config)/[\w./-]*\w", question or "")]
        + [g for g in (graines or []) if isinstance(g, str) and "/" in g])]
    if chemins:
        dossier = _dossier_fiches()
        if dossier is None:
            non_consulte.append({"organe": "fiche -> chemin (GRC-006)",
                                 "raison": "illisible : dossier des fiches memoire absent ou refuse a ce compte"})
        else:
            try:
                from nokido_agent.tools.forge_symptom_index import index_inverse_chemin  # noqa: PLC0415
                idx = index_inverse_chemin(dossier, non_consulte=non_consulte)
            except Exception as exc:  # noqa: BLE001
                non_consulte.append({"organe": "fiche -> chemin (GRC-006)", "raison": "illisible : %s" % type(exc).__name__})
                idx = {}
            for ch in chemins:
                for src in idx.get(ch, [])[:3]:
                    if src not in sources:
                        sources.add(src)
                        res.append({"source": src, "par_chemin": ch})
    return res


def _dossier_fiches():
    """Dossier des fiches memoire (source unique : forge_memory_ledger.DIR), ou None s'il est illisible ici."""
    try:
        from nokido_agent.tools.forge_memory_ledger import DIR  # noqa: PLC0415
        return DIR if DIR is not None and Path(DIR).is_dir() else None
    except Exception:  # noqa: BLE001 -- l'appelant dit l'absence dans non_consulte
        return None


# G1-G3 (audit Option 4, decision owner 01/12, NR test_anti_oubli_fraicheur_nr) : seuils de fraicheur des emetteurs
# anti-oubli. Mesure : capture muette 3 mois sans alerte, intent_verifier fige 211 h, census 53 h.
SEUIL_CAPTURE_H = 24
SEUIL_VERIFIER_H = 72
SEUIL_CENSUS_H = 48


def ligne_anti_oubli(racine: Path | None = None, maintenant: float | None = None, m2m_db=None) -> str:
    """UNE ligne si un emetteur anti-oubli est perime, absent ou illisible ; chaine vide si tout est frais.

    Capture des tours (dernier `conversation.turn` de la base M2M, par rowid couvert par l'index method : jamais un
    balayage), registre de l'intent_verifier et census des organes (mtime). Une source qu'on n'a pas pu lire est DITE
    ILLISIBLE : le silence n'est jamais rendu comme « sain »."""
    import sqlite3 as _sq
    import time as _t
    from datetime import datetime as _dt
    from datetime import timezone as _tz

    r = Path(racine or ROOT)
    now = float(maintenant if maintenant is not None else _t.time())
    alertes: list = []
    try:
        if m2m_db is None:
            try:
                from nokido_agent.app.forge_db_path import m2m_path  # noqa: PLC0415
            except ImportError:
                from app.forge_db_path import m2m_path  # noqa: PLC0415
            m2m_db = m2m_path()
        if not Path(m2m_db).exists():
            raise FileNotFoundError(str(m2m_db))
        con = _sq.connect("file:%s?mode=ro" % Path(m2m_db).as_posix(), uri=True, timeout=3)
        try:
            rid = con.execute("SELECT max(rowid) FROM agent_messages WHERE method='conversation.turn'").fetchone()[0]
            ts = (con.execute("SELECT created_at FROM agent_messages WHERE rowid=?", (rid,)).fetchone()[0]
                  if rid is not None else None)
        finally:
            con.close()
        if ts is None:
            alertes.append("capture : AUCUN tour enregistre")
        else:
            d = _dt.fromisoformat(str(ts).replace("Z", "+00:00"))
            d = d if d.tzinfo else d.replace(tzinfo=_tz.utc)
            age = (now - d.timestamp()) / 3600
            if age > SEUIL_CAPTURE_H:
                alertes.append("capture muette depuis %.0f h" % age)
    except Exception as e:  # noqa: BLE001 - dit, jamais tu
        alertes.append("capture ILLISIBLE (%s)" % type(e).__name__)
    for nom, rel, seuil in (("intent_verifier", "sandbox/demandes_verifiees.json", SEUIL_VERIFIER_H),
                            ("census", "sandbox/workspace/organ_map_full.json", SEUIL_CENSUS_H)):
        try:
            age = (now - (r / rel).stat().st_mtime) / 3600
            if age > seuil:
                alertes.append("%s fige depuis %.0f h (> %d h)" % (nom, age, seuil))
        except FileNotFoundError:
            alertes.append("%s : artefact ABSENT" % nom)
        except OSError as e:
            alertes.append("%s ILLISIBLE (%s)" % (nom, type(e).__name__))
    if not alertes:
        return ""
    return "[anti-oubli] " + " ; ".join(alertes) + " -- audit docs/AUDIT_OPTION4_NOKIDO_OUBLIE_20261201.md"


def _dette_digestion(base: Path | None = None) -> str:
    """Une ligne si des veilles sont `ingere_non_digere`, vide sinon (toutes surfaces via introspect).

    Si `base` est fourni (ex. fixture de test), ouvre uniquement cette base SQLite en lecture seule
    sans jamais toucher a `%NOKIDO_DATA%/embeddings.db`.
    """
    try:
        try:
            from nokido_agent.app.forge_watch_agent import ligne_dette_digestion  # noqa: PLC0415
        except ImportError:
            from app.forge_watch_agent import ligne_dette_digestion  # noqa: PLC0415
        if base is not None:
            p = Path(base)
            if not p.is_file():
                return ""
            conn = sqlite3.connect(str(p), timeout=2.0)
            try:
                return ligne_dette_digestion(conn=conn) or ""
            finally:
                conn.close()
        return ligne_dette_digestion() or ""
    except Exception:  # noqa: BLE001
        return ""


def _anergie_pipelines(vitalite_path: Path | None = None, jour: str | None = None) -> str:
    """Une ligne si un pipeline officiel est ANERGIQUE ou CASSE, vide sinon (toutes surfaces via introspect)."""
    try:
        try:
            from nokido_agent.app.forge_pipelines_gate import ligne_anergie_pipelines  # noqa: PLC0415
        except ImportError:
            from app.forge_pipelines_gate import ligne_anergie_pipelines  # noqa: PLC0415
        return ligne_anergie_pipelines(vitalite_path=vitalite_path, jour=jour) or ""
    except Exception as e:  # noqa: BLE001 - l'organe muet se NOMME, il ne se tait pas
        return "[pipelines] vitalite non evaluee (%s)" % type(e).__name__


def _memoire_active(query: str, budget_chars: int = _BUDGET_MEMOIRE_ACTIVE) -> str:
    """Projection de la memoire de travail pour CETTE question (geste 2b du 8/11).

    `forge_memoire_active.rendre(projeter(...))` est le meme reflexe que
    `claude_inbox_tick._memoire`, jusqu'ici seul appelant : un client non-Claude
    qui interroge introspect recoit ainsi ce que Claude recoit a chaque tour.
    Import et appel TOLERANTS : tout echec rend un champ ILLISIBLE avec la cause —
    jamais silencieux, jamais une exception qui casse introspect.
    """
    try:
        from nokido_agent.app.forge_memoire_active import projeter, rendre  # noqa: PLC0415
        return rendre(projeter(query or "", budget_chars=budget_chars)) or ""
    except Exception as exc:  # noqa: BLE001
        return "<ILLISIBLE : %s %s>" % (type(exc).__name__, str(exc)[:120])


def _veille(question: str, non_consulte: list, base: Path | None = None, plafond_s: float = _FTS_TOTAL_S) -> list:
    """Ce que le RAG sait des termes de la question : des POINTEURS par famille, jamais son texte.

    Trois formes, parce qu'un mot courant isole ramene n'importe quoi (mesure 5/11 : `marche` ->
    un fr.json) : un identifiant est servi tel quel ; les mots ensemble (ET) cherchent le theme ;
    un mot seul n'est garde que si une source le NOMME (`rtk` -> github:rtk-ai/rtk), les plus
    courts d'abord car un nom de projet l'est souvent.

    Bornes : quelques requetes, chacune coupee a `_FTS_PAR_TERME_S`, le tout a `plafond_s`. Une
    requete coupee ou jamais lancee est NOMMEE : le silence d'un index ne prouve pas l'absence.
    """
    termes = _termes(question)
    mots = [t for t in termes if not _est_identifiant(t)]

    def _quote(t: str) -> str:  # du TEXTE, pas une requete FTS5 (voir `_requete_fts`)
        return '"%s"' % t.replace('"', '""')

    requetes = [(t, _quote(t), False) for t in termes if _est_identifiant(t)]
    if len(mots) > 1:
        requetes.append((" + ".join(mots[:4]), " ".join(_quote(m) for m in mots[:4]), False))
    requetes += [(m, _quote(m), True) for m in sorted(mots, key=len)]
    requetes = requetes[:_FTS_MAX_REQUETES]
    if not requetes:
        return []
    chemin = base or next((b for b in _BASES_RAG if b.exists()), None)
    if chemin is None or not chemin.exists():
        non_consulte.append({"organe": _ORGANE_VEILLE, "raison": "base RAG absente"})
        return []
    fin = time.monotonic() + plafond_s
    rendu, coupes = [], []
    try:
        con = sqlite3.connect("%s?mode=ro" % chemin.resolve().as_uri(), uri=True, timeout=1)
    except sqlite3.Error as exc:
        non_consulte.append({"organe": _ORGANE_VEILLE, "raison": "illisible : %s" % type(exc).__name__})
        return []
    try:
        for t, requete, doit_nommer in requetes:
            reste = fin - time.monotonic()
            if reste <= 0:
                coupes.append(t)
                continue
            limite = time.monotonic() + min(reste, _FTS_PAR_TERME_S)
            con.set_progress_handler(lambda limite=limite: time.monotonic() > limite, 1000)
            try:
                from nokido_agent.app.forge_rag_truth import executer_fts_classe  # repli sans rang (03/12)
                sources = [r[0] for r in executer_fts_classe(con, _SQL_POINTEURS, (requete,))]
            except sqlite3.DatabaseError as exc:  # 03/12 : 'malformed' = DatabaseError, pas OperationalError -> levait
                if isinstance(exc, sqlite3.OperationalError) and "interrupted" in str(exc):
                    coupes.append(t)
                else:
                    non_consulte.append({"organe": _ORGANE_VEILLE, "raison": "illisible : %s" % str(exc)[:80]})
                continue
            familles: dict = {"veille": [], "lecons": [], "conversations": []}
            autres = 0
            for s in dict.fromkeys(sources):
                if doit_nommer and t.lower() not in str(s).lower():
                    continue
                f = _famille_source(s)
                if f == "autres":
                    autres += 1
                elif len(familles[f]) < MAX_POINTEURS:
                    familles[f].append(str(s)[:90])
            if any(familles.values()) or (sources and not doit_nommer):
                rendu.append({"terme": t, **{k: v for k, v in familles.items() if v}, "autres": autres})
    finally:
        con.close()
    if coupes:
        non_consulte.append({"organe": _ORGANE_VEILLE,
                             "raison": "requetes trop couteuses ou plafond atteint : %s" % ", ".join(coupes)})
    return rendu


def _code(question: str, non_consulte: list, jit=None) -> list:
    """Ce que la carte du code sait des symboles nommes.

    `jit` est INJECTABLE a dessein : `forge_callgraph_jit` importe en top-level
    et `app.forge_callgraph_jit` sont DEUX objets module distincts. Un appelant
    qui configure l'un ne configure pas l'autre — piege paye deux fois le
    2026-08-31, la premiere sur des exceptions qui ne se rattrapaient pas.
    """
    if jit is None:
        try:
            sys.path.insert(0, str(ROOT))
            from nokido_agent.app import forge_callgraph_jit as jit  # noqa: PLC0415
        except ImportError as exc:
            non_consulte.append({"organe": "forge_callgraph_jit",
                                 "raison": "import impossible (%s)"
                                           % type(exc).__name__})
            return []
    ambiguite, callers, definitions = jit.ambiguite, jit.callers, jit.definitions
    trouves = []
    candidats = list(_candidats(question))
    # UN git grep pour tous les candidats (mesure 18/10 : un par mot, 6 a 9 par appel). None = repli d'avant.
    pre = getattr(jit, "prefiltre_definitions", lambda _m: None)(candidats)
    for mot in candidats:
        if len(trouves) >= MAX_SYMBOLES:
            break
        try:
            defs = definitions(mot) if pre is None else definitions(mot, fichiers=pre.get(mot, []))
        except Exception as exc:  # noqa: BLE001
            non_consulte.append({"organe": "definitions(%s)" % mot,
                                 "raison": type(exc).__name__})
            continue
        if not defs:
            continue          # le mot n'est pas un symbole : on ne l'invente pas
        # Mesure 28/10 (cProfile) : `ambiguite(mot)` seul relancait un git grep `def <mot>` deja fait par
        # le prefiltre. On lui passe les fichiers connus (par APPEL, aucun cache persistant).
        amb = ambiguite(mot) if pre is None else ambiguite(mot, fichiers_def=pre.get(mot, []))
        try:
            n_app = len(callers(mot))
        except Exception:  # noqa: BLE001
            n_app = -1        # -1 = NON MESURE, a ne pas lire comme zero
        trouves.append({
            "symbole": mot,
            "definitions": [{"file": d["file"], "classe": d["classe"],
                             "line": d["line"]} for d in defs[:MAX_DEFS]],
            "definitions_total": len(defs),
            "attribution": amb.get("etat"),
            "classes_portant_le_nom": amb.get("classes"),
            "appelants": n_app,
            "reserve": amb.get("note"),
        })
    return trouves


def _definition(source: str, nom: str) -> str:
    """Resume d'un module = 1re phrase de sa docstring, en-tete machine retire, par la regle UNIQUE
    de `forge_wiki_modules` (wiki, fiches RAG et introspect lisent de la meme facon).

    Mesure du 2026-09-29 : l'ancienne heuristique (« 1re ligne de plus de 25 caracteres dans les 12
    premieres ») rendait « DATE:2026-06-02 | VER:... » pour les 181 modules a en-tete machine, et une
    ligne de CODE pour un module sans docstring. Sans docstring, on le DIT.
    """
    try:
        from nokido_agent.tools.forge_wiki_modules import definition_du_module
    except ImportError:
        try:
            from forge_wiki_modules import definition_du_module
        except ImportError:
            return "(regle de lecture des docstrings ILLISIBLE)"
    return definition_du_module(source, nom) or "(sans docstring)"


def _modules(question: str, non_consulte: list, jit) -> list:
    """Les MODULES que la question nomme, et qui les consomme.

    LE DEFAUT CORRIGE (mesure 2026-08-31, le jour meme de la mise en service).
    `definitions()` cherche `def <nom>` : un nom de MODULE n'est jamais une
    definition de fonction, donc une question sur `forge_reachability_ledger`
    rendait ZERO symbole alors que le module existe et pese 300 lignes. Le verbe
    disait « rien trouve » la ou il fallait lire « je n'ai pas cherche ca ».

    On reutilise `_grep_files` de la carte du code plutot que de re-scanner :
    c'est ripgrep, c'est borne, et c'est deja la primitive de recherche du corps.
    """
    trouves: list = []
    racines = [Path(jit.ROOT) / r for r in getattr(jit, "_SCAN_ROOTS", ("app", "tools"))]
    for mot in _candidats(question):
        if len(trouves) >= MAX_SYMBOLES:
            break
        chemin = next((r / (mot + ".py") for r in racines
                       if (r / (mot + ".py")).exists()), None)
        if chemin is None:
            continue
        try:
            resume = _definition(chemin.read_text(encoding="utf-8", errors="replace"), mot + ".py")
        except OSError as exc:
            resume = "(docstring ILLISIBLE : %s)" % type(exc).__name__
        try:
            citants = [f for f in jit._grep_files(mot) if Path(f).stem != mot]
        except Exception as exc:  # noqa: BLE001
            non_consulte.append({"organe": "_grep_files(%s)" % mot,
                                 "raison": type(exc).__name__})
            citants = []
        # CITER N'EST PAS CONSOMMER. Faux positif mesure sur ce module meme :
        # `forge_introspect` nomme `forge_reachability_ledger` dans un
        # commentaire, et il ressortait comme consommateur. Un module cite en
        # prose passe alors pour utilise, et un organe muet parait vivant --
        # exactement l'inverse de ce que ce verbe doit rendre.
        # L'AST du panorama (cache par mtime) voit les imports qualifies et differes ; l'ancienne
        # regex rendait importe_par=0 pour un module importe, et le plafond de 20 citants se taisait.
        from nokido_agent.app.forge_panorama_builder import _extract_imports
        importeurs, mentions = [], []
        for f in citants:
            (importeurs if str(f).endswith(".py") and mot in _extract_imports(Path(f))
             else mentions).append(f)

        def _rel(f):
            return str(Path(f).relative_to(Path(jit.ROOT))).replace("\\", "/")

        trouves.append({
            "module": mot,
            "chemin": str(chemin.relative_to(Path(jit.ROOT))).replace("\\", "/"),
            "resume": resume,
            "importe_par": len(importeurs),
            "cite_sans_import": len(mentions),
            "exemples_import": [_rel(f) for f in importeurs[:4]],
            "exemples_mention": [_rel(f) for f in mentions[:3]],
        })
    if trouves:
        # La primitive ne balaie que `_SCAN_ROOTS` : les tests n'y sont pas.
        # Le taire ferait lire « 0 consommateur » comme « meme pas teste ».
        non_consulte.append({"organe": "tests/ pour les consommateurs de module",
                             "raison": "hors du perimetre de _grep_files (%s)"
                                       % (getattr(jit, "_SCAN_ROOTS", ()),)})
    return trouves


# Ordre de confiance. `INFIRME` reste VISIBLE mais ne remonte jamais en tete :
# une procedure dont le symptome est revenu est une information precieuse
# (« ne refais pas ca »), pas une piste a suivre.
_RANG_ETAT = {"PROUVE": 0, "CONSTATE": 1, "INFIRME": 2}


def _succes(question: str, non_consulte: list, oplog: Path | None) -> list:
    """Les procedures DEJA REUSSIES qui ressemblent a la question.

    POURQUOI ICI. `forge_success_oplog` enregistre depuis le 2026-08-31 les
    corrections passees (197 sur 400 commits examines), et `introspect` est le
    seul point d'entree des agents. Les deux existaient sans se connaitre : le
    verbe rendait le code et les enquetes, jamais ce qui avait DEJA marche.

    Un agent doit consommer l'intelligence accumulee AVANT d'en produire une
    nouvelle. C'est le seul endroit ou cette regle peut s'appliquer sans
    dependre de sa bonne volonte.

    L'etat epistemique PRIME sur le score lexical : une procedure PROUVE passe
    devant une CONSTATE mieux notee, parce qu'une mesure posterieure vaut mieux
    qu'une ressemblance de mots.
    """
    try:
        sys.path.insert(0, str(ROOT))
        from nokido_agent.tools.forge_success_oplog import LOG as _LOG_DEFAUT  # noqa: PLC0415
        from nokido_agent.tools.forge_success_oplog import chercher  # noqa: PLC0415
    except ImportError as exc:
        non_consulte.append({"organe": "forge_success_oplog",
                             "raison": "import impossible (%s)" % type(exc).__name__})
        return []
    chemin = Path(oplog) if oplog else _LOG_DEFAUT
    if not chemin.exists():
        # ABSENT n'est pas VIDE : sans journal, « aucune procedure connue » ne
        # veut rien dire. Le backfill est le remede, il faut donc le nommer.
        non_consulte.append({"organe": "forge_success_oplog",
                             "raison": "journal absent (%s) — alimenter via "
                                       "tools/forge_success_oplog.py --backfill"
                                       % chemin.name})
        return []
    try:
        trouves = chercher(question, limite=MAX_SYMBOLES * 2, log=chemin)
    except Exception as exc:  # noqa: BLE001
        non_consulte.append({"organe": "forge_success_oplog.chercher",
                             "raison": type(exc).__name__})
        return []
    for t in trouves:
        t["deconseille"] = (t.get("etat") == "INFIRME")
    trouves.sort(key=lambda t: (_RANG_ETAT.get(t.get("etat"), 1), -t.get("score", 0)))
    return trouves[:MAX_SYMBOLES]


def _perimetre(procedures: list) -> list:
    """Les fichiers de TOUTES les procedures trouvees, dedupliques, hors budget.

    Trois niveaux se mesurent (exposition / pertinence / reutilisation) et le
    deuxieme se lisait dans `procedures_connues` — donc APRES le rogneur. Un
    budget serre effacait la pertinence, et toute edition suivante devenait non
    jugeable. Le perimetre coute quelques chaines : il reste TOUJOURS.
    """
    vus: list = []
    for p in procedures or []:
        for f in p.get("fichiers") or []:
            if f not in vus:
                vus.append(f)
    return vus


def _voisinage(seeds: list, non_consulte: list, k: int = 4) -> dict:
    """Les modules structurellement PROCHES de ce que la question nomme.

    LE TROU COMBLE (question la plus ANCIENNE du chantier, mesuree par git).
    `forge_panorama_builder.scan_forge_modules` construit le vrai graphe
    d'imports par AST depuis le 2026-04-16. `forge_graph_ppr.ppr` porte un
    Personalized PageRank dont la docstring dit mot pour mot « sur graphe de
    code » — ecrit le 2026-05-05. Les deux moities existaient depuis QUATRE MOIS
    et n'avaient jamais ete reliees : le PageRank servait le graphe RAG, pas le
    code. Il n'y avait donc aucun classement par question sur la carte du code.

    DEUX SENS, parce qu'un agent a besoin des deux : `aval` = ce dont le sujet
    depend, `amont` = ce qui depend de lui (donc ce qu'une modification casse).
    Un classement qui n'aurait que l'un des deux repondrait a la moitie de
    « quels modules sont concernes ».

    Cout mesure : 2,26 s pour 556 noeuds et 1108 aretes. Assez peu pour etre
    recalcule a CHAQUE appel — donc pas de cache, donc pas de carte figee (la
    carte du corps est deja restee 5,4 jours en arriere pour cette raison).
    """
    if not seeds:
        # Un dict vide SANS motif se lit « rien de proche », alors qu'il dit
        # « je n'avais pas de point de depart ». Trois etats, jamais deux.
        non_consulte.append({"organe": "voisinage structurel",
                             "raison": "aucun module ni symbole nomme par la "
                                       "question : pas de graine de depart"})
        return {}
    try:
        sys.path.insert(0, str(ROOT))
        from nokido_agent.app.forge_graph_ppr import ppr, top_k  # noqa: PLC0415
        from nokido_agent.app.forge_panorama_builder import scan_forge_modules  # noqa: PLC0415
    except ImportError as exc:
        non_consulte.append({"organe": "panorama_builder / graph_ppr",
                             "raison": "import impossible (%s)" % type(exc).__name__})
        return {}
    try:
        brut = scan_forge_modules(include_tools=True)
    except Exception as exc:  # noqa: BLE001
        non_consulte.append({"organe": "scan_forge_modules",
                             "raison": type(exc).__name__})
        return {}
    non_consulte.append({"organe": "voisinage structurel (angle mort)",
                         "raison": "imports dynamiques (importlib), app/*.py hors forge_* et proxy_deno (TS) "
                                   "absents du graphe : un module sans appelant ici n'est pas prouve orphelin"})
    aval = {n: sorted(v) for n, v in brut.items()}
    amont: dict = {n: [] for n in aval}
    for n, cibles in aval.items():
        for c in cibles:
            if c in amont:
                amont[c].append(n)

    presents = [s for s in seeds if s in aval]
    if not presents:
        # Le sujet n'est pas un module du graphe : le DIRE plutot que rendre {}.
        non_consulte.append({"organe": "voisinage structurel",
                             "raison": "aucun symbole de la question n'est un "
                                       "module du graphe d'imports"})
        return {"graphe": {"noeuds": len(aval), "aretes": sum(len(v) for v in aval.values())},
                "seeds": [], "amont": [], "aval": []}

    def _classer(g: dict) -> list:
        """Ne rend QUE des modules reellement atteints.

        Sans le filtre sur le score, un noeud PENDANT (un module qui n'importe
        aucun `forge_*`) renvoie toute la masse a la graine : tous les autres
        restent a 0.0 et `top_k` sort alors les quatre PREMIERS DANS L'ORDRE
        ALPHABETIQUE, avec l'air d'un classement. Mesure du 2026-08-31 sur
        `forge_callgraph_jit` : `forge_4096d_encoder`, `forge_access_switches`…
        Un classement de zeros est du bruit deguise en reponse.
        """
        cumul: dict = {}
        for s in presents:
            for nom, score in ppr(g, s).items():
                cumul[nom] = cumul.get(nom, 0.0) + score
        return [{"module": n, "score": round(sc, 4)}
                for n, sc in top_k(cumul, k + len(presents))
                if n not in presents and sc > 1e-9][:k]

    # UNE marche sur les deux types d'arete (19/11, NR test_graph_ppr_marche_unique_nr). Les deux marches ci-dessus
    # restent (un agent veut savoir ce dont le sujet depend ET ce qui depend de lui), mais deux modules FRERES --
    # meme dependance, ou meme importeur -- ne sont joignables par aucune des deux. Banc, moitie tenue a part :
    # 53,1 % -> 57,0 % de touche@5, 71,9 % -> 84,4 % de bons voisins dans les 200 premiers. Les imports restent
    # diriges : chaque voisin dit son sens. Des aretes « freres » explicites n'apportaient rien (mesure), non posees.
    proches: list = []
    try:
        from nokido_agent.app.forge_graph_ppr import classer as _classer_noms, ppr_multi  # noqa: PLC0415

        deux_sens = {n: sorted(set(aval[n]) | set(amont[n])) for n in aval}
        r = ppr_multi(deux_sens, presents, max_iter=40, tol=1e-6)
        directs_aval = {c for s in presents for c in aval[s]}
        directs_amont = {c for s in presents for c in amont[s]}
        for nom in _classer_noms(r["scores"], k, sauf=presents):
            sens = "+".join(x for x, ens in (("amont", directs_amont), ("aval", directs_aval)) if nom in ens)
            proches.append({"module": nom, "score": round(r["scores"][nom], 4), "sens": sens or "indirect"})
    except Exception as exc:  # noqa: BLE001 - la marche unique est un plus : son echec se DIT, les deux sens restent
        non_consulte.append({"organe": "voisinage structurel (marche unique)", "raison": type(exc).__name__})

    return {"graphe": {"noeuds": len(aval),
                       "aretes": sum(len(v) for v in aval.values())},
            "seeds": presents,
            "aval": _classer(aval), "amont": _classer(amont), "proches": proches}


def _enquetes(question: str, non_consulte: list, index_path: Path) -> list:
    """Nokido a-t-il DEJA enquete sur ce symptome ?

    L'index existe et il est consulte par le hook de session ; il n'etait
    simplement pas joignable depuis un verbe d'introspection.
    """
    # Vider AVANT tout retour anticipe : sinon la trace du dernier appel survit
    # et un index NON consulte se rapporterait comme consulte.
    _META_ENQUETES.clear()
    if not index_path.exists():
        non_consulte.append({"organe": "forge_symptom_index",
                             "raison": "index absent (%s) — construire via "
                                       "tools/forge_symptom_index.py" % index_path.name})
        return []
    try:
        idx = json.loads(index_path.read_text(encoding="utf-8"))
        sys.path.insert(0, str(ROOT))
        from nokido_agent.tools.forge_symptom_index import demander
    except Exception as exc:  # noqa: BLE001
        non_consulte.append({"organe": "forge_symptom_index",
                             "raison": "%s: %s" % (type(exc).__name__, str(exc)[:60])})
        return []
    sortie = []
    termes = _candidats(question)[:3]
    for mot in termes:
        try:
            for r in demander(mot, idx, limite=2) or []:
                sortie.append({"terme": mot, "session": r.get("session"),
                               "date": r.get("date"), "pieges": r.get("pieges")})
        except Exception as exc:  # noqa: BLE001
            non_consulte.append({"organe": "demander(%s)" % mot,
                                 "raison": type(exc).__name__})
    # « Consulte sans correspondance » et « pas consulte » rendent la MEME liste
    # vide. Sans cette trace, une reponse vide se lit comme une absence d'enquete
    # anterieure — le defaut exact que ce module doit empecher, applique a sa
    # propre sortie.
    _META_ENQUETES.update({"index": index_path.name, "termes_cherches": termes,
                           "correspondances": len(sortie)})
    return sortie[:MAX_SYMBOLES]


# --- Le corps : organe, service, reflexes. Lectures bon marche et sans base. ---
_CENSUS = ROOT / "sandbox" / "workspace" / "organ_map_full.json"
_SERVICES_TOML = ROOT / "proxy_deno" / "core" / "services.toml"
_HOOK_INTEGRITY = ROOT / "tools" / "hook_integrity_check.py"
_CORPS_MODULES_MAX = 5
_CORPS_LISTE_MAX = 60
_ILLISIBLE = "ILLISIBLE"
_RE_QUESTION_REFLEXES = re.compile(r"\b(r[eé]flexes?|hooks?|gardes?)\b", re.IGNORECASE)


def _corps_census(non_consulte: list) -> dict | None:
    """module -> organe. None = carte illisible, et c'est nomme : pas un module non classe."""
    try:
        carte = json.loads(_CENSUS.read_text(encoding="utf-8", errors="replace"))["module_organ"]
        if isinstance(carte, dict):
            return carte
        raison = "module_organ n'est pas une table"
    except (OSError, ValueError, KeyError, TypeError) as e:
        raison = type(e).__name__
    non_consulte.append({"organe": "census organ_map_full.json", "raison": raison})
    return None


def _corps_services(non_consulte: list) -> dict | None:
    """module -> services qui le portent, lus dans services.toml."""
    try:
        import tomllib  # noqa: PLC0415
        with open(_SERVICES_TOML, "rb") as f:
            blocs = tomllib.load(f).get("service") or []
    except (OSError, ValueError, ImportError) as e:
        non_consulte.append({"organe": "services.toml (services du corps)", "raison": type(e).__name__})
        return None
    portes: dict = {}
    for bloc in blocs:
        nom = bloc.get("name")
        for arg in bloc.get("args") or []:
            if isinstance(arg, str) and arg.endswith(".py"):
                portes.setdefault(Path(arg).stem, []).append(nom)
                break
    return portes


def _hook_integrity():
    """Le lecteur de cablages qui existe deja : charge a la demande, par chemin."""
    import importlib.util  # noqa: PLC0415
    spec = importlib.util.spec_from_file_location("hook_integrity_check", _HOOK_INTEGRITY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _settings_a_lire() -> list:
    """Les settings du CLI de l'owner, vus de n'importe quel compte : le hub tourne sous SYSTEM,
    dont le profil n'en porte aucun. La resolution du profil existe deja dans forge_comm_watch."""
    import importlib.util  # noqa: PLC0415
    spec = importlib.util.spec_from_file_location("forge_comm_watch", ROOT / "tools" / "forge_comm_watch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    chemins = [module._owner_home() / ".claude" / "settings.json"]
    # Le CLI s'ouvre sur le dossier parent, le hub tourne dans le depot : les deux projets comptent.
    for base in (ROOT.parent, ROOT):
        for nom in ("settings.json", "settings.local.json"):
            if (base / ".claude" / nom).is_file():
                chemins.append(base / ".claude" / nom)
    return chemins


def _corps_reflexes(non_consulte: list) -> dict | None:
    """script -> cablages. Un settings non lu se NOMME : sous le compte du hub, celui de
    l'owner ressort absent alors qu'il existe, et « aucun reflexe » y serait faux."""
    try:
        hic = _hook_integrity()
        inventaire = hic._inventaire_settings(_settings_a_lire())
    except (ImportError, OSError, AttributeError, ValueError, SyntaxError) as e:
        non_consulte.append({"organe": "reflexes (hook_integrity_check)", "raison": type(e).__name__})
        return None
    reflexes: dict = {}
    lus = 0
    for chemin, etat in inventaire:
        if etat != "lu":
            non_consulte.append({"organe": "reflexes de %s" % chemin,
                                 "raison": "%s pour ce compte : ses cablages manquent ici" % etat})
            continue
        try:
            settings = json.loads(Path(chemin).read_text(encoding="utf-8", errors="replace"))
            cablages = list(hic._iter_hook_commands(settings))
        except (OSError, ValueError, AttributeError, TypeError) as e:
            non_consulte.append({"organe": "reflexes de %s" % chemin, "raison": type(e).__name__})
            continue
        lus += 1
        for evenement, filtre, commande in cablages:
            for cible in hic._targets_from_command(commande):
                script = Path(str(cible))
                if script.suffix.lower() == ".exe":
                    continue
                entree = {"evenement": evenement, "filtre": filtre or ""}
                lignes = reflexes.setdefault(script.stem, [])
                if entree not in lignes:
                    lignes.append(entree)
    return reflexes if lus else None


def _corps(graines: list, query: str, non_consulte: list,
           census=None, services=None, reflexes=None) -> dict:
    """Ou vit ce dont parle la question : organe, service porteur, reflexes cables.

    Trois etats, jamais deux : source illisible = ILLISIBLE, source lue sans entree = vide.
    Les sources sont injectables pour le NR ; par defaut, les lectures reelles.
    """
    carte = (census or _corps_census)(non_consulte)
    portes = (services or _corps_services)(non_consulte)
    cables = (reflexes or _corps_reflexes)(non_consulte)
    mots = set(re.findall(r"[\w-]+", (query or "").lower()))
    nommes = sorted(h for h in (cables or {}) if h.lower() in mots)
    nommes += sorted(m for m, noms in (portes or {}).items() if any(str(n).lower() in mots for n in noms))
    nommes += sorted(m[:-3] for m in (carte or {}) if m.endswith(".py") and m[:-3].lower() in mots)
    # Un settings non lu : un compte n'est qu'un minimum, et « aucun cablage vu » n'est pas « aucun reflexe ».
    partiel = any(str(n.get("organe", "")).startswith("reflexes de ") for n in non_consulte)
    choisis: list = []
    for nom in nommes + [Path(g).stem for g in graines]:
        if nom not in choisis:
            choisis.append(nom)
    res = {
        "modules": [{
            "module": nom,
            "organe": _ILLISIBLE if carte is None else carte.get(nom + ".py", "non classe"),
            "services": _ILLISIBLE if portes is None else portes.get(nom, []),
            "reflexes": _ILLISIBLE if cables is None else cables.get(nom) or (_ILLISIBLE if partiel else []),
        } for nom in choisis[:_CORPS_MODULES_MAX]],
        "ensemble": {
            "reflexes_cables": _ILLISIBLE if cables is None else len(cables),
            "services_portant_un_module": _ILLISIBLE if portes is None else len(portes),
        },
    }
    if partiel:
        res["ensemble"]["reflexes_partiels"] = True
    if cables is not None and _RE_QUESTION_REFLEXES.search(query or ""):
        tous = sorted(cables)
        res["reflexes_cables"] = tous[:_CORPS_LISTE_MAX]
        if len(tous) > _CORPS_LISTE_MAX:
            res["reflexes_non_listes"] = len(tous) - _CORPS_LISTE_MAX
    return res


def introspect(query: str, budget_tokens: int = 2000,
               index_enquetes: Path | None = None, jit=None,
               oplog: Path | None = None, base_rag: Path | None = None,
               racine_litteraux: Path | None = None) -> dict:
    """Interroge le corps avant d'agir. Rend une reponse BORNEE et HONNETE."""
    non_consulte: list = []
    code = _code(query, non_consulte, jit=jit)
    litteraux = _litteraux(query, code, non_consulte, racine=racine_litteraux)
    veille = _veille(query, non_consulte, base=base_rag)
    _j = jit
    if _j is None:
        try:
            sys.path.insert(0, str(ROOT))
            from nokido_agent.app import forge_callgraph_jit as _j  # noqa: PLC0415
        except ImportError:
            _j = None
    modules = _modules(query, non_consulte, _j) if _j is not None else []
    enquetes = _enquetes(query, non_consulte, index_enquetes or INDEX_ENQUETES)
    procedures = _succes(query, non_consulte, oplog)
    # Graines : les modules nommes, plus ceux qui DEFINISSENT les symboles
    # trouves — un symbole designe son module aussi surement que son nom.
    graines = [m["module"] for m in modules]
    for s in code:
        for d in s.get("definitions", []):
            tige = Path(d["file"]).stem
            if tige not in graines:
                graines.append(tige)
    voisinage = _voisinage(graines[:5], non_consulte)
    corps = _corps(graines, query, non_consulte)
    fiches = _fiches_memory(query, non_consulte, graines=graines)
    memoire = _memoire_active(query)
    dette_veille = _dette_digestion(base=base_rag)
    anergie_pipes = _anergie_pipelines()

    # Organes volontairement hors du v1 : les NOMMER, sinon leur absence se lit
    # comme une reponse complete.
    non_consulte.append({"organe": "forge_capability_contracts / "
                                   "forge_reachability_ledger",
                         "raison": "hors v1 : reserves aux questions de SERVICE, "
                                   "pas de symbole"})
    non_consulte.append({"organe": "usage des CLI (token_usage) et refus de gardes",
                         "raison": "pas encore lus par introspect (lot 2)"})

    res = {
        "question": query,
        "symboles_trouves": code,
        "litteraux_trouves": litteraux,
        "veille_et_lecons": veille,
        "modules_trouves": modules,
        "voisinage_structurel": voisinage,
        "corps": corps,
        "memoire_active": memoire,
        "fiches_memory": fiches,
        # En TETE du resultat : c'est ce qu'un agent doit lire en premier.
        "procedures_connues": procedures,
        # PERIMETRE COMPLET, jamais rogne. Ce que le budget retire de
        # l'AFFICHAGE ne doit pas disparaitre de la MESURE : c'est exactement la
        # que se fabriquait `editions_jugeables = 0` (mesure du 2026-08-31).
        "fichiers_procedures": _perimetre(procedures),
        "enquetes_anterieures": enquetes,
        "enquetes_consultation": dict(_META_ENQUETES) or {"index": "non consulte"},
        "non_consulte": non_consulte,
    }
    if dette_veille:
        res["dette_digestion_veilles"] = dette_veille
    if anergie_pipes:
        res["anergie_pipelines"] = anergie_pipes
    # Avant le sacrifice : il vide ces listes EN PLACE, et « retire par le budget » se lisait
    # ensuite « n'existe pas » (mesure 2026-11-05, 2 symboles et 5 procedures retires, verdict d'absence).
    procedures_vues = list(procedures)
    rien_trouve = not (code or modules or enquetes or procedures or litteraux or veille)
    # Le budget est une PROMESSE : la tenir, et dire quand on tronque.
    estime = len(json.dumps(res, ensure_ascii=False)) // 4
    res["budget"] = {"demande": budget_tokens, "estime": estime,
                     "tronque": False, "retire": {}, "compresse": {}}
    # 01/12 (NR test_gate_cognitif_rognage_budget_nr) : le hub note la consultation sur le rendu ROGNE ; un module trouve
    # puis retire ne couvrait plus son domaine -> gate cognitif « PERIMEE » 3 fois apres introspect + sweep. Les chemins
    # vus AVANT le rognage restent rendus ici (la regle « seuls les domaines RENDUS comptent » tient).
    _vus_avant_rognage: list = []
    for _m in res.get("modules_trouves") or []:
        if isinstance(_m, dict) and _m.get("chemin") and _m["chemin"] not in _vus_avant_rognage:
            _vus_avant_rognage.append(_m["chemin"])
    for _s in res.get("symboles_trouves") or []:
        for _df in (_s.get("definitions") or []) if isinstance(_s, dict) else []:
            if isinstance(_df, dict) and _df.get("file") and _df["file"] not in _vus_avant_rognage:
                _vus_avant_rognage.append(_df["file"])
    res["budget"]["vus"] = _vus_avant_rognage[:20]
    # GRC-003 (grille cognitive) : fichier -> commits recents des fichiers vus (git, borne, delai = ILLISIBLE).
    # Liste PLATE, sans fichier vide : la boucle de sacrifice la reduit element par element (un dict {f: []} non
    # vide et sans contenu faisait tomber les procedures a sa place -- rouge job_eb5d268f9468).
    _cr = [dict(c, fichier=f) for f, cs in _commits_recents(_vus_avant_rognage, non_consulte).items() for c in cs]
    # Section ABSENTE si vide : la cle vide seule coutait les tokens qui evincaient une procedure d'un budget serre
    # (rouge job_b748728a8864).
    if _cr:
        res["commits_recents"] = _cr
    # ORDRE DE SACRIFICE, du plus contextuel au plus decisif. `enquetes_anterieures`
    # y entre le 2026-08-31 : elle en etait ABSENTE, donc une section INTRONQUABLE
    # et de taille variable affamait celle que le commentaire d'origine pretendait
    # proteger. Mesure : meme question, meme budget 500, 5 procedures rendues a un
    # appel et 0 a un autre — seule la taille des enquetes avait change, et aucun
    # champ ne disait laquelle des sections avait saute.
    # 8/11 : `fiches_memory` et `memoire_active` (geste 2b cognition) etaient sacrifiees EN PREMIER : leur retrait
    # suffisait au budget, enquetes et corps ne tombaient plus (NR test_introspect_corps_nr rouges) -- et c'est
    # l'inverse du choix owner (la memoire centralisee doit ATTEINDRE le client). Elles tombent apres le corps.
    # 15/12 (owner, grille cognitive « rien de perdu, servi intelligemment ») : enquetes et fiches passees ne
    # TOMBENT plus en 3e/5e -- le retrait des 84 stubs s'est fait sans l'enquete du 01/08, retiree ici par le
    # budget. A leur ancienne place elles se COMPRESSENT (« ~ ») en POINTEURS vers le tier froid (session, date,
    # source) : le verrou du 31/08 tient (elles ne gonflent plus au point d'affamer la procedure), et le pointeur
    # ne tombe qu'apres symboles et modules (relisibles a la demande), juste avant la procedure.
    _ORDRE = ("voisinage_structurel", "veille_et_lecons", "~enquetes_anterieures", "corps", "commits_recents", "~fiches_memory",
              "memoire_active", "litteraux_trouves", "symboles_trouves", "modules_trouves",
              "enquetes_anterieures", "fiches_memory", "procedures_connues")

    _CLES_POINTEUR = {"enquetes_anterieures": ("terme", "session", "date", "id"), "fiches_memory": ("source",)}

    def _compresser_un(sec: str) -> bool:
        # Une entree se reduit a ses cles de POINTEUR (ou la relire), quelle que soit sa forme ; marquee pour
        # ne pas etre recompressee.
        for i, it in enumerate(res[sec] or []):
            if not isinstance(it, dict) or it.get("pointeur"):
                continue
            garde = {k: it[k] for k in _CLES_POINTEUR[sec] if it.get(k)}
            if isinstance(it.get("pieges"), list):
                garde["pieges_retires"] = len(it["pieges"])
            if not garde:
                # Mesure 15/12 : sans cle d'identite, le pointeur devenait {"pointeur": true} -- un pointeur vers
                # rien est une perte. Il garde un extrait reperable (de quoi relancer la recherche).
                brut = it.get("preview") or it.get("conclusion") or it.get("texte") or json.dumps(it, ensure_ascii=False)
                garde["extrait"] = str(brut)[:120]
            garde["pointeur"] = True
            res[sec][i] = garde
            return True
        return False

    while estime > budget_tokens and any(res.get(s.lstrip("~")) for s in _ORDRE):
        for sec in _ORDRE:
            if sec.startswith("~"):
                if _compresser_un(sec[1:]):
                    res["budget"]["compresse"][sec[1:]] = res["budget"]["compresse"].get(sec[1:], 0) + 1
                    break
                continue
            if not res.get(sec):  # section absente (omise vide, ex. commits_recents) ou deja videe
                continue
            if sec == "corps" and len(res[sec].get("modules") or []) > 1:
                res[sec]["modules"].pop()  # module par module : ceux que la question nomme sont en tete
            elif isinstance(res[sec], dict):
                res[sec] = {}
            elif isinstance(res[sec], str):
                res[sec] = ""  # memoire_active : un texte entier se sacrifie d'un bloc
            else:
                res[sec].pop()
            # DIRE ce qui a saute : `[]` par manque de place et `[]` par absence
            # de resultat sont deux etats, indiscernables sans ce compteur.
            res["budget"]["retire"][sec] = res["budget"]["retire"].get(sec, 0) + 1
            break
        res["budget"]["tronque"] = True
        estime = len(json.dumps(res, ensure_ascii=False)) // 4
    res["budget"]["estime"] = estime
    if procedures_vues:
        prouvees = [p for p in procedures_vues if p.get("etat") == "PROUVE"]
        res["recommandation"] = (
            "%d procedure(s) deja appliquee(s) sur un symptome proche%s. Les "
            "INSPECTER avant d'en concevoir une nouvelle." %
            (len(procedures_vues),
             ", dont %d PROUVE(s)" % len(prouvees) if prouvees else
             " — toutes a l'etat CONSTATE, donc a revalider"))
    if not rien_trouve and not code and not modules and not enquetes and not procedures and not litteraux and not veille:
        res["verdict"] = ("budget trop court : des resultats existent mais tout a ete retire, voir "
                          "budget.retire ; relancer avec un budget_tokens plus haut")
    if rien_trouve:
        res["verdict"] = ("ni symbole ni module de la question n'existe dans "
                          "app/ ou tools/, aucune enquete anterieure et aucune "
                          "procedure connue — ce n'est PAS une preuve "
                          "d'absence, voir non_consulte")
    return res


# ── trace de consultation : la matiere du garde a venir ─────────────────────
# On MESURE d'abord, on refusera ensuite. Un garde pose avant de connaitre son
# taux de fausse alerte se fait desarmer au premier cri a faux — piege consigne
# le 2026-08-01 sur ce meme site `handle_governed_edit`.
TRACE = ROOT / "sandbox" / "introspect_trace.json"
TTL_CONSULTATION_S = 1800.0          # 30 min : la duree d'une tache, pas d'une session


def _lire_trace() -> dict:
    try:
        return json.loads(TRACE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}                     # muet-ok : trace absente = aucun historique


# ── la SERIE : sans elle, cet instrument ne peut pas dire s'il s'ameliore ────
#
# DEFAUT MESURE LE 2026-09-18, en repondant a la question de l'owner « est-ce que
# l'auto-amelioration a enfin servi a quelque chose ? ».
#
# `introspect_trace.json` ne porte que des CUMULS et une seule date (`derniere`).
# Un cumul ne peut pas repondre a « est-ce que ca s'ameliore » : il dilue toujours
# le present dans le passe. Pour comparer, il a fallu aller chercher A LA MAIN le
# chiffre du 2026-09-13 dans une fiche memoire -- 13,2 % contre 19,7 % cumules,
# soit 46,8 % sur la periode, un ecart que l'instrument etait incapable de montrer.
#
# L'autre source, `rag_chunks WHERE domain='mcp_result'`, ne peut pas non plus :
# ses 16 447 lignes ont `created_at` a NULL, et 16 334 d'entre elles viennent du
# daemon POST_COMMIT -- ce sont des commits indexes, pas des appels d'outil. D'ou
# le `delta_appels: 0` de `bilan()`, qui ne signifie pas « rien n'a bouge » mais
# « je compare deux nombres qui ne portent aucune date ».
#
# On pose donc UNE ligne par jour et par agent, en append : les cumuls du moment,
# horodates. Les deltas entre deux lignes donnent le taux MARGINAL, seul capable
# de montrer une tendance. Un instantane quotidien suffit (365 lignes par an et
# par agent) -- journaliser chaque evenement couterait 3 583 lignes pour la meme
# information.
#
# Cet ecrivain ne LEVE JAMAIS et n'est jamais dans un chemin critique : un
# instrument qui casse ce qu'il mesure est pire que pas d'instrument.
SERIE = ROOT / "sandbox" / "introspect_serie.jsonl"


def _dernier_jour_serie() -> str:
    """Date du dernier instantane, ou '' si la serie est vide OU ILLISIBLE.

    Les deux cas rendent '' et provoquent une ecriture : ecrire un instantane de
    trop est sans consequence, en manquer un fait un trou dans la tendance.
    """
    try:
        if not SERIE.exists():
            return ""
        lignes = SERIE.read_text(encoding="utf-8").strip().split("\n")
        return json.loads(lignes[-1]).get("jour", "") if lignes and lignes[-1] else ""
    except (OSError, ValueError, IndexError):
        return ""


def _poser_instantane(data: dict) -> None:
    """Un instantane par JOUR : appele a chaque ecriture, il n'ecrit qu'au changement de date."""
    jour = time.strftime("%Y-%m-%d")
    if _dernier_jour_serie() == jour:
        return
    try:
        lignes = []
        for agent, e in sorted(data.items()):
            if not isinstance(e, dict):
                continue
            avec = int(e.get("editions_avec") or 0)
            sans = int(e.get("editions_sans") or 0)
            lignes.append(json.dumps({
                "jour": jour, "ts": time.time(), "agent": agent,
                "consultations": int(e.get("consultations") or 0),
                "editions_avec": avec, "editions_sans": sans,
                "editions": avec + sans,
                "reutilisations": int(e.get("reutilisations") or 0),
                "divergences": int(e.get("divergences") or 0),
            }, ensure_ascii=False))
        if lignes:
            SERIE.parent.mkdir(parents=True, exist_ok=True)
            with SERIE.open("a", encoding="utf-8") as f:
                f.write("\n".join(lignes) + "\n")
    except (OSError, ValueError, TypeError) as exc:  # noqa: BLE001
        print("[introspect] serie non ecrite (%s)" % type(exc).__name__, flush=True)


def _ecrire_trace(data: dict) -> None:
    """Ecriture atomique : une trace a moitie ecrite ferait croire a zero
    consultation, donc avertir un agent qui avait fait son travail."""
    try:
        TRACE.parent.mkdir(parents=True, exist_ok=True)
        tmp = TRACE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(TRACE)
    except OSError as exc:  # noqa: BLE001
        print("[introspect] trace non ecrite (%s)" % type(exc).__name__, flush=True)
    # APRES la trace, jamais avant : la serie est un confort de mesure, la trace
    # est ce dont le garde depend.
    _poser_instantane(data)


import threading as _threading

# MISE A JOUR PERDUE (mesure 17/10) : la trace est un JSON lu, modifie et RECRIT en entier ; deux appels concurrents
# (CLAUDE, AGY et Codex en parallele) lisaient le meme instantane et le second effacait le premier -- la consultation de
# CLAUDE revenait a « il y a 9 h », le gate cognitif repondait « JAMAIS » a tort (et l'ecriture concurrente levait parfois
# PermissionError). Un verrou par processus (le hub) serialise lecture-modification-ecriture ; inter-processus : non couvert.
_VERROU_TRACE = _threading.RLock()


def _sous_verrou(fonction):
    import functools

    @functools.wraps(fonction)
    def gardee(*args, **kwargs):
        with _VERROU_TRACE:
            return fonction(*args, **kwargs)

    return gardee


@_sous_verrou
def noter_consultation(agent: str, question: str = "", resultat=None) -> None:
    """Retient AUSSI les fichiers des procedures proposees.

    LE MAILLON MANQUANT (question ouverte depuis le 2026-07-30). Consulter n'est
    pas reutiliser. Sans memoire de CE QUI A ETE PROPOSE, on ne peut pas
    distinguer :
        probleme -> introspect -> ancienne solution -> l'agent l'IGNORE -> reinvente
    de :
        probleme -> introspect -> ancienne solution -> l'agent la REUTILISE
    Dans les deux cas le compteur de consultations monte. Seul le rapprochement
    avec les fichiers reellement ecrits ensuite les separe.
    """
    d = _lire_trace()
    e = d.setdefault(str(agent or "INCONNU").upper(), {})
    e["derniere"] = time.time()
    e["question"] = str(question)[:160]
    e["consultations"] = int(e.get("consultations") or 0) + 1
    proposes: list = []
    if isinstance(resultat, dict):
        # Le perimetre HORS BUDGET d'abord : `procedures_connues` a pu etre vide
        # par le rogneur, `fichiers_procedures` ne l'est jamais.
        for f in resultat.get("fichiers_procedures") or []:
            if f not in proposes:
                proposes.append(f)
        for p in resultat.get("procedures_connues") or []:
            for f in p.get("fichiers") or []:
                if f not in proposes:
                    proposes.append(f)
    e["fichiers_proposes"] = proposes[:40]
    # PHASE 2 des gardes (owner 17/10 : « les garde fous doivent emaner du hub »). La trace juge aussi le DOMAINE : les
    # modules de la question et du rendu CUMULENT, horodates -- une consultation sur un autre sujet ne couvre plus un
    # module non consulte (mesure 17/10 : 3 fonctions ajoutees dans des modules jamais consultes).
    doms = e.get("domaines") if isinstance(e.get("domaines"), dict) else {}
    # Revue adverse de Codex (17/10, CONFIRME) : la QUESTION ne prouve rien -- y citer un module suffisait a passer le
    # gate. Seuls les domaines effectivement RENDUS par la consultation comptent.
    sources = [str(f) for f in proposes]
    if isinstance(resultat, dict):
        for m in resultat.get("modules_trouves") or []:
            if isinstance(m, dict):
                sources.append(str(m.get("chemin") or m.get("module") or ""))
        for s in resultat.get("symboles_trouves") or []:
            for df in (s.get("definitions") or []) if isinstance(s, dict) else []:
                if isinstance(df, dict):
                    sources.append(str(df.get("file") or ""))
    if isinstance(resultat, dict):
        # chemins vus avant le rognage par budget (introspect, NR test_gate_cognitif_rognage_budget_nr)
        sources.extend(str(f) for f in ((resultat.get("budget") or {}).get("vus") or []))
    for m in _domaines_de(" ".join(sources)):
        doms[m] = e["derniere"]
    # 28/11 (NR test_citer_un_module_dans_la_question_ne_prouve_pas_la_consultation) : `isinstance(resultat, dict)`
    # ne prouvait pas un RENDU -- {"fichiers_procedures": []} couvrait le module cite par la question.
    # Rendu = au moins une cle de TROUVAILLE non vide (memoire_active, injectee par le hook a chaque appel, n'en est pas).
    a_rendu = isinstance(resultat, dict) and (bool(sources) or any(resultat.get(k) for k in (
        "symboles_trouves", "modules_trouves", "litteraux_trouves", "procedures_connues",
        "fichiers_procedures", "fiches_memory", "enquetes_anterieures", "veille_et_lecons")))
    # Defaut 26/11 : un module reel nomme par la question mais sans symbole rendu (module recent, non indexe) laissait
    # le domaine PERIME malgre un introspect frais. Un nom ne couvre le domaine que si le fichier EXISTE dans app/ ou
    # tools/ ET que la consultation a rendu un resultat : un nom invente ou un appel sans rendu ne couvre rien.
    if a_rendu:
        e["rendu"] = e["derniere"]  # 09/12 : horodate d'une consultation qui a RENDU (preuve d'absence sans nom cite)
    if isinstance(resultat, dict):
        # 28/11 (choix owner, NR test_gate_cognitif_creation_absence_prouvee_nr) : un module NEUF ne pouvait jamais
        # etre couvert (ni rendu ni existant) -> toute creation etait refusee. Une consultation qui REND un resultat
        # sans citer le module, pour un fichier absent, PROUVE son absence : elle couvre la CREATION (anti-doublon fait).
        absences = e.get("absences") if isinstance(e.get("absences"), dict) else {}
        rendus = _domaines_de(" ".join(sources))
        for m in _domaines_de(question):
            if (ROOT / "tools" / (m + ".py")).is_file() or (ROOT / "app" / (m + ".py")).is_file():
                if a_rendu:  # module EXISTANT : un rendu vide ne le couvre pas (revue Codex 17/10)
                    doms[m] = e["derniere"]
            elif m not in rendus:
                absences[m] = e["derniere"]
        e["absences"] = dict(sorted(absences.items(), key=lambda kv: kv[1])[-100:])
    if len(doms) > 300:  # borne : les domaines les plus anciens partent au-dela de 300 par agent
        for k in sorted(doms, key=doms.get)[: len(doms) - 300]:
            del doms[k]
    e["domaines"] = doms
    _ecrire_trace(d)


def _domaines_de(texte: str) -> set:
    """Modules nommes dans un texte : `forge_x`, `forge_x.sync`, `tools/forge_x.py`, `core/supervisor.ts`."""
    import re as _re

    t = str(texte or "")
    noms = {m.lower() for m in _re.findall(r"\b((?:forge|nokido|hook|ci)_[A-Za-z0-9_]+)", t)}
    noms |= {m.lower() for m in _re.findall(r"([A-Za-z0-9_]+)\.(?:py|ts)\b", t)}
    return noms


def consultation_recente(agent: str, ttl: float = TTL_CONSULTATION_S) -> dict:
    """(vu, age). TROIS etats : consultee / jamais / trop ancienne."""
    e = _lire_trace().get(str(agent or "INCONNU").upper()) or {}
    derniere = float(e.get("derniere") or 0)
    if not derniere:
        return {"vu": False, "etat": "JAMAIS", "age_s": None}
    age = time.time() - derniere
    return {"vu": age <= ttl, "etat": "RECENTE" if age <= ttl else "PERIMEE",
            "age_s": round(age, 1), "question": e.get("question", "")}


def consultation_du_domaine(agent: str, chemin: str, ttl: float = TTL_CONSULTATION_S) -> dict:
    """(vu, etat, age_s) pour le DOMAINE de `chemin` (le module), par agent : JAMAIS / RECENTE / PERIMEE."""
    cible = Path(str(chemin).replace("\\", "/")).stem.lower()
    e = _lire_trace().get(str(agent or "INCONNU").upper()) or {}
    ts = (e.get("domaines") or {}).get(cible)
    if not ts:
        return {"vu": False, "etat": "JAMAIS", "age_s": None, "domaine": cible}
    age = time.time() - float(ts)
    return {"vu": age <= ttl, "etat": "RECENTE" if age <= ttl else "PERIMEE", "age_s": round(age, 1), "domaine": cible}


def mode_gardes_hub() -> str:
    """Interrupteur OWNER des gardes cote hub (LAFORGE_GARDES_HUB dans Nokido.env, decision owner 17/10) : 'refus' ou
    'observer' (defaut). Une valeur inconnue vaut 'observer' : jamais un refus fabrique par une faute de frappe."""
    import os as _os

    v = str(_os.environ.get("LAFORGE_GARDES_HUB") or "").strip().lower()
    return "refus" if v == "refus" else "observer"


def symboles_neufs(rel: str, contenu: str) -> tuple:
    """(creation, {noms}) : les def/class de PREMIER niveau qu'une ecriture ajoute a un .py de app/ ou tools/. Editer un
    symbole existant n'est pas en creer un -- sinon le garde devient un peage et on le desarme."""
    import ast as _ast

    chemin = Path(str(rel).replace("\\", "/"))
    if chemin.suffix != ".py" or not ({"app", "tools"} & set(chemin.parts)) or "tests" in chemin.parts:
        return (False, set())

    def noms(src):
        # Revue adverse de Codex (17/10, CONFIRME) : le premier niveau seul laissait passer une def imbriquee ou une
        # lambda affectee. Tout l'arbre est parcouru.
        try:
            arbre = _ast.parse(src)
        except (SyntaxError, ValueError):
            return set()
        trouves = set()
        for n in _ast.walk(arbre):
            if isinstance(n, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)):
                trouves.add(n.name)
            elif isinstance(n, _ast.Assign) and isinstance(n.value, _ast.Lambda):
                trouves |= {t.id for t in n.targets if isinstance(t, _ast.Name)}
        return trouves

    cible = chemin if chemin.is_absolute() else ROOT / chemin
    try:
        ancien = cible.read_text(encoding="utf-8") if cible.exists() else None
    except OSError:  # muet-ok : ancien illisible = on ne sait pas ce qui existait, on ne signale que du neuf PROUVE
        return (False, set())
    if ancien is None:
        return (True, noms(contenu))
    return (False, noms(contenu) - noms(ancien))


def _consultation_du_domaine(agent: str, chemin: str) -> dict:
    return consultation_du_domaine(agent, chemin)


def _absence_fraiche(agent: str, dom: str, ttl: float = TTL_CONSULTATION_S) -> bool:
    """Vrai si CET agent a, depuis `ttl`, une consultation qui a rendu un resultat sans jamais citer `dom` (absent)."""
    try:
        ts = ((_lire_trace().get(str(agent or "INCONNU").upper()) or {}).get("absences") or {}).get(str(dom).lower())
        return bool(ts) and (time.time() - float(ts)) <= ttl
    except (OSError, ValueError, TypeError):
        return False


def verdict_cognitif(agent: str, rel: str, contenu: str) -> str | None:
    """Gate COGNITIF (phase 2 cote hub, owner 17/10) : un symbole neuf, ou un fichier cree, dans app/ ou tools/ sans
    consultation de CE domaine par CET agent depuis 1 h. Mesure 17/10 : trois fonctions ajoutees dans des modules jamais
    consultes, dont un doublon (_partir_d_alpha = forge_worktree.sync). Rend le message, ou None.
    « COGNITIF : » = absence PROUVEE ; « COGNITIF INCONNU » = trace illisible, jamais un refus."""
    creation, nouveaux = symboles_neufs(rel, contenu)
    if not creation and not nouveaux:
        return None
    try:
        c = _consultation_du_domaine(agent, rel)
    except Exception as e:  # noqa: BLE001
        return "COGNITIF INCONNU : trace de consultation illisible (%s) -- consulter le domaine avant d'ecrire" % (
            type(e).__name__)
    if c.get("vu"):
        return None
    dom = Path(str(rel).replace("\\", "/")).stem
    # 28/11 (choix owner, NR test_gate_cognitif_creation_absence_prouvee_nr) : la CREATION d'un module neuf etait
    # impossible (ni rendu ni existant). Elle passe si une consultation FRAICHE de CET agent a prouve l'ABSENCE du module
    # (noter_consultation -> absences) ET si le contenu porte le protocole de creation (CLAUDE.md §3 : __FORGE_COLOR__
    # + « Pourquoi » l'existant ne convient pas). Citer un nom ne suffit toujours pas (revue Codex 17/10).
    # 09/12 : le delegue formule une question SANS nommer le module neuf -> aucune absence notee, creation refusee a
    # jamais. Cause prouvee (b). Une consultation FRAICHE qui a RENDU un resultat sans jamais couvrir `dom` (sinon
    # c.vu) prouve aussi l'absence d'un fichier qui n'existe ni dans app/ ni dans tools/ du depot. Fail-closed : sans
    # consultation rendue, ou si le module existe deja, rien ne change.
    def _rendu_frais() -> bool:
        try:
            ts = (_lire_trace().get(str(agent or "INCONNU").upper()) or {}).get("rendu")
            return bool(ts) and (time.time() - float(ts)) <= TTL_CONSULTATION_S
        except (OSError, ValueError, TypeError):
            return False

    _existe = (ROOT / "app" / (dom + ".py")).is_file() or (ROOT / "tools" / (dom + ".py")).is_file()
    if creation and not _existe and (_absence_fraiche(agent, dom) or _rendu_frais()) and "__FORGE_COLOR__" in str(contenu or "") \
            and "pourquoi" in str(contenu or "").lower():
        return None
    quoi = ("creation de %s" % rel) if creation else (
        "%d symbole(s) neuf(s) dans %s : %s" % (len(nouveaux), rel, ", ".join(sorted(nouveaux)[:5])))
    return ("COGNITIF : %s sans consultation du domaine %s par %s (%s) -- `introspect` sur ce domaine puis "
            "`tools/forge_retrieval_sweep.py %s` AVANT d'ecrire (anti-dup)" % (quoi, dom, agent, c.get("etat"), dom))


@_sous_verrou
def noter_edition(agent: str, avec_consultation: bool, chemin: str = "") -> None:
    """Compteurs du garde, ET le troisieme niveau : la REUTILISATION.

    Trois niveaux, jamais confondus :
      EXPOSITION    `introspect` est-il appele ?          -> consultations
      PERTINENCE    trouve-t-il une piste exploitable ?   -> fichiers_proposes
      REUTILISATION l'agent ecrit-il DANS cette piste ?   -> ici

    Une ecriture qui tombe dans un fichier propose est un indice FORT de
    reutilisation, pas une preuve : l'agent a pu y ecrire pour une autre raison.
    On compte donc `reutilisations` et `divergences` sans jamais les presenter
    comme un verdict.
    """
    d = _lire_trace()
    e = d.setdefault(str(agent or "INCONNU").upper(), {})
    cle = "editions_avec" if avec_consultation else "editions_sans"
    e[cle] = int(e.get(cle) or 0) + 1
    if avec_consultation and chemin:
        norm = str(chemin).replace("\\", "/")
        proposes = e.get("fichiers_proposes") or []
        touche = any(norm.endswith(p) or p.endswith(norm) for p in proposes)
        if proposes:
            e["reutilisations" if touche else "divergences"] = int(
                e.get("reutilisations" if touche else "divergences") or 0) + 1
    _ecrire_trace(d)


def taux_consultation() -> dict:
    """Le denominateur du garde : combien d'editions ont ete precedees d'une
    consultation. C'est ce chiffre qui autorisera (ou non) a passer au refus."""
    d = _lire_trace()
    avec = sum(int(v.get("editions_avec") or 0) for v in d.values())
    sans = sum(int(v.get("editions_sans") or 0) for v in d.values())
    total = avec + sans
    reut = sum(int(v.get("reutilisations") or 0) for v in d.values())
    div = sum(int(v.get("divergences") or 0) for v in d.values())
    juges = reut + div
    return {"editions": total, "avec_consultation": avec, "sans": sans,
            "taux_pct": round(100.0 * avec / total, 1) if total else None,
            "consultations": sum(int(v.get("consultations") or 0) for v in d.values()),
            # NIVEAU 3. `juges` est le DENOMINATEUR : une edition faite apres une
            # consultation qui n'a RIEN propose n'est ni une reutilisation ni une
            # divergence, elle n'est pas jugeable. La compter fausserait le taux.
            "reutilisations": reut, "divergences": div, "editions_jugeables": juges,
            "taux_reutilisation_pct": round(100.0 * reut / juges, 1) if juges else None,
            "agents": sorted(d)}


# ── mesurer ce que la reutilisation evite ───────────────────────────────────
# POINT ZERO fige le 2026-08-31, juste apres l'exposition du verbe et AVANT
# qu'un agent ait pu l'appeler. Miroir du fait `introspect_point_zero_20260831`
# au tableau noir. Les valeurs sont ecrites ICI pour que la mesure soit
# rejouable sans dependre d'un service : un indicateur qui exige que le hub
# tourne ne sera jamais relance le jour ou le hub est en panne.
POINT_ZERO = {"date": "2026-08-31", "appels": 70, "total": 16447}
_MATCH_INTROSPECTION = ("get_file_skeleton OR get_function_dependencies OR "
                        "forge_deep_explore OR deep_explore OR introspect")
BASE_DB = ROOT / "RAG" / "embeddings.db"


def _compter_appels(db: Path | None = None) -> dict:
    """(appels d'introspection, total des resultats d'outils) ou l'echec DIT.

    Rendre (0, 0) sur une base illisible ferait lire « aucun appel » la ou il
    faut lire « je n'ai pas pu compter » — le defaut que tout ce module combat.
    """
    chemin = db or BASE_DB
    if not chemin.exists():
        return {"lisible": False, "raison": "base absente (%s)" % chemin.name}
    try:
        import sqlite3  # noqa: PLC0415

        con = sqlite3.connect("file:%s?mode=ro" % chemin, uri=True, timeout=5)
        try:
            appels = con.execute(
                "SELECT COUNT(*) FROM rag_fts WHERE rag_fts MATCH ? "
                "AND domain='mcp_result'", (_MATCH_INTROSPECTION,)).fetchone()[0]
            total = con.execute(
                "SELECT COUNT(*) FROM rag_chunks WHERE domain='mcp_result'"
            ).fetchone()[0]
        finally:
            con.close()
    except Exception as exc:  # noqa: BLE001
        return {"lisible": False, "raison": "%s: %s" % (type(exc).__name__,
                                                        str(exc)[:80])}
    return {"lisible": True, "appels": int(appels), "total": int(total)}


def tendance(jours: int = 7, serie: Path | None = None) -> dict:
    """Taux MARGINAL de consultation sur les N derniers jours, depuis la serie.

    C'est la reponse a « est-ce que ca s'ameliore », que les cumuls ne peuvent pas
    donner. On compare deux instantanes : ce qui s'est passe ENTRE eux.

    Trois etats, jamais deux. `PAS_ASSEZ_DE_POINTS` (moins de deux instantanes) et
    `RIEN_A_MESURER` (aucune edition dans l'intervalle) ne se replient PAS sur
    « 0 % » : une tendance absente n'est pas une tendance nulle.
    """
    f = Path(serie) if serie else SERIE
    try:
        brut = f.read_text(encoding="utf-8").strip()
    except OSError as exc:  # noqa: BLE001 — ILLISIBLE n'est pas VIDE, on le DIT
        return {"mesure": "INCONNU",
                "raison": "serie illisible (%s)" % type(exc).__name__}
    points: list[dict] = []
    illisibles = 0
    for ligne in brut.split("\n"):
        if not ligne.strip():
            continue
        try:
            points.append(json.loads(ligne))
        except ValueError:
            illisibles += 1          # compte, pas ignore en silence
    if len(points) < 2:
        return {"mesure": "PAS_ASSEZ_DE_POINTS", "n_points": len(points),
                "lignes_illisibles": illisibles,
                "raison": "il faut au moins deux instantanes pour une tendance ; "
                          "la serie commence le jour de sa pose"}
    borne = time.time() - jours * 86400
    fenetre = [p for p in points if float(p.get("ts") or 0) >= borne] or points[-2:]
    par_agent: dict = {}
    for p in fenetre:
        par_agent.setdefault(p.get("agent", "?"), []).append(p)
    out: dict = {"mesure": "OK", "jours": jours, "n_points": len(points),
                 "lignes_illisibles": illisibles, "agents": {}}
    for agent, pts in par_agent.items():
        if len(pts) < 2:
            out["agents"][agent] = {"mesure": "PAS_ASSEZ_DE_POINTS", "n": len(pts)}
            continue
        a, b = pts[0], pts[-1]
        d_ed = int(b.get("editions") or 0) - int(a.get("editions") or 0)
        d_av = int(b.get("editions_avec") or 0) - int(a.get("editions_avec") or 0)
        if d_ed <= 0:
            out["agents"][agent] = {"mesure": "RIEN_A_MESURER", "editions": d_ed,
                                    "du": a.get("jour"), "au": b.get("jour")}
            continue
        out["agents"][agent] = {
            "mesure": "OK", "du": a.get("jour"), "au": b.get("jour"),
            "editions": d_ed, "avec_consultation": d_av,
            "taux_marginal_pct": round(100.0 * d_av / d_ed, 1),
            # Le cumul est donne A COTE, jamais a la place : c'est lui qui
            # dilue le present dans le passe.
            "taux_cumule_pct": round(
                100.0 * int(b.get("editions_avec") or 0) / max(int(b.get("editions") or 0), 1), 1),
        }
    return out


def bilan(db: Path | None = None) -> dict:
    """Le verbe est-il ADOPTE ? Et la memoire sert-elle a quelque chose ?

    DEUX INDICATEURS, ET UNE PRECAUTION DE METHODE.

    1. ADOPTION — part de l'introspection dans les appels d'outils. Compare au
       point zero par le taux MARGINAL, sur les appels APPARUS DEPUIS, et non
       par le pourcentage cumule : un cumul sur 16 447 lignes bouge de facon
       glaciale et masquerait une adoption reelle pendant des semaines.
    2. REUTILISATION — part des editions precedees d'une consultation.

    TROIS ETATS, jamais deux : ADOPTE / EN HAUSSE / STAGNANT, plus
    NON MESURABLE quand la base est illisible ou qu'aucun appel nouveau n'a ete
    enregistre. Une stagnation prouverait que le probleme n'etait pas
    l'exposition — et il faudrait alors chercher ailleurs plutot que d'ajouter
    un organe de plus.
    """
    c = _compter_appels(db)
    base_pct = 100.0 * POINT_ZERO["appels"] / POINT_ZERO["total"]
    _t = taux_consultation()
    res = {"point_zero": dict(POINT_ZERO), "base_pct": round(base_pct, 2),
           "reutilisation": _t,
           # INDICATEUR VIVANT. Mesure du 2026-08-31 : le domaine `mcp_result`
           # n'a pas grandi d'une ligne malgre des dizaines d'appels d'outils
           # dans la journee — le denominateur historique n'a plus d'emetteur.
           # Un indicateur branche sur un signal que personne n'emet reste a
           # zero pour toujours et se lit « aucune adoption », ce qui est faux.
           # Le compteur de consultations, lui, est ecrit a chaque appel du
           # verbe depuis aujourd'hui : c'est le seul chiffre qui bouge.
           "adoption_live": {"consultations": _t.get("consultations", 0),
                             "source": "sandbox/introspect_trace.json",
                             "depuis": POINT_ZERO["date"]}}
    try:
        sys.path.insert(0, str(ROOT))
        from nokido_agent.tools.forge_success_oplog import entrees as _entrees  # noqa: PLC0415

        etats: dict = {}
        for e in _entrees():
            etats[e.get("etat", "?")] = etats.get(e.get("etat", "?"), 0) + 1
        res["memoire_procedurale"] = etats
    except Exception as exc:  # noqa: BLE001
        res["memoire_procedurale"] = {"illisible": type(exc).__name__}

    # LA TENDANCE, seule capable de dire si ca s'ameliore. Elle vient de la serie
    # datee, pas du domaine RAG dont les lignes n'ont pas de `created_at`.
    res["tendance_7j"] = tendance(7)

    if not c.get("lisible"):
        res.update({"verdict": "NON MESURABLE", "raison": c.get("raison")})
        return res
    d_appels = c["appels"] - POINT_ZERO["appels"]
    d_total = c["total"] - POINT_ZERO["total"]
    res.update({"maintenant": {"appels": c["appels"], "total": c["total"]},
                "delta_appels": d_appels, "delta_total": d_total})
    if d_total <= 0:
        res.update({"verdict": "NON MESURABLE",
                    "raison": "le domaine `mcp_result` n'a pas grandi depuis le "
                              "point zero : son emetteur est mort. Ce n'est PAS "
                              "une absence d'adoption — lire `adoption_live`, "
                              "seul compteur dont l'ecriture est prouvee."})
        return res
    marginal = 100.0 * max(d_appels, 0) / d_total
    res["taux_marginal_pct"] = round(marginal, 2)
    # Seuils DECLARES : 5x le taux de depart pour parler d'adoption, sinon
    # « en hausse » reste une variation qui peut n'etre que du bruit.
    if marginal >= 5 * base_pct:
        res["verdict"] = "ADOPTE"
    elif marginal > base_pct:
        res["verdict"] = "EN HAUSSE"
    else:
        res["verdict"] = "STAGNANT"
    return res


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Interroge le corps avant d'agir.")
    ap.add_argument("query", nargs="*")
    ap.add_argument("--budget", type=int, default=2000)
    ap.add_argument("--taux", action="store_true",
                    help="rend le taux d'editions precedees d'une consultation")
    ap.add_argument("--bilan", action="store_true",
                    help="adoption du verbe et reutilisation, contre le point zero")
    a = ap.parse_args()
    if a.bilan:
        print(json.dumps(bilan(), ensure_ascii=False, indent=1))
        return 0
    if a.taux:
        print(json.dumps(taux_consultation(), ensure_ascii=False, indent=1))
        return 0
    if not a.query:
        ap.print_help()
        return 2
    print(json.dumps(introspect(" ".join(a.query), a.budget),
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
