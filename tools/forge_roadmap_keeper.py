#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""forge_roadmap_keeper.py — OrganAgent : TENUE + PRÉSENTATION de la ROADMAP vivante.

Directive user : un AGENT DÉDIÉ tient (maintient à jour) ET présente la roadmap.
Sous contrat OrganAgent (cf. blackboard architecture_rules:organ_agent_contract).

FÉDÈRE l'existant (anti-dup, ne réimplémente RIEN) :
  - TENUE / regen   -> forge_roadmap_synth (collecte RAG+docs anchors -> buckets ->
                       reduce -> ROADMAP.md). Override groq quand l'iGPU local est lent.
  - PRÉSENTATION    -> rend le doc canon en VUES : full / terse / prio / status / delta.
  - STATUT          -> parse les items P0/P1/P2 + état (done/wip/open) du markdown.

ANTI-DUP justifié : forge_roadmap_synth = GÉNÉRATION de contenu (un script one-off, pas
un owner) ; forge_cowork (secrétaire) = lifecycle de PROJETS-docs, PAS la roadmap
stratégique. Ce keeper = l'OWNER + presenter dédié de docs/ROADMAP.md, sous contrat
OrganAgent. Pattern keeper repris de forge_docker_keeper / forge_watch_agent_worker.

CLI :
  --regen [--fast groq] [--ctx run_job|trusted]   TENUE (régénère le doc, déportable)
  --present [full|terse|prio|status|delta]         PRÉSENTATION (lecture, ~instantané)
  --status                                         compteurs P0/P1/P2 × état
  --contract                                       expose le contrat OrganAgent (JSON)
  (sans argument) = --regen --fast groq            défaut quand lancé détaché (run_job)
"""
from __future__ import annotations

import argparse
import asyncio
import inspect
import json
import logging
import os
import re
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
# 10/12 (rejeu e86238f89, shards) : la garde testait ROOT/app et ROOT/tools mais inserait ROOT. Sous PYTHONPATH=ROOT/app
# (pose par ci_local pour ses shards, herite par ce sous-processus) ROOT n'etait jamais insere : ni `nokido_agent` ni
# `app` importables. On teste ce qu'on insere.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from nokido_agent.app import forge_goap as _forge_goap
    from nokido_agent.app.forge_goap import (
        PlanTree,
        decompose_goal,
        persist_plan,
        plafonner_plan,
    )
except ImportError:  # repli checkout : le pont nokido_agent n'existe pas
    from app import forge_goap as _forge_goap
    from app.forge_goap import (
        PlanTree,
        decompose_goal,
        persist_plan,
        plafonner_plan,
    )

_ORIG_GOAP_FNS = {
    "decompose_goal": decompose_goal,
    "plafonner_plan": plafonner_plan,
    "persist_plan": persist_plan,
}

CANON = ROOT / "docs" / "ROADMAP.md"                       # source de vérité (git)
GEN = ROOT / "docs" / "ROADMAP.gen.md"                     # nom de regen (évite la race)
WORKSPACE_GEN = ROOT / "sandbox" / "workspace" / "ROADMAP.gen.md"  # redirect run_job
PREV = ROOT / "sandbox" / "workspace" / "roadmap_prev.md"  # snapshot pour --delta
ARBRE_JSON = ROOT / "docs" / "roadmap_arbre.json"  # arbre d'évolution (UI web)
# Carte RELISIBLE des dependances que le texte du SSoT n'ecrit pas sous forme de cle (19/10 : 26 citations pour 140 items).
CARTE_DEPENDANCES = ROOT / "docs" / "roadmap_dependances.json"
_ETATS_ARBRE = ("CLOS", "PARTIEL", "OUVERT", "DECISION_OWNER", "OWNER_PLANIFIE",
                "GELE", "SANS_MARQUEUR")

# Contrat OrganAgent (organisme d'agents). Le keeper est un AGENT (état+proactif+autonome).
CONTRACT = {
    "agent": "ROADMAP_KEEPER",
    "organ": "observability/governance",          # gouvernance de trajectoire (SNP)
    "modalities": ["text", "markdown"],
    "proactive_triggers": ["post_commit", "new_anchor", "schedule_daily", "on_request"],
    "poolable": False,                            # keeper UNIQUE (single source de vérité)
    "connects_to": ["forge_roadmap_synth", "forge_knowledge_concierge(portier)",
                    "forge_postal(facteur)", "RAG(domain=reference)", "blackboard"],
    "owns": "docs/ROADMAP.md",
    "verbs": ["regen", "present", "status", "contract"],
}

# Marqueurs d'état tolérés dans le markdown (robuste aux variantes de rendu).
_DONE = ("✅", "[x]", "[X]", "(done)", "DONE", "LIVRÉ", "FAIT")
_WIP = ("🔄", "[~]", "[/]", "(wip)", "WIP", "EN COURS", "IN-PROGRESS")
_OPEN = ("⬜", "[ ]", "(open)", "TODO", "RESTE", "OUVERT")
_PRIOS = ("P0", "P1", "P2", "P3")


def _doc_path() -> Path:
    """Chemin du doc à présenter : canon (git) d'abord, sinon la regen déportée."""
    for p in (CANON, GEN, WORKSPACE_GEN):
        if p.exists() and p.stat().st_size > 0:
            return p
    return CANON


# ── TENUE ────────────────────────────────────────────────────────────────────
def regen(fast: str = "groq", ctx: str | None = None) -> dict:
    """Régénère la roadmap via forge_roadmap_synth (FÉDÉRATION). Override `fast` (groq)
    quand l'iGPU est trop lent ; le local reste le défaut souverain du synth. Écrit sous
    un nom distinct (ROADMAP.gen.md) pour ne PAS entrer en collision avec un autre run."""
    import os
    os.environ["LAFORGE_SYNTH_FAST"] = fast or ""
    if ctx:
        os.environ["LAFORGE_CTX"] = ctx
    from nokido_agent.tools import forge_roadmap_synth as synth
    synth.OUT = GEN  # nom de regen distinct (writable_path redirige en sandbox si déporté)
    try:
        from nokido_agent.app.forge_resolver import writable_path
        eff, _red = writable_path(GEN, context=os.environ.get("LAFORGE_CTX", "run_job"))
    except Exception:  # noqa: BLE001
        eff = GEN
    rc = synth.main()
    return {"rc": rc, "written": str(eff), "fast": fast}


def promote() -> dict:
    """Promeut la regen (ROADMAP.gen.md) vers le canon docs/ROADMAP.md. À exécuter EN
    contexte inscriptible-repo (trusted/user) ; le sandbox déporté ne peut pas écrire docs/."""
    src = GEN if GEN.exists() else WORKSPACE_GEN
    if not (src.exists() and src.stat().st_size > 0):
        return {"ok": False, "reason": f"aucune regen à promouvoir ({src})"}
    if CANON.exists():
        PREV.parent.mkdir(parents=True, exist_ok=True)
        PREV.write_text(CANON.read_text("utf-8", "ignore"), encoding="utf-8")  # snapshot delta
    CANON.write_text(src.read_text("utf-8", "ignore"), encoding="utf-8")
    return {"ok": True, "promoted_from": str(src), "canon": str(CANON)}


# ── PRÉSENTATION ──────────────────────────────────────────────────────────────
def _classify_state(line: str) -> str:
    u = line.upper()
    if any(m.upper() in u for m in _DONE):
        return "done"
    if any(m.upper() in u for m in _WIP):
        return "wip"
    if any(m.upper() in u for m in _OPEN):
        return "open"
    return "item"


def _render(text: str, view: str = "terse") -> str:
    """Fonction PURE de rendu (testable sans I/O). Vues sur le markdown roadmap."""
    if not text.strip():
        return "[roadmap vide — lancer `--regen`]"
    lines = text.splitlines()
    if view == "full":
        return text
    if view in ("terse", "prio"):
        keep = [ln for ln in lines
                if ln.lstrip().startswith("#")
                or any(p in ln for p in _PRIOS) or "⭐" in ln]
        if view == "terse":
            return "\n".join(keep) if keep else text[:1500]
        # prio : regroupe par priorité
        buckets = {p: [] for p in _PRIOS}
        other = []
        for ln in keep:
            hit = next((p for p in _PRIOS if p in ln), None)
            (buckets[hit] if hit else other).append(ln.strip())
        out = []
        for p in _PRIOS:
            if buckets[p]:
                out.append(f"### {p}")
                out.extend(f"  {x}" for x in buckets[p])
        return "\n".join(out) if out else "\n".join(keep)
    if view == "status":
        return json.dumps(_status(text), ensure_ascii=False, indent=2)
    if view == "delta":
        prev = PREV.read_text("utf-8", "ignore") if PREV.exists() else ""
        cur_set = {ln.strip() for ln in lines if ln.strip()}
        prev_set = {ln.strip() for ln in prev.splitlines() if ln.strip()}
        added = sorted(cur_set - prev_set)[:40]
        removed = sorted(prev_set - cur_set)[:40]
        return ("## Δ depuis le dernier snapshot\n+ "
                + "\n+ ".join(added) + ("\n- " + "\n- ".join(removed) if removed else ""))
    return text


def _status(text: str) -> dict:
    """Compteurs : items (bullets) par priorité × état. La priorité vient de la SECTION
    courante (header `## P0…`) ou, à défaut, d'un token prio inline dans le bullet."""
    counts = {p: {"done": 0, "wip": 0, "open": 0, "item": 0} for p in _PRIOS}
    total = {"done": 0, "wip": 0, "open": 0, "item": 0}
    cur = None
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("#"):
            cur = next((p for p in _PRIOS if p in ln), None)  # section prio (ou None)
            continue
        if not (s.startswith("-") or s.startswith("*") or s.startswith("+")):
            continue
        prio = next((p for p in _PRIOS if p in ln), cur)  # inline > section
        st = _classify_state(ln)
        total[st] += 1
        if prio:
            counts[prio][st] += 1
    return {"by_priority": counts, "total": total,
            "doc": str(_doc_path()), "exists": _doc_path().exists()}


def present(view: str = "terse") -> str:
    if view == "verified":
        v = verify()
        return ("## Registre intent VÉRIFIÉ — " + json.dumps(v["counts"], ensure_ascii=False)
                + f"\n\n### 🔴 DEAD (intention → module ABSENT = stub/oublié) [{len(v['dead'])}]\n"
                + "\n".join(f"- {x['src']}:{x['line']} {x['refs']} — {x['text']}" for x in v["dead"][:60])
                + f"\n\n### 🟡 DONE? (réf existe → clore l'intention) [{len(v['done_to_close'])}]\n"
                + "\n".join(f"- {x['src']}:{x['line']} {x['refs']}" for x in v["done_to_close"][:60]))
    p = _doc_path()
    if not (p.exists() and p.stat().st_size > 0):
        return "[roadmap absente — lancer `forge_roadmap_keeper --regen`]"
    return _render(p.read_text("utf-8", "ignore"), view)


def status() -> dict:
    p = _doc_path()
    if not (p.exists() and p.stat().st_size > 0):
        return {"exists": False, "doc": str(p)}
    return _status(p.read_text("utf-8", "ignore"))


# ── ARBRE D'ÉVOLUTION (UI web) ────────────────────────────────────────────────
# Marqueur lu UNIQUEMENT en TÊTE du texte du fait, après un préfixe de priorité
# éventuel (`P0: [PARTIEL ...]`) — même piège que `etat_roadmap` du SSoT : chercher
# le marqueur au fil du texte fermerait un chantier par le mot « fait » de la
# phrase qui le décrit (minage regex sur de la prose, mesuré le 2026-07-22).
# Livré par OPENCODE_NEMOTRON (job_094dea4e), intégré et relu par CLAUDE le 18/10.
_ARBRE_MARQUEUR = re.compile(r"^(?:P[012]\s*[:\-]\s*)?\[([^\]]{0,60})")
_PRIO_ARBRE = re.compile(r"(?<![A-Za-z0-9])P([012])(?![0-9])", re.I)
# 24/10 : 5 variantes (RESTE = / RESTE : / (5) RESTE : / EN COURS : / Ensuite :).
_RESTE_ARBRE = re.compile(r"(?:\(\d+\)\s*)?(?:reste|en\s+cours|ensuite)\s*[=:]", re.I)
_CLOTURE_ARBRE = re.compile(r"^(CLOS|FAIT|LIVRE|RESOLU|TERMINE|FERME)\b")


def _mot_normalise(mot: str) -> str:
    """Majuscules + accents ASCII (patron `etat_roadmap` du SSoT)."""
    return (mot.upper().replace("É", "E").replace("È", "E").replace("Ê", "E")
            .replace("À", "A").replace("Â", "A").replace("Î", "I")
            .replace("Ô", "O").replace("Û", "U").replace("Ï", "I"))


def _etat_arbre(texte) -> str:
    """État déclaré par le marqueur en TÊTE du texte, ou SANS_MARQUEUR.

    LISTE BLANCHE : seul un marqueur reconnu qualifie l'item. Absence de marqueur,
    marqueur inconnu, texte vide ou non-str : SANS_MARQUEUR — jamais CLOS. Clore
    par défaut fermerait des chantiers vivants ; c'est le mode d'échec que la
    doctrine sémantique du dépôt interdit (cf. `etat_roadmap`, SSoT).
    Cohérence famille de clôture avec `_ROADMAP_CLOTURE` de forge_ssot_maintainer.
    """
    if not texte or not isinstance(texte, str):
        return "SANS_MARQUEUR"
    # 19/10 : « [DECISION 19/10 ~15 h, decision owner ...] » consigne une decision PRISE, pas un etat : l'etat se lit
    # dans le segment qui suit (11 items rendus SANS_MARQUEUR par ce prefixe). [DECISION OWNER ...] n'est pas touche.
    t = re.sub(r"^P[012]\s*[:\-]\s*", "", texte.strip())
    while re.match(r"^\[DECISION\s+\d", t, re.I) and "]" in t:
        t = t[t.index("]") + 1:].lstrip()
    m = _ARBRE_MARQUEUR.match(t)
    if not m:
        return "SANS_MARQUEUR"
    mot = _mot_normalise(m.group(1).strip())
    if _CLOTURE_ARBRE.match(mot):
        return "CLOS"
    if re.match(r"^(PARTIEL|PARTIAL)\b", mot):
        return "PARTIEL"
    if mot.startswith("DECISION OWNER"):
        return "DECISION_OWNER"
    # `OWNER[\s_-]?PLANIFI` : attrape [OWNER-PLANIFIE]/[OWNER PLANIFIE]/[OWNER_PLANIFIE]
    # mais PAS `[OWNER 2026-...]` (un simple espace suivi d'un chiffre n'est pas
    # un marqueur de planification).
    if re.match(r"^OWNER[\s_-]?PLANIFI", mot):
        return "OWNER_PLANIFIE"
    if re.match(r"^(GELE|SANS OBJET)", mot):
        return "GELE"
    # 22/10 : un item NEUF « [OUVERT ...] » sortait SANS_MARQUEUR, donc hors du plan (les P0 du 21/10 inclus).
    if re.match(r"^(OUVERT|EN COURS|A FAIRE)\b", mot):
        return "OUVERT"
    if re.match(r"^A DECIDER\b", mot) or (re.match(r"^(PROPOSE|EVALUE)\b", mot) and "A VALIDER" in mot):
        return "DECISION_OWNER"
    return "SANS_MARQUEUR"


def _priorite_arbre(cle, texte) -> str:
    """P0/P1/P2 lu dans la clé d'abord (P0_audit…, p2_ctl…), sinon dans le texte ; "" sinon."""
    for src in (cle, texte):
        if src:
            m = _PRIO_ARBRE.search(str(src))
            if m:
                return "P" + m.group(1)
    return ""


def lire_structure(valeur):
    """Dict du canal roadmap_item si la valeur est un JSON intent=ROADMAP_ITEM, sinon None (prose)."""
    if isinstance(valeur, dict):
        d = valeur
    elif isinstance(valeur, str) and valeur.lstrip().startswith("{"):
        try:
            d = json.loads(valeur)
        except ValueError:
            return None
    else:
        return None
    return d if isinstance(d, dict) and d.get("intent") == "ROADMAP_ITEM" else None


def _etat_json(valeur):
    """`etat` d'une valeur JSON (tout intent, casse ignoree) s'il est un etat de l'arbre, sinon None.

    Le decompte SSoT lit `etat` dans tout JSON ; l'arbre ne le lisait que pour ROADMAP_ITEM et sensible a la casse
    (4 items SANS_MARQUEUR le 13/11). Liste blanche : un etat inconnu rend None, jamais devine."""
    if not (isinstance(valeur, str) and valeur.lstrip().startswith("{")):
        return None
    try:
        d = json.loads(valeur)
    except ValueError:
        return None
    etat = str(d.get("etat") or "").strip().upper() if isinstance(d, dict) else ""
    return etat if etat in _ETATS_ARBRE else None


def extraire_reste(texte) -> list:
    """Reste sous forme de liste ; non parse -> ["ILLISIBLE"] (jamais devine)."""
    r = _reste_arbre(texte)
    return [r] if r else ["ILLISIBLE"]


def structurer(texte, cle="") -> dict:
    """Prose -> dict roadmap_item. L'etat est LU (_etat_arbre), jamais change ; texte d'origine conserve."""
    return {"intent": "ROADMAP_ITEM", "etat": _etat_arbre(texte), "prio": _priorite_arbre(cle, texte),
            "titre": re.sub(r"\s+", " ", re.sub(r"^P[012]\s*[:\-]\s*", "", str(texte or "").strip()))[:120],
            "reste": extraire_reste(texte), "preuve": (_SHA_RE.findall(str(texte or "")) or [""])[0],
            "texte": str(texte or "")}


def migrer_structurer(faits, ecrire=None, dry_run=True) -> dict:
    """Migration --structurer : DRY-RUN par defaut. `ecrire(cle, json)` n'est appele que si dry_run=False."""
    a_migrer, ecrits = [], 0
    for f in faits or []:
        val = f.get("value") or ""
        if lire_structure(val) is not None:
            continue
        a_migrer.append(str(f.get("key") or ""))
        if not dry_run and ecrire:
            ecrire(f.get("key"), json.dumps(structurer(val, str(f.get("key") or "")), ensure_ascii=False))
            ecrits += 1
    return {"dry_run": bool(dry_run), "a_migrer": len(a_migrer), "cles": a_migrer[:50], "ecrits": ecrits}


def _reste_arbre(texte) -> str:
    """Texte après la PREMIÈRE occurrence de « reste = » (insensible casse), coupé au
    premier « ] » suivant si présent, borné à 200 caractères ; "" si absent."""
    if not texte or not isinstance(texte, str):
        return ""
    m = _RESTE_ARBRE.search(texte)
    if not m:
        return ""
    suite = texte[m.end():]
    crochet = suite.find("]")
    if crochet != -1:
        suite = suite[:crochet]
    return suite.strip()[:200]


# --- Quality gate CLOS : le MOTEUR D'ETAT refuse une transition sans preuve (cf. task-orchestrator
# AdvanceService.kt:856-889, GateId.NOTE -> GateBlocked(missingNotes) ; le prompt ne decide pas). ---
CLOS_JOURNAL = ROOT / "sandbox" / "workspace" / "roadmap_clos_refus.log"
_SHA_RE = re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{7,40}(?![0-9A-Za-z])")
_NR_RE = re.compile(r"(?:tests/(?:nr/)?)?(test_[A-Za-z0-9_]+?(?:_nr)?\.py)")


def _sha_existe(sha, root) -> bool:
    import subprocess
    try:
        # safe.directory : le hub et les jobs tournent sous un compte qui n'est PAS proprietaire du depot ;
        # sans lui git refuse (dubious ownership) et TOUT CLOS paraissait sans preuve (mesure 24/10).
        r = subprocess.run(["git", "-c", "safe.directory=*", "cat-file", "-e", sha + "^{commit}"], cwd=str(root),
                           capture_output=True, timeout=15)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _commit_porte_un_test(sha, root) -> bool:
    """Le commit cite modifie-t-il tests/ ? Recensement 24/10 : 112/127 CLOS sans preuve, dont des items dont
    les commits PORTENT leurs NR sans que le texte nomme le fichier -- le NR est dans le commit."""
    import subprocess
    try:
        r = subprocess.run(["git", "-c", "safe.directory=*", "show", "--name-only", "--format=", sha],
                           cwd=str(root), capture_output=True, text=True, errors="replace", timeout=15)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and any(l.startswith("tests/") for l in r.stdout.splitlines())


def _livrables_contrat(texte):
    mq = "[LIVRABLE_CONTRAT]"
    out = []
    i = texte.find(mq)
    if i < 0:
        return out
    try:
        obj, _ = json.JSONDecoder().raw_decode(texte[i + len(mq):].lstrip())
    except ValueError:
        return out
    # Contrat canonique emis et juge par forge_task_executor : {"type": ..., "chemins": [...]}.
    # "livrable" (format de la livraison d'origine, qu'aucun emetteur ne produit) reste lu en repli.
    liv = obj.get("chemins", obj.get("livrable")) if isinstance(obj, dict) else None

    def _coll(v):
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, dict):
            for x in v.values():
                _coll(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                _coll(x)
    _coll(liv)
    return out


def preuve_cloture(texte, root=None):
    """(ok, motif) : sha de commit EXISTANT (git cat-file) + (NR nomme present dans tests/ OU artefact
    [LIVRABLE_CONTRAT] existant, verifie par forge_mesure.artefact_reference)."""
    root = Path(root) if root else ROOT
    texte = texte if isinstance(texte, str) else ""
    shas = _SHA_RE.findall(texte)
    if not shas:
        return False, "aucun sha de commit cite"
    if not any(_sha_existe(s, root) for s in shas):
        return False, "sha de commit inexistant dans le depot"
    for nom in _NR_RE.findall(texte):
        if any(root.joinpath("tests", sub, nom).is_file() for sub in ("nr", "")):
            return True, "sha + NR present"
    for s in shas:
        if _sha_existe(s, root) and _commit_porte_un_test(s, root):
            return True, "sha d'un commit qui porte son test"
    from app.forge_mesure import artefact_reference
    for chemin in _livrables_contrat(texte):
        p = Path(chemin)
        p = p if p.is_absolute() else root / p
        if artefact_reference(p).statut_lu(__import__("time").time()) == "VALEUR":
            return True, "sha + artefact LIVRABLE_CONTRAT"
    return False, "ni NR present dans tests/ ni artefact LIVRABLE_CONTRAT existant"


def etat_affiche(texte, root=None) -> str:
    """Etat pour l'AFFICHAGE : un CLOS sans preuve devient CLOS_SANS_PREUVE (rien n'est reecrit)."""
    etat = _etat_arbre(texte)
    if etat == "CLOS" and not preuve_cloture(texte, root)[0]:
        return "CLOS_SANS_PREUVE"
    return etat


def _bb_read_zone(zone, **kw):
    """Lecture tolérante d'une zone du tableau noir, compatible avec un monkeypatch de
    `read_zone` (module) OU de `_conn().read_zone` (connexion factice)."""
    try:
        from nokido_agent.app import forge_swarm_blackboard as _bb
    except ImportError:  # repli checkout
        import app.forge_swarm_blackboard as _bb
    # 0) attribut sur la fonction `_conn` elle-meme
    try:
        rz = getattr(_bb._conn, "read_zone", None)
        if callable(rz):
            try:
                raw = rz(zone, **kw)
            except TypeError:
                raw = rz(zone)
            if isinstance(raw, dict):
                raw = raw.get("facts", raw.get("items", []))
            return list(raw) if isinstance(raw, (list, tuple)) else ([raw] if raw else [])
    except Exception:  # noqa: BLE001
        __import__("logging").getLogger(__name__).debug("preuve doublon : lecteur injecte illisible", exc_info=True)
    # 1) connexion factice éventuelle
    try:
        c = _bb._conn()
        rz = getattr(c, "read_zone", None)
        if callable(rz):
            try:
                raw = rz(zone, **kw)
            except TypeError:
                raw = rz(zone)
            if isinstance(raw, dict):
                raw = raw.get("facts", raw.get("items", []))
            return list(raw) if isinstance(raw, (list, tuple)) else ([raw] if raw else [])
    except Exception:  # noqa: BLE001
        __import__("logging").getLogger(__name__).debug("preuve doublon : connexion de lecture illisible", exc_info=True)
    # 2) module-level (peut être monkeypatché)
    try:
        raw = _bb.read_zone(zone, **kw)
    except TypeError:
        raw = _bb.read_zone(zone)
    if isinstance(raw, dict):
        raw = raw.get("facts", raw.get("items", []))
    return list(raw) if isinstance(raw, (list, tuple)) else ([raw] if raw else [])


def _doublon_cible(zone: str, cle: str) -> tuple:
    """Vérifie qu'une cible `bb:<zone>/<cle>` existe au tableau noir ET est CLOS.

    Renvoie (ok, motif). Cible absente ou non close => refus nommé.
    """
    items = _bb_read_zone(zone, key=cle)
    if not items:
        items = _bb_read_zone(zone)
    matches = [it for it in items if isinstance(it, dict) and str(it.get("key", "")) == str(cle)]
    if not matches:
        return False, "doublon : cible bb:%s/%s absente du tableau noir" % (zone, cle)
    val = matches[0].get("value") if isinstance(matches[0], dict) else None
    if val is None and isinstance(matches[0], dict):
        val = matches[0].get("fact")
    etat = ""
    if isinstance(val, dict):
        etat = str(val.get("etat") or "").strip().upper()
    elif isinstance(val, str):
        try:
            obj = json.loads(val)
            if isinstance(obj, dict):
                etat = str(obj.get("etat") or "").strip().upper()
        except (ValueError, TypeError):
            etat = ""
        if not etat:
            # Marqueur TEXTE (« P0: [CLOS ...] ») : l'analyseur du module. Mesure 16/11 : l'appel visait
            # `etat_roadmap_fin`, jamais importe ici -> NameError avale -> doublon vers une cible close
            # refuse « non close (INCONNU) ».
            etat = _etat_arbre(val)
    if not etat:
        etat = _etat_arbre(str(val) if val is not None else "")
    if etat == "CLOS":
        return True, "doublon : cible bb:%s/%s est CLOS" % (zone, cle)
    return False, "doublon : cible bb:%s/%s non close (%s)" % (zone, cle, etat or "INCONNU")


_DOUBLON_RE = re.compile(r"DOUBLON\s*->\s*bb:([A-Za-z_]+)/([^\s,;\])]+)")


def _etat_garde(texte) -> str:
    """État CLOS-aware pour la garde : comprend les ROADMAP_ITEM JSON (champ `etat`)
    ET les marqueurs crochet `[CLOS ...]`. Renvoie 'CLOS' si l'un ou l'autre le dit."""
    clos = False
    try:
        from nokido_agent.app import forge_ssot_maintainer as _ssm
    except ImportError:  # repli checkout
        try:
            import forge_ssot_maintainer as _ssm
        except Exception:  # noqa: BLE001
            _ssm = None
    if _ssm is not None:
        try:
            if getattr(_ssm, "etat_roadmap_fin", None) is not None and _ssm.etat_roadmap_fin(texte) == "CLOS":
                clos = True
        except Exception:  # noqa: BLE001
            __import__("logging").getLogger(__name__).debug("preuve doublon : etat_roadmap_fin illisible", exc_info=True)
    if _etat_arbre(texte) == "CLOS":
        clos = True
    return "CLOS" if clos else _etat_arbre(texte)


def exiger_preuve_cloture(ancien, nouveau, root=None, journal=None):
    """Garde de transition : passer vers CLOS sans preuve est REFUSE (motif nomme, journalise).

    Étendu (16/11) : une cloture de DEDUPLICATION legitime (`DOUBLON -> bb:<zone>/<cle>`)
    est acceptee SEULEMENT si la cible existe au tableau noir ET est CLOS.
    """
    if _etat_garde(nouveau) != "CLOS" or _etat_garde(ancien) == "CLOS":
        return True, "non gardee"
    # Deduplication legitime : DOUBLON -> bb:<zone>/<cle>
    m = _DOUBLON_RE.search(str(nouveau or ""))
    if m:
        zone, cle = m.group(1), m.group(2).rstrip(".,;:!?)]}")
        ok, motif = _doublon_cible(zone, cle)
        if ok:
            return True, motif
        # refus nomme (pas de repli sur le sha)
        try:
            j = Path(journal) if journal else CLOS_JOURNAL
            j.parent.mkdir(parents=True, exist_ok=True)
            with open(j, "a", encoding="utf-8") as f:
                f.write("%s refus CLOS : %s | %s\n" % (datetime.now(timezone.utc).isoformat(), motif,
                                                       str(nouveau)[:120].replace("\n", " ")))
        except OSError as exc:
            motif = "%s (journal du refus NON ecrit : %s)" % (motif, type(exc).__name__)
        return False, motif
    ok, motif = preuve_cloture(nouveau, root)
    if ok:
        return True, motif
    try:
        j = Path(journal) if journal else CLOS_JOURNAL
        j.parent.mkdir(parents=True, exist_ok=True)
        with open(j, "a", encoding="utf-8") as f:
            f.write("%s refus CLOS : %s | %s\n" % (datetime.now(timezone.utc).isoformat(), motif,
                                                   str(nouveau)[:120].replace("\n", " ")))
    except OSError as exc:
        # le refus tient ; seule sa trace manque -- le dire a l'appelant plutot que l'avaler
        motif = "%s (journal du refus NON ecrit : %s)" % (motif, type(exc).__name__)
    return False, motif


def arbre(out=None) -> dict:
    """Génère l'arbre d'évolution des roadmaps (JSON lisible par l'UI web, --arbre).

    Lit le tableau noir (zone architecture_rules, category roadmap) et classe CHAQUE
    item par l'état déclaré en tête de son texte — liste blanche : sans marqueur =
    SANS_MARQUEUR, jamais CLOS. Les six compteurs de `par_etat` sont publiés même à
    zéro (un comptage absent ne se distingue pas d'un comptage nul). `out` permet
    d'écrire ailleurs que dans docs/ — pendant pytest, jamais de docs/ du dépôt.
    """
    try:
        from nokido_agent.app.forge_swarm_blackboard import read_zone
    except ImportError:  # repli checkout : le pont nokido_agent n'existe pas
        from app.forge_swarm_blackboard import read_zone
    faits = read_zone("architecture_rules", category="roadmap", limit=1000) or []
    par_etat = {e: 0 for e in _ETATS_ARBRE}
    items, exclus, valeurs = [], [], {}
    for f in faits:
        cle = str(f.get("key") or "")
        val = f.get("value") or ""
        # Decision owner 19/10 : CURRENT_ / NEXT_ disent l'ETAT GLOBAL du projet (RULES_SHARED), ce ne sont pas des
        # items -- hors du denominateur, et nommes dans le document.
        if cle.startswith(("CURRENT_", "NEXT_")) or str(val).lstrip().startswith(("CURRENT:", "NEXT:")):
            exclus.append(cle)
            continue
        struct = lire_structure(val)   # champs structures d'abord, texte ensuite
        etat_json = _etat_json(val)
        if struct is not None:
            val = struct.get("texte") or struct.get("titre") or ""
            etat = etat_json or _etat_arbre(val)
            reste = struct.get("reste")
            reste = "; ".join(str(x) for x in reste) if isinstance(reste, list) else str(reste or "")
            prio = struct.get("prio") or _priorite_arbre(cle, val)
        else:
            etat, reste, prio = etat_json or _etat_arbre(val), _reste_arbre(val), _priorite_arbre(cle, val)
        par_etat[etat] += 1
        valeurs[cle] = str(val)
        items.append({"cle": cle, "etat": etat,
                      "etat_affiche": etat_affiche(val) if etat == "CLOS" else etat,
                      "priorite": prio,
                      "reste": reste,
                      "decision": bool(re.match(r"^(?:P[012]\s*[:\-]\s*)?\[DECISION\s+\d", str(val).strip(), re.I))})
    # 19/10 (owner : « il n'y a aucune hierarchie ») : un item qui CITE la cle d'un autre en depend -- la resolution
    # de l'item cite aide la sienne. Frontieres explicites : une cle prefixe d'une autre ne compte pas.
    import re as _re
    for it in items:
        texte = valeurs.get(it["cle"], "")
        it["cite"] = sorted(c["cle"] for c in items if c["cle"] and c["cle"] != it["cle"]
                            and _re.search(r"(?<![\w-])%s(?![\w-])" % _re.escape(c["cle"]), texte))
    # Carte des dependances : fusionnee aux citations ; une arete vers une cle inconnue est ECARTEE et comptee.
    carte, carte_ecartees = "absente", 0
    carte_conflits = []
    try:
        aretes = (json.loads(Path(CARTE_DEPENDANCES).read_text(encoding="utf-8")) or {}).get("aretes") or []
        carte = "lue"
    except FileNotFoundError:
        aretes = []
    except (OSError, ValueError, AttributeError):
        aretes, carte = [], "illisible"
    par_cle = {it["cle"]: it for it in items}
    for a in aretes:
        de, vers = str((a or {}).get("de") or ""), str((a or {}).get("vers") or "")
        if de in par_cle and vers in par_cle and de != vers:
            par_cle[vers]["cite"] = sorted(set(par_cle[vers]["cite"]) | {de})
            if vers in par_cle[de]["cite"]:
                par_cle[de]["cite"] = [c for c in par_cle[de]["cite"] if c != vers]
                conf = {"item": de, "cite": vers, "carte": "%s->%s" % (de, vers)}
                if conf not in carte_conflits:
                    carte_conflits.append(conf)
        else:
            carte_ecartees += 1
    carte_conflits.sort(key=lambda x: (x["item"], x["cite"]))
    doc = {"genere_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "total": len(items), "par_etat": par_etat, "items": items, "etats_globaux_exclus": exclus,
           "carte": carte, "carte_ecartees": carte_ecartees, "carte_conflits": carte_conflits}
    cible = Path(out) if out is not None else ARBRE_JSON
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return doc


def finalize() -> dict:
    """Clôt la TENUE en contexte inscriptible-repo (trusted) : promeut la regen vers le
    canon -> INTERNALISE dans le substrat souverain (RAG) -> ANNONCE aux agents (facteur).
    Sépare l'écriture-repo (ici) de la regen déportée-sandbox (qui ne peut pas écrire docs/)."""
    out = {"promote": promote()}
    try:
        from nokido_agent.app.forge_keeper_base import internalize, announce
        body = CANON.read_text("utf-8", "ignore") if CANON.exists() else ""
        out["internalize"] = internalize("roadmap", body, domain="reference")
        out["announce"] = announce("roadmap", "tenue", "ROADMAP régénérée + internalisée")
    except Exception as e:  # noqa: BLE001
        out["internalize"] = {"ok": False, "error": str(e)}
    return out


# ── VÉRIFICATION (directive user 2026-06-17 : centraliser + VÉRIFIER l'intention,
# ne plus nourrir stub & code mort / intention oubliée). Confronte au code réel. ──
import re as _re

# CREATE-intent = intention de CRÉER/CÂBLER un module (signal actionnable), distincte du
# descriptif ("stub dans X", "reste à X" = déjà câblé). On ne tracke QUE les create-intents
# = anti-bruit (sinon stub-délégation + RESTE descriptif polluent le registre).
_CREATE = _re.compile(r"(à cr[ée]er|à coder|à c[âa]bler|next[- ]step|\bTODO\b|à faire|\bbacklog\b)", _re.I)
_FORGE_REF = _re.compile(r"\b((?:la)?forge_[a-z0-9_]+)\b")


# Objets du corps qui portent un nom `forge_*` SANS etre des fichiers .py : triggers,
# tables, vues. Mesure du 2026-09-18 : `forge_tier_guard` est un TRIGGER SQLite, et
# `--verify` le declarait « dead (stub/oublie) » parce qu'aucun `.py` ne porte ce nom.
# Un instrument de CLOTURE qui compte des morts imaginaires fait fermer des chantiers
# qui n'existent pas et perdre la confiance dans les vrais.
#
# Lecture du CATALOGUE seulement (`sqlite_master`, quelques centaines de lignes) --
# jamais `rag_chunks`, dont le balayage a couche ce depot six fois. Cache de process :
# la reponse ne change pas pendant un run.
_OBJETS_SQL: set | None = None


def _objets_sql() -> set:
    """Noms des objets SQL du corps, ou un ENSEMBLE VIDE si la base est illisible.

    ILLISIBLE n'est PAS « aucun objet » : dans ce cas on ne requalifie rien et le
    comportement d'origine s'applique — mieux vaut un faux mort signale qu'un vrai
    mort masque par une base qu'on n'a pas pu lire.
    """
    global _OBJETS_SQL
    if _OBJETS_SQL is not None:
        return _OBJETS_SQL
    _OBJETS_SQL = set()
    try:
        import sqlite3 as _sq
        import sys as _sys
        _sys.path.insert(0, str(ROOT / "app"))
        from forge_db_path import DB_PATH as _DB  # noqa: PLC0415

        with _sq.connect(str(_DB), timeout=5) as _c:
            _OBJETS_SQL = {r[0] for r in _c.execute(
                "SELECT name FROM sqlite_master WHERE name LIKE 'forge\\_%' ESCAPE '\\'")}
    except Exception:  # noqa: BLE001 — muet-ok : base absente = aucune requalification
        _OBJETS_SQL = set()
    return _OBJETS_SQL


def _module_exists(name: str) -> bool:
    """Le module (la)forge_* existe-t-il dans le code ? Anti faux-positif : app/, tools/,
    sous-dirs (ctf…), + variante nokido_ (forge_hub→nokido_hub)."""
    cands = {name}
    if name.startswith("forge_"):
        cands.add("la" + name)             # forge_hub -> nokido_hub
        cands.add(name[len("forge_"):])    # forge_api_facade -> api_facade (naming-drift)
    elif name.startswith("nokido_"):
        cands.add(name[len("nokido_"):])
    for n in cands:
        for d in (ROOT / "app", ROOT / "tools"):
            if (d / f"{n}.py").exists() or list(d.rglob(f"{n}.py")):
                return True
    # Pas un fichier : l'objet existe peut-etre sous une AUTRE FORME dans le corps.
    return name in _objets_sql()


# GELE n'est pas MORT — distinction arretee par l'owner (« geler, jamais supprimer »)
# et payee le 2026-09-18. `docs/roadmap_event_mesh_neural.md` etait compte « dead »
# alors qu'il DIT lui-meme, en tete : « NON IMPLEMENTE — backlog (audit 2026-08-21) »,
# qu'il nomme correctement les trois bus existants, et qu'il porte une decision
# explicite « PAUSE » assortie de son critere de reprise (« si event throughput
# < 100/s actuel, pas de besoin urgent »).
#
# Un document qui a DEJA instruit sa dette n'est pas un oubli : c'est une decision.
# Les confondre fait deux degats opposes — on « decouvre » un chantier que quelqu'un
# a deja tranche, et on noie les VRAIS oublis dans le bruit.
#
# On lit l'EN-TETE du document (les marqueurs de gel s'y posent, pas sur la ligne de
# l'intention), borne a 2000 caracteres : au-dela ce n'est plus une annonce de statut.
_GEL = re.compile(
    r"(NON[\s_-]?IMPLEMENT|NON[\s_-]?IMPLÉMENT|BACKLOG|PRE[\s_-]?DECISION|PRÉ[\s_-]?DÉCISION"
    r"|PAUSE|GEL[EÉ]|PERIM|PÉRIM|ABANDONN|REPORTE|REPORTÉ|OBSOLET)", re.I)
# LA BORNE EST EN LIGNES, PAS EN CARACTERES — defaut trouve par le NR le 2026-09-18.
# Une borne de 2 000 caracteres couvrait l'INTEGRALITE d'un document court : un mot
# « backlog » ecrit n'importe ou dans un fichier de 60 caracteres gelait TOUT le
# fichier, et une vraie intention disparaissait sous une fausse instruction. Un en-tete
# est une notion STRUCTURELLE — titre, puis annonce de statut — donc on lit les
# premieres LIGNES, ce qui ne depend pas de la taille du document.
_EN_TETE_LIGNES = 8
_EN_TETE_CHARS = 2000        # plafond de securite sur un en-tete tres verbeux


# GEL PORTE PAR LA LIGNE ELLE-MEME — motif STRICT, et la difference compte.
#
# `docs/ROADMAP_GLOBALE_2026-09-06.md:23` etait compte « mort » alors que sa ligne dit
# « **NON DEMONTREE** » dans un tableau de statuts : l'auteur a instruit sa dette, mais
# a la ligne et non en tete, la ou `_document_gele` regarde.
#
# Ce motif-ci est VOLONTAIREMENT plus etroit que celui de l'en-tete : il exclut
# « backlog » et « pre-decision », qui sont trop courants pour qualifier une ligne
# isolee. Sans cette restriction, « TODO : vider le backlog » serait lu comme un gel,
# et on ferait disparaitre une vraie intention sous une fausse instruction -- le
# defaut exactement symetrique de celui qu'on corrige.
_GEL_LIGNE = re.compile(
    r"(NON[\s_-]?IMPLEMENT|NON[\s_-]?IMPLÉMENT|NON[\s_-]?DEMONTR|NON[\s_-]?DÉMONTR"
    r"|PERIM[EÉ]|PÉRIM[EÉ]|ABANDONN|OBSOLET|\bGEL[EÉ]\b|\bPAUSE\b)", re.I)


def _document_gele(txt: str, avant_ligne: int | None = None) -> str:
    """Motif de gel trouve dans l'EN-TETE, ou chaine vide. Sert a NE PAS crier au mort.

    L'en-tete est ce qui PRECEDE l'intention qualifiee : une annonce de statut est
    posee en tete d'un document et vaut pour ce qui suit, jamais pour ce qui la
    precede. Sans `avant_ligne`, un document de trois lignes etait integralement lu
    comme son propre en-tete, si bien qu'un mot ecrit DANS l'intention la gelait
    elle-meme -- defaut trouve par le NR, pas par la relecture.
    """
    lignes = txt.splitlines()[:_EN_TETE_LIGNES]
    if avant_ligne is not None:
        lignes = lignes[:max(0, avant_ligne - 1)]
    m = _GEL.search("\n".join(lignes)[:_EN_TETE_CHARS])
    return m.group(0) if m else ""


def _ligne_gelee(ligne: str) -> str:
    """Motif de gel porte par la LIGNE, ou chaine vide. Motif strict, cf. ci-dessus."""
    m = _GEL_LIGNE.search(ligne)
    return m.group(0) if m else ""


# « backlog » EST DANS `_CREATE` — et c'est aussi un mot du METIER (2026-09-18).
#
# Mesure : sur 394 intentions dites « ouvertes », 196 (50 %) etaient declenchees par ce
# seul mot, dont 169 dans du CODE `.py` et seulement 31 portaient un `#` ou un `TODO`.
# Les autres sont des colonnes SQL, des parametres et des variables :
#
#     backlog TEXT NOT NULL DEFAULT '[]'              <- une colonne
#     def create_project(goal, backlog: list[dict])   <- un parametre
#     backlog = _backlog()                            <- une variable
#
# Un instrument qui compte ces lignes annonce 138 chantiers qui n'existent pas. Le
# defaut est le meme que « un instrument ne lit jamais son propre vocabulaire »,
# elargi : ici il confond un TERME METIER avec un marqueur de statut, et le chiffre
# qu'il publie inquiete sans servir.
#
# Regle : dans du CODE, `backlog` ne vaut comme intention que s'il est accompagne d'un
# marqueur de commentaire ou de tache. Dans un `.md`, il reste un marqueur legitime --
# un plan qui ecrit « backlog » parle bien de travail a faire.
_MARQUEUR_TACHE = re.compile(r"(#|//|\bTODO\b|\bFIXME\b|\bXXX\b|- \[ \])")
_SEUL_BACKLOG = re.compile(r"(à cr[ée]er|à coder|à c[âa]bler|next[- ]step|\bTODO\b|à faire)", re.I)


# `todo` MINUSCULE EST UN NOM DE VARIABLE — mesure du 2026-09-18, tri par agent local.
#
# `_CREATE` teste `\bTODO\b` avec IGNORECASE, si bien que ces lignes comptaient comme
# des chantiers :
#
#     for todo in lots:              /  todo = _restant()  /  print(f"{len(todo)} …")
#
# La convention est universelle et c'est elle qui porte le sens : un marqueur de tache
# s'ecrit TODO en MAJUSCULES. En minuscules dans du code, c'est un identifiant.
# On ne filtre que si AUCUNE majuscule n'est presente ET qu'aucun marqueur de
# commentaire n'accompagne le mot -- « # todo: brancher X » reste une intention.
_TODO_MAJ = re.compile(r"\bTODO\b")
_TODO_MIN = re.compile(r"\btodo\b")


def _todo_identifiant(ligne: str) -> bool:
    """Le mot `todo` est-il un identifiant plutot qu'un marqueur de tache ?"""
    if _TODO_MAJ.search(ligne):
        return False                      # convention respectee : c'est un marqueur
    if not _TODO_MIN.search(ligne):
        return False                      # pas de `todo` du tout, rien a dire ici
    return not re.search(r"(#|//)[^\n]*\btodo\b", ligne, re.I)


def _bruit_lexical(ligne: str) -> bool:
    """Vrai si la ligne n'est retenue que par du vocabulaire, sans marqueur de tache.

    On ne filtre jamais une ligne portant un VRAI declencheur : « à créer », « TODO »
    en majuscules, « à câbler »… restent des intentions, ou qu'elles soient.
    """
    if _todo_identifiant(ligne) and not re.search(
            r"(à cr[ée]er|à coder|à c[âa]bler|next[- ]step|à faire)", ligne, re.I):
        return True                       # `todo` variable, et rien d'autre
    if _SEUL_BACKLOG.search(ligne):
        return False                      # un vrai marqueur est present : on garde
    return not _MARQUEUR_TACHE.search(ligne)


# UN MARQUEUR CITE N'EST PAS UNE INTENTION — 5e occurrence du meme motif (2026-09-18).
#
# Apres le filtre sur « backlog », les lignes restantes contenaient encore :
#
#     if re.match(r"#\s*(TODO|FIXME|HACK)\b", s)     <- du code qui DETECTE des TODO
#     # 3. Verification TODO/FIXME                   <- un commentaire qui DECRIT
#     > Marqueurs : ✅ fait · 🔄 en cours · ⬜ à faire  <- une LEGENDE
#
# Et le fichier le plus « charge en intentions » du depot etait `forge_roadmap_keeper.py`
# lui-meme, avec 15 -- parce que la prose de cet instrument cite les mots qu'il traque.
# C'est « un instrument ne lit jamais son propre vocabulaire », pris au pied de la lettre.
#
# Deux regles, et elles sont volontairement etroites : un marqueur enferme dans une
# EXPRESSION REGULIERE ou une CHAINE de detection appartient au vocabulaire du code,
# pas a son plan de travail ; et un fichier dont le METIER est de traquer ces marqueurs
# ne se compte pas lui-meme.
_CITATION = re.compile(r"(re\.(match|search|compile|findall|sub)|r\"|r'|\bregex\b|Marqueurs\s*:)")
_TRAQUEURS = ("forge_roadmap_keeper", "forge_intent_audit", "forge_intent_verifier",
              "forge_deadzone_scan", "forge_commit_guard", "forge_quality_gate",
              "forge_code", "forge_symptom_index")


def _marqueur_cite(ligne: str) -> bool:
    """Le marqueur est-il CITE (regex, chaine de detection, legende) plutot que POSE ?"""
    return bool(_CITATION.search(ligne))


def _fichier_traqueur(rel: str) -> bool:
    """Ce fichier a-t-il pour METIER de traquer les marqueurs ? Alors il s'exclut."""
    base = rel.replace("\\", "/").rsplit("/", 1)[-1]
    return any(base.startswith(t) for t in _TRAQUEURS)


# REGISTRE D'INSTRUCTION — ce qui a ete REGARDE une fois ne se represente plus.
#
# Apres six correctifs, l'instrument reperait encore 192 lignes « ouvertes ». Un tri
# SEMANTIQUE delegue a des agents LOCAUX (109 items, deux lots disjoints) a montre que
# quatre sur cinq n'etaient pas des chantiers : des DESCRIPTIONS de mecanismes
# existants, des RECITS d'incidents passes, des DONNEES (valeurs, cles, libelles).
#
# Ces lignes ne peuvent pas etre filtrees par une regex sans effacer de vraies
# intentions : la difference est de SENS, pas de forme. On les INSTRUIT donc une fois,
# avec leur motif, sur le patron de `forge_body_regulation_audit.INSTRUITS` pour les
# zones mortes -- « ZONE_MORTE n'autorise aucune suppression : c'est un signal a
# INSTRUIRE ». Ici non plus on ne supprime rien : on cesse de re-decouvrir.
#
# LA CLEF PORTE UNE EMPREINTE DU TEXTE. Une ligne qui se DEPLACE reste instruite ; une
# ligne REECRITE redevient OUVERTE. C'est voulu : l'instruction vaut pour un texte
# precis, pas pour un emplacement, et un texte modifie merite d'etre relu.
INSTRUITS = ROOT / "docs" / "roadmap_instruits.json"
_INSTRUITS_CACHE: dict | None = None


def _instruits() -> dict:
    """{clef: categorie}, ou VIDE si le registre est illisible — jamais une exception.

    Un registre absent ne doit pas faire disparaitre l'instrument : dans ce cas tout
    redevient simplement ouvert, ce qui est bruyant mais JUSTE. L'inverse -- masquer
    des intentions parce qu'un fichier manque -- serait un faux calme.
    """
    global _INSTRUITS_CACHE
    if _INSTRUITS_CACHE is None:
        try:
            _INSTRUITS_CACHE = json.loads(INSTRUITS.read_text(encoding="utf-8")).get("entrees", {})
        except (OSError, ValueError, AttributeError):  # noqa: BLE001 — muet-ok, cf. docstring
            _INSTRUITS_CACHE = {}
    return _INSTRUITS_CACHE


def _clef_instruction(rel: str, texte: str) -> str:
    """Clef stable d'une intention : chemin normalise + empreinte du texte normalise."""
    import hashlib

    t = re.sub(r"\s+", " ", texte).strip()
    return "%s#%s" % (rel.replace("\\", "/"),
                      hashlib.sha1(t.encode("utf-8")).hexdigest()[:10])


def _scan_intent_source(path: Path, rel: str) -> list[dict]:
    if "archive" in rel.replace("\\", "/").lower():
        return []  # docs/archive/ = historique, hors registre vivant
    try:
        txt = path.read_text("utf-8", "ignore")
    except Exception:  # noqa: BLE001
        return []
    if _fichier_traqueur(rel):
        return []       # un traqueur de marqueurs ne se compte pas lui-meme
    gel = _document_gele(txt)
    est_code = rel.lower().endswith(".py")
    out = []
    for i, ln in enumerate(txt.splitlines(), 1):
        if not _CREATE.search(ln):  # ne tracke QUE les create-intents (anti-bruit descriptif)
            continue
        if est_code and _bruit_lexical(ln):
            continue
        if _marqueur_cite(ln):
            continue
        refs = sorted({r for r in _FORGE_REF.findall(ln)})
        # Le gel de l'en-tete ne vaut que s'il PRECEDE cette intention-ci.
        gel_ici = (gel if _document_gele(txt, i) else "") or _ligne_gelee(ln)
        if not refs:
            verdict = "open"               # TODO sans module nommé
        elif any(not _module_exists(r) for r in refs):
            # Le document a-t-il DEJA instruit sa dette ? Alors c'est un GEL, pas un oubli.
            verdict = "gele" if gel_ici else "dead"
        elif gel_ici:
            # LE GEL PRIME SUR L'EXISTENCE DU FICHIER — mesure du 2026-09-18.
            #
            # `docs/specs/orchestrator_patterns_spec.md` etait classe `done?`, donc
            # « intention a clore », parce que `app/forge_orchestrator.py` existe
            # (34 595 octets, 8 importeurs). Or le document ecrit, en tete :
            #
            #     NON IMPLEMENTE — backlog (audit 2026-08-21). Aucune des 4 methodes
            #     (adversarial_verify, loop_until_dry, pipeline, completeness_critic)
            #     n'existe dans app/forge_orchestrator.py (0 def).
            #
            # VERIFIE : 0 def et 0 mention pour les trois premieres. Le document disait
            # vrai, l'instrument disait le contraire. `done?` ne prouve QUE l'existence
            # d'un fichier, jamais la realisation d'une intention -- c'est la confusion
            # « mecanisme present vs effet reel » que ce depot combat partout ailleurs.
            #
            # Clore sur ce signal fermerait des chantiers NON FAITS. Quand l'auteur a
            # pris la peine d'ecrire que ce n'est pas fait, on le croit lui, pas une
            # heuristique de nom de fichier.
            verdict = "gele"
        else:
            # `done?` = la reference EXISTE. Ce n'est PAS « c'est fait » : le point
            # d'interrogation est la pour cela, et l'instruction reste a faire.
            verdict = "done?"
        # Instruit ? Alors la ligne a DEJA ete regardee et qualifiee : on ne la
        # represente pas comme un chantier. La categorie est conservee pour que le
        # comptage reste verifiable.
        # PORTEE DU REGISTRE — corrigee le 2026-09-18, apres l'avoir payee.
        #
        # La condition etait `verdict == "open"` SEULE. Consequence mesuree : un tri
        # semantique de 26 lignes `done?` a ete mene par un agent local, 23 categories
        # ecrites au registre... et AUCUN compteur n'a bouge. Les entrees etaient sur
        # le disque (94 lues), les clefs recalculaient a l'identique, et elles restaient
        # INERTES -- parce qu'un item classe `done?` n'atteignait jamais cette ligne.
        #
        # C'est precisement « un mecanisme present dont l'effet n'existe pas », que ce
        # depot traque partout ailleurs : le registre se relisait comme une decision
        # appliquee alors qu'il ne gouvernait qu'un seau sur trois.
        #
        # `done?` entre donc dans la portee : ce verdict signifie « la reference existe »,
        # et il est PRESENTE comme un chantier (« clore l'intention »). Une ligne dont un
        # tri a etabli qu'elle n'est pas une intention -- B mecanisme, C recit, D donnee --
        # ne doit plus etre proposee a l'arbitrage : elle a DEJA ete arbitree.
        #
        # `gele` reste HORS portee, volontairement : un gel porte le motif cite depuis le
        # document lui-meme (`motif_gel`), ce qui est strictement plus informatif qu'une
        # lettre de categorie. On ne remplace pas une preuve par une etiquette.
        cat = _instruits().get(_clef_instruction(rel, ln.strip()[:160]))
        if cat and verdict in ("open", "done?"):
            out.append({"src": rel, "line": i, "text": ln.strip()[:160], "refs": refs,
                        "verdict": "instruit", "categorie": cat})
            continue
        item = {"src": rel, "line": i, "text": ln.strip()[:160], "refs": refs,
                "verdict": verdict}
        if verdict == "gele":
            item["motif_gel"] = gel_ici    # la PREUVE du gel, citee depuis le document
        out.append(item)
    return out


def verify(limit: int = 5000) -> dict:
    """AGRÈGE l'intention éparpillée (ROADMAP canon + COMMUNICATIONS.md + marqueurs code
    app/+tools/ + docs) et la CONFRONTE au code réel. Verdict/item : dead (réf forge_*
    ABSENTE = stub/oublié) / done? (réf existe = intention à clore) / open. Alimente la purge."""
    items: list[dict] = []
    for f, rel in ((CANON, "docs/ROADMAP.md"), (ROOT / "COMMUNICATIONS.md", "COMMUNICATIONS.md")):
        if f.exists():
            items += _scan_intent_source(f, rel)
    for base, pat in ((ROOT / "app", "forge_*.py"), (ROOT / "tools", "forge_*.py"),
                      (ROOT / "docs", "*.md"), (ROOT / "sandbox" / "skill_proposals", "*.md")):
        if not base.exists():
            continue
        for f in list(base.rglob(pat))[:limit]:
            sp = str(f)
            if "_attic" in sp or "node_modules" in sp or ".git" in sp:
                continue
            items += _scan_intent_source(f, str(f.relative_to(ROOT)))
    dead = [x for x in items if x["verdict"] == "dead"]
    done = [x for x in items if x["verdict"] == "done?"]
    gele = [x for x in items if x["verdict"] == "gele"]
    # LES OUVERTES SONT RENDUES, ELLES AUSSI. Elles etaient seulement COMPTEES : on
    # savait qu'il y en avait 394 et on ne pouvait pas les traiter, ce qui est la
    # definition d'un chiffre qui inquiete sans servir. Une ventilation par fichier
    # accompagne la liste, pour attaquer par famille plutot qu'au hasard.
    ouvertes = [x for x in items if x["verdict"] == "open"]
    instruits = [x for x in items if x["verdict"] == "instruit"]
    par_fichier: dict = {}
    for x in ouvertes:
        par_fichier[x["src"]] = par_fichier.get(x["src"], 0) + 1
    return {"total": len(items), "dead": dead, "done_to_close": done, "gele": gele,
            "open": ouvertes,
            "open_par_fichier": dict(sorted(par_fichier.items(),
                                            key=lambda kv: -kv[1])),
            "instruits": instruits,
            "counts": {"dead": len(dead), "done_to_close": len(done), "gele": len(gele),
                       "instruit": len(instruits), "open": len(ouvertes)},
            # La purge ne vise QUE les vrais oublis : un gel instruit n'y entre jamais.
            "purge_candidates": sorted({f"{x['src']}:{x['line']} -> {x['refs']}" for x in dead})}


# Auto-enregistrement dans le registre central des keepers (intégration portier/gate).
try:
    from nokido_agent.app.forge_keeper_base import register as _register
    _register("roadmap", owns=CONTRACT["owns"], present=present, status=status,
              regen=regen, contract=CONTRACT, source="module")
except Exception:  # noqa: BLE001 - muet-ok : registre indisponible a l'import, le keeper reste autonome
    pass


# ── Planificateur AlphaGo de la roadmap (owner 18/10 ~23 h 40) ────────────────────
# PUCT sur (item ouvert, repondeur libre) : Q = force mesuree du repondeur pour la classe de l'item (registre de
# recompense, forge_motivation), P = poids de priorite x confiance dans le repondeur, n = visites passees de l'item.
# OBSERVATION d'abord (decision owner) : le plan est journalise a cote des attributions reelles ; DUEL (arene) sur
# les P0/P1 de code : deux ecrivains libres produisent chacun un candidat, l'oracle gele departage.
_JOUABLES = ("PARTIEL", "OUVERT")
_POIDS_PRIORITE = {"P0": 1.0, "P1": 0.6, "P2": 0.3}
_C_PUCT = 1.0
_Q_JAMAIS_ESSAYE = 0.25
_RX_ECRIT = None
# v2 (19/10, enquete AGY job_55a851be) : un reste qui cite un geste de l'owner n'est pas jouable par un repondeur.
_RX_ATTENTE_OWNER = re.compile(r"\b(d[eé]cision|geste|d[eé]rogation|arbitrage)\s*(?:de\s+l['’]|d['’])?owner\b"
                               r"|\battente\s+owner\b|\breposer\s+la\s+bascule\s+[àa]\s+l['’]owner\b", re.I)
_RX_GESTE_OWNER = re.compile(r"\b(geste|d[eé]rogation)\s*(?:de\s+l['’]|d['’])?owner\b|\bl['’]owner\s+(?:relance|lance|doit)\b"
                             r"|\battente\s+owner\b|\breposer\s+la\s+bascule\s+[àa]\s+l['’]owner\b", re.I)
_RX_DECISION_PRISE = re.compile(r"^(?:P[012]\s*[:\-]\s*)?\[DECISION\s+\d", re.I)
_EN_VOL = ("running", "claimed", "assigned")    # meme liste que tools/forge_task_executor._EN_VOL


def attend_owner(item: dict) -> bool:
    """Vrai si le reste de l'item attend un geste ou une decision de l'owner."""
    reste = str(item.get("reste") or "")
    # 22/10 : decision deja prise -> « decision/arbitrage owner » du reste est le passe ; seul un GESTE explicite attend.
    decide = bool(item.get("decision")) or bool(_RX_DECISION_PRISE.match(str(item.get("texte") or "").strip()))
    return bool((_RX_GESTE_OWNER if decide else _RX_ATTENTE_OWNER).search(reste))


# PORTES (owner 19/10, « liens de cause a effet ») : mesure sur 58 items ouverts -- le graphe est plat (levier max 4
# en aval), les causes COMMUNES sont des portes. Premiere porte reconnue dans cet ordre ; OWNER = attend_owner (une
# seule definition, alignee sur `attente_owner` du plan). Rien de reconnu = LIBRE (jouable sans porte).
_PORTES = (
    ("RELANCE", re.compile(r"relanc|red[eé]marr|apr[eè]s\s+restart", re.I)),
    ("CI", re.compile(r"\bCI\b|ci de r[eé]f[eé]rence")),
    ("SERIE", re.compile(r"\bs[eé]rie\b|remesur|observ", re.I)),
    ("EXECUTEUR", re.compile(r"ex[eé]cuteur|\bAGY\b|OpenCode|\bGLM\b", re.I)),
)
_ORDRE_PORTES = ["OWNER"] + [p for p, _ in _PORTES] + ["LIBRE"]


def porte_item(item: dict) -> str:
    if attend_owner(item):
        return "OWNER"
    reste = str(item.get("reste") or "")
    return next((p for p, rx in _PORTES if rx.search(reste)), "LIBRE")


def gestes_groupes(items: list) -> list:
    """Une ligne par porte (hors LIBRE, hors CLOS) : {porte, n, cles, aval, poids}, aval = items ouverts debloques en
    aval (fermeture des `cite`) ; poids = somme des _POIDS_PRIORITE des items de la porte et de leur aval (19/10 :
    compter seul faisait passer 3 items P2 devant 2 items P0). Tri par poids, puis n + aval, puis ordre des portes. Pur."""
    ouverts = {it.get("cle"): it for it in items if str(it.get("etat") or "").upper() != "CLOS"}
    succ: dict = {}
    for it in ouverts.values():
        for c in it.get("cite") or []:
            succ.setdefault(c, set()).add(it.get("cle"))
    groupes: dict = {}
    for cle, it in ouverts.items():
        groupes.setdefault(porte_item(it), []).append(cle)
    out = []
    for porte, cles in groupes.items():
        if porte == "LIBRE":
            continue
        aval, pile = set(), list(cles)
        while pile:
            for s in succ.get(pile.pop(), ()):
                if s in ouverts and s not in aval:
                    aval.add(s)
                    pile.append(s)
        poids = sum(_POIDS_PRIORITE.get(str(ouverts[k].get("priorite") or ""), 0.2) for k in set(cles) | aval)
        out.append({"porte": porte, "n": len(cles), "cles": sorted(cles), "aval": len(aval), "poids": round(poids, 3)})
    return sorted(out, key=lambda x: (-x["poids"], -(x["n"] + x["aval"]), _ORDRE_PORTES.index(x["porte"])))


def _tasks_db() -> Path:
    """tasks.db vivante, ou NOKIDO_PLAN_TASKS_DB : un test de --plan qui n'isole pas l'occupation depend
    de qui travaille a l'instant (rouge mesure le 24/10 : OPENCODE_NEMOTRON en vol, donc retire)."""
    import os
    return Path(os.environ.get("NOKIDO_PLAN_TASKS_DB")
                or Path(__file__).resolve().parents[1] / "sandbox" / "tasks.db")


def _occupes(db=None) -> tuple:
    """(agents en vol dans tasks.db, raison) ; base illisible -> (set(), raison NOMMEE), jamais un silence."""
    import sqlite3
    db = Path(db) if db is not None else _tasks_db()
    try:
        c = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
        try:
            rows = c.execute("SELECT DISTINCT upper(agent) FROM tasks WHERE status IN (%s)"
                             % ",".join("?" * len(_EN_VOL)), _EN_VOL).fetchall()
        finally:
            c.close()
    except Exception as exc:  # noqa: BLE001
        return set(), "tasks.db ILLISIBLE (%s) : occupation inconnue, aucun repondeur retire" % type(exc).__name__
    return {r[0] for r in rows if r[0]}, ""


_RX_BB = re.compile(r"\bbb:([\w\-.]+)")


def items_en_cours(taches: list | None = None) -> dict[str, str]:
    """{cle: agent} pour chaque tache pending|claimed|running dont la description cite 'bb:<cle>' (cle = [\\w\\-.]+)."""
    if taches is None:
        res, _ = _en_cours()
        return res
    out = {}
    for t in taches:
        if not isinstance(t, dict):
            continue
        st = str(t.get("statut") or t.get("status") or "").lower()
        if st not in ("pending", "claimed", "running"):
            continue
        agent = str(t.get("agent") or "")
        desc = str(t.get("description") or "")
        m = _RX_BB.search(desc)
        if m and agent:
            out[m.group(1)] = agent
    return out


def _en_cours(db=None) -> tuple[dict[str, str], str]:
    """{cle: agent} pour les taches en cours (pending|claimed|running) dans tasks.db lu en lecture seule ; ({}, raison) si illisible."""
    import sqlite3
    db = Path(db) if db is not None else _tasks_db()
    try:
        c = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
        try:
            rows = c.execute("SELECT agent, status, description FROM tasks").fetchall()
        finally:
            c.close()
    except Exception as exc:  # noqa: BLE001
        return {}, "tasks.db ILLISIBLE (%s) : items en cours inconnus" % type(exc).__name__
    taches = [{"agent": r[0], "status": r[1], "description": r[2]} for r in rows]
    return items_en_cours(taches), ""


def classe_item(item: dict) -> str:
    """M:ecrit si le reste demande du code (RED/GREEN, cabler, implementer, ecrire, coder), sinon M:lit."""
    import re as _re
    global _RX_ECRIT
    if _RX_ECRIT is None:
        _RX_ECRIT = _re.compile(r"\b(RED|GREEN|c[aâ]bler|impl[ée]menter|[ée]crire|coder|codemod|refactor)", _re.I)
    return "M:ecrit" if _RX_ECRIT.search(str(item.get("reste") or "")) else "M:lit"


# ── Chronologie en vagues (owner 21/10) ──────────────────────────────────────────
# Résolution multipartite ordonnée selon causalité + contraintes déclarées inline.
_TAG_PAT = re.compile(r"(?i)\b(apr[eè]s|pas_avant|exclusif|palier|[eé]ch[eé]ance|remplace)\s*:")


def contraintes_item(item: dict) -> dict:
    """Lit les étiquettes du reste : apres, pas_avant, exclusif, palier, echeance, remplace."""
    reste = str(item.get("reste") or "")
    tags: dict = {"apres": [], "pas_avant": [], "exclusif": [], "palier": "", "echeance": "", "remplace": []}
    matches = list(_TAG_PAT.finditer(reste))
    for i, m in enumerate(matches):
        raw = m.group(1).lower()
        if raw.startswith("apr"):
            key = "apres"
        elif raw == "pas_avant":
            key = "pas_avant"
        elif raw == "exclusif":
            key = "exclusif"
        elif raw == "palier":
            key = "palier"
        elif raw.startswith("remplace"):
            key = "remplace"
        else:
            key = "echeance"
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(reste)
        val = reste[start:end].strip()
        if key in ("apres", "pas_avant", "exclusif", "remplace"):
            tags[key].extend([p.strip() for p in val.split(",") if p.strip()])
        elif key == "palier":
            m_pal = re.search(r"\b([SML])\b", val, re.I)
            tags["palier"] = m_pal.group(1).upper() if m_pal else (val.split()[0].upper() if val else "")
        elif key == "echeance":
            m_ech = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", val)
            tags["echeance"] = m_ech.group(1) if m_ech else (val.split()[0] if val else "")
    return tags


def nature_item(item: dict) -> str:
    """Classe la nature de l'item : doc | verif | publication | miroir | autre."""
    reste = str(item.get("reste") or "").lower()
    if re.search(r"\b(miroir|miroirs)\b", reste):
        return "miroir"
    if re.search(r"\b(publi(?:er|cation)|release|pypi|tag\s+public)\b", reste):
        return "publication"
    if re.search(r"\b(readme|changelog|docs?|documentation)\b", reste):
        return "doc"
    if re.search(r"\b(v[eé]rif(?:ication)?|\bci\b)\b", reste):
        return "verif"
    return "autre"


def _cle_tri_vague(it: dict, eff_prio: dict | None = None, eff_ech: dict | None = None,
                   aval: dict | None = None) -> tuple:
    prio_map = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
    k = str(it.get("cle") or "")
    if eff_prio and k in eff_prio:
        p_str = eff_prio[k]
    else:
        p_str = str(it.get("priorite") or "").upper()
    p = prio_map.get(p_str, 4)

    if eff_ech and k in eff_ech and eff_ech[k]:
        ech = eff_ech[k]
    else:
        c_it = contraintes_item(it)
        ech = c_it.get("echeance") or "9999-99-99"

    av = aval.get(k, 0) if aval else 0
    return (p, ech, -av, k)


_EXTS_EMPREINTE = {"py", "ts", "js", "json", "toml", "yaml", "yml", "md", "ps1", "sh", "sql"}
_RX_CHEMIN_SEP = re.compile(r"[\s,;()\"'<>`]+")


def empreinte_item(item: dict) -> set[str]:
    """Chemins du depot cites (avec / ou extension connue), README->readme.md, CHANGELOG->changelog.md en minuscules."""
    reste = str(item.get("reste") or "")
    tokens = _RX_CHEMIN_SEP.split(reste)
    out: set[str] = set()
    for raw in tokens:
        tok = raw.strip(" \t\r\n'\"`()[]{}<>,;")
        tok = tok.replace("\\", "/")
        if tok.endswith(":"):
            tok = tok.rstrip(":")
        while tok.endswith(".") and not tok.endswith("/."):
            tok = tok[:-1]
        if not tok:
            continue
        tok_lower = tok.lower()
        if tok_lower in ("readme", "readme.md"):
            out.add("readme.md")
        elif tok_lower in ("changelog", "changelog.md"):
            out.add("changelog.md")
        elif not tok_lower.startswith(("http://", "https://")) and tok_lower not in ("et/ou", "and/or", "n/a"):
            ext = tok_lower.rsplit(".", 1)[1] if "." in tok_lower else ""
            if "/" in tok_lower or ext in _EXTS_EMPREINTE:
                out.add(tok_lower)
    return out


def _paths_collision(p1: str, p2: str) -> bool:
    if p1 == p2:
        return True
    p1_slash = p1 if p1.endswith("/") else p1 + "/"
    p2_slash = p2 if p2.endswith("/") else p2 + "/"
    return p2.startswith(p1_slash) or p1.startswith(p2_slash)


def empreintes_collision(a: set[str] | list[str], b: set[str] | list[str]) -> bool:
    """Vrai si meme chemin ou prefixe de dossier (app/web_hub/ englobe app/web_hub/routes.py)."""
    for p1 in a:
        for p2 in b:
            if _paths_collision(p1, p2):
                return True
    return False


def _trouver_cycles(noeuds: list[str], adj: dict[str, list[str]]) -> list[list[str]]:
    """Composantes fortement connexes (Tarjan) : taille > 1 ou boucle sur soi."""
    index = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    on_stack: dict[str, bool] = {}
    stack: list[str] = []
    cycles: list[list[str]] = []

    def strongconnect(node: str) -> None:
        nonlocal index
        indices[node] = index
        lowlink[node] = index
        index += 1
        stack.append(node)
        on_stack[node] = True

        for nxt in adj.get(node, []):
            if nxt not in indices:
                strongconnect(nxt)
                lowlink[node] = min(lowlink[node], lowlink[nxt])
            elif on_stack.get(nxt, False):
                lowlink[node] = min(lowlink[node], indices[nxt])

        if lowlink[node] == indices[node]:
            scc: list[str] = []
            while True:
                w = stack.pop()
                on_stack[w] = False
                scc.append(w)
                if w == node:
                    break
            # composante de taille > 1 ou boucle sur soi
            if len(scc) > 1 or (len(scc) == 1 and scc[0] in adj.get(scc[0], [])):
                cycles.append(sorted(scc))

    for n in sorted(noeuds):
        if n not in indices:
            strongconnect(n)

    cycles.sort(key=lambda cy: (len(cy), cy))
    return cycles


def vagues(items: list, contexte: dict | None = None) -> dict:
    """Chronologie en vagues (couches topologiques) des items jouables sous contraintes.

    Retourne : {mode: 'OBSERVATION', vagues, prets, attente, liens_deduits, cycles, en_retard, heritage, aval, fusions, subsomptions, cloturables}.
    Pur, sans E/S.
    """
    ctx = contexte or {}
    maintenant = str(ctx.get("maintenant") or "")
    _go = ctx.get("go_owner")  # "UNKNOWN" (source illisible) : aucun accord prouve, jamais itere en caracteres
    go_owner = [str(x) for x in _go] if isinstance(_go, (list, tuple, set)) else []
    _occ = ctx.get("ressources_occupees")
    occupees = set(_occ) if isinstance(_occ, (list, tuple, set)) else set()
    quotas = ctx.get("quotas")
    en_cours_raw = ctx.get("en_cours")
    en_cours = en_cours_raw if isinstance(en_cours_raw, dict) else (items_en_cours(en_cours_raw) if isinstance(en_cours_raw, (list, tuple)) else {})

    items_by_key = {it.get("cle"): it for it in items if it.get("cle")}
    jouables = [it for it in items if str(it.get("etat") or "").upper() in _JOUABLES and it.get("cle")]
    jouables_keys = {it["cle"] for it in jouables}

    # 1. Liens déduits par nature
    open_docs_verifs = [it for it in jouables if nature_item(it) in ("doc", "verif")]
    open_pubs = [it for it in jouables if nature_item(it) == "publication"]
    open_miroirs = [it for it in jouables if nature_item(it) == "miroir"]
    liens_deduits = []
    seen_links = set()
    for pub in open_pubs:
        for dv in open_docs_verifs:
            if dv["cle"] != pub["cle"]:
                pair = (dv["cle"], pub["cle"])
                if pair not in seen_links:
                    seen_links.add(pair)
                    liens_deduits.append({
                        "de": dv["cle"],
                        "vers": pub["cle"],
                        "raison": f"nature:{nature_item(dv)}->publication",
                    })
    for mir in open_miroirs:
        for pub in open_pubs:
            if pub["cle"] != mir["cle"]:
                pair = (pub["cle"], mir["cle"])
                if pair not in seen_links:
                    seen_links.add(pair)
                    liens_deduits.append({
                        "de": pub["cle"],
                        "vers": mir["cle"],
                        "raison": "nature:publication->miroir",
                    })
    liens_deduits.sort(key=lambda x: (x["de"], x["vers"]))

    # 2. Prérequis par item
    ded_par_item: dict[str, list[str]] = {}
    for l in liens_deduits:
        ded_par_item.setdefault(l["vers"], []).append(l["de"])

    prereqs: dict[str, list[str]] = {}
    for it in jouables:
        k = it["cle"]
        c_it = contraintes_item(it)
        vus: list[str] = []
        for p in (it.get("cite") or []):
            if p not in vus and p != k:
                vus.append(p)
        for p in c_it["apres"]:
            if p not in vus and p != k:
                vus.append(p)
        for p in ded_par_item.get(k, []):
            if p not in vus and p != k:
                vus.append(p)
        prereqs[k] = vus

    # 3. Détection des cycles (Tarjan SCC)
    deps_jouables = {k: [p for p in prereqs[k] if p in jouables_keys] for k in jouables_keys}
    cycles = _trouver_cycles(list(jouables_keys), deps_jouables)
    cycle_nodes = {n for cy in cycles for n in cy}

    # 4. Aval {cle: n} : descendants ouverts distincts (fermeture transitive)
    succ: dict[str, set[str]] = {k: set() for k in jouables_keys}
    for k in jouables_keys:
        for p in prereqs[k]:
            if p in jouables_keys:
                succ[p].add(k)

    descendants: dict[str, set[str]] = {}
    for k in jouables_keys:
        vus_desc = set()
        stack = list(succ.get(k, []))
        while stack:
            curr = stack.pop()
            if curr != k and curr not in vus_desc:
                vus_desc.add(curr)
                stack.extend(succ.get(curr, []))
        descendants[k] = vus_desc
    aval = {k: len(descendants[k]) for k in jouables_keys}

    # 5. Héritage {cle: {priorite, echeance, de}} : backward pass sur le DAG
    eff_prio: dict[str, str] = {}
    eff_ech: dict[str, str] = {}
    heritage: dict[str, dict] = {}
    prio_rank_map = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}

    for k in jouables_keys:
        it = items_by_key[k]
        c_it = contraintes_item(it)
        intr_prio = str(it.get("priorite") or "").upper()
        intr_prio_rank = prio_rank_map.get(intr_prio, 4)
        intr_ech = c_it.get("echeance") or ""

        best_prio_rank = intr_prio_rank
        best_prio_str = intr_prio
        best_ech = intr_ech

        for d in descendants[k]:
            it_d = items_by_key[d]
            c_d = contraintes_item(it_d)
            d_prio = str(it_d.get("priorite") or "").upper()
            d_prio_rank = prio_rank_map.get(d_prio, 4)
            d_ech = c_d.get("echeance") or ""

            if d_prio_rank < best_prio_rank:
                best_prio_rank = d_prio_rank
                best_prio_str = d_prio

            if d_ech:
                if not best_ech or d_ech < best_ech:
                    best_ech = d_ech

        eff_prio[k] = best_prio_str
        eff_ech[k] = best_ech

        if best_prio_str != intr_prio or best_ech != intr_ech:
            imposers = []
            for d in descendants[k]:
                it_d = items_by_key[d]
                c_d = contraintes_item(it_d)
                d_prio = str(it_d.get("priorite") or "").upper()
                d_prio_rank = prio_rank_map.get(d_prio, 4)
                d_ech = c_d.get("echeance") or ""

                is_prio_imposer = (best_prio_str != intr_prio and d_prio_rank == best_prio_rank)
                is_ech_imposer = (best_ech != intr_ech and d_ech == best_ech)
                if is_prio_imposer or is_ech_imposer:
                    score = (
                        0 if (is_prio_imposer and is_ech_imposer) else 1,
                        d_prio_rank,
                        d_ech or "9999-99-99",
                        -aval.get(d, 0),
                        d,
                    )
                    imposers.append((score, d))
            imposers.sort()
            de = imposers[0][1] if imposers else ""
            heritage[k] = {
                "priorite": best_prio_str,
                "echeance": best_ech,
                "de": de,
            }

    # 6. Motifs d'attente
    attente = {}
    for it in jouables:
        k = it["cle"]
        c_it = contraintes_item(it)
        motifs = []
        # Prérequis
        for p in prereqs[k]:
            if p not in items_by_key:
                motifs.append(f"inconnu:{p}")
            else:
                p_etat = str(items_by_key[p].get("etat") or "").upper()
                if p_etat != "CLOS":
                    motifs.append(f"cause:{p}")
        # pas_avant
        for val in c_it["pas_avant"]:
            if re.match(r"^\d{4}-\d{2}-\d{2}$", val):
                if not maintenant or maintenant < val:
                    motifs.append(f"pas_avant:{val}")
            else:
                if val not in go_owner and k not in go_owner:
                    motifs.append(f"pas_avant:{val}")
        # exclusif (ressource occupée à l'instant)
        for r in c_it["exclusif"]:
            if r in occupees:
                motifs.append(f"exclusif:{r}")
        # quota
        palier = c_it["palier"]
        if palier:
            if quotas is None or palier not in quotas or not quotas.get(palier):
                motifs.append(f"quota:{palier}:INCONNU")
        # en_cours
        if k in en_cours:
            motifs.append(f"en_cours:{en_cours[k]}")

        if motifs:
            attente[k] = motifs

    # Subsomptions (remplace:)
    # Un item ouvert remplace par un item OUVERT -> motif 'remplace_par:<cle>' ; subsomptions=[{par, items tries}]
    # Remplaçant CLOS -> cloturables=[{cle, par}], l'item n'est pas pret (motif 'cloturable_par:<cle>')
    subsomptions_map: dict[str, list[str]] = {}
    cloturables: list[dict[str, str]] = []

    for it in items:
        cle_par = it.get("cle")
        if not cle_par:
            continue
        c_it = contraintes_item(it)
        remplaces = c_it.get("remplace") or []
        if not remplaces:
            continue
        etat_par = str(it.get("etat") or "").upper()
        if etat_par in _JOUABLES:
            for sub in remplaces:
                if sub in jouables_keys and sub != cle_par:
                    subsomptions_map.setdefault(cle_par, []).append(sub)
                    motifs = attente.setdefault(sub, [])
                    m_str = f"remplace_par:{cle_par}"
                    if m_str not in motifs:
                        motifs.append(m_str)
        elif etat_par == "CLOS":
            for sub in remplaces:
                if sub in jouables_keys and sub != cle_par:
                    clot_entry = {"cle": sub, "par": cle_par}
                    if clot_entry not in cloturables:
                        cloturables.append(clot_entry)
                    motifs = attente.setdefault(sub, [])
                    m_str = f"cloturable_par:{cle_par}"
                    if m_str not in motifs:
                        motifs.append(m_str)

    subsomptions = [
        {"par": par, "items": sorted(set(subs))}
        for par, subs in sorted(subsomptions_map.items())
    ]
    cloturables.sort(key=lambda x: (x["cle"], x["par"]))

    # 7. Échéances dépassées
    en_retard = []
    for it in jouables:
        c_it = contraintes_item(it)
        ech = c_it.get("echeance")
        if ech and maintenant and ech < maintenant:
            en_retard.append(it["cle"])
    en_retard.sort()

    # 8. Empreintes et ressources
    empreinte = {it["cle"]: empreinte_item(it) for it in jouables}
    excl = {it["cle"]: set(contraintes_item(it)["exclusif"]) for it in jouables}

    # 9. Couches topologiques (vagues)
    restants = [it for it in jouables if it["cle"] not in cycle_nodes]
    places = set()
    vagues_list = []
    deps = {it["cle"]: set(deps_jouables.get(it["cle"], [])) for it in jouables}

    def _tri(item_dict: dict) -> tuple:
        return _cle_tri_vague(item_dict, eff_prio, eff_ech, aval)

    while restants:
        eligibles = [it for it in restants if deps[it["cle"]].issubset(places)]
        if not eligibles:
            break
        eligibles.sort(key=_tri)
        vague_courante = []
        ressources_vague = set()
        fichiers_vague = set()

        for it in eligibles:
            k = it["cle"]
            r_it = excl[k]
            emp_it = empreinte[k]
            has_res_col = bool(r_it & ressources_vague)
            has_file_col = empreintes_collision(emp_it, fichiers_vague)

            if not has_res_col and not has_file_col:
                vague_courante.append(k)
                ressources_vague.update(r_it)
                fichiers_vague.update(emp_it)
            else:
                if has_file_col:
                    for f in sorted(emp_it):
                        if any(_paths_collision(f, fv) for fv in fichiers_vague):
                            motifs = attente.setdefault(k, [])
                            m_str = f"fichier:{f}"
                            if m_str not in motifs:
                                motifs.append(m_str)
                if has_res_col:
                    for r in sorted(r_it & ressources_vague):
                        motifs = attente.setdefault(k, [])
                        m_str = f"exclusif:{r}"
                        if m_str not in motifs:
                            motifs.append(m_str)

        if not vague_courante:
            break
        vagues_list.append(vague_courante)
        places.update(vague_courante)
        restants = [it for it in restants if it["cle"] not in places]

    # 10. Prêts : items de la vague 0 sans motif d'attente et hors cycles
    prets = [cle for cle in (vagues_list[0] if vagues_list else []) if cle not in attente and cle not in cycle_nodes]

    # 11. Fusions : >=2 items causalement libres et sans motif pas_avant/quota touchant un meme fichier
    par_fichier: dict[str, list[dict]] = {}
    for it in jouables:
        k = it["cle"]
        if k in cycle_nodes:
            continue
        motifs = attente.get(k, [])
        if any(m.startswith(("cause:", "inconnu:", "pas_avant:", "quota:", "en_cours:", "remplace_par:", "cloturable_par:")) for m in motifs):
            continue
        emp = empreinte.get(k, set())
        for f in sorted(emp):
            par_fichier.setdefault(f, []).append(it)

    fusions = []
    for f in sorted(par_fichier.keys()):
        group_items = par_fichier[f]
        if len(group_items) >= 2:
            group_items.sort(key=_tri)
            fusions.append({
                "fichier": f,
                "cles": [it["cle"] for it in group_items],
            })

    return {
        "mode": "OBSERVATION",
        "vagues": vagues_list,
        "prets": prets,
        "attente": attente,
        "liens_deduits": liens_deduits,
        "cycles": cycles,
        "en_retard": en_retard,
        "heritage": heritage,
        "aval": aval,
        "fusions": fusions,
        "subsomptions": subsomptions,
        "cloturables": cloturables,
    }


def plan_puct(items: list, libres: list, resultats: list, visites: dict | None = None, duel: bool = True,
              c: float = _C_PUCT, contexte: dict | None = None, use_epistemic: bool | None = None,
              epistemic_weight: float = 0.1) -> dict:
    """Attributions (item, repondeur) par PUCT, gloutonnes : chaque repondeur libre recoit au plus un item ; un item
    au plus un repondeur, sauf DUEL (P0/P1 de code, deux meilleurs ecrivains libres). Pur, sans E/S."""
    import math
    import sys as _s
    _a = str(Path(__file__).resolve().parents[1] / "app")
    if _a not in _s.path:
        _s.path.insert(0, _a)
    from forge_motivation import force_repondeurs
    visites = visites or {}
    if contexte is None:
        contexte = {
            "maintenant": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "go_owner": [],
            "ressources_occupees": [],
            "quotas": {},
            "en_cours": {},
        }
    ctx = contexte
    en_cours_raw = ctx.get("en_cours")
    en_cours = en_cours_raw if isinstance(en_cours_raw, dict) else (items_en_cours(en_cours_raw) if isinstance(en_cours_raw, (list, tuple)) else {})
    jouables_tous = [it for it in items if str(it.get("etat") or "").upper() in _JOUABLES]
    nb_ecartes = len(items) - len(jouables_tous)
    attente = [it.get("cle") for it in jouables_tous if attend_owner(it)]
    jouables = [it for it in jouables_tous if not attend_owner(it) and it.get("cle") not in en_cours]
    # Owner 14/11 : l'ordre de resolution suit les dependances. La chronologie (prerequis cite/apres/deduits,
    # cycles, priorite heritee, aval) etait calculee mais JAMAIS lue par l'attribution : un item au prerequis
    # ouvert partait avant lui. Seul ce que les dependances permettent est attribue ; le reste est DIT (bloques).
    chronologie = vagues(items, contexte)
    attente_chrono = chronologie.get("attente") or {}
    noeuds_cycle = {n for cy in (chronologie.get("cycles") or []) for n in cy}
    bloques = {}
    for it in jouables:
        k = it.get("cle")
        motifs = [m for m in attente_chrono.get(k, []) if m.startswith(_MOTIFS_BLOQUANTS)]
        if k in noeuds_cycle:
            motifs.append("cycle")
        if motifs:
            bloques[k] = motifs
    jouables = [it for it in jouables if it.get("cle") not in bloques]
    # Perception du corps : RAM/pression inconnues ou >= GENE -> zero ecriture lourde ; ressource exclusive occupee
    # -> exclut les items qui la demandent. Une valeur inconnue n'est JAMAIS une capacite libre.
    # Regle 2 : capacite RAM UNKNOWN ou pression >= gene. Une pression UNKNOWN seule (signal non emis) ne bloque pas
    # quand la RAM libre est mesuree ; elle reste DITE dans perception_raisons, jamais lue comme « calme ».
    ram_inconnue = ctx.get("ram_libre_gb") == "UNKNOWN"
    pression_val = ctx.get("pression_ram")
    pression_gene = (isinstance(pression_val, (int, float)) and not isinstance(pression_val, bool)
                     and pression_val >= _SEUIL_PRESSION_GENE)
    bloquer_ecriture_lourde = ram_inconnue or pression_gene
    res_occ_raw = ctx.get("ressources_occupees")
    occ_set = {str(r).upper() for r in res_occ_raw if r} if isinstance(res_occ_raw, (list, tuple, set)) else set()
    jouables_filtres = []
    for it in jouables:
        k = it.get("cle")
        if bloquer_ecriture_lourde and classe_item(it) == "M:ecrit":
            bloques.setdefault(k, []).append("ram_unknown" if ram_inconnue else "pression_ram_gene")
            continue
        demandes = {str(r).upper() for r in (it.get("ressources") or []) if r}
        conflit = demandes & occ_set
        if conflit:
            bloques.setdefault(k, []).extend(f"ressource_occupee:{r}" for r in sorted(conflit))
            continue
        jouables_filtres.append(it)
    jouables = jouables_filtres
    heritage = chronologie.get("heritage") or {}
    aval = chronologie.get("aval") or {}
    forces = {cl: force_repondeurs(resultats, cl) for cl in ("M:ecrit", "M:lit")}

    def _q(rep, cl):
        u = (forces[cl].get(str(rep).upper()) or {}).get("utilite")
        return _Q_JAMAIS_ESSAYE if u is None else u

    use_ep = (os.getenv("PUCT_USE_EPISTEMIC", "0").strip().lower() in ("1", "true", "yes", "on")
              if use_epistemic is None else bool(use_epistemic))
    epistemic_fn = None
    epistemic_erreurs = []
    if use_ep:
        try:
            # DEFENSIF : les l. 37-38 inserent ROOT et non ROOT/app. Le rouge N'A PAS ete observe (job_b11b313984f9 :
            # NR chemin reel vert des c6593d104, app/ arrive deja par un autre import) ; ligne gardee pour ne pas
            # dependre de cet ordre d'import (NR test_plan_puct_bonus_epistemique_chemin_reel).
            if str(ROOT / "app") not in sys.path:
                sys.path.insert(0, str(ROOT / "app"))
            from forge_active_inference import epistemic_value as epistemic_fn
        except Exception as exc:
            epistemic_erreurs.append(f"import:{type(exc).__name__}")

    total = sum(int(v) for v in visites.values()) + 1
    paires = []
    for it in jouables:
        cl = classe_item(it)
        n = int(visites.get(it.get("cle"), 0))
        bonus = 0.0
        if use_ep and epistemic_fn is not None:
            try:
                surprise = float(it.get("surprise", it.get("incertitude", 0.0)) or 0.0)
                bonus = float(epistemic_weight) * float(epistemic_fn(surprise, n))
            except Exception as exc:
                bonus = 0.0
                epistemic_erreurs.append(f"{it.get('cle')}:{type(exc).__name__}")
        for rep in libres:
            q = _q(rep, cl)
            prio = (heritage.get(it.get("cle")) or {}).get("priorite") or it.get("priorite")
            # prior : priorite HERITEE de l'aval (un prerequis d'un P0 vaut P0), bonus a ce qui debloque le plus
            p = (_POIDS_PRIORITE.get(str(prio or ""), 0.2) * max(0.05, min(1.0, (q + 1.0) / 2.0))
                 * (1.0 + math.log1p(int(aval.get(it.get("cle"), 0)))))
            score = q + c * p * math.sqrt(total) / (1 + n) + bonus
            paires.append({"cle": it.get("cle"), "repondeur": rep, "classe": cl, "priorite": it.get("priorite"),
                           "q": round(q, 4), "p": round(p, 4), "n": n, "bonus_epistemique": round(bonus, 4),
                           "score": round(score, 4), "duel": False})
    paires.sort(key=lambda x: -x["score"])
    pris_rep, pris_item, out = set(), set(), []
    empreintes = {it.get("cle"): empreinte_item(it) for it in jouables}
    fichiers_pris: set = set()
    for x in paires:
        if x["repondeur"] in pris_rep or x["cle"] in pris_item:
            continue
        emp = empreintes.get(x["cle"]) or set()
        if empreintes_collision(emp, fichiers_pris):  # deux delegues sur un meme fichier = clobber
            continue
        fichiers_pris.update(emp)
        rivaux = [y for y in paires if y["cle"] == x["cle"] and y["repondeur"] not in pris_rep
                  and y["repondeur"] != x["repondeur"] and y["q"] > 0]
        if (duel and x["classe"] == "M:ecrit" and x["priorite"] in ("P0", "P1") and x["q"] > 0 and rivaux):
            second = dict(rivaux[0], duel=True)
            out.extend([dict(x, duel=True), second])
            pris_rep.update({x["repondeur"], second["repondeur"]})
        else:
            out.append(x)
            pris_rep.add(x["repondeur"])
        pris_item.add(x["cle"])
    return {"mode": "OBSERVATION", "attributions": out, "ecartes": nb_ecartes,
            "attente_owner": attente, "bloques": bloques, "libres": list(libres), "portes": gestes_groupes(items),
            "chronologie": chronologie, "perception_raisons": ctx.get("perception_raisons") or {},
            "ecriture_lourde_bloquee": bloquer_ecriture_lourde,
            "epistemic_actif": use_ep,
            "epistemic_etat": "erreur" if epistemic_erreurs else ("actif" if use_ep else "inactif"),
            "epistemic_erreurs": epistemic_erreurs}


# Niveau d'hormone NORADRENALINE_PRESSION_RAM a partir duquel la pression est « gene » (= NIVEAU_PALIER["GENE"]).
_SEUIL_PRESSION_GENE = 0.5

# Motifs de `vagues` qui interdisent d'attribuer maintenant (fichier:/exclusif: ne valent que pour la co-planification
# d'une meme vague : l'attribution les traite par collision d'empreinte).
_MOTIFS_BLOQUANTS = ("cause:", "inconnu:", "pas_avant:", "quota:", "remplace_par:", "cloturable_par:")


def _visites_taches() -> tuple:
    """{cle d'item: nombre de taches qui la citent} lu dans sandbox/tasks.db ; ({}, raison) si illisible."""
    import sqlite3
    db = Path(__file__).resolve().parents[1] / "sandbox" / "tasks.db"
    try:
        c = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
        descs = [str(r[0] or "") for r in c.execute("SELECT description FROM tasks")]
        c.close()
    except Exception as exc:  # noqa: BLE001
        return {}, "tasks.db ILLISIBLE (%s) : visites inconnues, comptees 0" % type(exc).__name__
    return descs, ""


def _organe(nom: str):
    """Module d'organe, UNE seule identite : celle que `_percevoir_corps` lit (les doublures patchent CET objet)."""
    import importlib
    try:
        return importlib.import_module("nokido_agent.app." + nom)
    except ImportError:  # repli checkout
        return importlib.import_module("app." + nom)


def _bb_zones() -> set:
    """Noms des zones reellement presentes dans le tableau noir (lecture seule)."""
    try:
        from nokido_agent.app import forge_swarm_blackboard as _bb
    except ImportError:
        import app.forge_swarm_blackboard as _bb
    return {z.get("zone") for z in _bb.list_zones()}


def _percevoir_corps() -> dict:
    """Lit l'etat du corps (quotas, baux, RAM, pression, go_owner) en OBSERVATION seule.
    Toute source illisible vaut 'UNKNOWN' avec sa raison dans perception_raisons (jamais une capacite libre).
    Note : `_ram_libre_gb` et `_lire_baux` sont privees, aucune API publique equivalente n'existe."""
    raisons: dict[str, str] = {}

    def _lire(cle, fn):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            raisons[cle] = f"{type(exc).__name__}: {exc}"
            return "UNKNOWN"

    def _quotas():
        q = _organe("forge_quota_tracker").get_all_quotas(fetch_live=False)
        q = q.get("providers") if isinstance(q, dict) else q
        if not isinstance(q, dict):
            raise ValueError("quotas_invalides")
        return q

    def _occupees():
        baux = _organe("forge_resource_manager")._lire_baux()
        occ = []
        for b in baux or []:
            if isinstance(b, dict) and b.get("etat", "ACTIF") == "ACTIF":
                r = b.get("ressource") or b.get("motif") or b.get("classe") or b.get("service")
                if r:
                    occ.append(r)
        return occ

    def _ram():
        v = _organe("forge_resource_manager")._ram_libre_gb()
        if v is None:
            raise ValueError("ram_libre_none")
        return v

    def _pression():
        r = _organe("forge_endocrine").read_full("NORADRENALINE_PRESSION_RAM")
        if r is None:
            raise ValueError("hormone_absente")
        if getattr(r, "expired", False):
            raise ValueError("hormone_perimee")
        return r.level

    def _go():
        if "go_owner" not in _bb_zones():
            raise LookupError("zone go_owner absente")
        return _bb_read_zone("go_owner")

    return {
        "quotas": _lire("quotas", _quotas),
        "ressources_occupees": _lire("ressources_occupees", _occupees),
        "ram_libre_gb": _lire("ram_libre_gb", _ram),
        "pression_ram": _lire("pression_ram", _pression),
        "go_owner": _lire("go_owner", _go),
        "perception_raisons": raisons,
    }


def _mode_allocation() -> str:
    """Interrupteur global NOKIDO_PUCT_ALLOCATION, lu A CHAQUE APPEL : 'lecture' ou 'off' (defaut, et toute autre valeur)."""
    import os
    v = (os.environ.get("NOKIDO_PUCT_ALLOCATION") or "").strip().lower()
    return "lecture" if v == "lecture" else "off"


def _creer_tache_hub(item: dict, repondeur: str) -> dict:
    """Voie EXISTANTE de creation : `task action=assign` du hub (jamais d'ecriture directe dans tasks.db).
    Pointeur bb:<cle> vers l'item, contrat de livrable exigeant une preuve. {"task_id"} | {"error"} ; ne leve jamais."""
    cle = str(item.get("cle") or "")
    desc = ("Item de roadmap bb:%s (lecture seule / docs, aucun code a ecrire). Reste : %s\n"
            "Livrable : un fichier de PREUVE (constats + references verifiables) ; sans preuve, la tache echoue."
            % (cle, str(item.get("reste") or "")[:600]))
    try:
        from nokido_agent.app.forge_hub_client import HubClient
        hub = HubClient(agent="PUCT_ALLOCATION", timeout=30.0)
        txt = hub.tool("task", {
            "action": "assign", "agent": str(repondeur), "intent": "HANDOFF_NEXT", "description": desc,
            "contrat": {"type": "fichier", "chemins": ["sandbox/workspace/preuve_%s.md" % cle]}})
        if txt is None or not str(txt).strip():
            cause = str(getattr(hub, "derniere_erreur", "") or "cause transport illisible")[:120]
            return {"error": "HUB_SANS_REPONSE : %s" % cause}
        if str(txt).startswith("[Hub] Erreur"):
            return {"error": "HUB_ERREUR : %s" % str(txt)[:120]}
        try:
            d = json.loads(txt)
        except ValueError:
            return {"error": "REPONSE_NON_JSON : %s" % str(txt)[:120]}
    except Exception as e:  # noqa: BLE001 - rendu, jamais cache
        return {"error": "%s: %s" % (type(e).__name__, str(e)[:120])}
    tid = d.get("task_id") if isinstance(d, dict) else None
    return {"task_id": tid} if tid else {"error": "pas de task_id : %s" % str(d)[:160]}


def allouer_lecture(plan: dict, items: list, en_cours: dict, ctx: dict, creer=None) -> dict:
    """Allocation limitee derriere l'interrupteur : en mode 'lecture', AU PLUS UNE tache lecture/docs creee par appel.
    Gardes : item deja en cours, collision d'empreinte avec une tache en cours, RAM/quotas/pression inconnus ou
    >= gene. Ne clot aucun item. Mode 'off' : ne fait rien."""
    mode = _mode_allocation()
    if mode == "off":
        return {"mode": "off", "cree": 0, "raison": "interrupteur_off"}

    def _inconnu(v):
        return v is None or v == "UNKNOWN"

    for k in ("ram_libre_gb", "quotas", "pression_ram"):
        if _inconnu(ctx.get(k)):
            return {"mode": mode, "cree": 0, "raison": "perception_unknown:" + k}
    p = ctx.get("pression_ram")
    if isinstance(p, (int, float)) and not isinstance(p, bool) and p >= _SEUIL_PRESSION_GENE:
        return {"mode": mode, "cree": 0, "raison": "pression_ram_gene"}
    par_cle = {it.get("cle"): it for it in items if isinstance(it, dict)}
    en_cours = en_cours if isinstance(en_cours, dict) else {}
    occupees: set = set()
    for k in en_cours:
        if k in par_cle:
            occupees |= empreinte_item(par_cle[k])
    creer = creer or _creer_tache_hub
    refus: dict = {}
    for x in plan.get("attributions") or []:
        cle = x.get("cle")
        it = par_cle.get(cle)
        if it is None:
            refus[cle] = "item_inconnu"
        elif cle in en_cours:
            refus[cle] = "deja_en_cours"
        elif classe_item(it) != "M:lit":
            refus[cle] = "ecriture_de_code"
        elif empreintes_collision(empreinte_item(it), occupees):
            refus[cle] = "collision_empreinte"
        else:
            r = creer(it, x.get("repondeur"))
            return {"mode": mode, "cree": 1 if not (isinstance(r, dict) and r.get("error")) else 0,
                    "cle": cle, "repondeur": x.get("repondeur"), "resultat": r, "refus": refus}
    return {"mode": mode, "cree": 0, "raison": "aucun_candidat", "refus": refus}


def _plan_cli(libres: list) -> dict:
    """--plan : arbre (ou NOKIDO_PLAN_ARBRE), registre de recompense, visites ; journalise le plan (OBSERVATION)."""
    import os as _os
    import sys as _s
    import time as _t
    _a = str(Path(__file__).resolve().parents[1] / "app")
    if _a not in _s.path:
        _s.path.insert(0, _a)
    from forge_motivation import lire_resultats
    src = _os.environ.get("NOKIDO_PLAN_ARBRE")
    # sans `out`, arbre() ecrit docs/roadmap_arbre.json : refuse au compte bac a sable (mesure 18/10)
    sortie = Path(__file__).resolve().parents[1] / "sandbox" / "workspace" / "roadmap_arbre_plan.json"
    items = (json.loads(Path(src).read_text(encoding="utf-8")) if src else arbre(out=str(sortie))).get("items") or []
    resultats = lire_resultats(_os.environ.get("NOKIDO_MOTIVATION_RESULTATS") or None)
    descs, raison = _visites_taches()
    visites = {it.get("cle"): sum(1 for d in descs if it.get("cle") and it.get("cle") in d) for it in items} \
        if isinstance(descs, list) else {}
    occupes, raison_occ = _occupes()
    en_cours, raison_enc = _en_cours()
    retires = [x for x in libres if str(x).upper() in occupes]
    corps = _percevoir_corps()
    ctx = {
        "maintenant": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "go_owner": corps["go_owner"],
        "ressources_occupees": corps["ressources_occupees"],
        "quotas": corps["quotas"],
        "ram_libre_gb": corps["ram_libre_gb"],
        "pression_ram": corps["pression_ram"],
        "perception_raisons": corps["perception_raisons"],
        "en_cours": en_cours,
    }
    plan = plan_puct(items, [x for x in libres if x not in retires], resultats, visites, contexte=ctx)
    plan.update(ts=_t.time(), visites_raison=raison or None, occupes=retires, occupes_raison=raison_occ or None,
                en_cours=en_cours, en_cours_raison=raison_enc or None)
    if _mode_allocation() != "off":  # mode off : plan strictement inchange
        plan["allocation"] = allouer_lecture(plan, items, en_cours, ctx)
    journal = Path(_os.environ.get("NOKIDO_PLAN_JOURNAL")
                   or Path(__file__).resolve().parents[1] / "sandbox" / "plan_puct_observe.jsonl")
    journal.parent.mkdir(parents=True, exist_ok=True)
    with open(journal, "a", encoding="utf-8") as f:
        f.write(json.dumps(plan, ensure_ascii=False) + "\n")
    return plan


_STOPWORDS_UNIF = frozenset({
    "a", "au", "aux", "avec", "ce", "ces", "dans", "de", "des", "du", "en",
    "et", "est", "il", "la", "le", "les", "leur", "ne", "ou", "par", "pas",
    "pour", "qui", "que", "sa", "se", "ses", "son", "sur", "un", "une",
    "the", "and", "for", "with", "from", "into", "that", "this",
})


def _norm_titre_unif(texte: str) -> str:
    """Normalise un titre pour comparaison (minuscules, ASCII simple, espaces réduits)."""
    t = _mot_normalise(str(texte or "")).lower()
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _mots_significatifs_unif(texte: str) -> set[str]:
    """Mots significatifs (>= 3 chars, hors mots vides) pour recouvrement."""
    return {m for m in _norm_titre_unif(texte).split() if len(m) >= 3 and m not in _STOPWORDS_UNIF}


def _slug_cle_unif(texte: str) -> str:
    """Clé proposée déterministe depuis un texte d'item."""
    mots = [m for m in _norm_titre_unif(texte).split() if m not in _STOPWORDS_UNIF][:6]
    slug = "_".join(mots) if mots else "item"
    return slug[:48]


def _bb_item_info(entry: dict) -> tuple[str, str, str]:
    """Extrait (cle, etat, titre) d'une entrée du tableau noir."""
    cle = str(entry.get("key") or "")
    val = entry.get("value")
    if val is None:
        val = entry.get("fact")
    etat = ""
    titre = ""
    if isinstance(val, dict):
        etat = str(val.get("etat") or "").strip().upper()
        titre = str(val.get("titre") or val.get("texte") or "")
    elif isinstance(val, str):
        try:
            obj = json.loads(val)
            if isinstance(obj, dict):
                etat = str(obj.get("etat") or "").strip().upper()
                titre = str(obj.get("titre") or obj.get("texte") or "")
        except (ValueError, TypeError):  # muet-ok : valeur non JSON = prose libre, lue plus bas comme texte
            pass
        if not etat:
            etat = _etat_arbre(val)
        if not titre:
            titre = val
    if not etat:
        etat = _etat_arbre(str(val) if val is not None else "")
    return cle, etat or "SANS_MARQUEUR", titre


def _extraire_items_doc(path: Path) -> tuple[int, list[tuple[int, str, str]]]:
    """Lit un fichier markdown et extrait [(lineno, etat_doc, texte_nettoye), ...]."""
    lignes = path.read_text(encoding="utf-8", errors="replace").splitlines()
    section_afaire = False
    items: list[tuple[int, str, str]] = []
    for idx, raw in enumerate(lignes, 1):
        s = raw.strip()
        if not s:
            continue
        if s.startswith("#"):
            titre_sec = _mot_normalise(s.lstrip("#").strip())
            section_afaire = bool(re.search(r"\b(A FAIRE|RESTE|TODO)\b", titre_sec))
            continue
        m_chk = re.match(r"^[-*]\s*\[([ xX])\]\s*(.+)$", s)
        if m_chk:
            est_clos = m_chk.group(1).lower() == "x"
            texte = m_chk.group(2).strip()
            items.append((idx, "CLOS" if est_clos else "OUVERT", texte))
            continue
        m_puce = re.match(r"^(?:[-*]|\d+\.)\s+(.+)$", s)
        corps = m_puce.group(1).strip() if m_puce else s
        if corps.startswith("✅"):
            items.append((idx, "CLOS", corps.lstrip("✅").strip()))
            continue
        if corps.startswith(("⬜", "🔄")):
            items.append((idx, "OUVERT", corps.lstrip("⬜🔄").strip()))
            continue
        etat_m = _etat_arbre(corps)
        if etat_m == "CLOS":
            items.append((idx, "CLOS", corps))
        elif etat_m in ("OUVERT", "PARTIEL", "DECISION_OWNER", "OWNER_PLANIFIE"):
            items.append((idx, etat_m, corps))
        elif m_puce and section_afaire:
            items.append((idx, "OUVERT", corps))
    return len(lignes), items


def _resoudre_sources_unif(sources) -> list[Path]:
    """Résout une liste de chemins ou motifs glob en liste ordonnée de Path."""
    import glob as _glob
    resolus: list[Path] = []
    vus: set[str] = set()
    for src in sources or []:
        s = str(src)
        if any(c in s for c in ("*", "?", "[")):
            matches = sorted(_glob.glob(s, recursive=True))
            if matches:
                for m in matches:
                    if m not in vus:
                        vus.add(m)
                        resolus.append(Path(m))
                continue
        if s not in vus:
            vus.add(s)
            resolus.append(Path(s))
    return resolus


def proposer_unification(sources, out=None) -> dict:
    """Unifie des sources roadmap en PROPOSITION d'items structurés (lecture seule du tableau noir)."""
    bb_raw = _bb_read_zone("architecture_rules", category="roadmap", limit=1000)
    bb_entries = []
    for entry in bb_raw:
        if isinstance(entry, dict):
            cle, etat, titre = _bb_item_info(entry)
            bb_entries.append({
                "cle": cle,
                "etat": etat,
                "titre_norm": _norm_titre_unif(titre),
                "mots": _mots_significatifs_unif(titre),
            })

    items_out: list[dict] = []
    conflits: list[dict] = []
    sources_rapport: dict[str, dict] = {}
    doublons = 0
    nouveaux = 0

    for path in _resoudre_sources_unif(sources):
        clef_src = str(path)
        if not path.exists() or not path.is_file():
            sources_rapport[clef_src] = {"lus": 0, "items": 0, "erreur": "fichier_absent"}
            continue
        try:
            nb_lus, extraits = _extraire_items_doc(path)
        except OSError as exc:
            sources_rapport[clef_src] = {"lus": 0, "items": 0, "erreur": str(exc)}
            continue
        sources_rapport[clef_src] = {"lus": nb_lus, "items": len(extraits), "erreur": None}

        for lineno, etat_doc, texte in extraits:
            cle_prop = _slug_cle_unif(texte)
            item = structurer(texte, cle_prop)
            if item["etat"] == "SANS_MARQUEUR":
                item["etat"] = etat_doc
            item["cle"] = cle_prop
            item["source"] = f"{clef_src}:{lineno}"

            titre_norm = _norm_titre_unif(item["titre"])
            mots_item = _mots_significatifs_unif(item["titre"])
            cible_bb = None
            for bb in bb_entries:
                if bb["cle"] and bb["cle"] == cle_prop:
                    cible_bb = bb
                    break
                if titre_norm and bb["titre_norm"] == titre_norm:
                    cible_bb = bb
                    break
                if mots_item and bb["mots"]:
                    recouvrement = len(mots_item & bb["mots"]) / len(mots_item)
                    if recouvrement >= 0.60:
                        cible_bb = bb
                        break

            if cible_bb is not None:
                etat_bb = cible_bb["etat"]
                doc_clos = etat_doc == "CLOS"
                bb_clos = etat_bb == "CLOS"
                bb_ouvert = etat_bb in ("OUVERT", "PARTIEL", "DECISION_OWNER", "OWNER_PLANIFIE", "SANS_MARQUEUR")
                if (doc_clos and bb_ouvert) or (not doc_clos and bb_clos):
                    conflits.append({
                        "cle": cible_bb["cle"],
                        "source": item["source"],
                        "etat_doc": etat_doc,
                        "etat_bb": etat_bb,
                        "titre": item["titre"],
                        "statut": "conflit_etat",
                    })
                if not doc_clos:
                    item["statut"] = "doublon"
                    item["doublon_de"] = cible_bb["cle"]
                    doublons += 1
                    items_out.append(item)
            else:
                if etat_doc != "CLOS":
                    item["statut"] = "nouveau"
                    nouveaux += 1
                    items_out.append(item)

    resultat = {
        "items": items_out,
        "doublons": doublons,
        "nouveaux": nouveaux,
        "conflits": conflits,
        "sources": sources_rapport,
    }
    if out is not None:
        out_path = Path(out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(resultat, ensure_ascii=False, indent=2), encoding="utf-8")
        md_path = out_path.with_suffix(".md")
        lignes_md = [
            "# Proposition d'unification roadmap",
            "",
            f"- Nouveaux : {nouveaux}",
            f"- Doublons : {doublons}",
            f"- Conflits d'état : {len(conflits)}",
            "",
            "## Sources",
        ]
        for src, info in sources_rapport.items():
            err = f" (ERREUR: {info['erreur']})" if info["erreur"] else ""
            lignes_md.append(f"- `{src}` : {info['lus']} lignes lues, {info['items']} items{err}")
        md_path.write_text("\n".join(lignes_md) + "\n", encoding="utf-8")
    return resultat


# ── L6 (22/11) : PROPOSITION de dépendances explicites entre items ─────────────
# Une arête PROPOSÉE porte son motif et sa preuve ; l'owner décide, et rien n'est
# écrit dans CARTE_DEPENDANCES. Une collision d'empreinte ne crée JAMAIS d'arête :
# elle dit seulement que deux items ne tournent pas ensemble (exclusif).
ROADMAP_V2 = ROOT / "sandbox" / "roadmap_v2"
DEPENDANCES_JSON = ROADMAP_V2 / "proposition_dependances.json"   # sortie L6 (proposition)
SOUS_GOAP_JSON = ROADMAP_V2 / "sous_goap.json"                   # sortie L7 (sous-GOAP)
ITEMS_L5_JSON = ROOT / "sandbox" / "roadmap_v2" / "proposition_items.json"  # entrée L5
ARBRE_REFLEXIONS = ROOT / "sandbox" / "arbre_reflexions.json"    # fils de réflexion
DEMANDES_VERIFIEES = ROOT / "sandbox" / "demandes_verifiees.json"  # textes/dates des indices


def _reste_texte_item(item: dict) -> str:
    """`reste` d'un item en texte : la liste rendue par structurer() est aplatie, jamais devinée."""
    reste = item.get("reste")
    if isinstance(reste, (list, tuple)):
        return " ; ".join(str(x) for x in reste if str(x).strip())
    return str(reste or "")


def _id_item(item: dict) -> str:
    """Clé stable d'un item (cle L5, id ou key) ; vide si l'item n'en porte pas."""
    return str(item.get("cle") or item.get("id") or item.get("key") or "").strip()


def _titre_item(item: dict) -> str:
    """Titre d'un item, à défaut son texte, à défaut sa clé."""
    return str(item.get("titre") or item.get("texte") or "").strip() or _id_item(item)


def _date_entier(valeur) -> str:
    """Date AAAA-MM-JJ depuis un epoch ou une chaîne ; '?' si illisible (jamais devinée)."""
    if valeur is None:
        return "?"
    if isinstance(valeur, (int, float)):
        try:
            return datetime.fromtimestamp(float(valeur), timezone.utc).strftime("%Y-%m-%d")
        except (OverflowError, OSError, ValueError):
            return "?"
    m = re.search(r"(\d{4}-\d{2}-\d{2})", str(valeur))
    return m.group(1) if m else "?"


def _termes_rares_fils(enonces: list[dict]) -> set[str]:
    """Termes rares : significatifs, >= 4 lettres, cités par 2 énoncés au plus."""
    df: dict[str, int] = {}
    for e in enonces:
        for t in {m for m in _mots_significatifs_unif(e["texte"]) if len(m) >= 4}:
            df[t] = df.get(t, 0) + 1
    return {t for t, n in df.items() if n <= 2}


def _enonces_du_fil(fil: dict, demandes: dict | None) -> list[dict]:
    """Énoncés d'un fil, du plus ancien au plus récent : [{indice, texte, date}].

    Trois formes acceptées, dans cet ordre : `enonces` déjà portés par le fil (NR, enrichissement) ;
    `indices` résolus dans demandes_verifiees.json (sortie réelle de _main_enonces) ; la `racine` seule.
    """
    enonces: list[dict] = []
    brut = fil.get("enonces")
    if isinstance(brut, list):
        for k, e in enumerate(brut):
            if not isinstance(e, dict):
                continue
            texte = str(e.get("texte") or e.get("racine") or "").strip()
            if not texte:
                continue
            enonces.append({"indice": e.get("indice", e.get("index", k)), "texte": texte,
                            "date": _date_entier(e.get("date") or e.get("vu_le") or e.get("horodatage"))})
    if not enonces and isinstance(demandes, dict):
        for idx in fil.get("indices") or []:
            try:
                d = demandes.get(int(idx))
            except (TypeError, ValueError):
                d = None
            if not isinstance(d, dict):
                continue
            texte = str(d.get("texte") or "").strip()
            if not texte:
                continue
            enonces.append({"indice": idx, "texte": texte,
                            "date": _date_entier(d.get("horodatage") or d.get("vu_le"))})
    if not enonces:
        racine = str(fil.get("racine") or "").strip()
        if racine:
            indices = fil.get("indices") or []
            enonces.append({"indice": indices[0] if indices else None, "texte": racine,
                            "date": _date_entier(fil.get("premier_le"))})
    enonces.sort(key=lambda e: (e["date"] if e["date"] != "?" else "9999-99-99",
                                e["indice"] if isinstance(e["indice"], int) else 10 ** 9))
    return enonces


def _chemin_dependance(adj: dict[str, list[str]], depart: str, arrivee: str) -> list[str] | None:
    """Chemin depart -> arrivee dans le graphe DÉJÀ accepté : sa présence prouve qu'une arête fermerait un cycle."""
    if depart == arrivee:
        return [depart]
    vus = {depart}
    pile: list[tuple[str, list[str]]] = [(depart, [depart])]
    while pile:
        noeud, chemin = pile.pop()
        for nxt in sorted(adj.get(noeud, [])):
            if nxt == arrivee:
                return chemin + [nxt]
            if nxt not in vus:
                vus.add(nxt)
                pile.append((nxt, chemin + [nxt]))
    return None


def proposer_dependances(items, fils, out=None, demandes=None, sources=None) -> dict:
    """PROPOSE des arêtes de dépendance entre items — sans écrire la carte, le tableau noir ni docs/.

    Règles : un tag `apres:X`/`remplace:X` donne X -> item ; deux items rattachés (>= 2 termes rares
    communs) à deux énoncés d'un MÊME fil donnent ancien -> récent ; une collision d'empreinte donne
    un `exclusif` SANS arête. Une arête qui fermerait un cycle part dans `cycles_evites`.
    """
    if isinstance(items, dict):
        items = items.get("items") or []
    items = [it for it in (items or []) if isinstance(it, dict)]
    if isinstance(fils, dict):
        fils = fils.get("fils") or []

    # Index de résolution des cibles de tag (clé, clé normalisée, titre normalisé, slug).
    index_cible: dict[str, str] = {}
    for it in items:
        cle = _id_item(it)
        if not cle:
            continue
        titre = _titre_item(it)
        for forme in (cle, _norm_titre_unif(cle), _norm_titre_unif(titre), _slug_cle_unif(titre)):
            if forme:
                index_cible.setdefault(forme, cle)

    candidats: dict[tuple[str, str], dict] = {}
    cibles_inconnues: list[dict] = []

    def _ajouter(de: str, vers: str, motif: str, preuve: str) -> None:
        if not de or not vers or de == vers:
            return
        e = candidats.setdefault((de, vers), {"de": de, "vers": vers, "motifs": [], "preuves": []})
        if motif not in e["motifs"]:
            e["motifs"].append(motif)
        if preuve not in e["preuves"]:
            e["preuves"].append(preuve)

    # Règle 1 — tags déclarés dans le reste : `apres:X` / `remplace:X` -> X est un préalable.
    for it in items:
        cle = _id_item(it)
        if not cle:
            continue
        tags = contraintes_item({"reste": _reste_texte_item(it)})
        for genre in ("apres", "remplace"):
            for cible in tags.get(genre) or []:
                c = str(cible).strip()
                if not c:
                    continue
                resolu = (index_cible.get(c) or index_cible.get(_norm_titre_unif(c))
                          or index_cible.get(_slug_cle_unif(c)))
                if not resolu:
                    cibles_inconnues.append({"item": cle, "motif": "tag", "cible": c,
                                             "preuve": "%s:%s (cible inconnue)" % (genre, c)})
                    continue
                _ajouter(resolu, cle, "tag", "%s:%s -> %s" % (genre, c, cle))

    # Règle 2 — filiation : deux énoncés datés d'un même fil, le plus ancien d'abord.
    fils_info = {"statut": "lu", "exploites": 0, "raison": None}
    if not fils:
        fils_info = {"statut": "IGNORE", "exploites": 0, "raison": "fils indisponibles"}
    else:
        par_fil: list[tuple[dict, list[dict]]] = []
        tous: list[dict] = []
        for fil in fils:
            if not isinstance(fil, dict):
                continue
            enonces = _enonces_du_fil(fil, demandes)
            if len(enonces) >= 2:
                par_fil.append((fil, enonces))
                tous.extend(enonces)
        rares = _termes_rares_fils(tous) if tous else set()
        for fil, enonces in par_fil:
            rattaches: list[tuple[int, int, list[str]]] = []
            for ii, it in enumerate(items):
                mots = {m for m in _mots_significatifs_unif(_titre_item(it)) if len(m) >= 4}
                if not mots:
                    continue
                for ei, e in enumerate(enonces):
                    communs = mots & {m for m in _mots_significatifs_unif(e["texte"]) if len(m) >= 4} & rares
                    if len(communs) >= 2:
                        rattaches.append((ii, ei, sorted(communs)))
            if not rattaches:
                continue
            fils_info["exploites"] += 1
            racine = str(fil.get("racine") or "")[:60]
            for ei in range(len(enonces)):
                for ej in range(ei + 1, len(enonces)):
                    for ii, ai, termes_a in [r for r in rattaches if r[1] == ei]:
                        for jj, bj, termes_b in [r for r in rattaches if r[1] == ej]:
                            if ii == jj:
                                continue
                            _ajouter(_id_item(items[ii]), _id_item(items[jj]), "filiation",
                                     "fil=%s | enonce#%s(%s) -> enonce#%s(%s) | termes=%s"
                                     % (racine, enonces[ai]["indice"], enonces[ai]["date"],
                                        enonces[bj]["indice"], enonces[bj]["date"],
                                        ",".join(sorted(set(termes_a) | set(termes_b)))))

    # Règle 3 — collision d'empreinte : exclusif, jamais une dépendance inventée.
    exclusifs: list[dict] = []
    empreintes = [empreinte_item({"reste": _reste_texte_item(it)}) for it in items]
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = _id_item(items[i]), _id_item(items[j])
            if not a or not b or a == b or not empreintes[i] or not empreintes[j]:
                continue
            if not empreintes_collision(empreintes[i], empreintes[j]):
                continue
            paires = sorted({tuple(sorted((p1, p2))) for p1 in empreintes[i] for p2 in empreintes[j]
                             if _paths_collision(p1, p2)})
            exclusifs.append({"a": a, "b": b, "motif": "collision",
                              "preuve": ["%s ~ %s" % (x, y) for x, y in paires]})

    # Règle 4 — cycles : l'arête qui ferme un cycle est rendue, jamais acceptée. Ordre déterministe,
    # et une arête DÉCLARÉE (tag) passe avant une arête DÉDUITE (filiation).
    noeuds = sorted({n for n in (_id_item(it) for it in items) if n}
                    | {e["de"] for e in candidats.values()} | {e["vers"] for e in candidats.values()})
    adj: dict[str, list[str]] = {n: [] for n in noeuds}
    aretes: list[dict] = []
    cycles_evites: list[dict] = []
    for e in sorted(candidats.values(), key=lambda x: (0 if "tag" in x["motifs"] else 1, x["de"], x["vers"])):
        de, vers = e["de"], e["vers"]
        adj.setdefault(de, [])
        adj.setdefault(vers, [])
        chemin = _chemin_dependance(adj, vers, de)
        if chemin is not None:
            cycles_evites.append({"de": de, "vers": vers, "motif": "+".join(e["motifs"]),
                                  "preuve": " | ".join(e["preuves"]), "cycle": [de] + chemin})
            continue
        adj[de].append(vers)
        aretes.append({"de": de, "vers": vers, "motif": "+".join(e["motifs"]),
                       "preuve": " | ".join(e["preuves"])})
    cycles_residuels = _trouver_cycles(sorted(adj), adj)  # doit rester vide : preuve, pas promesse

    resultat = {
        "genere_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "total_items": len(items),
        "aretes": aretes,
        "exclusifs": exclusifs,
        "cycles_evites": cycles_evites,
        "cycles_residuels": cycles_residuels,
        "cibles_inconnues": cibles_inconnues,
        "fils": fils_info,
        "sources": dict(sources or {}),
        "compte": {"aretes": len(aretes), "exclusifs": len(exclusifs),
                   "cycles_evites": len(cycles_evites)},
    }
    if out is not None:
        out_path = Path(out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(resultat, ensure_ascii=False, indent=2), encoding="utf-8")
        lignes_md = [
            "# Proposition de dépendances roadmap (L6)",
            "",
            f"- Items : {len(items)}",
            f"- Arêtes proposées : {len(aretes)}",
            f"- Exclusifs (collision, sans arête) : {len(exclusifs)}",
            f"- Cycles évités : {len(cycles_evites)}",
            f"- Fils : {fils_info['statut']} ({fils_info['exploites']} exploités"
            + (f", {fils_info['raison']}" if fils_info.get("raison") else "") + ")",
            "",
            "## Arêtes",
        ]
        for a in aretes:
            lignes_md.append(f"- `{a['de']}` -> `{a['vers']}` ({a['motif']}) : {a['preuve']}")
        lignes_md.append("")
        lignes_md.append("## Exclusifs")
        for x in exclusifs:
            lignes_md.append(f"- `{x['a']}` / `{x['b']}` : {', '.join(x['preuve'])}")
        lignes_md.append("")
        lignes_md.append("## Cycles évités")
        for c in cycles_evites:
            lignes_md.append(f"- `{c['de']}` -> `{c['vers']}` fermerait {' -> '.join(c['cycle'])}")
        out_path.with_suffix(".md").write_text("\n".join(lignes_md) + "\n", encoding="utf-8")
    return resultat


def _charger_entrees_dependances():
    """Charge (items, fils, demandes, sources) du sandbox : items L5 + tableau noir, fils, textes des indices."""
    items: list[dict] = []
    sources: dict[str, str] = {}
    if ITEMS_L5_JSON.exists():
        try:
            charge = json.loads(ITEMS_L5_JSON.read_text(encoding="utf-8")) or {}
            items.extend(it for it in (charge.get("items") or []) if isinstance(it, dict))
            sources[str(ITEMS_L5_JSON)] = "lue"
        except (OSError, ValueError) as exc:
            sources[str(ITEMS_L5_JSON)] = "illisible (%s)" % type(exc).__name__
    else:
        sources[str(ITEMS_L5_JSON)] = "absente"
    vus = {_id_item(it) for it in items if _id_item(it)}
    n_bb = 0
    for entry in _bb_read_zone("architecture_rules", category="roadmap", limit=1000):
        if not isinstance(entry, dict):
            continue
        cle, etat, titre = _bb_item_info(entry)
        if not cle or cle in vus:
            continue
        val = entry.get("value")
        struct = lire_structure(val) if isinstance(val, str) else None
        if struct is not None:
            titre = str(struct.get("titre") or struct.get("texte") or titre)
            reste = struct.get("reste")
            reste = " ; ".join(str(x) for x in reste) if isinstance(reste, list) else str(reste or "")
        else:
            reste = _reste_arbre(str(val if val is not None else ""))
        items.append({"cle": cle, "etat": etat, "titre": re.sub(r"\s+", " ", titre)[:120], "reste": reste})
        vus.add(cle)
        n_bb += 1
    sources["tableau_noir:architecture_rules/roadmap"] = "%d items" % n_bb

    fils = []
    if ARBRE_REFLEXIONS.exists():
        try:
            fils = (json.loads(ARBRE_REFLEXIONS.read_text(encoding="utf-8")) or {}).get("fils") or []
            sources[str(ARBRE_REFLEXIONS)] = "%d fils" % len(fils)
        except (OSError, ValueError) as exc:
            sources[str(ARBRE_REFLEXIONS)] = "illisible (%s)" % type(exc).__name__
    else:
        sources[str(ARBRE_REFLEXIONS)] = "absente (fils indisponibles)"

    demandes = None
    if DEMANDES_VERIFIEES.exists():
        try:
            brut = (json.loads(DEMANDES_VERIFIEES.read_text(encoding="utf-8")) or {}).get("demandes") or []
            demandes = {i: d for i, d in enumerate(brut) if isinstance(d, dict)}
            sources[str(DEMANDES_VERIFIEES)] = "%d demandes" % len(demandes)
        except (OSError, ValueError) as exc:
            sources[str(DEMANDES_VERIFIEES)] = "illisible (%s)" % type(exc).__name__
    return items, fils, demandes, sources


# ── L7 (22/11) : sous-GOAP — décomposition des items P0/P1 ouverts en sous-buts ──
_LOGGER_SOUS_GOAP = logging.getLogger(__name__)
_DEFAULT_SOUS_GOAP_MAX_STEPS = 12


def _est_mode_essai_sous_goap(out) -> bool:
    """Vrai si `out` est absent, se termine par `_test` ou contient `essai`."""
    if out is None:
        return True
    s = str(out).strip()
    if not s:
        return True
    low = s.lower()
    if low.endswith("_test") or "essai" in low:
        return True
    return Path(s).stem.lower().endswith("_test")


def _resoudre_goap_fn(nom: str):
    """Résout une primitive GOAP en respectant un monkeypatch sur ce module ou sur forge_goap."""
    courant = globals().get(nom)
    orig = _ORIG_GOAP_FNS.get(nom)
    if courant is not None and courant is not orig:
        return courant
    for mod in (
        _forge_goap,
        sys.modules.get("nokido_agent.app.forge_goap"),
        sys.modules.get("app.forge_goap"),
    ):
        if mod is not None:
            fn = getattr(mod, nom, None)
            if fn is not None and fn is not orig:
                return fn
    return courant


@contextmanager
def _sans_persistance_goap():
    """Neutralise `persist_plan` dans `forge_goap` pendant `decompose_goal` (évite toute
    écriture dans RAG/embeddings.db avant plafonnement ou en mode essai)."""
    modules = []
    for mod in (
        _forge_goap,
        sys.modules.get("nokido_agent.app.forge_goap"),
        sys.modules.get("app.forge_goap"),
    ):
        if mod is not None and all(m is not mod for m, _ in modules):
            modules.append((mod, getattr(mod, "persist_plan", None)))
    try:
        for mod, _ in modules:
            mod.persist_plan = lambda *a, **kw: False
        yield
    finally:
        for mod, orig_fn in modules:
            if orig_fn is not None:
                mod.persist_plan = orig_fn


async def _default_local_llm_call(prompt: str, system: str = "") -> str:
    """Appel par défaut sur le modèle LOCAL du routeur (aucun cloud payant)."""
    try:
        from nokido_agent.app.forge_llm_router import LLMRouter
    except ImportError:
        from app.forge_llm_router import LLMRouter

    res = await asyncio.to_thread(
        lambda: LLMRouter().call_cascade(
            prompt,
            use_case="code",
            max_tokens=600,
            temperature=0.2,
            system=system,
            json_mode=True,
            inject_persona=False,
            force_local=True,
        )
    )
    if isinstance(res, dict) and res.get("ok") and (res.get("text") or "").strip():
        return res["text"]
    motif = (res.get("error") if isinstance(res, dict) else None) or "routeur local indisponible"
    raise RuntimeError(str(motif))


def _wrap_llm_call_fn(llm_call_fn: Optional[Callable]):
    """Adapte une fonction synchrone ou asynchrone au contrat `async (prompt, system) -> str`."""
    if llm_call_fn is None:
        return _default_local_llm_call
    try:
        sig = inspect.signature(llm_call_fn)
        params = [
            p for p in sig.parameters.values()
            if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]
        has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in sig.parameters.values())
        accepts_two = has_varargs or len(params) >= 2
    except (TypeError, ValueError):
        accepts_two = True

    async def _wrapped(prompt: str, system: str) -> str:
        res = llm_call_fn(prompt, system) if accepts_two else llm_call_fn(prompt)
        if inspect.isawaitable(res):
            res = await res
        return res

    return _wrapped


def _run_async_sous_goap(coro):
    """Exécute une coroutine même si une boucle asyncio est déjà active dans le thread."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _priorite_item_sous_goap(item: dict) -> str:
    """Extrait P0/P1/P2 d'un item structuré (`priorite` ou `prio`)."""
    raw = str(item.get("priorite") or item.get("prio") or "").strip().upper()
    if raw:
        return raw
    return _priorite_arbre(_id_item(item), str(item.get("texte") or item.get("titre") or ""))


def decomposer_items(
    items: List[Dict],
    out: Optional[str | Path] = None,
    llm_call_fn: Optional[Callable] = None,
    limite: int = 20,
    max_steps: int = _DEFAULT_SOUS_GOAP_MAX_STEPS,
) -> dict:
    """Décompose les items OUVERTS (P0 puis P1) en plans de sous-buts GOAP (L7).

    Écrit `sous_goap.json` sous `out` (ou directement à `out` si suffixe `.json`).
    N'appelle `persist_plan` que si `out` n'est pas en mode essai (`_test` ou `essai`).
    N'écrit jamais au tableau noir ni dans docs/.
    """
    if isinstance(items, dict):
        items = items.get("items") or []
    items_list = [it for it in (items or []) if isinstance(it, dict)]

    selection = [
        it for it in items_list
        if str(it.get("etat") or "").strip().upper() == "OUVERT"
        and _priorite_item_sous_goap(it) in ("P0", "P1")
    ]

    def _cle_tri(it: dict) -> tuple:
        prio = _priorite_item_sous_goap(it)
        rang = 0 if prio == "P0" else 1
        d = _date_entier(it.get("date") or it.get("created_at") or it.get("cree_le"))
        date_key = d if d != "?" else "9999-99-99"
        return (rang, date_key, _id_item(it))

    selection.sort(key=_cle_tri)
    try:
        lim = max(0, int(limite))
    except (TypeError, ValueError):
        lim = 0

    n_total = len(selection)
    a_traiter = selection[:min(lim, n_total)]
    n_traites = len(a_traiter)
    n_restants = max(0, n_total - n_traites)
    msg_passe = f"{n_traites}/{n_total} items traités, reste {n_restants} ({n_restants} restent)"
    _LOGGER_SOUS_GOAP.info(msg_passe)

    mode_essai = _est_mode_essai_sous_goap(out)
    decompose_fn = _resoudre_goap_fn("decompose_goal")
    plafonner_fn = _resoudre_goap_fn("plafonner_plan")
    persist_fn = _resoudre_goap_fn("persist_plan")
    wrapped_llm = _wrap_llm_call_fn(llm_call_fn)

    resultats_items: list[dict] = []
    for item in a_traiter:
        cle = _id_item(item)
        prio = _priorite_item_sous_goap(item)
        titre = _titre_item(item)
        reste_txt = _reste_texte_item(item)
        goal = f"{titre}\n{reste_txt}" if reste_txt else titre
        context = {
            "cle": cle,
            "contraintes": contraintes_item({"reste": reste_txt}),
            "preuve": str(item.get("preuve") or ""),
        }
        try:
            with _sans_persistance_goap():
                plan = _run_async_sous_goap(
                    decompose_fn(
                        goal,
                        context=context,
                        ring_max=2,
                        max_retries=2,
                        llm_call_fn=wrapped_llm,
                    )
                )
        except Exception as exc:  # noqa: BLE001
            motif = str(exc).strip() or type(exc).__name__
            resultats_items.append({
                "cle": cle,
                "priorite": prio,
                "titre": titre,
                "etat": "ILLISIBLE",
                "motif": motif,
                "plan_id": None,
                "plan": None,
            })
            continue

        plan_err = getattr(plan, "error", None) if plan is not None else "plan absent"
        subgoals = getattr(plan, "subgoals", None) if plan is not None else None
        if plan is None or plan_err or not subgoals:
            motif = str(plan_err or "plan vide (aucun sous-but)")
            resultats_items.append({
                "cle": cle,
                "priorite": prio,
                "titre": titre,
                "etat": "ILLISIBLE",
                "motif": motif,
                "plan_id": None,
                "plan": None,
            })
            continue

        plafond = plafonner_fn(plan, max_steps)
        if not getattr(plan, "subgoals", None):
            resultats_items.append({
                "cle": cle,
                "priorite": prio,
                "titre": titre,
                "etat": "ILLISIBLE",
                "motif": "plan vide après plafonnement",
                "plan_id": None,
                "plan": None,
            })
            continue

        if not mode_essai:
            persist_fn(plan)

        plan_dict = plan.to_dict() if isinstance(plan, PlanTree) or hasattr(plan, "to_dict") else dict(plan)
        plan_id = getattr(plan, "plan_id", None) or (plan_dict.get("plan_id") if isinstance(plan_dict, dict) else None)
        resultats_items.append({
            "cle": cle,
            "priorite": prio,
            "titre": titre,
            "etat": "DECOMPOSE",
            "plan_id": plan_id,
            "plan": plan_dict,
            "plafond": plafond,
            "persiste": not mode_essai,
        })

    resultat = {
        "genere_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "total_eligibles": n_total,
        "traites": n_traites,
        "restants": n_restants,
        "message": msg_passe,
        "mode_essai": mode_essai,
        "items": resultats_items,
    }
    if out is not None:
        out_path = Path(out)
        json_path = out_path if out_path.suffix.lower() == ".json" else out_path / "sous_goap.json"
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(resultat, ensure_ascii=False, indent=2), encoding="utf-8")
    return resultat


def _charger_entrees_sous_goap() -> list[dict]:
    """Charge les items L5 + tableau noir `architecture_rules`/roadmap (lecture seule), structurés."""
    items: list[dict] = []
    if ITEMS_L5_JSON.exists():
        try:
            charge = json.loads(ITEMS_L5_JSON.read_text(encoding="utf-8")) or {}
            items.extend(it for it in (charge.get("items") or []) if isinstance(it, dict))
        except (OSError, ValueError) as e:
            # 10/12 (gate recidive) : un fichier d'items L5 illisible n'est pas « aucun item » ; il se dit.
            __import__("logging").getLogger(__name__).warning(
                "items L5 illisibles (%s) : %s -- sous-GOAP sans eux", ITEMS_L5_JSON, type(e).__name__)
    vus = {_id_item(it) for it in items if _id_item(it)}
    try:
        bb_entries = _bb_read_zone("architecture_rules", category="roadmap", limit=1000)
    except Exception as exc:  # noqa: BLE001 - base BB inaccessible hors contexte owner (ex. bac a sable)
        _LOGGER_SOUS_GOAP.debug("lecture tableau noir sous-GOAP ignoree (%s): %s", type(exc).__name__, exc)
        bb_entries = []
    for entry in bb_entries:
        if not isinstance(entry, dict):
            continue
        cle, etat, titre = _bb_item_info(entry)
        if not cle or cle in vus or cle.startswith(("CURRENT_", "NEXT_")):
            continue
        val = entry.get("value")
        struct = lire_structure(val) if isinstance(val, str) else None
        if struct is not None:
            titre = str(struct.get("titre") or struct.get("texte") or titre)
            reste = struct.get("reste")
            reste = " ; ".join(str(x) for x in reste) if isinstance(reste, list) else str(reste or "")
            prio = struct.get("prio") or _priorite_arbre(cle, titre)
            preuve = str(struct.get("preuve") or "")
        else:
            st = structurer(str(val if val is not None else ""), cle)
            titre = st["titre"] or titre
            reste = _reste_texte_item(st)
            prio = st["prio"]
            preuve = st["preuve"]
        items.append({
            "cle": cle,
            "etat": etat,
            "priorite": prio,
            "titre": re.sub(r"\s+", " ", titre)[:120],
            "reste": reste,
            "preuve": preuve,
        })
        vus.add(cle)
    return items


# ── CLI ───────────────────────────────────────────────────────────────────────
def _main() -> int:
    ap = argparse.ArgumentParser(description="ROADMAP keeper — tenue + présentation")
    ap.add_argument("--regen", action="store_true", help="régénère le doc (tenue)")
    ap.add_argument("--promote", action="store_true", help="promeut la regen vers le canon")
    ap.add_argument("--finalize", action="store_true", help="promote + internalise + annonce")
    ap.add_argument("--present", nargs="?", const="terse",
                    choices=["full", "terse", "prio", "status", "delta"])
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--arbre", action="store_true",
                    help="arbre d'évolution JSON (UI web) depuis le tableau noir")
    ap.add_argument("--contract", action="store_true")
    ap.add_argument("--fast", default="groq", help="provider rapide pour regen (défaut groq)")
    ap.add_argument("--ctx", default=None, help="contexte d'exécution (run_job|trusted)")
    ap.add_argument("--verify", action="store_true",
                    help="registre intent VÉRIFIÉ (dead/done/open : intention confrontée au code réel)")
    ap.add_argument("--structurer", action="store_true",
                    help="migration prose -> roadmap_item : DRY-RUN par defaut")
    ap.add_argument("--appliquer", action="store_true", help="avec --structurer : ecrit reellement")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--plan", action="store_true",
                    help="planificateur AlphaGo (PUCT item x repondeur), OBSERVATION : plan journalise, rien attribue")
    ap.add_argument("--libres", default="", help="avec --plan : repondeurs libres, separes par des virgules")
    ap.add_argument("--html", default=None, metavar="CHEMIN",
                    help="ecrit la page arbre d'evolution (vis-network embarque) ; le JSON va a cote")
    ap.add_argument("--dependances", action="store_true",
                    help="PROPOSITION d'aretes de dependance entre items (L6) : sandbox/roadmap_v2/proposition_dependances.json")
    ap.add_argument("--sous-goap", action="store_true",
                    help="decompose les items ouverts P0/P1 en sous-buts GOAP (L7) : sandbox/roadmap_v2/sous_goap.json")
    ap.add_argument("--limite", type=int, default=20, help="avec --sous-goap : nombre max d'items par passe (defaut 20)")
    a = ap.parse_args()
    try:  # console Windows = cp1252 ; le registre vérifié contient →/emoji/unicode
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001 - muet-ok : console non reconfigurable, la sortie reste lisible en remplacement
        pass

    if a.plan:
        libres = [x.strip() for x in a.libres.split(",") if x.strip()]
        print(json.dumps(_plan_cli(libres), ensure_ascii=False))
        return 0
    if a.html:
        try:
            from nokido_agent.app.web_hub.roadmap_arbre import ecrire_page
        except ImportError:  # repli checkout : le pont nokido_agent n'existe pas
            from app.web_hub.roadmap_arbre import ecrire_page
        doc = arbre(out=Path(a.html).with_suffix(".json"))
        print(json.dumps({"page": str(ecrire_page(doc, a.html)), "items": len(doc.get("items") or [])}))
        return 0
    if a.structurer:
        try:
            from nokido_agent.app.forge_swarm_blackboard import read_zone
        except ImportError:
            from app.forge_swarm_blackboard import read_zone
        faits = read_zone("architecture_rules", category="roadmap", limit=1000) or []
        print(json.dumps(migrer_structurer(faits, dry_run=True), ensure_ascii=False))
        if a.appliquer:
            print("ecriture non branchee ici : --appliquer exige un geste owner", file=sys.stderr)
        return 0
    if a.dependances:
        items_dep, fils_dep, demandes_dep, sources_dep = _charger_entrees_dependances()
        doc = proposer_dependances(items_dep, fils_dep, out=DEPENDANCES_JSON,
                                   demandes=demandes_dep, sources=sources_dep)
        print(json.dumps(doc, ensure_ascii=False))
        return 0
    if a.sous_goap:
        items_sg = _charger_entrees_sous_goap()
        doc = decomposer_items(items_sg, out=ROADMAP_V2, limite=a.limite)
        print(json.dumps(doc, ensure_ascii=False))
        return 0
    if a.selftest:
        return _selftest()
    if a.contract:
        print(json.dumps(CONTRACT, ensure_ascii=False, indent=2))
        return 0
    if a.status:
        print(json.dumps(status(), ensure_ascii=False, indent=2))
        return 0
    if a.arbre:
        print(json.dumps(arbre(), ensure_ascii=False))
        return 0
    if a.verify:
        print(json.dumps(verify(), ensure_ascii=False, indent=1))
        return 0
    if a.present:
        print(present(a.present))
        return 0
    if a.finalize:
        print(json.dumps(finalize(), ensure_ascii=False))
        return 0
    if a.promote:
        print(json.dumps(promote(), ensure_ascii=False))
        return 0
    # défaut (aucun arg, ex. lancé détaché en run_job) = TENUE via groq.
    r = regen(fast=a.fast, ctx=a.ctx)
    print(json.dumps(r, ensure_ascii=False))
    return int(r.get("rc", 1) or 0)


def _selftest() -> int:
    ok = total = 0

    def chk(c, label):
        nonlocal ok, total
        total += 1
        ok += bool(c)
        print(f"  [{'OK' if c else 'FAIL'}] {label}")

    fixture = (
        "# ROADMAP LaForge\n\n"
        "## P0 — socle\n"
        "- ✅ canal postal LIVRÉ\n"
        "- 🔄 LMSTUDIO_TOKEN vault EN COURS\n"
        "- ⬜ nssm AppKillProcessTree RESTE\n\n"
        "## P1 — autonomie\n"
        "- ⭐ forge_gemini_autonomous_agent\n"
        "- [ ] Contract Net Protocol\n"
    )
    terse = _render(fixture, "terse")
    chk("P0" in terse and "P1" in terse, f"terse garde les priorités ({len(terse)} ch)")
    prio = _render(fixture, "prio")
    chk("### P0" in prio and "### P1" in prio, "prio regroupe par P0/P1")
    st = _status(fixture)
    chk(st["total"]["done"] >= 1 and st["total"]["wip"] >= 1 and st["total"]["open"] >= 1,
        f"status compte done/wip/open: {st['total']}")
    chk(st["by_priority"]["P0"]["done"] == 1, f"P0 done=1: {st['by_priority']['P0']}")
    chk(_render("", "terse").startswith("[roadmap vide"), "doc vide -> message clair")
    chk(set(CONTRACT["verbs"]) == {"regen", "present", "status", "contract"}
        and CONTRACT["poolable"] is False, "contrat OrganAgent bien formé")
    chk(callable(regen) and callable(present) and callable(promote), "verbes callables")
    print(f"selftest: {ok}/{total} OK")
    return 0 if ok == total else 1


if __name__ == "__main__":
    raise SystemExit(_main())
