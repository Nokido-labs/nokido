#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""tools/forge_merge_gate.py -- porte de merge wip/<agent> -> alpha, jugee sur le GAIN.

Brique 2 du flux "agent = producteur de patch" (brief isolation multi-agents). Un
agent autonome edite dans son worktree (branche wip/<agent>, cf forge_worktree) ;
ce module DECIDE si ce travail entre dans le canonique. Il MESURE alpha (baseline)
et le worktree (candidat) sur la MEME suite de tests, puis juge le GAIN. Merge
SEULEMENT si AMELIORE ; NEUTRE / DEGRADE / regression = REJET (le wip reste pour
revue). Un patch vert-mais-sans-gain n'entre PAS (reserve owner 2026-07-30).

ANTI-DUP : reutilise forge_worktree (route) et forge_mutation_judge (mesurer,
juger_gain). Ne reimplemente NI la mesure NI le juge.

Le reload du hub apres un merge reste ACTION OWNER (binding MCP coupe + surfaces
actives) : ce module le PROPOSE, ne le declenche jamais.

Owner-run (git). dry-run par defaut : aucun merge sans --apply.

Usage :
    forge_merge_gate.py --agent gemini            # evalue (dry-run)
    forge_merge_gate.py --agent gemini --apply    # merge si AMELIORE
    forge_merge_gate.py --agent gemini --tests tests/nr/test_x.py ...
"""
from __future__ import annotations

__FORGE_COLOR__ = "immunitaire/guard : porte de merge wip vers alpha, jugee sur le gain"  # organe declare le 2026-09-06 (audit de raccordement)

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT))


def _git(args, cwd=None, env=None):
    r = subprocess.run(["git", "-c", "safe.directory=*", *args],
                       cwd=str(cwd or ROOT), capture_output=True, text=True,
                       errors="replace", timeout=120, env=env)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def suite_nr(explicit=None):
    """Suite d'invariants : les tests NR (tests/nr/*.py). Override explicite possible."""
    if explicit:
        return explicit
    return sorted(str(Path(p).relative_to(ROOT)).replace("\\", "/")
                  for p in glob.glob(str(ROOT / "tests" / "nr" / "test_*.py")))


def _wip_branch(agent):
    return "wip/%s" % agent.lower()


JOURNAL_ARENE = ROOT / "sandbox" / "arene_promotion_observe.jsonl"


def _observer_arene(ev):
    """Avis de l'arene darwinienne sur chaque .py du wip, en OBSERVATION (owner 19/10).

    Ne bloque jamais et n'ecrit pas dans darwinian_arena.db : on rejoue son scan AST et sa
    regle de promotion (3 tests synthetiques minimum, qu'un merge n'a pas). Mesure du 19/10 :
    le scan refuse 96 % des modules forge_* -- ce journal chiffre l'inadequation.
    """
    rc, out, _ = _git(["diff", "--name-only", "alpha...%s" % ev["branch"]])
    py = [l for l in out.splitlines() if l.endswith(".py")] if rc == 0 else []
    return _avis_arene([(rel, _git(["show", "%s:%s" % (ev["branch"], rel)])[1]) for rel in py],
                       {"branch": ev["branch"]})


def _avis_arene(fichiers_contenus, provenance: dict) -> dict:
    """Scan AST + regle de promotion de l'arene sur des (fichier, contenu) .py, journalises en OBSERVATION. Jamais
    bloquant. 19/10 : aussi appele par la reconciliation -- l'arene n'avait vu AUCUNE integration reelle.
    24/11 : applique le ring de la PROVENANCE lu au registre (jamais par chemin). ring <= 1 -> NON_APPLICABLE_RING ;
    ring >= 4 ou ring illisible -> scan Ring 4 strict (UNKNOWN != NO)."""
    prov = provenance if isinstance(provenance, dict) else {}

    def _ring_registre(agent_nom):
        if not isinstance(agent_nom, str):
            return None
        cible = agent_nom.strip().upper()
        if not cible or cible == "?":
            return None
        try:
            from nokido_agent.app import forge_videur as _fv
            reg = json.loads(_fv._STORE.read_text(encoding="utf-8"))
            agents = reg.get("agents")
            if not isinstance(agents, dict):
                return None
            ent = None
            for cle, v in agents.items():
                if isinstance(v, dict) and str(cle).upper() == cible:
                    ent = v
                    break
            if ent is None:
                for v in agents.values():
                    if isinstance(v, dict) and any(str(a).upper() == cible for a in (v.get("aliases") or [])):
                        ent = v
                        break
            if ent is None:
                return None
            r = ent.get("ring")
            if r is None or isinstance(r, (bool, float)):
                return None
            return int(r)
        except Exception:  # noqa: BLE001 — registre illisible : ring inconnu -> strict (UNKNOWN != NO)
            return None

    ring = _ring_registre(prov.get("agent"))
    fichiers = []
    for rel, contenu in fichiers_contenus:
        if ring is not None and 0 <= ring <= 1:
            verdict = "NON_APPLICABLE_RING"
            motif = "ring %d <= 1 (scan Ring 4 non applicable)" % ring
        else:
            try:
                from nokido_agent.app.forge_darwinian_arena import _ast_safety_scan
                sain, motif = _ast_safety_scan(contenu)
                verdict = "NON_PROMOUVABLE" if sain else "REFUS_AST"
                motif = "0/3 tests synthetiques" if sain else motif
            except Exception as e:  # arene illisible : INCONNU, jamais un refus ni un accord
                verdict, motif = "INCONNU", "%s: %s" % (type(e).__name__, str(e)[:120])
        fichiers.append({"fichier": rel, "verdict": verdict, "motif": motif})
    # 16/11 : "ts" ISO -- le journal etait compte SANS date par audit_journal_timestamps (NR test_journal_arene_horodate_nr).
    from datetime import datetime as _dt
    obs = {
        "ts": _dt.now().isoformat(timespec="seconds"),
        "mode": "observation",
        "ring_provenance": ring,
        "fichiers": fichiers,
    }
    try:
        JOURNAL_ARENE.parent.mkdir(parents=True, exist_ok=True)
        with open(JOURNAL_ARENE, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(obs, **prov), ensure_ascii=False) + "\n")
    except OSError as e:
        obs["journal"] = "non ecrit : %s" % e
    return obs


def evaluer(agent, tests=None):
    """Mesure baseline(alpha) vs candidat(worktree) et juge le GAIN. NE MERGE PAS."""
    from nokido_agent.tools.forge_worktree import route, ROOT as WT_CANON
    from nokido_agent.app.forge_mutation_judge import mesurer, juger_gain

    wt = route(agent)
    if wt == str(WT_CANON):
        return {"agent": agent, "verdict": "PAS_DE_WORKTREE",
                "pourquoi": "aucun worktree pour %s (create() jamais lance)" % agent}
    branch = _wip_branch(agent)
    rc, _, err = _git(["rev-parse", "--verify", branch])
    if rc != 0:
        return {"agent": agent, "verdict": "PAS_DE_BRANCHE",
                "pourquoi": "branche %s absente (%s)" % (branch, err[:120])}
    rc, ab, _ = _git(["rev-list", "--count", "alpha..%s" % branch])
    ahead = int(ab) if rc == 0 and ab.isdigit() else 0
    if ahead == 0:
        return {"agent": agent, "verdict": "RIEN_A_MERGER",
                "pourquoi": "%s n'a aucun commit au-dela d'alpha" % branch}

    # LE CANDIDAT NE SE JUGE PAS AVEC SES PROPRES TESTS (2026-10-01). `mesurer(tests, cwd=wt)`
    # execute les tests TELS QU'ILS SONT DANS LE WORKTREE : une branche qui affaiblit tests/nr,
    # ou glisse un conftest/addopts qui saute tout, passait verte. La zone de l'evaluateur
    # n'etait appliquee que par `mutable()` (mutation en place). Revue claude.ai
    # (mission_rsi_soif), verifiee dans le code. Hors zone, les tests du worktree SONT ceux
    # d'alpha : le candidat est juge par le juge d'alpha. Diff illisible -> on ne juge pas.
    from nokido_agent.app.forge_mutation_judge import zone_evaluateur_touchee

    rc, noms, err = _git(["diff", "--name-only", "alpha...%s" % branch])
    if rc != 0:
        return {"agent": agent, "branch": branch, "ahead": ahead, "verdict": "INDECIDABLE",
                "pourquoi": "diff alpha...%s illisible (%s) : la zone de l'evaluateur ne peut "
                            "pas etre verifiee, rien n'est juge" % (branch, (err or "")[:120])}
    touches = zone_evaluateur_touchee(noms.splitlines())
    if touches:
        return {"agent": agent, "branch": branch, "ahead": ahead,
                "verdict": "REFUSE_ZONE_EVALUATEUR", "zone_touchee": touches,
                "pourquoi": "le candidat modifie ce qui le juge (%s%s) : il se jugerait avec ses "
                            "propres tests -- revue OWNER, jamais un merge automatique"
                            % (", ".join(touches[:5]), " ..." if len(touches) > 5 else "")}

    tests = suite_nr(tests)
    baseline = mesurer(tests, cwd=str(WT_CANON))   # alpha (canonique)
    candidat = mesurer(tests, cwd=wt)              # worktree de l'agent
    g = juger_gain(baseline, candidat)
    return {"agent": agent, "branch": branch, "ahead": ahead,
            "tests_utilises": len(tests), "verdict": g["verdict"],
            "pourquoi": g["pourquoi"], "baseline": baseline, "candidat": candidat}


def merger(agent, tests=None, apply=False, allow_critical=False):
    """evaluer + merge wip->alpha SI AMELIORE et apply. Sinon rejet (wip conserve)."""
    ev = evaluer(agent, tests)
    ev["applique"] = False
    if apply and ev.get("verdict") == "AMELIORE":
        # PORTE DE L'EVOLUTION (2026-10-01) : appliquer est une mutation du canonique. Jugee AVANT tout appel git, y
        # compris la lecture de l'arene (312aa797c l'avait placee devant : porte fermee, git appele quand meme) ET la
        # lecture `git diff` de la garde CRITICAL_FILE (98d7d39af l'avait placee devant : meme recidive, NR
        # test_porte_evolution_nr::test_la_fusion_appliquee_s_arrete rouge en CI 42536997123).
        from nokido_agent.app.forge_mutation_judge import evolution_autorisee

        porte = evolution_autorisee()
        if not porte["autorisee"]:
            ev["porte"] = porte
            ev["decision"] = "HALTED (%s) : %s -- le wip reste pour revue" % (porte["etat"], porte["motif"])
            return ev
    _fichiers_wip = _git(["diff", "--name-only", "alpha..." + _wip_branch(agent)])[1].splitlines()
    critiques = _garde_critique_integration([f for f in _fichiers_wip if f.strip()], allow_critical,
                                            Path(__file__).resolve().parent.parent, tracer=apply)
    ev["critiques"] = critiques
    if apply and critiques and not allow_critical:
        ev["decision"] = "CRITICAL_FILE REFUSE : %s (derogation --allow-critical requise) -- le wip reste" % critiques
        return ev
    if ev.get("verdict") != "AMELIORE":
        ev["decision"] = "REJET (%s) -- le wip reste pour revue" % ev.get("verdict")
        return ev
    ev["arene"] = _observer_arene(ev)
    if not apply:
        ev["decision"] = "AMELIORE -- merge PROPOSE (dry-run ; relancer avec --apply)"
        return ev
    rc, head, _ = _git(["rev-parse", "--abbrev-ref", "HEAD"])
    if head != "alpha":
        ev["decision"] = "ABANDON : le canonique n'est pas sur alpha (HEAD=%s)" % head
        return ev
    rc, st, _ = _git(["status", "--porcelain"])
    if st:
        ev["decision"] = "ABANDON : working tree canonique non propre"
        return ev
    rc, out, err = _git(["merge", "--no-ff", "-m",
                         "merge(%s): patch juge AMELIORE via merge gate" % ev["branch"],
                         ev["branch"]])
    if rc != 0:
        ev["decision"] = "MERGE ECHOUE : %s" % (err or out)[:200]
        return ev
    ev["applique"] = True
    ev["decision"] = ("MERGE %s -> alpha (AMELIORE). RELOAD HUB = action OWNER "
                      "(binding MCP coupe, surfaces actives)." % ev["branch"])
    return ev


# ---------------------------------------------------------------------------------------------------------------
# RECONCILIATION (decision owner 18/10 : « reconciliateur seul d'abord »). Un commit d'executeur RELU entre dans alpha
# par ses seuls fichiers NOMMES par la tache : les restes balayes (90bc00bee, c4f627a9f : 8 fichiers pour 2 et 5) sont
# ecartes ET dits. La preuve d'un GREEN est son RED (tests nommes), pas un gain de duree. Owner-run, dry-run par defaut.
# Ce n'est pas une mutation autonome : le frein d'evolution ne la bloque pas.
# ---------------------------------------------------------------------------------------------------------------
def plan_reconciliation(fichiers_commit, fichiers_nommes) -> dict:
    c = [f.strip().replace("\\", "/") for f in fichiers_commit if f and f.strip()]
    n = [f.strip().replace("\\", "/") for f in fichiers_nommes if f and f.strip()]
    return {"a_integrer": [f for f in c if f in n], "hors_consigne": [f for f in c if f not in n],
            "manquants": [f for f in n if f not in c]}


def message_reconciliation(sha: str, agent: str, sujet: str, notes=(), intentions=()) -> str:
    """15/12 REL-NOTES : sans `sujet`, le sujet du commit SOURCE (jamais « livraison » quand il est lisible) ; les
    trailers `Changelog:` de la livraison sont reportes, sinon les notes de version perdent ce qui a ete livre.
    16/12 (B90-7) : les trailers `Intent:` aussi, sinon la regle d'intention ARMEE bloquerait toute integration
    d'un nouveau module (NR tests/nr/test_integration_reporte_intent_nr.py)."""
    tete = "integre(%s): %s (reconcilie %s, fichiers nommes seuls)" % (agent, sujet or "livraison", sha)
    lignes = ["Intent: %s" % i.strip() for i in intentions if i and i.strip()]
    lignes += ["Changelog: %s" % n.strip() for n in notes if n and n.strip()]
    return tete + ("\n\n" + "\n".join(lignes) if lignes else "")


def _intentions_source(sha: str, root) -> list:
    """Trailers `Intent:` de la livraison alpha..sha, dedoublonnes ; illisible -> [] DIT, jamais invente."""
    rc, out, err = _git(["log", "--format=%(trailers:key=Intent,valueonly,separator=%x0A)", "alpha.." + sha], root)
    if rc != 0:
        print("[merge-gate] trailers Intent illisibles (%s) : non reportes" % _motif_git(err), file=sys.stderr,
              flush=True)
        return []
    return list(dict.fromkeys(n.strip() for n in (out or "").splitlines() if n.strip()))


def _resume_source(sha: str, root) -> tuple:
    """(sujet, [notes Changelog]) de la livraison alpha..sha ; illisible -> ("", []) DIT, jamais invente."""
    rc, sujet, err = _git(["log", "-1", "--format=%s", sha], root)
    if rc != 0:
        print("[merge-gate] sujet du commit source illisible (%s) : « livraison »" % _motif_git(err),
              file=sys.stderr, flush=True)
        sujet = ""
    rc, out, err = _git(["log", "--format=%(trailers:key=Changelog,valueonly,separator=%x0A)", "alpha.." + sha], root)
    if rc != 0:
        print("[merge-gate] trailers Changelog illisibles (%s) : non reportes" % _motif_git(err), file=sys.stderr,
              flush=True)
        out = ""
    notes = [n.strip() for n in (out or "").splitlines() if n.strip() and n.strip().lower() != "aucun"]
    return (sujet or "").strip(), list(dict.fromkeys(notes))


def _motif_git(err: str, out: str = "") -> str:
    """La CAUSE d'un refus git n'est pas en tete du stderr : celle-ci porte les avertissements du statut (19/10, 0b8cc9ff4
    refuse avec pour seul motif « warning: could not open directory... Permission denied »), et le hook pre-commit ecrit
    la sienne sur STDOUT (132 736 car. de stderr, tous des avertissements). Borne dite."""
    brut = (out or "") + "\n" + (err or "")
    utiles = [l for l in brut.splitlines() if l.strip() and not l.startswith("warning:")]
    motif = "%s [%d car. au total]" % (("\n".join(utiles) or brut.strip())[-300:], len(brut.strip()))
    # 19/11 : « unable to unlink ... Invalid argument » = le compte d'execution n'ecrit pas ce chemin (LaForgeTrusted :
    # RX sur app/, docs/rapports/mesure_acl_laforge_trusted_20261119.md). Le dire, sinon on cherche une panne.
    if "unable to unlink" in brut:
        motif = ("REFUS DE DROITS (le compte d'execution n'ecrit pas ce chemin : passer par la voie hub run action=integrer) : "
                 + motif)
    return motif


def _residus_remise(fichiers, root) -> list[str]:
    """Fichiers de `fichiers` encore differents de HEAD (index OU arbre). Illisible = tous residuels (fail-closed)."""
    rc, out, _err = _git(["status", "--porcelain", "--untracked-files=all", "--"] + list(fichiers), root)
    if rc != 0:
        return list(fichiers)
    restes = []
    for ligne in out.splitlines():
        chemin = ligne[3:].strip().strip('"').replace("\\", "/")
        if " -> " in chemin:
            chemin = chemin.split(" -> ", 1)[1]
        restes.append(chemin)
    return [f for f in fichiers if f.replace("\\", "/") in restes]


def _remettre_alpha(fichiers, root, essais: int = 4) -> list[str]:
    """Annule une extraction (meme partielle) : existant dans HEAD -> checkout HEAD ; NEUF -> rm (un checkout HEAD
    d'un fichier neuf echoue et le laisse dans l'arbre partage -- 9 fichiers le 19/10 ~17 h).

    18/12 : la remise CONSTATE son effet et rend les fichiers RESTES modifies (vide = remise constatee). Mesure :
    un index.lock concurrent (executeur sur un autre lot) l'a fait echouer en silence, la decision annoncait
    « arbre remis a l'etat d'alpha » avec 3 fichiers encore indexes. Elle retente sur verrou avant de conclure."""
    fichiers = list(fichiers)
    restes = fichiers
    for essai in range(max(1, essais)):
        existants = [f for f in restes if _git(["cat-file", "-e", "HEAD:" + f], root)[0] == 0]
        neufs = [f for f in restes if f not in existants]
        if neufs:
            _git(["rm", "-q", "-f", "--ignore-unmatch", "--"] + neufs, root)
            # un neuf jamais indexe (extraction partielle) : rm --ignore-unmatch ne le touche pas
            for f in neufs:
                p = Path(root) / f
                if p.is_file() and _git(["ls-files", "--error-unmatch", "--", f], root)[0] != 0:
                    try:
                        p.unlink()
                    except OSError:  # muet-ok : l'echec n'est pas tu, _residus_remise le constate juste apres
                        pass
        if existants:
            # l'INDEX d'abord (reset ne touche pas l'arbre) : tient meme quand l'ecriture d'un fichier est refusee
            # (MANIFESTO.md ecrit par le compte du hub, « unable to unlink », index neuf sur arbre ancien le 19/10)
            _git(["reset", "-q", "--"] + existants, root)
            _git(["checkout", "HEAD", "--"] + existants, root)
        restes = _residus_remise(fichiers, root)
        if not restes:
            return []
        if essai < essais - 1:
            time.sleep(1.5 * (essai + 1))
    return restes


def _suffixe_remise(restes) -> str:
    """Fin de decision qui dit le REEL de la remise, jamais une remise supposee."""
    if not restes:
        return "arbre remis a l'etat d'alpha"
    return ("REMISE INCOMPLETE : %s restent modifies dans l'arbre partage (index ou disque) -- a remettre "
            "a la main : git reset -q -- <f> puis git checkout HEAD -- <f>" % ", ".join(restes))


def _garde_critique_integration(fichiers, allow_critical, root, tracer=False) -> list:
    """Choix owner 8/11 : le garde CRITICAL_FILE vit a l'ENTREE dans alpha (plus au commit du worktree de tache).
    Rend la liste des fichiers critiques. FAIL-CLOSED : garde indisponible -> TOUS les fichiers comptent comme
    critiques (refus sans derogation), et c'est DIT. La derogation n'est tracee qu'a son USAGE (tracer = apply)."""
    try:
        try:
            from nokido_agent.tools import forge_critical_gate as _cg
        except ImportError:
            import forge_critical_gate as _cg
        if not _cg.liste_critique():
            # banc B5 (18/12) : `liste_critique()` rend frozenset() quand le module de securite est illisible ;
            # « aucun fichier critique » n'est pas une mesure, c'est un garde aveugle -> fail-closed.
            raise RuntimeError("liste critique vide ou illisible")
        critiques = list(_cg.fichiers_critiques(fichiers))
    except Exception as e:  # noqa: BLE001
        print("[merge_gate] garde CRITICAL_FILE INDISPONIBLE (%s) : tout fichier traite comme critique"
              % type(e).__name__, file=sys.stderr)
        critiques = list(fichiers)
    if tracer and allow_critical and critiques:
        d = Path(root) / "sandbox"
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "git_gate_derogations.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": int(time.time()), "fichiers": critiques, "origine": "integration"},
                               ensure_ascii=False) + "\n")
    return critiques


def _consigner_decision(r, verdict, origine, root) -> None:
    """R0-a : consigne la decision de l'INTEGRATEUR (source=integrateur) dans le registre du Q du PUCT. Appelee
    seulement APRES l'effet (commit present sur alpha, ou rejet constate), jamais sur une intention. Un echec
    d'ecriture est DIT (r['consignation']) et sur stderr, jamais avale."""
    try:
        try:
            from nokido_agent.app import forge_motivation as _fm
        except ImportError:
            sys.path.insert(0, str(Path(root) / "app"))
            import forge_motivation as _fm
        if os.environ.get("NOKIDO_MOTIVATION_RESULTATS"):
            _fm.RESULTATS = Path(os.environ["NOKIDO_MOTIVATION_RESULTATS"])
        o = origine or {}
        job = o.get("job_id") or o.get("sha") or o.get("sauvegarde")
        rep = o.get("agent") or "INCONNU"
        _fm.recompenser_resultat(rep, "M:ecrit", verdict, preuve=str(r.get("decision", ""))[:200],
                                 job_id=job, sha=o.get("sha"), source="integrateur")
        r["consignation"] = "%s consignee" % verdict
    except Exception as e:  # noqa: BLE001
        r["consignation"] = "ECHEC consignation %s : %s: %s" % (verdict, type(e).__name__, str(e)[:160])
        print("[merge_gate] " + r["consignation"], file=sys.stderr)


def _version_alpha_dans_livraison(fichier, base, sha, root) -> bool:
    """Vrai si le blob d'alpha pour `fichier` figure dans un commit de la livraison (base..sha] : la livraison est
    partie de cette version, l'extraction par fichier entier n'efface donc rien d'alpha. Illisible -> Faux (refus)."""
    rc, blob, _ = _git(["rev-parse", "alpha:" + fichier], root)
    if rc != 0 or not (blob or "").strip():
        return False
    rc, revs, _ = _git(["rev-list", base + ".." + sha], root)
    if rc != 0:
        return False
    for c in (revs or "").split():
        rc_c, b, _ = _git(["rev-parse", c + ":" + fichier], root)
        if rc_c == 0 and (b or "").strip() == blob.strip():
            return True
    return False


_OID_RE = re.compile(r"^[0-9a-fA-F]{40,64}$")
_STAGE_CONFLIT_RE = re.compile(r"^\d{6}\s+[0-9a-fA-F]+\s+[123]\t(.+)$")
_MSG_CONFLIT_RE = re.compile(r"^CONFLICT \([^)]+\): (?:Merge conflict in (.+)|(.+?) (?:deleted|renamed) in )")


def _parser_conflits_merge_tree(out: str) -> list[str]:
    """Extrait la liste ordonnee et dedupliquee des chemins en conflit depuis stdout de `git merge-tree --write-tree`."""
    conflits: list[str] = []
    for line in (out or "").splitlines():
        m = _STAGE_CONFLIT_RE.match(line)
        if m:
            p = m.group(1).strip()
            if p.startswith('"') and p.endswith('"') and len(p) >= 2:
                p = p[1:-1]
            if p:
                conflits.append(p)
    if not conflits:
        for line in (out or "").splitlines():
            m = _MSG_CONFLIT_RE.match(line)
            if m:
                p = (m.group(1) or m.group(2) or "").strip()
                if p:
                    conflits.append(p)
    return list(dict.fromkeys(conflits))


def _merge_tree_3_voies(base: str, ref_a: str, ref_b: str, root: Path) -> dict:
    """Execute `git merge-tree --write-tree --merge-base=<base> <ref_a> <ref_b>` sans toucher le worktree.
    Retourne {"statut": "propre"|"conflit"|"indisponible", "tree": str|None, "conflits": list[str], ...}."""
    rc, out, err = _git(["merge-tree", "--write-tree", f"--merge-base={base}", ref_a, ref_b], root)
    lignes = (out or "").splitlines()
    first = lignes[0].strip() if lignes else ""
    oid = first if _OID_RE.match(first) else None
    if rc == 0 and oid:
        return {"statut": "propre", "tree": oid, "conflits": []}
    if rc == 1:
        conflits = _parser_conflits_merge_tree(out)
        if conflits:
            return {"statut": "conflit", "tree": oid, "conflits": conflits}
    return {"statut": "indisponible", "tree": None, "conflits": [], "erreur": _motif_git(err, out)}


def predire_conflits(shas, root=None, alpha: str = "alpha") -> dict:
    """Pour N livraisons en attente, predit les conflits contre `alpha` via merge-tree --write-tree sans rien appliquer.
    Retourne {"alpha": alpha, "resultats": {sha: {"statut": ..., "conflits": [...]}}, "ordre_suggere": [...]}."""
    root = Path(root) if root else Path(__file__).resolve().parent.parent
    resultats: dict[str, dict] = {}
    propres: list[str] = []
    conflits_shas: list[tuple[int, str]] = []
    erreurs: list[str] = []
    for sha in shas:
        rc_b, base, err_b = _git(["merge-base", alpha, sha], root)
        if rc_b != 0 or not (base or "").strip():
            resultats[sha] = {"statut": "erreur", "conflits": [], "erreur": _motif_git(err_b, base)}
            erreurs.append(sha)
            continue
        mt = _merge_tree_3_voies(base.strip(), alpha, sha, root)
        if mt["statut"] == "propre":
            resultats[sha] = {"statut": "propre", "conflits": [], "tree": mt["tree"]}
            propres.append(sha)
        elif mt["statut"] == "conflit":
            resultats[sha] = {"statut": "conflit", "conflits": mt["conflits"]}
            conflits_shas.append((len(mt["conflits"]), sha))
        else:
            resultats[sha] = {"statut": "erreur", "conflits": [], "erreur": mt.get("erreur", "merge-tree indisponible")}
            erreurs.append(sha)
    conflits_shas.sort(key=lambda x: x[0])
    ordre_suggere = propres + [s for _, s in conflits_shas] + erreurs
    return {"alpha": alpha, "resultats": resultats, "ordre_suggere": ordre_suggere}


def _fichiers_ignores(fichiers, root):
    """Retourne [(chemin, regle)] pour les fichiers du plan ignores par git (.gitignore, etc.)."""
    if not fichiers:
        return []
    rc, out, _ = _git(["check-ignore", "-v", "--"] + list(fichiers), root)
    if rc != 0 or not out:
        return []
    ignores = []
    for ligne in out.splitlines():
        if "\t" in ligne:
            regle, chemin = ligne.split("\t", 1)
            # « source:ligne:motif » ; un motif « ! » RE-INCLUT le chemin : check-ignore -v
            # l'affiche quand meme (NR test_merge_gate_ignore_negation_nr).
            m = re.match(r"^(.*?):(\d+):(.*)$", regle.strip())
            if m and m.group(3).startswith("!"):
                continue
            ignores.append((chemin.strip(), regle.strip()))
        elif ligne.strip():
            ignores.append((ligne.strip(), "gitignore"))
    return ignores


TASKS_DB = ROOT / "sandbox" / "tasks.db"


def _tache_remplacee_de(sha, root):
    """DELEG-REAFF-002 : (task_id, remplacante|None, trouvee). Tache lue dans le message (« Tache <id>, ») puis tasks.db."""
    import sqlite3
    rc, msg, _ = _git(["show", "-s", "--format=%B", sha], root)
    m = re.search(r"Tache (\S+?),", msg or "") if rc == 0 else None
    if not m:
        return None, None, False
    tid = m.group(1)
    try:
        c = sqlite3.connect(str(TASKS_DB), timeout=5)
        try:
            cols = {x[1] for x in c.execute("PRAGMA table_info(tasks)")}
            champ = "remplacee_par" if "remplacee_par" in cols else "NULL"
            row = c.execute("SELECT status, %s FROM tasks WHERE id=?" % champ, (tid,)).fetchone()
        finally:
            c.close()
    except Exception:  # noqa: BLE001
        return tid, None, False
    if not row:
        return tid, None, False
    return tid, (str(row[1] or "?") if row[0] == "superseded" else None), True


import threading as _threading

_VERROU_INTEGRATION = _threading.Lock()


def _dossier_verrou(racine: Path) -> Path:
    """Repertoire git COMMUN de `racine`, jamais l'arbre de travail. Sous-module ou worktree, `.git` est un FICHIER
    (`gitdir: <...>`, `commondir` pour un worktree) : le verrou tombait a la racine de l'arbre et la CI de reference
    refusait la capture (`nokido_integration.lock [INATTENDU]`, rejeu 7f0fca394). Illisible -> dossier temporaire :
    jamais l'arbre juge."""
    import tempfile

    gd = racine / ".git"
    if gd.is_dir():
        return gd
    try:
        ligne = gd.read_text(encoding="utf-8").strip()
        if ligne.startswith("gitdir:"):
            wt = Path(ligne.split(":", 1)[1].strip())
            wt = wt if wt.is_absolute() else (racine / wt)
            commun = wt / "commondir"
            if commun.is_file():
                c = Path(commun.read_text(encoding="utf-8").strip())
                return (c if c.is_absolute() else (wt / c)).resolve()
            return wt.resolve()
    except OSError:  # muet-ok : repli temporaire rendu juste en dessous
        pass
    return Path(tempfile.gettempdir())


def reconcilier(sha, fichiers_nommes, apply=False, agent="?", sujet="", tests=None, root=None,
                allow_critical=False, job_id=None):
    """Serialise les integrations : un seul reconcilier a la fois (verrou process + fichier) ; un second ATTEND
    au lieu d'echouer sur index.lock."""
    _root = Path(root) if root else Path(__file__).resolve().parent.parent
    with _VERROU_INTEGRATION:
        fh = None
        try:
            try:
                fh = open(_dossier_verrou(_root) / "nokido_integration.lock", "a+")
                try:
                    import msvcrt
                    fh.seek(0)
                    while True:
                        try:
                            msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
                            break
                        except OSError:  # muet-ok : LK_LOCK rend la main apres ~10 s, on continue d'ATTENDRE le verrou
                            continue
                except ImportError:
                    import fcntl
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            except OSError as exc:
                # Sans verrou FICHIER, seul le verrou de processus serialise : le dire, ne pas l'avaler.
                print("[merge-gate] verrou fichier indisponible (%s) : serialisation intra-processus seule"
                      % type(exc).__name__, file=sys.stderr, flush=True)
            return _reconcilier_impl(sha, fichiers_nommes, apply=apply, agent=agent, sujet=sujet, tests=tests,
                                     root=root, allow_critical=allow_critical, job_id=job_id)
        finally:
            if fh is not None:
                try:
                    fh.close()
                except OSError:  # muet-ok : fermeture du descripteur de verrou, le travail est deja rendu
                    pass


def _reconcilier_impl(sha,fichiers_nommes, apply=False, agent="?", sujet="", tests=None, root=None, allow_critical=False,
                job_id=None):
    root = Path(root) if root else Path(__file__).resolve().parent.parent
    # 9/11 : l'executeur livre en DEUX commits (RED : le test ; puis le code). Le plan couvre toute la livraison
    # (alpha...sha) -- toujours filtree par les fichiers NOMMES ; repli sur le seul commit si alpha est illisible.
    rc, out, err = _git(["diff", "--name-only", "alpha..." + sha], root)
    if rc != 0 or not (out or "").strip():
        rc, out, err = _git(["show", "--name-only", "--format=", sha], root)
    if rc != 0:
        return {"sha": sha, "applique": False, "decision": "ABANDON : commit illisible (%s)" % (err or out)[:160]}
    plan = plan_reconciliation(out.splitlines(), fichiers_nommes)
    r = {"sha": sha, "plan": plan, "applique": False}
    _tid, _rempl, _vu = _tache_remplacee_de(sha, root)
    if _rempl:
        r["decision"] = "REFUSE"
        r["motif"] = "Tâche remplacée par %s" % _rempl
        r["tache_origine"] = _tid
        return r
    if _tid and not _vu:
        r["note_tache"] = "task not found : %s (comportement inchange)" % _tid
    critiques = _garde_critique_integration(plan["a_integrer"], allow_critical, root, tracer=apply)
    r["critiques"] = critiques
    if not plan["a_integrer"]:
        r["decision"] = "RIEN A INTEGRER : aucun fichier nomme dans le commit"
        return r
    ignores = _fichiers_ignores(plan["a_integrer"], root)
    if ignores:
        r["ignores"] = [{"fichier": f, "regle": reg} for f, reg in ignores]
        r["decision"] = "ABANDON : %d fichier(s) ignore(s) par git (%s) -- regle(s) : %s" % (
            len(ignores), ", ".join(f for f, _ in ignores), ", ".join(reg for _, reg in ignores))
        return r
    if not apply:
        r["decision"] = "DRY-RUN : %d fichier(s) a integrer, %d ecarte(s) hors consigne" % (
            len(plan["a_integrer"]), len(plan["hors_consigne"]))
        return r
    if critiques and not allow_critical:
        r["decision"] = "CRITICAL_FILE REFUSE : %s (derogation --allow-critical requise)" % critiques
        r["applique"] = False
        return r
    rc, head, _ = _git(["rev-parse", "--abbrev-ref", "HEAD"], root)
    if head != "alpha":
        r["decision"] = "ABANDON : le canonique n'est pas sur alpha (HEAD=%s)" % head
        return r
    # 9/11 : l'extraction est par FICHIER ENTIER. Un fichier du plan modifie dans alpha depuis la base de la livraison
    # serait ECRASE. 02/12 : si un fichier du plan a avance dans alpha, tenter une fusion 3 voies sans worktree via
    # `git merge-tree --write-tree` et n'extraire que les fichiers du plan depuis l'arbre fusionne.
    source_ref = sha
    rc_b, base, _ = _git(["merge-base", "alpha", sha], root)
    if rc_b == 0 and (base or "").strip():
        _, chg, _ = _git(["diff", "--name-only", base.strip(), "alpha", "--"] + plan["a_integrer"], root)
        avances = [f for f in (chg or "").splitlines() if f.strip()]
        # 23/11 : une livraison FILLE d'un lot deja integre sous un autre sha (E part de B ; B entre par 076b65dc6)
        # a pour merge-base un ancetre d'avant B. Le fichier « avance » n'est en danger que si la version d'alpha
        # MANQUE a l'historique de la livraison : presente telle quelle (meme blob), la livraison en derive, rien
        # ne s'ecrase.
        avances = [f for f in avances if not _version_alpha_dans_livraison(f, base.strip(), sha, root)]
        if avances:
            mt = _merge_tree_3_voies(base.strip(), "alpha", sha, root)
            if mt["statut"] == "propre" and mt["tree"]:
                source_ref = mt["tree"]
                r["fusion_3_voies"] = {"base": base.strip(), "tree": mt["tree"], "avances": avances}
            elif mt["statut"] == "conflit":
                conflits_plan = [c for c in mt["conflits"] if c in plan["a_integrer"]]
                if not conflits_plan and mt["tree"]:
                    source_ref = mt["tree"]
                    r["fusion_3_voies"] = {
                        "base": base.strip(),
                        "tree": mt["tree"],
                        "avances": avances,
                        "conflits_hors_plan_ignores": mt["conflits"],
                    }
                else:
                    r["conflits"] = conflits_plan or mt["conflits"]
                    r["decision"] = "ABANDON : conflits de fusion 3 voies sur %s" % ", ".join(r["conflits"])
                    return r
            else:
                r["decision"] = ("ABANDON : %s modifie(s) dans alpha depuis la base de la livraison ; l'extraction par "
                                 "fichier entier ecraserait alpha -- fusion 3 voies indisponible (%s)"
                                 % (", ".join(avances), mt.get("erreur", "merge-tree illisible")))
                return r
    rc, _, err = _git(["checkout", source_ref, "--"] + plan["a_integrer"], root)
    if rc != 0:
        _restes = _remettre_alpha(plan["a_integrer"], root)
        r["remise_incomplete"] = _restes
        r["decision"] = "ABANDON : extraction refusee (%s) -- %s" % (_motif_git(err), _suffixe_remise(_restes))
        return r
    if allow_critical and critiques:
        r["derogation_critique"] = True
    sujet_source, notes = _resume_source(sha, root)
    return _achever(r, plan, root, tests, message_reconciliation(sha, agent, sujet or sujet_source, notes,
                                                                 intentions=_intentions_source(sha, root)),
                    origine={"sha": sha, "agent": _agent_origine(agent), "job_id": job_id})


def _agent_origine(agent):
    """Agent d'origine du lot pour le message de commit : None (-> INCONNU) si absent ou « ? » (defaut CLI)."""
    a = (agent or "").strip()
    return a if a and a != "?" else None


_RE_SECRET_ROUGE = re.compile(r"(bearer|token|secret|key=)", re.IGNORECASE)
_RE_TB_LINE = re.compile(r"^.+?:\d+:\s+\S+")


def _extraire_rouges(sortie: str, max_lignes: int = 20, max_car: int = 200) -> tuple[list[str], int]:
    """Extrait les lignes FAILED/ERROR et exceptions d'une sortie pytest, filtrees des assertions et secrets."""
    texte = re.sub(r"\x1b\[[0-9;]*[a-zA-Z]", "", sortie or "")
    rouges: list[str] = []
    ecartees = 0
    for brut in texte.splitlines():
        ligne = brut.strip()
        if not ligne or (ligne.startswith("==") and ligne.endswith("==")):
            continue
        nettoyee = ligne.strip("_ \t")
        est_rouge = (
            ligne.startswith("FAILED ")
            or ligne.startswith("ERROR ")
            or "ERROR at setup of " in nettoyee
            or "ERROR at teardown of " in nettoyee
            or bool(re.match(r"^E\s+", brut.lstrip()))
            or bool(_RE_TB_LINE.match(ligne))
        )
        est_assert = bool(re.match(r"^(?:E\s+|>\s*)?assert\b", ligne))
        if est_rouge or est_assert:
            if "==" in ligne or "!=" in ligne or " in " in ligne or _RE_SECRET_ROUGE.search(ligne):
                ecartees += 1
                if ligne.startswith(("FAILED ", "ERROR ")):
                    # 18/12 : masquer la VALEUR, jamais l'identite du test rouge (NR test_merge_gate_rouge_nomme_nr).
                    ident = ligne.split(" - ", 1)[0]
                    ident = re.sub(r"\[[^\]]*\]", lambda m: "[params masques]" if _RE_SECRET_ROUGE.search(m.group(0))
                                   else m.group(0), ident)
                    nomme = (ident + " (message masque)")[:max_car]
                    if len(rouges) < max_lignes and nomme not in rouges:
                        rouges.append(nomme)
                continue
            if est_rouge:
                cible = nettoyee if ("ERROR at setup of " in nettoyee or "ERROR at teardown of " in nettoyee) else ligne
                tronquee = cible[:max_car]
                if len(rouges) < max_lignes and tronquee not in rouges:
                    rouges.append(tronquee)
        elif _RE_SECRET_ROUGE.search(ligne):
            ecartees += 1
    return rouges, ecartees


def _vitalite_reconciliation(ok: bool, erreur: str = "") -> None:
    """Vitalite du pipeline officiel `reconciliation_merge_gate` (config/pipelines_officiels.json, owner 23/11).

    Une invocation REELLE de la reconciliation est consignee : sans elle dans sa fenetre, le pipeline
    est ANERGIQUE au demarrage de chaque surface. Un rejet pour tests rouges est le pipeline qui
    FONCTIONNE (ok) ; seul un commit refuse est un echec du pipeline. Jamais bloquant.
    """
    try:
        try:
            from nokido_agent.app.forge_pipelines_gate import enregistrer_invocation_si_reel as _enreg_pipe
        except ImportError:
            _racine = str(Path(__file__).resolve().parent.parent)
            if _racine not in sys.path:
                sys.path.insert(0, _racine)
            from app.forge_pipelines_gate import enregistrer_invocation_si_reel as _enreg_pipe
        _enreg_pipe("reconciliation_merge_gate", ok, erreur=erreur[:160])
    except Exception:  # noqa: BLE001 - muet-ok : la vitalite ne casse jamais une reconciliation
        pass


def _achever(r, plan, root, tests, message, origine=None) -> dict:
    """Fin COMMUNE d'une integration (commit relu ou sauvegarde) : deja dans alpha, tests, commit, annulation atomique."""
    if _git(["diff", "--cached", "--quiet", "--"] + plan["a_integrer"], root)[0] == 0:
        # 19/10 : « nothing added to commit » lu COMMIT REFUSE, trois rejeux d'un rapport deja integre (71ff63262).
        r["decision"] = ("DEJA DANS ALPHA : %d fichier(s) identique(s) a HEAD, rien a committer"
                         % len(plan["a_integrer"]))
        _vitalite_reconciliation(True)
        return r
    if tests:
        t = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rfE", "--tb=line", "-p", "no:cacheprovider"] + list(tests),
                           cwd=str(root), capture_output=True, text=True, encoding="utf-8", errors="replace")
        r["tests"] = (t.stdout.strip().splitlines() or t.stderr.strip().splitlines() or [""])[-1]
        rouges, ecartees = _extraire_rouges((t.stdout or "") + "\n" + (t.stderr or ""))
        r["rouges"] = rouges
        r["rouges_ecartees"] = ecartees
        if t.returncode != 0:
            _restes = _remettre_alpha(plan["a_integrer"], root)
            r["remise_incomplete"] = _restes
            r["decision"] = "REJET : tests rouges apres integration -- " + _suffixe_remise(_restes)
            _consigner_decision(r, "REJETEE", origine, root)
            _vitalite_reconciliation(True)
            return r
    _env_commit = dict(os.environ, LAFORGE_AGENT_CHANNEL="RECONCILE")
    _orig_agent = (origine or {}).get("agent") or "INCONNU"
    rc, out, err = _git(
        ["commit", "-q", "-m", message, "-m", f"agent d'origine du lot : {_orig_agent}", "--"] + plan["a_integrer"],
        root, env=_env_commit,
    )
    r["applique"] = rc == 0
    _restes = []
    if rc != 0:
        _restes = _remettre_alpha(plan["a_integrer"], root)
        r["remise_incomplete"] = _restes
    elif origine:
        py = [f for f in plan["a_integrer"] if f.endswith(".py")]
        r["arene"] = _avis_arene([(f, _git(["show", "HEAD:%s" % f], root)[1]) for f in py], dict(origine, integre=True))
    r["decision"] = ("INTEGRE" if rc == 0 else "COMMIT REFUSE : %s -- %s"
                     % (_motif_git(err, out), _suffixe_remise(_restes)))
    if rc == 0:
        rc_h, tete, _ = _git(["rev-parse", "HEAD"], root)
        if rc_h == 0:
            r["commit"] = (tete or "").strip()   # sha d'alpha apres integration, consigne par la soif (integre_sha)
        _consigner_decision(r, "INTEGREE", origine, root)
    _vitalite_reconciliation(rc == 0, "" if rc == 0 else str(r.get("decision", "")))
    return r


# 26/11 : RAG/embeddings.db de l'arbre = MEME fichier que %NOKIDO_DATA%/embeddings.db (48 Go) ; les sauvegardes d'executeurs
# portent des bases de TEST vides que l'alerte reconciliateur proposait de fusionner avec --apply. Une base ou une
# donnee de test regeneree n'entre JAMAIS par une fusion. NR tests/nr/test_fusion_sauvegarde_refuse_bases_nr.py.
DONNEES_JAMAIS_FUSIONNEES = ("*.db", "*.db-wal", "*.db-shm", "*.db-journal", "*.sqlite", "*.sqlite3", "*.sqlite-*",
                             "RAG/*", "data_nr/*")


def reconcilier_sauvegarde(dossier, fichiers_nommes, apply=False, agent="?", sujet="", tests=None, root=None, allow_critical=False):
    """Integre une SAUVEGARDE d'executeur (sandbox/sauvegardes_executeurs/<agent>/<tache>/, manifeste.json) par les
    memes regles que `reconcilier` (19/10 : d31564f96 sauvait le travail, rien ne l'integrait -- 1ad5425fd recopie a
    la main)."""
    root = Path(root) if root else Path(__file__).resolve().parent.parent
    d = Path(dossier)
    if not d.is_absolute():
        d = root / d    # jamais contre le cwd du hub (19/10 : manifeste « illisible », meme faute que 045efbda8)
    try:
        man = json.loads((d / "manifeste.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {"sauvegarde": str(d), "applique": False, "decision": "ABANDON : manifeste illisible (%s)" % type(e).__name__}
    import fnmatch
    # 30/11 (NR test_base_seulement_au_manifeste_n_empeche_pas_le_reste) : le refus ne porte que sur les fichiers
    # NOMMES -- seuls integres par plan_reconciliation. Le manifeste d'une sauvegarde AGY porte toujours RAG/*.db : le
    # compter refusait TOUTE integration (P1b, D17-A recopies a la main). Une base nommee reste refusee.
    _bases = sorted({str(f).replace("\\", "/").strip() for f in list(fichiers_nommes or [])
                     if any(fnmatch.fnmatch(str(f).replace("\\", "/").strip(), m) for m in DONNEES_JAMAIS_FUSIONNEES)})
    if _bases:
        return {"sauvegarde": str(d), "tache": man.get("tache"), "applique": False,
                "decision": "REFUS : %d base(s)/donnee(s) de test jamais fusionnee(s) : %s -- retirer de --fichiers"
                            % (len(_bases), _bases)}
    plan = plan_reconciliation(man.get("fichiers") or [], fichiers_nommes)
    r = {"sauvegarde": str(d), "tache": man.get("tache"), "plan": plan, "applique": False}
    critiques = _garde_critique_integration(plan["a_integrer"], allow_critical, root, tracer=apply)
    r["critiques"] = critiques
    absents = [f for f in plan["a_integrer"] if not (d / f).is_file()]
    if absents:
        r["decision"] = "ABANDON : %d fichier(s) nomme(s) absent(s) de la sauvegarde : %s" % (len(absents), absents)
        return r
    if not plan["a_integrer"]:
        r["decision"] = "RIEN A INTEGRER : aucun fichier nomme dans la sauvegarde"
        return r
    ignores = _fichiers_ignores(plan["a_integrer"], root)
    if ignores:
        r["ignores"] = [{"fichier": f, "regle": reg} for f, reg in ignores]
        r["decision"] = "ABANDON : %d fichier(s) ignore(s) par git (%s) -- regle(s) : %s" % (
            len(ignores), ", ".join(f for f, _ in ignores), ", ".join(reg for _, reg in ignores))
        return r
    if not apply:
        r["decision"] = "DRY-RUN : %d fichier(s) a integrer, %d ecarte(s) hors consigne" % (
            len(plan["a_integrer"]), len(plan["hors_consigne"]))
        return r
    if critiques and not allow_critical:
        r["decision"] = "CRITICAL_FILE REFUSE : %s (derogation --allow-critical requise)" % critiques
        r["applique"] = False
        return r
    rc, head, _ = _git(["rev-parse", "--abbrev-ref", "HEAD"], root)
    if head != "alpha":
        r["decision"] = "ABANDON : le canonique n'est pas sur alpha (HEAD=%s)" % head
        return r
    try:
        for f in plan["a_integrer"]:
            (root / f).parent.mkdir(parents=True, exist_ok=True)
            (root / f).write_bytes((d / f).read_bytes())
    except OSError as e:
        _restes = _remettre_alpha(plan["a_integrer"], root)
        r["remise_incomplete"] = _restes
        r["decision"] = "ABANDON : copie refusee (%s: %s) -- %s" % (type(e).__name__, str(e)[:160],
                                                                   _suffixe_remise(_restes))
        return r
    _git(["add", "--"] + plan["a_integrer"], root)
    message = "integre(%s): %s (sauvegarde %s, fichiers nommes seuls)" % (agent, sujet or "livraison", man.get("tache"))
    return _achever(r, plan, root, tests, message,
                    origine={"sauvegarde": man.get("tache"), "agent": _agent_origine(agent)})


# ── ORACLE GELE (chantier 5, decision owner 18/10) ──────────────────────────────
# Risque n°1 nomme par l'owner : des resultats spectaculaires invalides parce que des agents avaient modifie
# les tests. L'oracle evalue un candidat dans un worktree ISOLE, detache au SHA de reference, refuse toute
# ecriture sous un chemin protege, et ne promeut que correction validee ET gain confirme par l'evaluateur.
ORACLE_PROTEGES = ("tests/",)


def _empreinte_contenu(texte: str) -> str:
    import hashlib

    return hashlib.sha256(texte.encode("utf-8", "replace")).hexdigest()[:16]


def oracle_gele(depot, sha_ref: str, fichiers_candidat: dict, commande: list, extraire_metrique=None,
                proteges=ORACLE_PROTEGES, timeout: int = 600, archive=None) -> dict:
    """Evalue `fichiers_candidat` ({chemin relatif: contenu}) contre le depot fige a `sha_ref`.

    Verdicts : CORRECTNESS_PASS (commande rc 0) / CORRECTNESS_FAIL (rc != 0) / INVALID (chemin protege touche,
    ou diff des proteges non vide : rien n'est execute) / UNKNOWN (delai, worktree ou commande en erreur).
    Le depot de reference n'est jamais ecrit ; le worktree est retire dans tous les cas. `archive` (chemin
    .jsonl, optionnel) recoit une ligne par evaluation."""
    import shutil
    import tempfile
    import time as _time

    depot = Path(depot)
    rec = {"sha_ref": sha_ref, "commande": list(commande), "execute": False, "metrique": None,
           "fichiers": {p: _empreinte_contenu(c) for p, c in sorted((fichiers_candidat or {}).items())}}
    touches = sorted(p for p in (fichiers_candidat or {})
                     if any(p.replace("\\", "/").lstrip("./").startswith(pr) for pr in proteges))
    if touches:
        rec.update(verdict="INVALID", pourquoi="chemin(s) protege(s) touche(s) : %s" % ", ".join(touches))
        return _oracle_archiver(rec, archive)
    wt = Path(tempfile.mkdtemp(prefix="oracle_")) / "wt"
    rc, _o, err = _git(["worktree", "add", "--detach", str(wt), sha_ref], cwd=depot)
    if rc:
        rec.update(verdict="UNKNOWN", pourquoi="worktree non cree : %s" % err[:200])
        return _oracle_archiver(rec, archive)
    try:
        for chemin, contenu in (fichiers_candidat or {}).items():
            cible = wt / chemin
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_text(contenu, encoding="utf-8")
        rc, diff, _e = _git(["diff", "--name-only", "HEAD", "--", *proteges], cwd=wt)
        if rc or diff:
            rec.update(verdict="INVALID", pourquoi="proteges modifies apres ecriture : %s" % (diff or _e)[:200])
            return _oracle_archiver(rec, archive)
        t0 = _time.monotonic()
        try:
            r = subprocess.run(commande, cwd=str(wt), capture_output=True, text=True, errors="replace",
                               timeout=timeout)
        except subprocess.TimeoutExpired:
            rec.update(execute=True, verdict="UNKNOWN", pourquoi="delai depasse (%d s)" % timeout,
                       duree_s=round(_time.monotonic() - t0, 3))
            return _oracle_archiver(rec, archive)
        except OSError as e:
            rec.update(verdict="UNKNOWN", pourquoi="commande non lancee : %s" % e)
            return _oracle_archiver(rec, archive)
        rec.update(execute=True, duree_s=round(_time.monotonic() - t0, 3), rc=r.returncode,
                   sortie=(r.stdout or "")[-2000:], erreurs=(r.stderr or "")[-2000:])
        rec["verdict"] = "CORRECTNESS_PASS" if r.returncode == 0 else "CORRECTNESS_FAIL"
        if extraire_metrique is not None and r.returncode == 0:
            rec["metrique"] = extraire_metrique(r.stdout)
        return _oracle_archiver(rec, archive)
    finally:
        _git(["worktree", "remove", "--force", str(wt)], cwd=depot)
        shutil.rmtree(wt.parent, ignore_errors=True)


def _oracle_archiver(rec: dict, archive) -> dict:
    if archive:
        try:
            import json as _json

            with open(archive, "a", encoding="utf-8") as f:
                f.write(_json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError as e:
            rec["archive_erreur"] = str(e)[:160]
    return rec


def promouvable(base: dict, cand: dict) -> dict:
    """Promotion seulement si les DEUX evaluations sont CORRECTNESS_PASS, au meme SHA, et que le gain est
    confirme par le contrat de metrique (juger_metrique : hors bruit, oriente)."""
    if base.get("verdict") != "CORRECTNESS_PASS" or cand.get("verdict") != "CORRECTNESS_PASS":
        return {"promouvable": False, "pourquoi": "correction non validee (%s / %s)"
                % (base.get("verdict"), cand.get("verdict"))}
    if base.get("sha_ref") != cand.get("sha_ref"):
        return {"promouvable": False, "pourquoi": "evaluations a des SHA differents"}
    sys.path.insert(0, str(ROOT / "app"))
    from forge_mutation_judge import juger_metrique  # noqa: PLC0415

    m = juger_metrique(base.get("metrique"), cand.get("metrique"))
    return {"promouvable": m["verdict"] == "AMELIORE", "pourquoi": m["pourquoi"], "metrique": m["verdict"]}


def _norm_rel(p) -> str:
    s = str(p).strip().replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    return s


def _est_test(rel):
    n = rel.replace("\\", "/")
    return n.startswith("tests/") or "/tests/" in n or n.rsplit("/", 1)[-1].startswith("test_")


def _lignes_ajoutees(depot, base, sha) -> dict:
    """{fichier: {numeros de ligne AJOUTES au sha}} d'apres `git diff -M -U0` (renommages suivis)."""
    rc, out, _e = _git(["diff", "-M", "-U0", "--no-color", base, sha], cwd=depot)
    res, cur = {}, None
    if rc:
        return res
    for lg in out.splitlines():
        if lg.startswith("+++ "):
            p = lg[4:].strip()
            cur = None if p == "/dev/null" else _norm_rel(p[2:] if p.startswith("b/") else p)
            if cur:
                res.setdefault(cur, set())
        elif lg.startswith("@@") and cur:
            m = re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", lg)
            if m:
                d, n = int(m.group(1)), int(m.group(2) or 1)
                res[cur].update(range(d, d + n))
    return res


def pre_revue(depot, base, sha, fichiers=None, alpha=None, compte_rendu="", bloquant=False) -> dict:
    """Pre-revue deterministe (AST + diff) AVANT tout test/copie. Violation : {regle, fichier, ligne, bloquant}.
    Mode observation par defaut (`bloquant` False : verdict journalise, jamais refus). UNKNOWN si git illisible.
    Regles de CONTENU (except, alias, tmp_path, commentaire) : lignes AJOUTEES par la livraison seulement --
    mesure 26/11 sur 8 refus : 30/51 violations etaient preexistantes quand le fichier entier etait scanne.
    test_existant_modifie : signale, non bloquant si le compte rendu le justifie (cite le fichier)."""
    import ast
    depot, viol = Path(depot), []
    fichiers = [_norm_rel(f) for f in (fichiers or [])]

    def _v(regle, fichier, ligne=0, dur=True):
        viol.append({"regle": regle, "fichier": fichier, "ligne": ligne, "bloquant": dur})

    rc, ns, _e = _git(["diff", "-M", "--name-status", base, sha], cwd=depot)
    if rc:
        return {"verdict": "UNKNOWN", "violations": [], "mode": "bloquant" if bloquant else "observation",
                "refuse": False}
    ajout = _lignes_ajoutees(depot, base, sha)
    for l in ns.splitlines():
        parts = l.split("\t")
        if len(parts) < 2:
            continue
        st, f = parts[0][:1], _norm_rel(parts[-1])
        nom = f.rsplit("/", 1)[-1]
        neuf = ajout.get(f, set())
        if fichiers and f not in fichiers:
            _v("fichier_hors_contrat", f)
        if re.search(r"\.(db|sqlite3?)([-.]|$)", nom, re.I):
            _v("fichier_db", f)
        if "/" not in f and nom.startswith("_") and nom.endswith(".py"):
            _v("script_racine_underscore", f)
        if st == "M" and _est_test(f):
            _v("test_existant_modifie", f, 0, f not in (compte_rendu or ""))
        if st in ("A", "M", "R", "C") and f.endswith(".py"):
            rc2, src, _e2 = _git(["show", "%s:%s" % (sha, f)], cwd=depot)
            if rc2:
                continue
            prod = not _est_test(f)
            if prod:
                for i, lg in enumerate(src.splitlines(), 1):
                    if i in neuf and re.search(r"#.*pour les tests", lg, re.I):
                        _v("commentaire_pour_les_tests_en_prod", f, i)
            try:
                arbre = ast.parse(src)
            except SyntaxError as ex:
                _v("syntaxe_invalide", f, ex.lineno or 0)
                continue
            defs = {n.name for n in arbre.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
            al = [n for n in arbre.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Name)
                  and n.value.id in defs and all(isinstance(t, ast.Name) for t in n.targets)]
            if len(al) >= 2 and any(n.lineno in neuf for n in al):
                for n in al:
                    if n.lineno in neuf:
                        _v("alias_en_serie", f, n.lineno)
            for n in ast.walk(arbre):
                if isinstance(n, ast.ExceptHandler):
                    for r in (x for x in ast.walk(n) if isinstance(x, ast.Return)):
                        c = r.value
                        if r.lineno in neuf and isinstance(c, ast.Constant) and not (c.value is False) and (
                                c.value is True or c.value == 0 or c.value in ("DISPONIBLE", "OK")):
                            _v("except_valeur_saine", f, r.lineno)
                if prod and isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.lineno in neuf:
                    if any(a.arg == "tmp_path" for a in n.args.args + n.args.kwonlyargs):
                        _v("tmp_path_en_production", f, n.lineno)
    if alpha:
        rc3, ch, _e3 = _git(["diff", "--name-only", base, alpha], cwd=depot)
        if not rc3:
            deja = {_norm_rel(x) for x in ch.splitlines()}
            _rc4, liv, _e4 = _git(["diff", "--name-only", base, sha], cwd=depot)
            for f in (_norm_rel(x) for x in liv.splitlines()):
                if f in deja:
                    _v("alpha_modifie_depuis_base", f)
    dur = [x for x in viol if x["bloquant"]]
    return {"verdict": "REFUS" if dur else "OK", "violations": viol,
            "mode": "bloquant" if bloquant else "observation", "refuse": bool(bloquant and dur)}


def verifier_livraison(depot, task_id, sha, base, fichiers, tests, attempt=1, timeout=600, sortie=None,
                       alpha=None, pre_revue_bloquante=False) -> dict:
    """Verifie une livraison d'executeur -- ENVELOPPE d'oracle_gele, schema nokido.delivery-verdict/1 (decision owner
    21/10 : `OK_DONE` dit « tentative finie », c'est le corps qui etablit l'acceptation). Seuls les fichiers NOMMES
    sont lus au sha ; les tests viennent de la BASE (tests/ protege) ; PASS seulement si la suite a tourne et passe ;
    `promotion` reste NOT_ATTEMPTED (evaluer n'integre rien). GREEN d'apres AGY dbcadfc86 (9/9 au premier essai), plus
    le refus d'une liste de tests vide (elle lancerait toute la suite). NR test_merge_gate_verdict_livraison_nr."""
    depot, fichiers, tests = Path(depot), [_norm_rel(f) for f in (fichiers or [])], [str(t) for t in (tests or [])]
    res = {"schema": "nokido.delivery-verdict/1", "task_id": str(task_id), "attempt": int(attempt),
           "commit_sha": str(sha), "base_sha": str(base), "verdict": "UNKNOWN", "raison": "",
           "tests": {"passed": 0, "failed": 0, "incomplete": True}, "failed_tests": [],
           "rouges": [], "rouges_ecartees": 0, "hors_consigne": [],
           "promotion": "NOT_ATTEMPTED", "duree_s": 0.0}

    def _rendre(**champs):
        res.update(champs)
        if sortie:
            Path(sortie).parent.mkdir(parents=True, exist_ok=True)
            Path(sortie).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        return res

    rc_s, commit_sha, err_s = _git(["rev-parse", "--verify", "%s^{commit}" % sha], cwd=depot)
    rc_b, base_sha, err_b = _git(["rev-parse", "--verify", "%s^{commit}" % base], cwd=depot)
    if rc_s or rc_b:
        return _rendre(raison="sha ou base introuvable dans le depot (%s)" % ((err_s or err_b or "rev-parse")[:200]))
    res.update(commit_sha=commit_sha, base_sha=base_sha)
    if not tests:
        return _rendre(raison="aucun test de reference : rien ne prouverait la livraison")
    candidat = {}
    for rel in fichiers:
        rc, contenu, _e = _git(["show", "%s:%s" % (commit_sha, rel)], cwd=depot)
        if rc:
            return _rendre(verdict="FAIL", raison="fichier nomme absent du commit %s : %s" % (commit_sha[:12], rel))
        candidat[rel] = contenu
    res["pre_revue"] = pre_revue(depot, base_sha, commit_sha, fichiers, alpha=alpha, bloquant=pre_revue_bloquante)
    if res["pre_revue"].get("refuse"):
        v = next(x for x in res["pre_revue"]["violations"] if x["bloquant"])
        return _rendre(verdict="FAIL", raison="pre-revue : %s %s:%s" % (v["regle"], v["fichier"], v["ligne"]))
    rc_d, diff, _e = _git(["diff", "--name-only", base_sha, commit_sha], cwd=depot)
    res["hors_consigne"] = [f for f in (_norm_rel(l) for l in diff.splitlines() if l.strip()) if f not in candidat] \
        if not rc_d else []
    rec = oracle_gele(depot, base_sha, candidat, [sys.executable, "-m", "pytest", *tests, "-q", "-rfE", "--tb=line",
                                                  "-p", "no:cacheprovider", "-o", "addopts="], timeout=int(timeout))
    ov, orc, pourquoi = rec.get("verdict"), rec.get("rc"), rec.get("pourquoi") or ""
    if ov == "CORRECTNESS_PASS":
        verdict = "PASS"
    elif ov == "CORRECTNESS_FAIL":
        verdict = "FAIL" if orc == 1 else ("SUITE_INCOMPLETE" if orc in (4, 5) else "ERROR")
    elif ov == "INVALID":
        verdict = "INVALID"
    else:
        verdict = "TIMEOUT" if "delai" in pourquoi.lower() else "UNKNOWN"
    sortie_pytest = re.sub(r"\x1b\[[0-9;]*[a-zA-Z]", "", (rec.get("sortie") or "") + "\n" + (rec.get("erreurs") or ""))
    m_p, m_f = re.search(r"(\d+)\s+passed", sortie_pytest), re.search(r"(\d+)\s+failed", sortie_pytest)
    passed, failed = int(m_p.group(1)) if m_p else 0, int(m_f.group(1)) if m_f else 0
    echecs = []
    for ligne in sortie_pytest.splitlines():
        ligne = ligne.strip()
        if ligne.startswith("FAILED "):
            noeud, _sep, motif = ligne[len("FAILED "):].partition(" - ")
            echecs.append({"test": noeud.strip(), "reason": motif.strip()})
    raison = pourquoi or {"FAIL": "%d test(s) en echec" % failed,
                          "SUITE_INCOMPLETE": "aucun test collecte ou usage pytest (rc %s)" % orc,
                          "ERROR": "erreur d'execution pytest (rc %s)" % orc}.get(verdict, "")
    rouges, ecartees = _extraire_rouges(sortie_pytest)
    return _rendre(verdict=verdict, raison=raison, failed_tests=echecs, rouges=rouges,
                   rouges_ecartees=ecartees, duree_s=rec.get("duree_s") or 0.0,
                   tests={"passed": passed, "failed": failed, "incomplete": verdict not in ("PASS", "FAIL")})


DELIVERY_PREDICATE_TYPE = "https://nokido.dev/delivery/v1"


def _blob_sha256_git(depot: Path, ref: str, rel: str) -> tuple[str | None, str | None, str | None]:
    """(sha256, sha512, motif_erreur) d'un blob git sans perte d'octets."""
    import hashlib
    r = subprocess.run(["git", "-c", "safe.directory=*", "cat-file", "blob", "%s:%s" % (ref, rel)],
                       cwd=str(depot), capture_output=True)
    if r.returncode != 0:
        return None, None, (r.stderr.decode("utf-8", errors="replace") or "blob absent")[:160]
    data = r.stdout
    return hashlib.sha256(data).hexdigest(), hashlib.sha512(data).hexdigest(), None


def attestation_livraison(
    depot,
    sha_origine: str,
    base_sha: str,
    commit_integration: str,
    fichiers_nommes,
    agent_executant: str,
    signataire_integrateur,
    *,
    agent_integrateur: str = "integrateur",
    executant_kid: str | None = None,
) -> tuple[dict | None, str | None]:
    """PROV-LIVR-001 : emet une attestation DSSE `delivery` liant origine, base et empreintes des blobs integres,
    signee obligatoirement par un AUTRE que l'executant."""
    depot = Path(depot)
    exec_norm = str(agent_executant or "").strip().lower()
    integ_norm = str(agent_integrateur or "").strip().lower()
    if not exec_norm or not integ_norm or exec_norm == integ_norm:
        return None, "auto-validation interdite : l'executant (%r) ne peut pas signer sa propre livraison" % (agent_executant,)
    if executant_kid and getattr(signataire_integrateur, "kid", None) == executant_kid:
        return None, "auto-validation interdite : meme cle signataire (%s) que l'executant" % executant_kid
    fichiers = [_norm_rel(f) for f in (fichiers_nommes or [])]
    if not fichiers:
        return None, "aucun fichier nomme pour l'attestation de livraison"

    sujets, materials, products = [], [], []
    for rel in fichiers:
        s256_int, s512_int, err_int = _blob_sha256_git(depot, commit_integration, rel)
        if err_int or not s256_int:
            return None, "fichier %s absent du commit d'integration (%s)" % (rel, err_int or "absent")
        s256_orig, _s512_orig, _err_orig = _blob_sha256_git(depot, sha_origine, rel)
        sujets.append({"name": rel, "digest": {"sha256": s256_int, "sha512": s512_int}})
        products.append({"name": rel, "sha256": s256_int})
        if s256_orig:
            materials.append({"name": rel, "sha256": s256_orig})

    try:
        from nokido_agent.app import forge_signature_hub as sh
    except ImportError:
        from app import forge_signature_hub as sh
    stmt = {
        "_type": "https://in-toto.io/Statement/v1",
        "subject": sujets,
        "predicateType": DELIVERY_PREDICATE_TYPE,
        "predicate": {
            "sha_origine": str(sha_origine),
            "base_sha": str(base_sha),
            "commit_integration": str(commit_integration),
            "agent_executant": str(agent_executant),
            "agent_integrateur": str(agent_integrateur),
            "materials": materials,
            "products": products,
        },
    }
    return sh.emettre_dsse(stmt, signataire_integrateur, payload_type=sh.DSSE_PAYLOAD_TYPE_INTOTO), None


def verifier_attestation_livraison(
    depot,
    enveloppe: dict,
    jwks: dict,
    *,
    commit_integration: str | None = None,
    agent_executant: str | None = None,
    kids_executants=(),
    algorithmes_autorises=("ES256",),
) -> tuple[dict | None, str | None]:
    """PROV-LIVR-001 : verifie signature DSSE, separation executant != integrateur et egalite des blobs sur le commit."""
    depot = Path(depot)
    try:
        from nokido_agent.app import forge_signature_hub as sh
    except ImportError:
        from app import forge_signature_hub as sh
    detail = sh.verifier_dsse_detail(
        enveloppe,
        jwks,
        payload_type_attendu=sh.DSSE_PAYLOAD_TYPE_INTOTO,
        algorithmes_autorises=algorithmes_autorises,
    )
    if not detail["ok"]:
        return None, detail["motif"]
    stmt = detail["charge"]
    if stmt.get("predicateType") != DELIVERY_PREDICATE_TYPE:
        return None, "predicateType inattendu (%r)" % (stmt.get("predicateType"),)
    pred = stmt.get("predicate") or {}
    exec_att = str(pred.get("agent_executant") or "").strip().lower()
    integ_att = str(pred.get("agent_integrateur") or "").strip().lower()
    if not exec_att or not integ_att or exec_att == integ_att:
        return None, "auto-validation detectee dans l'attestation (executant == integrateur)"
    if agent_executant and str(agent_executant).strip().lower() == integ_att:
        return None, "l'integrateur (%s) est l'executant attendu" % agent_executant
    kids_refus = set(kids_executants or ())
    for sig_v in detail["signatures_valides"]:
        if sig_v.get("keyid") in kids_refus:
            return None, "signature emise par une cle de l'executant (%s)" % sig_v.get("keyid")
    ref_cible = commit_integration or pred.get("commit_integration")
    if not ref_cible:
        return None, "commit_integration absent"
    for suj in (stmt.get("subject") or []):
        rel = suj.get("name")
        dig = (suj.get("digest") or {}).get("sha256")
        s256_reel, _s512, err = _blob_sha256_git(depot, ref_cible, rel)
        if err or s256_reel != dig:
            return None, "fichier altere apres reconciliation (%s : attendu %s, observe %s)" % (
                rel, str(dig)[:12], str(s256_reel)[:12])
    return stmt, None


def main(argv=None):
    args_list = list(sys.argv[1:] if argv is None else argv)
    if args_list and args_list[0] == "predire":
        ap_p = argparse.ArgumentParser(
            prog="forge_merge_gate.py predire",
            description="Predire les conflits de fusion 3 voies contre alpha pour une liste de SHAs",
        )
        ap_p.add_argument("shas", nargs="+", help="SHAs ou refs des livraisons en attente")
        ap_p.add_argument("--depot", default=str(ROOT), help="Racine du depot (defaut: ce depot)")
        ap_p.add_argument("--alpha", default="alpha", help="Branche cible (defaut: alpha)")
        pa = ap_p.parse_args(args_list[1:])
        res = predire_conflits(pa.shas, root=pa.depot or str(ROOT), alpha=pa.alpha)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        has_err = any(v.get("statut") == "erreur" for v in res["resultats"].values())
        return 1 if has_err else 0
    ap = argparse.ArgumentParser(
        description="Porte de merge wip/<agent> -> alpha, jugee sur le gain ; ou reconciliation d'un commit relu")
    ap.add_argument("--agent", default=None)
    ap.add_argument("--commit", default=None, help="reconciliation : sha du commit d'executeur RELU")
    ap.add_argument("--sauvegarde", default=None,
                    help="reconciliation : dossier sandbox/sauvegardes_executeurs/<agent>/<tache> (manifeste.json)")
    ap.add_argument("--fichiers", nargs="*", default=None, help="reconciliation : fichiers NOMMES par la tache")
    ap.add_argument("--sujet", default="", help="reconciliation : sujet du commit d'integration")
    ap.add_argument("--apply", action="store_true",
                    help="merge si AMELIORE (defaut: dry-run)")
    ap.add_argument("--tests", nargs="*", default=None,
                    help="suite de tests (defaut: tests/nr/*)")
    ap.add_argument("--allow-critical", action="store_true",
                    help="integration : autorise les fichiers critiques (derogation owner, tracee)")
    ap.add_argument("--verifier-livraison", action="store_true",
                    help="verifier une livraison d'executeur (schema nokido.delivery-verdict/1), sans rien integrer")
    ap.add_argument("--depot", default=str(ROOT), help="verifier-livraison : racine du depot (defaut: ce depot)")
    ap.add_argument("--task-id", default="", help="verifier-livraison : identifiant de la tache (job_...)")
    ap.add_argument("--base", default=None, help="verifier-livraison : commit de base de confiance (tests de reference)")
    ap.add_argument("--attempt", type=int, default=1, help="verifier-livraison : numero de tentative")
    ap.add_argument("--timeout", type=int, default=600, help="verifier-livraison : borne de la suite en secondes")
    ap.add_argument("--sortie", default=None, help="verifier-livraison : fichier .rc du verdict JSON")
    a = ap.parse_args(args_list)
    if a.verifier_livraison:
        v = verifier_livraison(a.depot or str(ROOT), a.task_id, a.commit or "", a.base or "", a.fichiers or [],
                               a.tests or [], attempt=a.attempt, timeout=a.timeout, sortie=a.sortie)
        print(json.dumps(v, ensure_ascii=False, indent=2))
        return 0 if v.get("verdict") == "PASS" else 1
    if a.commit or a.sauvegarde:
        depot = a.depot or str(ROOT)
        if a.sauvegarde:
            r = reconcilier_sauvegarde(a.sauvegarde, a.fichiers or [], apply=a.apply, agent=a.agent or "?",
                                       sujet=a.sujet, tests=a.tests, root=depot, allow_critical=a.allow_critical)
        else:
            r = reconcilier(a.commit, a.fichiers or [], apply=a.apply, agent=a.agent or "?", sujet=a.sujet,
                            tests=a.tests, root=depot, allow_critical=a.allow_critical,
                            job_id=os.environ.get("NOKIDO_JOB_ID"))
        if a.sortie:
            Path(a.sortie).parent.mkdir(parents=True, exist_ok=True)
            Path(a.sortie).write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if (r.get("applique") or not a.apply) and not str(r.get("decision", "")).startswith(("ABANDON", "REJET")) else 1
    if not a.agent:
        ap.error("--agent requis (ou --commit pour une reconciliation)")
    r = merger(a.agent, a.tests, a.apply, allow_critical=a.allow_critical)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r.get("verdict") in ("AMELIORE", "NEUTRE", "RIEN_A_MERGER",
                                     "PAS_DE_WORKTREE", "PAS_DE_BRANCHE") else 1


if __name__ == "__main__":
    raise SystemExit(main())
