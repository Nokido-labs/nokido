#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""forge_docker_agent.py - broker d'actions Docker GOUVERNE : pont hub <-> docker.

Probleme resolu : le pipe Docker Windows (npipe docker_engine) n'est accessible
qu'aux membres du groupe `docker-users`. Les comptes service Nokido (sandbox,
LaForgeTrusted) n'y sont PAS -> tout `docker ...` lance par le hub/agents =
"permission denied". L'humain (token complet, docker-users) passe, pas le hub.

Solution (l'agent docker) :
  1. ENABLING (une fois, admin) : `net localgroup docker-users LaForgeTrusted /add`
     -> LaForgeTrusted gagne l'acces pipe au prochain logon (trusted_script
     refait un LogonUser a chaque appel -> pris en compte direct).
  2. Ce module tourne en contexte LaForgeTrusted (via spawn_as_trusted /
     trusted_script) = le SEUL a parler a docker. Tout agent -> hub verbe
     `docker_action` -> handler valide DockerPolicy -> spawn trusted -> ici.

Securite (meme template que ConsolePolicy/console_exec, defense en profondeur) :
DockerPolicy.decide() = default-DENY. La validation tourne 2x (handler hub +
ce process trusted). Audit JSONL. Reutilise forge_searxng_keeper /
forge_docker_keeper pour les actions haut-niveau (ensure_*).

CLI (appele par le handler hub en trusted) :
  LAFORGE_PYTHON app/forge_docker_agent.py --argv '["ps","-a"]'
  -> imprime un JSON {ok, decision, reason, rc, stdout}
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "sandbox" / "docker_agent_audit.jsonl"
WANT_FLAG = ROOT / "sandbox" / "docker.wanted"  # flag on-demand lu par forge_docker_keeper

# ── Politique (default-DENY) ────────────────────────────────────────────────
# 1. Lecture seule : toujours autorise (aucune mutation).
_RO_VERBS = {
    "ps", "images", "inspect", "logs", "stats", "version", "info",
    "port", "top", "events", "df", "history",
}
# 2. Cycle de vie : autorise UNIQUEMENT sur conteneurs Nokido-geres (prefixe).
_LIFECYCLE_VERBS = {"start", "stop", "restart", "rm", "pause", "unpause", "kill"}
_CONTAINER_PREFIXES = (
    "searxng-laforge", "nokido-", "nokido_", "exegol", "ollama",
    "clawhub", "searxng", "lobehub", "deno",
    # Projet compose de Nokido = « laforge » (forge_docker_keeper.CRAWL4AI_PROJET) : conteneurs laforge-<svc>-1.
    # Le renommage n'avait garde que nokido- : start laforge-crawl4ai-1 etait PARQUE (14/11).
    "laforge-",
    # 03/12 (choix owner « Ajouter n8n a la liste ») : conteneur n8n existant (volume n8n_data, 5678 local), cycle de
    # vie seulement, pour le test reel de Nod fork ; un `run` d'image n8n reste retenu (_IMAGE_PREFIXES intouche).
    "n8n",
    # 04/12 (choix owner « déclare ces conteneurs comme siens ») : pile Nod self-host (projet compose nod-<id> :
    # server, runtime, postgres, workspace, browser) ; `n8n` couvre deja n8n-sandbox-*. Cycle de vie seulement (delester
    # la RAM, relacher Docker par l'intention). Tiret exige : `node-*` reste parque. Le keeper (_OWN_CONTAINERS) n'est
    # PAS etendu : sans signal d'usage, il couperait Nod sous l'owner au bout du TTL.
    "nod-",
)
# 3. run/create : images Nokido connues + BLOCAGE des evasions hote.
_IMAGE_PREFIXES = (
    "searxng/searxng", "ollama/ollama", "clawhub", "lobehub/lobe-chat",
    "nokrahaboof/exegol", "exegol", "ghcr.io/",
    # 03/12 (choix owner « Ajouter a la liste ») : Postgres officiel pour les BANCS DE TEST seulement (fork Nod,
    # tests/thread.test.ts exige TEST_DATABASE_URL) ; conteneur jetable nokido-test-pg, port sur 127.0.0.1.
    # Version FIXE : une autre version reste retenue (NR test_docker_image_postgres_banc_nr).
    "postgres:17-alpine",
)
# Flags qui cassent l'isolation (evasion vers l'hote) -> jamais en auto.
# Liste NOIRE : refus immediat, avec un motif nomme. Elle reste utile pour DIRE
# pourquoi, mais elle ne suffit pas -- voir `_ALLOW_RUN_FLAGS` juste en dessous.
_BLOCK_RUN_FLAGS = (
    "--privileged", "--pid=host", "--pid", "--ipc=host", "--uts=host",
    "--cap-add", "--device", "--network=host", "--net=host",
    "--userns=host", "--cgroupns", "--runtime",
    "--device-cgroup-rule", "--volumes-from", "--group-add", "--sysctl",
)

# LISTE BLANCHE DES OPTIONS (audit securite 2026-09-18, finding #1).
#
# Le defaut : les IMAGES etaient en liste blanche, les OPTIONS en liste noire.
# Une option absente des deux tombait donc en ALLOW. Or une liste noire finie
# laisse toute valeur inattendue tomber du cote sain -- c'est le corollaire
# explicite de la constitution semantique du depot, applique ici a l'envers.
#
# Contournement NOMME qui l'a demontre : `_bad_volume` n'examinait que `-v` et
# `--volume`. La forme `--mount type=bind,source=C:\,target=/host` n'etait
# examinee par PERSONNE -- ni par la liste noire, ni par le controle de volume.
#
# POURQUOI `PARK` ET NON `DENY` pour l'inconnu. `decide()` a TROIS etats, et le
# troisieme existe pour ce cas : une option qu'on ne connait pas n'est pas
# forcement hostile, elle est NON INSTRUITE. La refuser casserait un usage
# legitime au premier flag nouveau ; l'accepter est le defaut qu'on corrige.
# `PARK` retient et laisse un humain trancher -- et un garde qui crie a faux se
# fait desarmer, donc on ne crie pas, on retient.
#
# Le contenu vient de l'USAGE REEL mesure ce jour (`forge_docker_transient` :
# `-d --rm --init --name -v -w`), elargi aux options sans effet sur l'isolation
# de l'hote. Toute addition ici est une DECISION, pas un effet de bord.
_ALLOW_RUN_FLAGS = (
    "-d", "--detach", "--rm", "--init", "--name", "-w", "--workdir",
    "-v", "--volume",              # le CONTENU reste juge par `_bad_volume`
    "-e", "--env", "--env-file", "--label", "-l",
    "-p", "--publish", "-i", "--interactive", "-t", "--tty",
    "--entrypoint", "--restart", "--memory", "-m", "--cpus", "--pull",
    "--network", "--net",          # la valeur `host` est refusee par la liste noire
    "--platform", "--hostname", "-h", "--add-host", "--dns",
    "--cap-drop", "--read-only",
)
# 4. compose : seulement up/down/ps/logs (pas de build arbitraire ici).
_COMPOSE_VERBS = {"up", "down", "ps", "logs", "stop", "start", "restart"}


# Options qui CONSOMMENT la valeur suivante. Sans cette table, l'image d'un
# `docker run` ne peut pas etre localisee : voir `_image_de_run`.
_FLAGS_A_VALEUR = {
    "--name", "-v", "--volume", "-w", "--workdir", "-e", "--env", "--env-file",
    "-p", "--publish", "-l", "--label", "--entrypoint", "--restart", "--memory",
    "-m", "--cpus", "--network", "--net", "--platform", "--hostname", "-h",
    "--add-host", "--dns", "--mount", "--pull", "--user", "-u",
    "--cap-drop", "--security-opt",
}


def _racine_de_source(src: str) -> str:
    """Racine normalisee d'une source de montage, LETTRE DE LECTEUR COMPRISE.

    DEFAUT CORRIGE le 2026-09-18, trouve par le premier NR jamais ecrit sur ce
    garde. L'ancienne forme faisait `src.split(":", 1)[0]` : sur `C:\\:/host`
    elle rendait `"c"`, parce que le separateur de `-v` est le MEME caractere que
    celui d'une lettre de lecteur Windows. Aucun controle ne matchait ensuite, et
    la docstring affirmait pourtant detecter `-v C:\\ : /`.

    Consequence : sur cette machine, AUCUN bind-mount de racine de disque n'etait
    vu. Le trou `--mount` que l'audit avait nomme n'en etait que la moitie --
    la cause commune est ici.
    """
    s = src.strip().replace("\\", "/")
    # `C:/...` ou `C:` -> on garde la lettre AVEC son deux-points
    if len(s) >= 2 and s[1] == ":" and s[0].isalpha():
        reste = s[2:]
        # `C:/x:/cible` -> on coupe la CIBLE, pas le lecteur
        racine = ("%s:%s" % (s[0], reste.split(":", 1)[0])) if reste else s[:2]
        return racine.lower().rstrip("/") + ("/" if racine.endswith("/") or len(racine) == 2 else "")
    return s.split(":", 1)[0].strip().lower()


def _image_de_run(rest: list) -> str:
    """L'image d'un `run`, c'est le PREMIER token non-flag apres les options.

    DEFAUT CORRIGE le 2026-09-18. L'ancienne heuristique prenait le DERNIER
    token non-flag ; or `docker run ... <image> sleep infinity` en porte trois,
    et elle rendait `infinity`. L'unique invocation reelle du depot
    (`forge_docker_transient:61`) etait donc retenue par la route gouvernee,
    « image hors whitelist ».

    Un token qui SUIT une option a valeur n'est pas un candidat : c'est sa valeur.
    """
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok.startswith("-"):
            if "=" not in tok and tok in _FLAGS_A_VALEUR:
                i += 2          # l'option ET sa valeur
            else:
                i += 1
            continue
        return tok              # premier non-flag = l'image ; la suite est la commande
    return ""


def _source_de_mount(spec: str) -> str:
    """Extrait la source d'un `--mount type=bind,source=X,target=Y`.

    Ajoute le 2026-09-18 : cette forme n'etait examinee par PERSONNE. Elle est
    strictement equivalente a `-v X:Y` du point de vue de l'evasion, et c'est
    exactement le genre d'angle mort qu'une liste noire produit -- elle protege
    les formes qu'on a pensees, pas la capacite.
    """
    for champ in spec.split(","):
        cle, _, valeur = champ.partition("=")
        if cle.strip().lower() in ("source", "src"):
            return valeur.strip()
    return ""


def _bad_volume(argv: list) -> bool:
    """Detecte un bind-mount dangereux (-v C:\\ : / : //./pipe ..., ou --mount)."""
    for i, tok in enumerate(argv):
        src = ""
        if tok in ("-v", "--volume") and i + 1 < len(argv):
            src = argv[i + 1]
        elif tok.startswith("-v") and len(tok) > 2:
            src = tok[2:]
        elif tok.startswith("--volume="):
            src = tok.split("=", 1)[1]
        elif tok == "--mount" and i + 1 < len(argv):
            src = _source_de_mount(argv[i + 1])
        elif tok.startswith("--mount="):
            src = _source_de_mount(tok.split("=", 1)[1])
        if not src:
            continue
        s = _racine_de_source(src)
        # racine disque (c:/, d:/...), racine unix, pipe docker, dossiers systeme
        if (len(s) == 2 and s[1] == ":") or s in ("c:/", "/", "//./pipe", ""):
            return True
        if s.endswith(":/") or "//./pipe" in s or s in ("/var/run/docker.sock",):
            return True
        if s.startswith(("c:/windows", "c:/users", "/etc", "/var/run")):
            return True
    return False


# `docker mcp` (owner 2/11, « etendre le broker, limite ») : un SEUL acces gouverne par Nokido au MCP Toolkit.
# Lecture des catalogues / profils / serveurs / clients / outils ; ecriture SEULEMENT sur le catalogue « nokido » et
# le profil « laforge » (Nokido expose dans le Toolkit) ; passerelle et connexion des clients = decision owner (PARK).
# NR : tests/nr/test_docker_broker_mcp_limite_nr.py
_MCP_GROUPES = {"catalog", "profile", "server", "client", "tools"}
_MCP_LECTURE = {"ls", "list", "show", "inspect"}
_MCP_CIBLES_ECRITURE = {"catalog": "nokido", "profile": "laforge"}
# 16/11 : `config` (profile config <profil> --set srv.cle=val) -- le Gateway refusait le profil laforge, 3 serveurs
# sans config ; la cible reste verifiee (laforge seul). NR test_docker_mcp_profil_propre_nr.
_MCP_ECRITURE = {"create", "add", "rm", "remove", "update", "import", "config"}


def _mcp_name_flag(rest: list) -> str | None:
    """Extrait la valeur de `--name <val>` ou `--name=<val>` dans `rest` (16/11, livraison AGY fd258fb37 :
    la valeur de `--server` etait prise pour la cible d'ecriture ; NR test_docker_mcp_profil_propre_nr)."""
    for i, tok in enumerate(rest):
        if tok == "--name":
            return rest[i + 1] if i + 1 < len(rest) else ""
        if tok.startswith("--name="):
            return tok.split("=", 1)[1]
    return None


def _decide_mcp(rest: list) -> tuple:
    pos = [a for a in rest if not a.startswith("-")]
    if not pos:
        return ("PARK", "mcp sans sous-commande")
    if pos[0] == "version":
        return ("ALLOW", "read-only:mcp version")
    grp, act = pos[0], (pos[1] if len(pos) > 1 else "")
    if grp not in _MCP_GROUPES:
        return ("PARK", "mcp %s hors politique (decision owner)" % grp)
    if act in _MCP_LECTURE:
        return ("ALLOW", "read-only:mcp %s %s" % (grp, act))
    cible = _MCP_CIBLES_ECRITURE.get(grp)
    if cible is None:
        return ("PARK", "mcp %s %s : ecriture hors politique (decision owner)" % (grp, act))
    name_flag = _mcp_name_flag(rest)
    if act in _MCP_ECRITURE:
        visee = name_flag if name_flag is not None else (pos[2] if len(pos) > 2 else "")
    elif grp == "profile" and act == "server" and len(pos) > 2 and pos[2] in ("add", "rm", "remove"):
        visee = name_flag if name_flag is not None else (pos[3] if len(pos) > 3 else "")
    else:
        return ("PARK", "mcp %s %s non instruit" % (grp, act))
    if visee != cible:
        return ("PARK", "mcp %s : seule la cible %r est autorisee en ecriture (vise %r)" % (grp, cible, visee))
    return ("ALLOW", "mcp %s %s sur %s" % (grp, act, cible))


def _decide_update(rest: list) -> tuple:
    """04/12 (choix owner « Intention ou sommeil ») : seule la forme qui RETIRE la persistance passe,
    `update --restart no <cibles du cycle de vie>`. Toute autre option (memoire, CPU, restart persistant) est
    non instruite, donc retenue. NR tests/nr/test_docker_update_restart_no_nr.py."""
    targets, i, politique = [], 0, None
    while i < len(rest):
        a = rest[i]
        if a == "--restart" and i + 1 < len(rest):
            politique, i = rest[i + 1], i + 2
            continue
        if a.startswith("--restart="):
            politique, i = a.split("=", 1)[1], i + 1
            continue
        if a.startswith("-"):
            return ("PARK", f"update : option non instruite {a}")
        targets.append(a)
        i += 1
    if politique != "no":
        return ("PARK", f"update : seule --restart no est autorisee (vu {politique!r})")
    if not targets:
        return ("PARK", "update sans cible explicite")
    for t in targets:
        if not any(t.lower().startswith(p) for p in _CONTAINER_PREFIXES):
            return ("PARK", f"update sur conteneur non-Nokido: {t}")
    return ("ALLOW", f"update:restart=no sur {targets}")


def decide(argv: list) -> tuple:
    """Retourne (ALLOW|PARK|DENY, reason). default-DENY."""
    if not argv:
        return ("DENY", "argv vide")
    verb = argv[0].lower()
    rest = argv[1:]

    if verb in _RO_VERBS:
        return ("ALLOW", f"read-only:{verb}")

    if verb in _LIFECYCLE_VERBS:
        targets = [a for a in rest if not a.startswith("-")]
        if not targets:
            return ("PARK", f"{verb} sans cible explicite")
        for t in targets:
            if not any(t.lower().startswith(p) for p in _CONTAINER_PREFIXES):
                return ("PARK", f"{verb} sur conteneur non-Nokido: {t}")
        return ("ALLOW", f"lifecycle:{verb} sur {targets}")

    if verb == "update":
        return _decide_update(rest)

    if verb in ("run", "create"):
        if _bad_volume(argv):
            return ("DENY", "bind-mount hote interdit (evasion)")
        i = 0
        while i < len(rest):
            f = rest[i]
            if not f.startswith("-"):
                i += 1
                continue
            fl = f.split("=", 1)[0]
            if fl == "--security-opt":
                if "=" in f:
                    val = f.split("=", 1)[1]
                elif i + 1 < len(rest):
                    val = rest[i + 1]
                    i += 1
                else:
                    return ("DENY", "security-opt sans valeur")
                if val not in ("no-new-privileges", "no-new-privileges:true"):
                    return ("DENY", f"security-opt value '{val}' non autorisee")
                i += 1
                continue
            if f in _BLOCK_RUN_FLAGS or fl in _BLOCK_RUN_FLAGS:
                return ("DENY", f"flag d'evasion interdit: {f}")
            # Liste BLANCHE : ce qui n'y figure pas est NON INSTRUIT, donc retenu.
            # `-v` colle (`-vC:/x`) et `--env=X` sont reconnus par leur prefixe.
            connu = (fl in _ALLOW_RUN_FLAGS
                     or any(f.startswith(a) for a in _ALLOW_RUN_FLAGS if len(a) == 2))
            if not connu:
                return ("PARK", f"option hors liste blanche, non instruite: {f}")
            i += 1
        image = _image_de_run(rest)
        if not any(image.startswith(p) for p in _IMAGE_PREFIXES):
            return ("PARK", f"image hors whitelist: {image!r}")
        return ("ALLOW", f"run image:{image}")

    if verb == "compose":
        sub = next((a for a in rest if not a.startswith("-")), "")
        if sub not in _COMPOSE_VERBS:
            return ("PARK", f"compose {sub} non autorise (up/down/ps/logs)")
        return ("ALLOW", f"compose:{sub}")

    if verb == "mcp":
        return _decide_mcp(rest)

    return ("PARK", f"verbe docker hors politique: {verb}")


def _audit(rec: dict) -> None:
    try:
        AUDIT.parent.mkdir(parents=True, exist_ok=True)
        with open(AUDIT, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception as exc:  # noqa: BLE001
        # 318f0aa29 (31/07) tracait cet echec ; le revert 4187e084a (02/08) l'avait defait collateralement.
        print(f"[docker_agent] audit write failed: {exc}", file=sys.stderr, flush=True)


def _build_mcp_env(base_env: dict | None = None) -> dict:
    """Environnement isole sous `sandbox/docker_mcp_profil` pour `docker mcp` (choix owner 16/11 : Gateway MCP sous
    le compte du hub, PROFIL PROPRE ; la base mcp-toolkit.db de l'owner n'est jamais touchee). Sans lui, le broker
    rendait « unable to open database file (14) » (CANTOPEN : pas de .docker pour ce compte)."""
    profil_dir = ROOT / "sandbox" / "docker_mcp_profil"
    profil_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ if base_env is None else base_env)
    profil_str = str(profil_dir)
    env["HOME"] = profil_str
    env["USERPROFILE"] = profil_str
    env["DOCKER_CONFIG"] = profil_str
    return env


def resumer_catalogue(texte: str) -> dict:
    """Inventaire COMPACT d'un catalogue MCP (sortie YAML de `docker mcp catalog show`) : une entree par serveur.

    16/11 (choix owner, NR test_docker_catalogue_resume_nr) : la sortie brute detaille chaque outil, le broker la
    coupait apres 2 serveurs. Ici : nom, titre, categorie, type, nombre d'outils, cles requises (env), outils
    DESTRUCTEURS (annotation destructiveHint), archive. Lecture seule, rien d'active."""
    try:
        import yaml
    except ImportError:
        return {"ok": False, "raison": "PyYAML absent : resume impossible"}
    try:
        doc = yaml.safe_load(texte or "") or {}
    except Exception as e:  # noqa: BLE001 - sortie illisible : dit, jamais un inventaire vide silencieux
        return {"ok": False, "raison": "catalogue illisible (%s)" % type(e).__name__}
    serveurs = []
    for s in doc.get("servers") or []:
        s = s or {}
        srv = (s.get("snapshot") or {}).get("server") or {}
        outils = [t for t in (srv.get("tools") or []) if isinstance(t, dict)]
        titre = str(srv.get("title") or "")
        serveurs.append({
            "nom": srv.get("name") or "",
            "titre": titre,
            "categorie": (srv.get("metadata") or {}).get("category") or "",
            "type": s.get("type") or srv.get("type") or "",
            "n_outils": len(outils),
            "secrets": [x.get("env") or x.get("name") for x in (srv.get("secrets") or []) if isinstance(x, dict)],
            "destructeurs": [t.get("name") for t in outils if (t.get("annotations") or {}).get("destructiveHint")],
            "archive": "archived" in titre.lower(),
        })
    return {"ok": True, "ref": doc.get("ref"), "n": len(serveurs), "serveurs": serveurs}


_PIPE_DEFAUT = r"\\.\pipe\docker_engine"
_PIPE_DESKTOP = r"\\.\pipe\dockerDesktopLinuxEngine"


def _env_moteur(base=None, *, existe=None, windows=None):
    """Env du CLI docker visant le moteur REEL (NR test_docker_broker_pipe_desktop_nr, 01/12).

    Le compte du hub n'a pas le contexte `desktop-linux` : le CLI nu vise `docker_engine`, absent sous Docker
    Desktop, et le broker fabriquait un faux « moteur absent » pendant que le keeper le constatait vivant.
    Sans DOCKER_HOST/DOCKER_CONTEXT explicite, pipe defaut absent et pipe Desktop present -> viser le pipe Desktop.
    Rend None (comportement inchange) dans tous les autres cas."""
    import os as _os
    existe = existe or _os.path.exists
    windows = (_os.name == "nt") if windows is None else windows
    env = dict(_os.environ if base is None else base)
    if not windows or env.get("DOCKER_HOST") or env.get("DOCKER_CONTEXT"):
        return None
    if existe(_PIPE_DEFAUT) or not existe(_PIPE_DESKTOP):
        return None
    env["DOCKER_HOST"] = "npipe:////./pipe/dockerDesktopLinuxEngine"
    return env


def run_docker(argv: list, timeout: int = 120, max_chars: int | None = 8000) -> dict:
    """Valide (DockerPolicy) puis execute `docker <argv>`. A appeler en
    contexte trusted (docker-users). Renvoie {ok, decision, reason, rc, stdout}.
    `max_chars` : plafond de stdout (8000 par defaut, rendu au hub) ; None = sortie ENTIERE pour un consommateur
    qui la resume lui-meme (16/11 : le catalogue MCP tronque a 8000 car. rendait 2 serveurs sur des centaines)."""
    decision, reason = decide(argv)
    rec = {"ts": time.time(), "argv": argv, "decision": decision, "reason": reason}
    if decision != "ALLOW":
        _audit(rec)
        return {"ok": False, "decision": decision, "reason": reason, "rc": None, "stdout": ""}
    try:
        env = _build_mcp_env() if (argv and argv[0] == "mcp") else None
        env = _env_moteur(env) or env
        p = subprocess.run(["docker", *argv], capture_output=True, text=True,
                           errors="replace", timeout=timeout, env=env)
        out = ((p.stdout or "") + (p.stderr or "")).strip()
        rec["rc"] = p.returncode
        if p.returncode == 0:
            _tracer_intention(argv)
        _audit(rec)
        return {"ok": p.returncode == 0, "decision": "ALLOW", "reason": reason,
                "rc": p.returncode, "stdout": out if max_chars is None else out[:max_chars]}
    except Exception as e:  # noqa: BLE001
        rec["rc"] = -1
        rec["err"] = f"{type(e).__name__}: {e}"
        _audit(rec)
        return {"ok": False, "decision": "ALLOW", "reason": reason, "rc": -1,
                "stdout": f"EXC {type(e).__name__}: {e}"}


# 04/12 (choix owner « Intention ou sommeil ») : EMETTEUR de l'intention des consommateurs tiers, lue par
# forge_docker_keeper._tick_consommateurs (meme chemin). Un start/restart reussi par le broker = geste explicite ->
# <nom>.wanted ; stop/kill/rm le retire. Un conteneur renaissant par unless-stopped n'a donc AUCUNE intention.
INTENTIONS_CONSOMMATEURS = ROOT / "sandbox" / "consommateurs"


def _tracer_intention(argv: list) -> None:
    verbe = (argv[0] if argv else "").lower()
    if verbe not in ("start", "restart", "stop", "kill", "rm"):
        return
    for nom in (a for a in argv[1:] if not a.startswith("-")):
        f = INTENTIONS_CONSOMMATEURS / ("%s.wanted" % nom)
        try:
            if verbe in ("start", "restart"):
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(str(time.time()), encoding="utf-8")
            elif f.exists():
                f.unlink()
        except OSError:  # muet-ok : sans intention ecrite, le keeper ne compte pas le conteneur (sur, jamais l'inverse)
            pass


def ensure_daemon(motif: str = "") -> dict:
    """Demande le demarrage de Docker au keeper SOUVERAIN (NokidoDockerKeeper,
    service LocalSystem) : pose/rafraichit sandbox/docker.wanted -> le keeper lance
    Docker Desktop EN SESSION USER au prochain tick (il a SeTcbPrivilege/WTS ; nous
    non). On-demand, gouverne, anti-gaspillage RAM. Retour immediat (daemon up ~60-90s).
    Si deja up -> no-op cote keeper.

    29/10 (point 3 de l'homeostasie, inhibition reciproque) : la demande passe par l'ARBITRE
    (forge_pillar_arbiter.reclamer), comme forge_embed_router.declare_wanted -- un seul point de decision
    pour toutes les demandes de piliers. Arbitre indisponible = pas de blocage (meme regle)."""
    import time as _t

    if daemon_up():
        return {"ok": True, "action": "already_up"}
    try:
        from nokido_agent.app.forge_pillar_arbiter import reclamer

        verdict = reclamer("docker.wanted", motif)
        if not verdict.get("accorde", True):
            return {"ok": False, "action": "refuse_par_arbitre", "motif": verdict.get("motif") or "",
                    "substitut": verdict.get("substitut")}
    except Exception:  # noqa: BLE001 -- muet-ok : arbitre indisponible, la reclamation passe non filtree
        pass
    try:
        WANT_FLAG.parent.mkdir(parents=True, exist_ok=True)
        WANT_FLAG.write_text(str(_t.time()), encoding="utf-8")
        # Owner 27/11 (« pourquoi docker est allume ? ») : reveil de 15:01 sans reclamant (claims vide) -> auteur
        # ILLISIBLE. Chaque pose est inscrite dans l'audit EXISTANT (appelants + identite du processus).
        try:
            from nokido_agent.app.forge_docker_audit import record as _audit_docker

            _audit_docker("docker_wanted_pose", (motif or "").strip() or "ANONYME : reveil sans motif ni reclamant",
                          anonyme=not (motif or "").strip())
        except Exception:  # noqa: BLE001 - muet-ok : tracer ne doit jamais empecher de poser
            pass
        # CONSTATER l'emission. Mesure 2026-08-02 : `docker.wanted` est le seul flag
        # d'intention qui ait toujours eu un ecrivain — le registre le cite comme « le
        # seul qui marchait » — et pourtant le capteur de couplage le voyait a
        # `emetteurs_connus: 0`. Poser le drapeau et le DECLARER sont deux gestes
        # distincts : sans le second, un emetteur bien vivant reste invisible et son
        # signal passe pour mort.
        try:
            import sys as _s
            _s.path.insert(0, str(ROOT / "app"))
            from nokido_agent.app.forge_signal_coupling import emit_signal

            emit_signal(WANT_FLAG.name, emitter="forge_docker_agent.poser_intention")
        except Exception:  # noqa: BLE001 - muet-ok: declarer ne doit pas empecher de poser
            pass
        return {"ok": True, "action": "docker_wanted_posted", "flag": str(WANT_FLAG),
                "note": "keeper lance Docker en ~60-90s ; re-tester ensuite"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"ensure_daemon: {e}"}


def declarer_usage(par: str = "inconnu") -> bool:
    """Prolonge le BAIL de la prothese : quelqu'un s'en sert MAINTENANT.

    Distinct de `ensure_daemon`, qui DEMANDE UN LANCEMENT et sort en `already_up`
    SANS toucher le drapeau quand Docker tourne deja. Ce raccourci laissait le bail
    expirer PENDANT l'usage : passe TTL (900 s) + grace (900 s) sans demande, le
    keeper relachait Docker sous les pieds d'une veille en cours, puis un
    consommateur le redemandait — la dent de scie observee de longue date.

    Le meme drapeau porte donc DEUX sens : « lance-le » et « je m'en sers encore ».
    `ensure_daemon` couvre le premier, cette fonction le second (cf. la lecon
    `llama.wanted`, ou un signal a deux sens produisait les deux pannes opposees).

    N'allume JAMAIS rien : on ne declare un usage qu'apres avoir ete SERVI, donc
    le daemon est deja debout. Retour booleen, jamais d'exception : une declaration
    ratee ne doit pas casser le travail qu'elle accompagne.
    """
    import time as _t

    # UN BAIL NE SURVIT PAS A SA PROTHESE. Mesure 2026-09-05 : cette fonction a
    # prolonge `docker.wanted` a chaque test E2E servi, pendant que le moteur mourait
    # seul quelques minutes plus tard. Le drapeau restant frais, le keeper relancait
    # a chaque mort — la boucle que l'owner a vue. Chacun des deux mecanismes est
    # correct isolement ; ensemble ils s'entretiennent.
    #
    # On exige donc que la prothese soit DEBOUT au moment de prolonger. Ce n'est pas
    # une precaution theorique : declarer un usage sur un moteur mort, c'est demander
    # un LANCEMENT en croyant prolonger un bail — deux actes que tout ce module
    # s'attache a distinguer.
    if not daemon_up():
        return False
    # Point 3 de l'homeostasie (29/10 soir) : DEUXIEME ecrivain du meme levier. Il prolongeait le bail sans l'arbitre :
    # un Docker refuse par la politique mais leve par un autre restait maintenu a chaque usage. Meme point de decision
    # que ensure_daemon ; arbitre indisponible = pas de blocage.
    try:
        from nokido_agent.app.forge_pillar_arbiter import reclamer
        verdict = reclamer("docker.wanted", "usage:%s" % par) or {}
    except Exception:  # noqa: BLE001 - muet-ok : arbitre indisponible, le bail suit comme avant
        verdict = {}
    if verdict.get("accorde") is False:
        return False
    try:
        WANT_FLAG.parent.mkdir(parents=True, exist_ok=True)
        WANT_FLAG.write_text(str(_t.time()), encoding="utf-8")
    except Exception:  # noqa: BLE001 - muet-ok: le bail est un confort, pas un SPOF
        return False
    # Owner 27/11 : docker.wanted reecrit 9 s apres l'arret owner (15:06:27Z) sans aucune trace -> ce DEUXIEME
    # ecrivain s'inscrit dans l'audit comme ensure_daemon (appelants + identite du processus).
    try:
        from nokido_agent.app.forge_docker_audit import record as _audit_docker

        _audit_docker("docker_wanted_bail", "usage:%s" % par)
    except Exception:  # noqa: BLE001 - muet-ok : tracer ne doit jamais empecher le bail
        pass
    try:
        import sys as _s
        _s.path.insert(0, str(ROOT / "app"))
        from nokido_agent.app.forge_signal_coupling import emit_signal

        emit_signal(WANT_FLAG.name, emitter="forge_docker_agent.declarer_usage:%s" % par)
    except Exception:  # noqa: BLE001 - muet-ok: declarer ne doit pas empecher de poser
        pass
    return True


def release_daemon() -> dict:
    """Retire la DEMANDE Docker (supprime sandbox/docker.wanted) -> le keeper cesse
    de relancer Docker. RESPECTE un arret manuel par l'utilisateur (ne pas le forcer)."""
    try:
        if WANT_FLAG.exists():
            WANT_FLAG.unlink()
        if CRAWL4AI_FLAG.exists():
            CRAWL4AI_FLAG.unlink()
        return {"ok": True, "action": "docker_wanted_cleared"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"release_daemon: {e}"}


CRAWL4AI_FLAG = ROOT / "sandbox" / "crawl4ai.wanted"  # lu par forge_docker_keeper._demarrer_crawl4ai


def demander_crawl4ai(par: str = "inconnu", lancer: bool = True) -> bool:
    """Pose crawl4ai.wanted : le keeper `docker start` le conteneur a la demande (19/10).

    `lancer=True` = crawl4ai injoignable : on reclame aussi Docker (ensure_daemon).
    `lancer=False` = crawl4ai vient de SERVIR : on prolonge seulement son bail.
    Jamais d'exception : une demande ratee ne casse pas le crawl qu'elle accompagne.
    """
    import time as _t

    try:
        CRAWL4AI_FLAG.parent.mkdir(parents=True, exist_ok=True)
        CRAWL4AI_FLAG.write_text(str(_t.time()), encoding="utf-8")
    except Exception:  # noqa: BLE001 - muet-ok: le drapeau est un confort, pas un SPOF
        return False
    if lancer:
        # Owner 27/11 (« quand je le quitte tu le rallumes ») : ce reveil partait SANS motif -> audit ANONYME,
        # reclamant illisible. Il porte desormais son demandeur, lu dans lifecycle_actions.jsonl.
        ensure_daemon(motif="crawl4ai injoignable : %s" % par)
    try:
        from nokido_agent.app.forge_signal_coupling import emit_signal

        emit_signal(CRAWL4AI_FLAG.name, emitter="forge_docker_agent.demander_crawl4ai:%s" % par)
    except Exception:  # noqa: BLE001 - muet-ok: declarer ne doit pas empecher de poser
        pass
    return True


def relacher_crawl4ai() -> dict:
    """Supprime crawl4ai.wanted si présent (idempotent). Renvoie {ok, action}."""
    try:
        if CRAWL4AI_FLAG.exists():
            CRAWL4AI_FLAG.unlink()
        return {"ok": True, "action": "crawl4ai_wanted_cleared"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"relacher_crawl4ai: {e}"}


def daemon_up() -> bool:
    try:
        p = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"],
                           capture_output=True, text=True, errors="replace", timeout=6, env=_env_moteur())
        return p.returncode == 0 and bool(p.stdout.strip())
    except Exception:  # noqa: BLE001
        return False


# ── Reglages Docker Desktop (owner 2026-11-10 : « tous les reglages dans docker desktop via le lien mcp ») ──────
# settings-store.json vit dans le PROFIL OWNER ; ACL additive LaForgeTrusted:(M) posee par l'owner (cmd-5ae504fb4fe5),
# donc la voie est `trusted_script app/forge_docker_agent.py --desktop-...`. Profil owner derive comme
# forge_conv_indexer.OWNER_HOME (LAFORGE_OWNER_HOME, sinon deux crans au-dessus du depot) : aucun nom en dur.
# parents[1] = depot (ROOT de conv_indexer) ; ROOT.parent.parent = parents[3]. Mesure du 10/11 : parents[2] visait
# « Script python IA », d'ou un ILLISIBLE sur un chemin inexistant.
_OWNER_HOME = Path(os.environ.get("LAFORGE_OWNER_HOME") or Path(__file__).resolve().parents[3])
SETTINGS_DESKTOP = _OWNER_HOME / "AppData" / "Roaming" / "Docker" / "settings-store.json"
SAUVEGARDES_DESKTOP = Path(os.environ.get("NOKIDO_DD_SAUVEGARDES") or r"C:\tmp\nokido_dd_sauvegardes")
# Liste BLANCHE typee : seules ces cles s'ecrivent, avec ce type. Le reste se lit masque (default-deny).
DESKTOP_ECRITURE = {k: bool for k in (
    "AutoDownloadUpdates", "AutoStart", "DesktopTerminalEnabled", "DisableUpdate",
    "EnableDockerAI", "EnableInference", "EnableIntegrationWithDefaultWslDistro", "EnableLogsTab",
    "EnableWasmShims", "SilentModulesUpdate", "UseContainerdSnapshotter", "UseResourceSaver")}
# DisableHardwareAcceleration vaut « always » (chaine, lecture reelle 10/11) : lue, jamais ecrite en booleen.
DESKTOP_LECTURE = set(DESKTOP_ECRITURE) | {"DisableHardwareAcceleration", "DefaultNetworkingMode",
                                           "EngineTypeWindows", "IntegratedWslDistros",
                                           "SettingsVersion", "WslEngineEnabled", "UpdatePreviousVersion"}


def _lire_store(chemin):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8")), ""
    except (OSError, ValueError) as e:
        return None, "%s illisible (%s) : ILLISIBLE n'est pas absent" % (chemin, type(e).__name__)


def desktop_reglages_lire(chemin=None) -> dict:
    """Valeurs des cles de la liste de lecture ; les autres masquees, et les cles inconnues NOMMEES."""
    d, motif = _lire_store(chemin or SETTINGS_DESKTOP)
    if d is None:
        return {"etat": "ILLISIBLE", "motif": motif}
    return {"etat": "LU", "reglages": {k: (v if k in DESKTOP_LECTURE else "<masque>") for k, v in sorted(d.items())},
            "cles_inconnues": sorted(k for k in d if k not in DESKTOP_LECTURE)}


def desktop_reglage_ecrire(cle: str, valeur: str, chemin=None, sauvegardes=None) -> dict:
    """Ecrit UNE cle de la liste blanche, au type impose, apres sauvegarde HORS du dossier Docker. L'effet n'est
    atteint qu'au redemarrage de Desktop (REQUESTED != ACHIEVED) : c'est dit dans le verdict."""
    chemin = Path(chemin or SETTINGS_DESKTOP)
    if cle not in DESKTOP_ECRITURE:
        return {"verdict": "PARK", "motif": "cle %r hors liste blanche d'ecriture (decision owner)" % cle}
    brut = str(valeur).strip().lower()
    if DESKTOP_ECRITURE[cle] is bool:
        if brut not in ("true", "false"):
            return {"verdict": "REFUS_TYPE", "motif": "%s attend true ou false, recu %r" % (cle, valeur)}
        neuve = brut == "true"
    d, motif = _lire_store(chemin)
    if d is None:
        return {"verdict": "ILLISIBLE", "motif": motif}
    avant = d.get(cle)
    if avant is not None and type(avant) is not DESKTOP_ECRITURE[cle]:
        return {"verdict": "REFUS_TYPE", "motif": "%s vaut une valeur de type %s, pas %s : Desktop l'a change, "
                "la liste blanche est a revoir" % (cle, type(avant).__name__, DESKTOP_ECRITURE[cle].__name__)}
    if avant == neuve:
        return {"verdict": "INCHANGE", "cle": cle, "avant": avant, "apres": neuve, "redemarrage_requis": False}
    sauv = Path(sauvegardes or SAUVEGARDES_DESKTOP)
    sauv.mkdir(parents=True, exist_ok=True)
    copie = sauv / ("settings-store.%s.json" % time.strftime("%Y%m%d-%H%M%S"))
    copie.write_text(json.dumps(d, indent=2), encoding="utf-8")
    d[cle] = neuve
    chemin.write_text(json.dumps(d, indent=2), encoding="utf-8")
    _audit({"ts": time.time(), "desktop_reglage": cle, "avant": avant, "apres": neuve, "sauvegarde": str(copie)})
    return {"verdict": "ECRIT", "cle": cle, "avant": avant, "apres": neuve, "sauvegarde": str(copie),
            "redemarrage_requis": True}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--argv", help="JSON list des arguments docker (ex: '[\"ps\",\"-a\"]')")
    ap.add_argument("--argv-b64", dest="argv_b64", help="meme JSON encode base64 (shell-safe, voie hub)")
    ap.add_argument("--check", action="store_true", help="check daemon + identite")
    ap.add_argument("--ensure-daemon", dest="ensure_daemon", action="store_true",
                    help="demande au keeper de lancer Docker (pose docker.wanted)")
    ap.add_argument("--release-daemon", dest="release_daemon", action="store_true",
                    help="retire la demande Docker (respecte un arret manuel)")
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--desktop-lire", dest="desktop_lire", action="store_true",
                    help="reglages Docker Desktop (liste blanche, le reste masque)")
    ap.add_argument("--desktop-regler", dest="desktop_regler", metavar="CLE=VALEUR",
                    help="ecrit UNE cle de la liste blanche (sauvegarde avant ; redemarrage de Desktop requis)")
    ap.add_argument("--catalogue-resume", dest="catalogue_resume", metavar="REF",
                    help="inventaire compact d'un catalogue MCP (ex: mcp/docker-mcp-catalog), lecture seule")
    a = ap.parse_args()
    if a.catalogue_resume:
        r = run_docker(["mcp", "catalog", "show", a.catalogue_resume, "--pull", "missing"], timeout=a.timeout,
                       max_chars=None)
        if not r.get("ok") or r.get("rc"):
            print(json.dumps({"ok": False, "raison": r.get("reason"), "rc": r.get("rc"),
                              "extrait": (r.get("stdout") or "")[:300]}, ensure_ascii=False))
            return 1
        print(json.dumps(resumer_catalogue(r.get("stdout") or ""), ensure_ascii=False))
        return 0
    if a.desktop_lire:
        print(json.dumps(desktop_reglages_lire(), ensure_ascii=False))
        return 0
    if a.desktop_regler:
        cle, _, val = a.desktop_regler.partition("=")
        r = desktop_reglage_ecrire(cle.strip(), val)
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r["verdict"] in ("ECRIT", "INCHANGE") else 1

    if a.check:
        import getpass
        print(json.dumps({"daemon_up": daemon_up(), "user": getpass.getuser()}))
        return 0
    if a.ensure_daemon:
        print(json.dumps(ensure_daemon(), ensure_ascii=False))
        return 0
    if a.release_daemon:
        print(json.dumps(release_daemon(), ensure_ascii=False))
        return 0
    raw = a.argv
    if a.argv_b64:
        import base64
        raw = base64.b64decode(a.argv_b64).decode("utf-8")
    if not raw:
        print(json.dumps({"ok": False, "reason": "--argv ou --argv-b64 requis"}))
        return 1
    try:
        argv = json.loads(raw)
        assert isinstance(argv, list)
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"ok": False, "reason": f"argv parse: {e}"}))
        return 1
    print(json.dumps(run_docker([str(x) for x in argv], timeout=a.timeout), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
