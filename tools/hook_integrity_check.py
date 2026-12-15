#!/usr/bin/env python3
"""hook_integrity_check.py — SessionStart : vérifie le filet de hooks AVANT la session.

Pourquoi : skipAutoPermissionPrompt + skipDangerousModePermissionPrompt sont actifs
dans ~/.claude/settings.json => AUCUN prompt de permission de secours. Les hooks
(bash_guard, hook_search_guard, forge_tool_gate, ...) sont l'UNIQUE garde. Claude
Code IGNORE un hook dont la commande échoue : un script supprimé/déplacé/cassé =
garde morte EN SILENCE. Ce hook rend la panne BRUYANTE au démarrage de session.

Trois états par cible, jamais deux (RULES_SHARED 2026-07-30) :
  OK        — le script existe et compile (compile() en mémoire, pas py_compile
              qui échoue sur __pycache__ sous ACL restreinte)
  MORT      — prouvé absent OU SyntaxError
  ILLISIBLE — pas pu regarder (ACL/IO) : ne se lit JAMAIS comme un OK

Anti-dup : forge_embolie_scanner._check_hooks_integrity ne vérifie que l'UTF-8 de
2 hooks Gemini côté corps ; ici = existence+compile de TOUS les hooks câblés côté
client Claude Code, au moment utile (SessionStart). Recouvrement quasi nul.

Câblé : ~/.claude/settings.json -> hooks.SessionStart (PREMIER hook, timeout 5s).
Auto-test : LAFORGE_PYTHON tools/hook_integrity_check.py --settings <f.json> --json
Doc : docs/claude_hooks_architecture.md
"""

__FORGE_COLOR__ = "immunitaire/garde-integrite-hooks-client"

import json
import os
import re
import sys
from pathlib import Path

_TOKEN_RE = re.compile(r'"([^"]+)"|(\S+)')
_CHECKABLE_EXT = (".py", ".exe", ".ps1", ".bat", ".cmd")

# 25/11 nuit (morphologie cible, proposition 2 ; NR test_hook_integrity_ecarts_schema_nr) : rubrique `écarts_schema`.
# Le keeper Docker est reste mort 38 h sans que le demarrage de session ne le dise. Lecture de services.toml par
# tomllib ICI (et non forge_nervous_map._services_declares) : ce hook tourne au SessionStart sous 5 s et n'importe
# aucun module app/. Le contrat est celui DECLARE (objectif « hb<N », puis heartbeat_max_s, puis le tier du
# superviseur, supervisor.ts HEARTBEAT_TIERS.stale_restart_s) : aucun seuil n'est invente ici.
_RACINE_DEPOT = Path(__file__).resolve().parent.parent
_SERVICES_TOML = _RACINE_DEPOT / "proxy_deno" / "core" / "services.toml"
_TIER_S = {"fast": 90, "normal": 600, "slow": 3600}
_CYCLES_ECART = 3
_RE_HB = re.compile(r"\bhb\s*<\s*(\d+)")


def _contrat_pouls_s(spec: dict):
    m = _RE_HB.search(str(spec.get("objectif") or ""))
    if m:
        return int(m.group(1))
    if isinstance(spec.get("heartbeat_max_s"), (int, float)) and spec["heartbeat_max_s"] > 0:
        return int(spec["heartbeat_max_s"])
    return _TIER_S.get(str(spec.get("heartbeat_tier") or "normal"))


def _ecarts_schema(toml_path=None, racine=None, maintenant=None) -> dict:
    """Delta M pouls : {ecarts:[{service, attendu_s, age_s, severite}], incertains, politique, illisible}.
    Ecart = pouls DECLARE perime au-dela de 3 cycles du contrat d'un service qui DOIT etre eveille (essential ou
    intention declaree, regle de boot du superviseur) ; un service qui peut dormir au pouls perime est INCERTAIN.
    disabled -> politique (DISABLED_BY_POLICY, pas une panne) ; pouls absent d'un service qui peut dormir ou
    contrat inconnu -> incertains (INCERTAIN, jamais NON) ; services.toml illisible -> illisible (jamais « 0 ecart »)."""
    import time as _t
    toml_path = Path(toml_path or _SERVICES_TOML)
    racine = Path(racine or _RACINE_DEPOT)
    t = _t.time() if maintenant is None else float(maintenant)
    out = {"ecarts": [], "incertains": [], "politique": [], "illisible": None}
    try:
        import tomllib
        services = tomllib.loads(toml_path.read_text(encoding="utf-8")).get("service") or []
    except Exception as e:  # noqa: BLE001 — dit : ILLISIBLE, pas « aucun ecart »
        out["illisible"] = "%s: %s" % (type(e).__name__, str(e)[:120])
        return out
    for spec in services:
        nom, hb = spec.get("name"), spec.get("heartbeat")
        if not nom or not hb:
            continue
        if spec.get("disabled") is True:
            out["politique"].append(nom)
            continue
        # « doit etre eveille » = la regle de boot du superviseur (supervisor_repos.planDeBoot, owner 23/11) :
        # essential ou intention declaree. neverSleep concerne le delestage RAM, PAS le repos (NR
        # supervisor_repos_test « sans intention il dort ») : il ne rend pas un service vital ici.
        vital = spec.get("essential") is True or bool(str(spec.get("intention") or "").strip())
        contrat = _contrat_pouls_s(spec)
        try:
            age = t - (racine / hb).stat().st_mtime
        except FileNotFoundError:
            if vital and contrat:
                out["ecarts"].append({"service": nom, "attendu_s": contrat, "age_s": None, "severite": "critical"})
            else:
                out["incertains"].append(nom)
            continue
        except OSError:
            out["incertains"].append(nom)
            continue
        if not contrat:
            out["incertains"].append(nom)
            continue
        if age > _CYCLES_ECART * contrat:
            # 25/11 nuit (mesure + journal laforge-master) : 48 services « naissent sleeping SANS intention » au
            # demarrage du superviseur ; un pouls perime d'un service qui PEUT dormir est un repos, pas une panne
            # (STALE != DEAD). Seul un service qui DOIT etre eveille (essential / intention) endormi est un ecart.
            if vital:
                out["ecarts"].append({"service": nom, "attendu_s": contrat, "age_s": int(age), "severite": "critical"})
            else:
                out["incertains"].append(nom)
    return out


def _lignes_ecarts_schema(r: dict) -> list:
    if r.get("illisible"):
        return ["[hook-integrity] écarts_schema ILLISIBLE (services.toml : %s) -- pas pu regarder != aucun ecart"
                % r["illisible"]]
    lignes = ["[hook-integrity] écarts_schema : %d ecart(s) de pouls (> %d cycles du contrat declare), "
              "%d INCERTAIN, %d DISABLED_BY_POLICY" % (len(r["ecarts"]), _CYCLES_ECART, len(r["incertains"]),
                                                     len(r["politique"]))]
    for e in r["ecarts"]:
        lignes.append("  %-8s %s : pouls %s (contrat hb<%ss)" % (
            e["severite"], e["service"], "ABSENT" if e["age_s"] is None else "age %ss" % e["age_s"], e["attendu_s"]))
    if r["incertains"]:
        lignes.append("  INCERTAIN (peut dormir ou contrat inconnu) : %s" % ", ".join(r["incertains"]))
    return lignes


def _iter_hook_commands(settings):
    for _event, entries in (settings.get("hooks") or {}).items():
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            for h in entry.get("hooks") or []:
                cmd = isinstance(h, dict) and h.get("command")
                if cmd:
                    # Format {command, args} (2026-11-04) : le script vit dans `args`. Ne lire que
                    # `command` ne voyait que python.exe -> tous les gardes « CABLAGE ABSENT ».
                    # Chaque argument est re-cite : un chemin avec espaces reste UN jeton.
                    args = h.get("args") if isinstance(h.get("args"), list) else []
                    if args:
                        cmd = " ".join(['"%s"' % cmd] + ['"%s"' % a for a in args if isinstance(a, str)])
                    yield _event, entry.get("matcher", ""), cmd


def _targets_from_command(cmd):
    """Chemins vérifiables d'une commande hook (interpréteur + script)."""
    out = []
    for m in _TOKEN_RE.finditer(cmd):
        tok = os.path.expandvars((m.group(1) or m.group(2) or "").strip())
        if tok and not tok.startswith("-") and tok.lower().endswith(_CHECKABLE_EXT):
            out.append(tok)
    return out


def _check_target(path_str):
    """-> (etat, detail), etat dans {ok, mort, illisible}."""
    p = Path(path_str)
    try:
        if not p.exists():
            return "mort", "absent"
    except OSError as e:
        return "illisible", "exists() en erreur: %s" % e
    if p.suffix.lower() != ".py":
        return "ok", "present (non-python)"
    try:
        src = p.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return "illisible", "lecture refusee: %s" % e
    try:
        compile(src, str(p), "exec")
    except SyntaxError as e:
        return "mort", "SyntaxError l.%s: %s" % (e.lineno, e.msg)
    return "ok", "present + compile"


# G4 (audit Option 4, NR test_hook_integrity_perimetre_owner_nr) : un ABSENT ne se conclut que sur un perimetre lu en
# ENTIER. Positionne par main() ; True par defaut pour les appels directs.
_PERIMETRE_COMPLET = True


def _home_owner() -> Path:
    """Profil de l'OWNER, derive du chemin du depot (C:/Users/<owner>/...). Sous le compte bac a sable, Path.home()
    designe un autre profil : on y lisait un settings utilisateur qui n'est pas celui de l'owner (job_5f1d46b28265)."""
    for p in Path(__file__).resolve().parents:
        if p.parent.name.lower() == "users":
            return p
    return Path.home()


def _perimetre_complet(inv) -> bool:
    """Vrai si chaque settings du perimetre a ete LU ou est reellement absent ; un illisible rend le perimetre incomplet."""
    return all(e in ("lu", "absent") for _, e in inv)


def _settings_files(cli_paths):
    if cli_paths:
        return [Path(x) for x in cli_paths]
    proj = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    return [
        _home_owner() / ".claude" / "settings.json",
        Path(proj) / ".claude" / "settings.json",
        Path(proj) / ".claude" / "settings.local.json",
    ]


def _inventaire_settings(cli_paths=None):
    """-> [(chemin, etat)], etat dans {lu, absent, illisible: <raison>}.

    Un fichier de settings qu'on ne lit pas ne dit rien de lui-meme. Mesure
    2026-08-29 : sous le compte de service du hub, `~/.claude/settings.json`
    ressort ABSENT alors qu'il EXISTE (ACL du profil owner). Une enumeration faite
    de la se lit comme « pas de hooks » au lieu de « pas pu regarder » : trois
    etats, jamais deux (RULES_SHARED 2026-07-30).
    """
    out = []
    for sf in _settings_files(cli_paths):
        try:
            sf.read_text(encoding="utf-8")
            out.append((str(sf), "lu"))
        except FileNotFoundError:
            out.append((str(sf), "absent"))
        except OSError as e:
            out.append((str(sf), "illisible: %s" % e))
    return out


def _settings_orphelins(cli_paths=None):
    """Settings PRESENTS sur le disque mais HORS du perimetre lu.

    Mesure 2026-08-29, payee trois tours : deux `.claude/settings.local.json`
    coexistent — racine du projet et sous-dossier `Nokido/` — et SEUL celui de la
    racine est charge. Deux matchers morts ont ete corriges dans l'autre, verifies
    dans l'autre, et annonces repares : ils sont restes morts. Un fichier de config
    CORRECT n'est pas un fichier de config CHARGE, et rien ne le disait.
    """
    inspectes = {str(p).replace("\\", "/").lower() for p in _settings_files(cli_paths)}
    racine = Path(__file__).resolve().parent.parent
    orphelins = []
    for base in (racine, racine.parent, Path.home()):
        for nom in ("settings.json", "settings.local.json"):
            p = base / ".claude" / nom
            try:
                if not p.exists():
                    continue
            except OSError:  # muet-ok : ACL -> on ne peut rien affirmer sur ce chemin
                continue
            if str(p).replace("\\", "/").lower() not in inspectes:
                orphelins.append(str(p))
    return sorted(set(orphelins))


# Scripts de garde du dépôt : hook_*.py + *_guard.py. Un garde qui existe sur le
# disque mais qu'AUCUN settings inspecté ne câble est soit DORMANT (jamais branché),
# soit câblé HORS périmètre (plugin, managed-settings) — mesuré le 2026-08-02 :
# bash_guard MORD alors qu'il n'est dans aucun des 3 fichiers inspectés, et
# hook_posttool_validate (validation AST promise par CLAUDE.md) n'était câblé nulle
# part. Le check d'origine ne voyait QUE les scripts câblés : il ne pouvait pas
# signaler un garde promis-mais-absent. On croise donc l'existant avec le câblé.
# Hooks CLIENT uniquement : préfixe `hook_` + exceptions nommées (bash_guard n'a pas
# le préfixe mais EST un hook PreToolUse:Bash). On EXCLUT volontairement les
# `forge_*_guard.py` (firehose/license/log) : ce sont des modules INTERNES du gate,
# pas des hooks Claude Code — les lister ferait crier le garde à faux, et un garde
# qui crie à faux se fait désarmer (RULES_SHARED 2026-07-30).
_HOOKS_SANS_PREFIXE = {"bash_guard.py"}

# Le CABLAGE ATTENDU, versionne dans le depot. Pourquoi : les settings qui pilotent
# reellement les hooks vivent dans le PROFIL OWNER (~/.claude/settings.json), hors
# depot, donc hors CI et hors revue -- personne ne voit un matcher se retrecir.
# Mesure 2026-08-29 : hook_posttool_validate etait cable sur "Write|Edit" alors que
# l'enforce thin-client deny justement Write/Edit sur Nokido. Le script existait et
# compilait, donc ce verificateur le comptait OK ("18 cibles, toutes OK") pendant
# qu'il ne tournait sur AUCUNE edition du depot. Verifier la CIBLE ne dit rien de la
# COUVERTURE : un garde branche sur un evenement que plus personne n'emet est mort.
_REFERENCE = Path(__file__).resolve().parent.parent / "docs" / "claude_hooks_expected.json"


def _reference():
    """-> (ref|None, etat). Trois etats, jamais deux : presente / absente / illisible."""
    try:
        return json.loads(_REFERENCE.read_text(encoding="utf-8")), "ok"
    except FileNotFoundError:
        return None, "absente"
    except (OSError, json.JSONDecodeError) as e:
        return None, "illisible: %s" % e


def _est_hook(cible):
    """Un INTERPRETEUR n'est pas un hook. `_targets_from_command` rend aussi
    python.exe : le figer dans la reference lui attribue le matcher du PREMIER hook
    qui l'invoque, donc un simple reordonnancement des entrees crierait DERIVE sans
    qu'aucun cablage n'ait bouge. Un garde qui crie a faux se fait desarmer
    (RULES_SHARED 2026-07-30) : on garde les SCRIPTS, pas ce qui les execute."""
    return not Path(cible).name.lower().endswith(".exe")


def _ecarts_au_reference(rows, ref):
    """Cablage REEL vs cablage versionne. Rend [(genre, cle, attendu, reel)]."""
    reels = {}
    for r in rows:
        if r.get("cible") and _est_hook(r["cible"]):
            reels[(r.get("event", ""), Path(r["cible"]).name)] = r.get("matcher", "")
    ecarts = []
    for att in ref.get("cablage", []):
        cle = (att.get("event", ""), att.get("script", ""))
        libelle = "%s -> %s" % cle
        if cle not in reels:
            # pas pu regarder != non cable : sur un perimetre incomplet, ABSENT n'est pas prouve
            ecarts.append(("ABSENT" if _PERIMETRE_COMPLET else "ILLISIBLE", libelle, att.get("matcher", ""),
                           "(non cable)" if _PERIMETRE_COMPLET else "(perimetre incomplet : un settings illisible)"))
        elif reels[cle] != att.get("matcher", ""):
            ecarts.append(("DERIVE", libelle, att.get("matcher", ""), reels[cle]))
    return ecarts


def _capture(rows):
    """Fige le cablage courant comme reference. JAMAIS automatique : une reference
    qui suit la derive ne garde plus rien (c'est le principe du cliquet)."""
    cablage = [{"event": r.get("event", ""), "script": Path(r["cible"]).name,
                "matcher": r.get("matcher", "")}
               for r in rows if r.get("cible") and _est_hook(r["cible"])]
    cablage.sort(key=lambda d: (d["event"], d["script"]))
    _REFERENCE.parent.mkdir(parents=True, exist_ok=True)
    _REFERENCE.write_text(json.dumps(
        {"_note": "Cablage hooks attendu. Regenerer SCIEMMENT via "
                  "hook_integrity_check.py --capture, jamais en automatique.",
         "cablage": cablage}, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(cablage)


def _guardes_du_depot():
    tools = Path(__file__).resolve().parent
    vus = {}
    try:
        for p in tools.iterdir():
            n = p.name
            if p.suffix == ".py" and (n.startswith("hook_") or n in _HOOKS_SANS_PREFIXE):
                vus[n] = p
    except OSError:  # muet-ok : tools/ illisible -> 0 garde listé, le check principal a déjà parlé
        pass
    return vus


def _dormants(rows):
    """Gardes présents sur disque mais référencés par AUCUNE commande câblée."""
    cables = {Path(r["cible"]).name for r in rows if r.get("cible")}
    dormants = []
    for nom, chemin in sorted(_guardes_du_depot().items()):
        if nom in cables:
            continue
        etat, _ = _check_target(str(chemin))
        # Un garde dont le script est cassé compte double : dormant ET mort.
        dormants.append({"garde": nom, "compile": etat})
    return dormants


def _doublons(rows):
    """Meme (event, matcher, cible) declare dans PLUSIEURS settings lus.

    Le dedup de `run_check` est volontairement PAR FICHIER (cf. son commentaire du
    2026-08-29 : deux settings peuvent cabler le meme script avec des matchers
    DIFFERENTS, et fusionner rendrait le second invisible). Le croisement ci-dessous
    est ce qu'il ne dit PAS : a matcher IDENTIQUE, le hook tire une fois par fichier.

    Mesure 2026-09-19 : 11 hooks declares a la fois dans ~/.claude/settings.json et
    dans <projet>/.claude/settings.local.json -- dont ce verificateur lui-meme, qui
    annoncait "60 cablages verifies, tous OK" sans jamais regarder d'un fichier a
    l'autre. Un instrument aveugle a sa propre duplication.
    """
    par_cle = {}
    for r in rows:
        if "event" not in r:  # ligne d'erreur (settings illisible/mort) : pas un cablage
            continue
        cle = (r["event"], r.get("matcher", ""), r["cible"])
        par_cle.setdefault(cle, set()).add(r["settings"])
    return sorted(((cle, sorted(f)) for cle, f in par_cle.items() if len(f) > 1),
                  key=lambda x: (x[0][0], x[0][2], x[0][1]))


def _recouvrements(rows):
    """Meme (event, cible) dans PLUSIEURS settings, avec des matchers DIFFERENTS.

    Ce n'est PAS un doublon certain : ce peut etre le cas legitime du 2026-08-29
    (deux matchers complementaires), ou deux regex qui SE RECOUVRENT -- auquel cas
    le hook tire bien deux fois sur les outils communs. Decider de l'inclusion de
    deux regex n'est pas a la portee de ce verificateur : on NOMME le cas au lieu
    de trancher, troisieme etat entre "doublon" et "distinct".

    Mesure 2026-09-19 : `hook_capability_gate` est cable `...__run|Bash` d'un cote
    et `...__run|Bash|PowerShell|mcp__playwright__.*` de l'autre. Le second CONTIENT
    le premier, le garde s'affichait deux fois sur un simple appel Bash, et le test
    d'egalite des matchers ne voyait rien. Un garde ne vaut que par le nombre de
    portes qu'il tient.
    """
    par_cle = {}
    for r in rows:
        if "event" not in r:  # ligne d'erreur : pas un cablage
            continue
        par_cle.setdefault((r["event"], r["cible"]), set()).add(
            (r["settings"], r.get("matcher", "")))
    out = []
    for cle, paires in par_cle.items():
        if len({s for s, _ in paires}) > 1 and len({m for _, m in paires}) > 1:
            out.append((cle, sorted(paires)))
    return sorted(out, key=lambda x: (x[0][0], x[0][1]))


# Outils que les REGLES d'un garde visent (nom court) : chaque prefixe MCP route vers ce garde doit les router
# TOUS. 15/11 : les regles « task » et « hub » de hook_capability_gate (8-9/11) n'ont jamais tire sur la surface
# OAuth, son matcher ne routait que run|governed_edit. Verrouille par tests/nr/test_hook_integrity_outils_vises_routes_nr.py.
_OUTILS_VISES = {"hook_capability_gate.py": ("run", "governed_edit", "hub", "task")}


def _outils_non_routes(rows):
    """Noms complets mcp__<serveur>__<outil> vises par un garde mais qu'AUCUN de ses matchers PreToolUse ne route."""
    manquants = []
    for garde, outils in _OUTILS_VISES.items():
        matchers = [r.get("matcher", "") for r in rows
                    if r.get("event") == "PreToolUse" and Path(str(r.get("cible", ""))).name == garde]
        prefixes = sorted({p for m in matchers for p in re.findall(r"mcp__([A-Za-z0-9_-]+?)__", m or "")})
        for prefixe in prefixes:
            for outil in outils:
                nom = "mcp__%s__%s" % (prefixe, outil)
                routes = False
                for m in matchers:
                    try:
                        routes = routes or re.fullmatch(m or ".*", nom) is not None
                    except re.error:  # muet-ok : matcher invalide = ne route rien, DIT par le manquant
                        continue
                if not routes:
                    manquants.append(nom)
    return manquants


def run_check(cli_paths=None):
    # Dedup par CABLAGE (fichier, event, matcher, cible) et non par cible : un meme
    # script peut etre cable plusieurs fois avec des matchers DIFFERENTS, et n'en
    # retenir qu'un rend les autres invisibles. Mesure 2026-08-29 :
    # hook_posttool_validate etait cable dans le profil owner ET dans le
    # settings.local.json du projet ; le matcher du second, reste mort, n'apparaissait
    # nulle part. Meme cas pour bash_guard (Bash + PowerShell).
    # Le resultat de _check_target reste mis en cache PAR CIBLE : on ne recompile pas
    # le meme fichier N fois pour autant.
    rows, seen, cache = [], set(), {}
    for sf in _settings_files(cli_paths):
        try:
            data = json.loads(sf.read_text(encoding="utf-8"))
        except FileNotFoundError:  # muet-ok : settings absent = legitime (pas de local)
            continue
        except OSError as e:
            rows.append({"settings": str(sf), "cible": str(sf),
                         "etat": "illisible", "detail": str(e)})
            continue
        except json.JSONDecodeError as e:
            rows.append({"settings": str(sf), "cible": str(sf),
                         "etat": "mort", "detail": "JSON invalide: %s" % e})
            continue
        for event, matcher, cmd in _iter_hook_commands(data):
            for tgt in _targets_from_command(cmd):
                cle = (str(sf), event, matcher, tgt)
                if cle in seen:
                    continue
                seen.add(cle)
                if tgt not in cache:
                    cache[tgt] = _check_target(tgt)
                etat, detail = cache[tgt]
                rows.append({"settings": str(sf), "event": event,
                             "matcher": matcher, "cible": tgt,
                             "etat": etat, "detail": detail})
    return rows


_TASKS_DB = _RACINE_DEPOT / "sandbox" / "tasks.db"
_ETATS_OUVERTS = ("pending", "assigned", "claimed", "running")


def _marqueur_diagnostic(problemes) -> str:
    import hashlib
    cles = sorted("%s|%s" % (p.get("etat"), p.get("cible")) for p in problemes)
    return "[HOOK_INTEGRITY:%s]" % hashlib.sha256("\n".join(cles).encode("utf-8")).hexdigest()[:12]


def _appel_hub_defaut(outil, arguments):
    """Voie officielle : client hub existant (jeton du coffre), comme hub_call.py -> tool `task` action `assign`."""
    sys.path.insert(0, str(_RACINE_DEPOT / "nokido_agent"))
    from app.forge_mpc_executor import _hub_call
    return _hub_call(outil, arguments)


def _tache_deja_ouverte(marqueur, tasks_db):
    """-> id|None ; leve si la file n'est pas lisible (pas de conclusion « aucun doublon » sans avoir regarde)."""
    import sqlite3
    conn = sqlite3.connect("file:%s?mode=ro" % Path(tasks_db).as_posix(), uri=True, timeout=3)
    try:
        r = conn.execute("SELECT id FROM tasks WHERE description LIKE ? AND status IN (%s) LIMIT 1"
                         % ",".join("?" * len(_ETATS_OUVERTS)),
                         ("%" + marqueur + "%",) + _ETATS_OUVERTS).fetchone()
    finally:
        conn.close()
    return str(r[0]) if r else None


def _ouvrir_tache_diagnostic(problemes, appel_hub=None, tasks_db=None, agent="CLAUDE") -> dict:
    """Ouvre UNE tache de diagnostic dans la file LUE par l'executeur (tasks.db/tasks) via `hub task assign`.
    Jamais d'ecriture SQL directe ni la creation du bus agent_tasks (table sans consommateur).
    Idempotent (marqueur = hash des cibles ; tache ouverte existante -> rien de nouveau).
    Fail-closed DIT : file illisible ou hub en refus -> etat ILLISIBLE/REFUS, jamais « ouverte » ni silence."""
    if not problemes:
        return {"etat": "RIEN", "detail": "aucun probleme"}
    marqueur = _marqueur_diagnostic(problemes)
    try:
        existante = _tache_deja_ouverte(marqueur, tasks_db or _TASKS_DB)
    except Exception as e:  # noqa: BLE001 — dit
        return {"etat": "ILLISIBLE", "detail": "file des taches illisible (%s: %s) : dedoublonnage impossible, "
                "aucune tache ouverte" % (type(e).__name__, str(e)[:100])}
    if existante:
        return {"etat": "DEJA_OUVERTE", "task_id": existante, "marqueur": marqueur}
    lignes = ["  %s %s -- %s" % (str(p.get("etat")).upper(), p.get("cible"), p.get("detail")) for p in problemes]
    desc = ("%s Diagnostiquer le filet de hooks troué (hook_integrity_check) :\n%s\n"
            "Reparer ou signaler a l'owner ; ne rien conclure d'un hook illisible." % (marqueur, "\n".join(lignes)))
    try:
        brut = (appel_hub or _appel_hub_defaut)("task", {"action": "assign", "agent": agent,
                                                          "intent": "task_assign", "task": desc})
        d = json.loads(brut) if isinstance(brut, str) else brut
    except Exception as e:  # noqa: BLE001 — dit
        return {"etat": "REFUS", "detail": "hub injoignable ou reponse illisible (%s: %s)" % (type(e).__name__, str(e)[:100])}
    if not isinstance(d, dict) or not d.get("ok") or not d.get("task_id"):
        return {"etat": "REFUS", "detail": "assign refuse: %s" % str(brut)[:120]}
    return {"etat": "OUVERTE", "task_id": str(d["task_id"]), "marqueur": marqueur}


# SPEC constitution rev2 (docs/gouvernance/SPEC_CONSTITUTION_POLICY_ADAPTATEURS_2026-12-12.md), lot L0 / EXG-C03 :
# la mesure des hooks ne vaut que prise SOUS LE COMPTE OWNER (le compte des jobs lit `~/.claude/settings.json`
# ILLISIBLE, job_e07b46615ce9). Ce hook tourne au SessionStart sous l'owner : il ECRIT sa mesure, les NR la jugent.
# `sandbox/*.json` est ignore par git : la mesure, ecrite a chaque demarrage, ne salit jamais l'arbre.
EXPORT_MESURE = Path(__file__).resolve().parent.parent / "sandbox" / "hooks_integrity_owner.json"
EXPORT_MAX_AGE_S = 7 * 24 * 3600
# Configurations des AUTRES clients dans le profil owner : EXISTENCE seulement, jamais le contenu (secrets possibles).
CONFIGS_CLIENTS = {
    "agy": ".gemini/settings.json",
    "codex": ".codex/config.toml",
    "opencode": ".config/opencode/opencode.json",
    "vibe": ".vibe/config.toml",
}


def _etat_fichier(p: Path) -> str:
    """Trois etats, jamais deux : present / absent / illisible:<raison>. N'ouvre PAS le fichier en lecture de contenu."""
    try:
        return "present" if p.is_file() else "absent"
    except OSError as e:
        return "illisible: %s" % type(e).__name__


def construire_mesure(rows, inv, ref, compte, maintenant):
    """Mesure exportable : rien n'y est conclu, `verdict_conformite` juge. `compte` = qui a mesure."""
    home = _home_owner()
    ecarts = _ecarts_au_reference(rows, ref) if ref is not None else []
    return {
        "schema": 1, "ts": maintenant, "compte": compte, "owner": home.name,
        "perimetre_complet": _perimetre_complet(inv),
        "settings": [{"chemin": c, "etat": e} for c, e in inv],
        "n_cablages": len(rows),
        "morts": [r["cible"] for r in rows if r.get("etat") == "mort"],
        "illisibles": [r["cible"] for r in rows if r.get("etat") == "illisible"],
        "reference": "ok" if ref is not None else "absente_ou_illisible",
        "ecarts": [{"genre": g, "cle": k} for g, k, _a, _r in ecarts],
        "dormants": [d["garde"] for d in _dormants(rows)],
        "configs_clients": {nom: _etat_fichier(home / rel) for nom, rel in CONFIGS_CLIENTS.items()},
    }


def exporter_mesure(mesure, chemin=None):
    """Ecriture atomique. Rend (ok, detail) : un export rate se DIT, il ne casse jamais le demarrage."""
    cible = Path(chemin) if chemin else EXPORT_MESURE
    try:
        cible.parent.mkdir(parents=True, exist_ok=True)
        tmp = cible.with_suffix(".tmp")
        tmp.write_text(json.dumps(mesure, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, cible)
        return True, str(cible)
    except OSError as e:
        return False, "%s: %s" % (type(e).__name__, e)


def verdict_conformite(mesure, maintenant, owner=None):
    """EXG-C03 : CONFORME seulement si TOUT est prouve (liste blanche). Mesure absente, prise par un autre compte,
    perimee, perimetre incomplet, garde mort ou illisible, ou config client illisible -> NON_CONFORME + motifs."""
    if not isinstance(mesure, dict):
        return "NON_CONFORME", ["mesure absente ou illisible"]
    motifs = []
    attendu = owner or _home_owner().name
    if str(mesure.get("compte", "")).lower() != attendu.lower():
        motifs.append("mesure prise par %r, pas par l'owner %r" % (mesure.get("compte"), attendu))
    ts = mesure.get("ts")
    if not isinstance(ts, (int, float)) or maintenant - ts > EXPORT_MAX_AGE_S or ts > maintenant + 300:
        motifs.append("mesure perimee ou non datee")
    if mesure.get("perimetre_complet") is not True:
        motifs.append("perimetre des settings incomplet")
    if mesure.get("n_cablages", 0) <= 0:
        motifs.append("aucun cablage vu (rien vu != rien a garder)")
    if mesure.get("morts") or mesure.get("illisibles"):
        motifs.append("garde(s) mort(s) ou illisible(s)")
    if mesure.get("reference") != "ok":
        motifs.append("reference de cablage absente ou illisible")
    for nom, etat in (mesure.get("configs_clients") or {}).items():
        if str(etat).startswith("illisible"):
            motifs.append("config client %s illisible" % nom)
    return ("CONFORME" if not motifs else "NON_CONFORME"), motifs


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--settings", action="append", default=[],
                    help="fichier(s) settings a verifier (defaut: global+projet)")
    ap.add_argument("--json", action="store_true", help="sortie JSON (tests)")
    ap.add_argument("--capture", action="store_true",
                    help="fige le cablage courant dans docs/claude_hooks_expected.json")
    ap.add_argument("--detail", action="store_true",
                    help="tout le detail (ecarts, orphelins, recouvrements, dormants) ; par defaut UNE "
                         "ligne au demarrage quand rien n'est mort ni illisible (owner 4/11 : contexte)")
    ap.add_argument("--exporter", default="",
                    help="chemin de l'export JSON de la mesure (defaut : sandbox/hooks_integrity_owner.json, "
                         "ecrit seulement pour le perimetre reel, sans --settings)")
    ap.add_argument("--ouvrir-tache", action="store_true",
                    help="si filet troue : ouvre une tache de diagnostic via `hub task assign` (idempotent)")
    args = ap.parse_args(argv)

    rows = run_check(args.settings)
    morts = [r for r in rows if r["etat"] == "mort"]
    illisibles = [r for r in rows if r["etat"] == "illisible"]
    if args.ouvrir_tache and (morts or illisibles) and not args.json:
        t = _ouvrir_tache_diagnostic(morts + illisibles)
        print("[hook-integrity] tache de diagnostic : %s %s" % (t["etat"], t.get("task_id") or t.get("detail", "")))

    if args.json:
        # `ok` ne bascule PAS sur les doublons : on observe avant d'enforcer.
        print(json.dumps({"ok": not morts and not illisibles, "n": len(rows),
                          "morts": morts, "illisibles": illisibles,
                          "doublons": [{"event": e, "matcher": m, "cible": c,
                                        "settings": f, "n_executions": len(f)}
                                       for (e, m, c), f in _doublons(rows)],
                          "recouvrements": [{"event": e, "cible": c,
                                             "cablages": [{"settings": s,
                                                           "matcher": m}
                                                          for s, m in paires]}
                                            for (e, c), paires in _recouvrements(rows)]},
                         ensure_ascii=False))
        return 0

    if not rows:
        # Rien vu ≠ tout va bien : le dire explicitement (source qui se tait).
        print("[hook-integrity] ALERTE : AUCUN hook trouve dans les settings — "
              "verifier chemins/CLAUDE_PROJECT_DIR (rien vu != rien a garder).")
        return 0
    if args.capture:
        print("[hook-integrity] reference capturee : %d entrees -> %s"
              % (_capture(rows), _REFERENCE))
        return 0
    # Owner 4/11 (« 16 % de contexte au demarrage ») : le detail est COLLECTE, puis imprime en entier
    # seulement sur --detail, filet TROUE ou reference absente/illisible ; sinon UNE ligne de compteurs.
    import io
    _vrai_stdout, _detail = sys.stdout, io.StringIO()
    sys.stdout = _detail
    inv = _inventaire_settings(args.settings)
    n_lus = sum(1 for _, e in inv if e == "lu")
    global _PERIMETRE_COMPLET
    _PERIMETRE_COMPLET = _perimetre_complet(inv)
    for chemin, etat in inv:
        if etat.startswith("illisible"):
            print("[hook-integrity] settings %s -- %s (pas pu regarder != pas de hooks)"
                  % (chemin, etat))
    for orph in _settings_orphelins(args.settings):
        print("[hook-integrity] SETTINGS ORPHELIN %s : present sur le disque mais HORS "
              "du perimetre lu -- l'editer n'a AUCUN effet sur les hooks actifs" % orph)
    for (event, matcher, cible), fichiers in _doublons(rows):
        # NON bloquant : un doublon ne troue pas le filet, il le fait tirer deux fois
        # (latence doublee sur CHAQUE appel d'outil, sorties dupliquees en contexte).
        print("[hook-integrity] DOUBLON %s / matcher=%s -> %s : declare dans %d "
              "settings, donc EXECUTE %d fois par evenement (%s)"
              % (event, matcher or "*", cible, len(fichiers), len(fichiers),
                 " + ".join(fichiers)))
    for (event, cible), paires in _recouvrements(rows):
        # Troisieme etat : ni doublon certain, ni distinct. A INSTRUIRE, pas a trancher.
        print("[hook-integrity] RECOUVREMENT A INSTRUIRE %s -> %s : cable dans %d "
              "settings avec des matchers DIFFERENTS -- s'ils se recouvrent, le hook "
              "tire deux fois sur les outils communs :" % (event, cible, len(paires)))
        for s, m in paires:
            print("    %s  matcher=%s" % (s, m or "*"))
    dormants = _dormants(rows)
    try:
        _schema = _ecarts_schema()
    except Exception as _e:  # noqa: BLE001 — dit, jamais avale : la rubrique ne peut pas casser le demarrage
        _schema = {"ecarts": [], "incertains": [], "politique": [], "illisible": type(_e).__name__}
    for _l in _lignes_ecarts_schema(_schema):
        print(_l)
    if morts or illisibles:
        print("[hook-integrity] ⚠️ FILET DE HOOKS TROUE — prompts de permission "
              "DESACTIVES, ces gardes sont l'unique filet :")
        for r in morts:
            print("  MORT      %s — %s" % (r["cible"], r["detail"]))
        for r in illisibles:
            print("  ILLISIBLE %s — %s (pas pu verifier != OK)" % (r["cible"], r["detail"]))
        print("[hook-integrity] Reparer AVANT toute action sensible. "
              "Carte: LaForge/docs/claude_hooks_architecture.md")
    else:
        print("[hook-integrity] %d cablages hook verifies, tous OK (%d settings lus)"
              % (len(rows), n_lus))
    ref, etat_ref = _reference()
    if ref is not None:
        for genre, cle, attendu, reel in _ecarts_au_reference(rows, ref):
            print("[hook-integrity] CABLAGE %s : %s\n    attendu: %s\n    reel   : %s"
                  % (genre, cle, attendu, reel))
    elif etat_ref == "absente":
        # Ne PAS se taire : sans reference, la couverture n'est pas gardee du tout.
        # Un garde qui attend en silence un fichier que personne n'a cree est dormant.
        print("[hook-integrity] aucune reference de cablage -- la COUVERTURE des hooks "
              "n'est pas gardee. Figer l'etat courant : "
              "LAFORGE_PYTHON tools/hook_integrity_check.py --capture")
    else:
        # Illisible n'est pas OK : le dire (source qui se tait).
        print("[hook-integrity] reference de cablage %s -- couverture NON verifiee"
              % etat_ref)
    if dormants:
        # NON bloquant, mais visible : un garde existe et n'est câblé nulle part
        # dans les settings inspectés. Peut être normal (câblé via plugin/managed,
        # hors des 3 fichiers) — à vérifier, jamais à ignorer par défaut.
        print("[hook-integrity] gardes PRESENTS mais NON cables dans les settings "
              "inspectes (dormant, OU cable hors perimetre plugin/managed) :")
        for d in dormants:
            suff = "" if d["compile"] == "ok" else " [%s]" % d["compile"]
            print("  DORMANT   %s%s" % (d["garde"], suff))
    sys.stdout = _vrai_stdout
    # L0 / EXG-C03 : exporter la mesure du perimetre REEL (sans --settings : un perimetre de test ne remplace jamais
    # la mesure owner) ; --exporter force un chemin (tests).
    if args.exporter or not args.settings:
        import getpass
        import time
        _ok, _det = exporter_mesure(construire_mesure(rows, inv, ref, getpass.getuser(), time.time()),
                                    args.exporter)
        if not _ok:
            print("[hook-integrity] mesure NON exportee (%s) -- EXG-C03 la jugera NON_CONFORME" % _det)
    non_routes = _outils_non_routes(rows)
    if non_routes:
        # Alerte REELLE, toujours visible (owner 4/11 : une ligne si tout va bien, le detail en cas d'alerte).
        print("[hook-integrity] ⚠️ REGLES MUETTES : outils vises par un garde mais NON routes par son matcher : %s"
              " -- geste owner : les ajouter au matcher (settings.json)" % ", ".join(non_routes))
    if args.detail or morts or illisibles or ref is None:
        sys.stdout.write(_detail.getvalue())
        return 0
    ecarts = _ecarts_au_reference(rows, ref)
    print("[hook-integrity] %d cablages OK (%d settings lus) ; reference : %d absent(s), %d derive(s) ; "
          "%d orphelin(s), %d doublon(s), %d recouvrement(s), %d dormant(s) -- detail : tools/hook_integrity_check.py --detail"
          % (len(rows), n_lus, sum(1 for e in ecarts if e[0] == "ABSENT"),
             sum(1 for e in ecarts if e[0] == "DERIVE"), len(_settings_orphelins(args.settings)),
             len(_doublons(rows)), len(_recouvrements(rows)), len(dormants)))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:  # fail-LOUD : un verificateur casse muet = pire que rien
        print("[hook-integrity] PANNE DU VERIFICATEUR (%s: %s) — le filet de hooks "
              "n'est PAS verifie ce demarrage." % (type(e).__name__, e))
        sys.exit(0)
