#!/usr/bin/env python3
"""PreToolUse hook — verrouille Bash/PowerShell.

Deux couches, dans l'ordre :

LAYER 1 — DENYLIST SECRETS (inconditionnelle). Tout pattern capable d'imprimer
  un secret stocke dans le transcript est bloque, peu importe le reste. AUCUN
  passthrough ne contourne. Ferme la fuite de PAT GitHub du 2026-05-20
  (`git remote -v` -> URL remote avec token embarque).

LAYER 2 — ROUTING par segment. La commande est decoupee sur && || ; et les
  retours ligne ; CHAQUE segment doit etre un passthrough sanctionne (curl vers
  hub :8766, recovery NSSM, git/gh, ou schtasks Nokido-*). Un seul segment non
  conforme -> toute la commande est bloquee. git/gh + schtasks Nokido-* sont
  autorises en direct : le hub ne peut PAS les executer (sandbox = mauvais owner
  du repo + pas de reseau sortant + non-interactif sans acces GPU) ; les
  variantes qui fuient un secret restent bloquees inconditionnellement par
  LAYER 1.

Fail-open uniquement sur erreur de parse JSON (le harness controle le JSON).
Cable dans .claude/settings.local.json -> hooks.PreToolUse (Bash | PowerShell).
"""

import json
import re
import sys
import time
from pathlib import Path

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)  # fail-open : parse JSON casse = hoquet harness, ne pas bricker

command = (data.get("tool_input", {}) or {}).get("command", "") or ""
low = command.lower()

# GRC-004 (spec grille cognitive §4) : un `git commit` depose la session qui le lance, lue au post-commit pour la
# note locale laforge-agent. Import seulement si la commande cite commit (cout nul ailleurs) ; jamais d'effet sur
# le verdict du garde.
if "commit" in low:
    try:
        from forge_git_gate import noter_session_commit
        noter_session_commit(data)
    except Exception as _e:  # noqa: BLE001
        print("[bash_guard] session non deposee: %s" % str(_e)[:80], file=sys.stderr)

# ─────────────────────────────────────────────────────────────────────────
# LAYER 0 — DEV MODE BYPASS (TTL + audit log). Si sandbox/.bash_guard_armed
# existe et < 30 min : LAYER 1 (secrets) reste appliquee, LAYER 2 (routing)
# est sautee. Permet pytest, build, debug local quand le hub sandbox est HS.
# Armer via Write/touch ; desarmer = supprimer le fichier ou attendre TTL.
# ─────────────────────────────────────────────────────────────────────────
_ROOT = Path(__file__).resolve().parent.parent
# HORS `sandbox/` depuis le 2026-09-13. Mesure du jour : `sandbox/` porte
# `LaForgeSandboxUsers:(OI)(CI)(M)` -- le compte que ce garde CONTRAINT pouvait
# donc poser lui-meme le fichier d'armement et sauter LAYER 2, puis effacer sa
# trace dans le journal d'audit voisin. Un garde n'est un garde que si son
# interrupteur est hors de portee de ce qu'il contraint (meme forme que
# l'attestation DEV dont le dossier de jeton etait inscriptible par le client).
# `etat_protege/` est en (RX)/(R) pour les bacs a sable, (F) pour l'owner.
_ARM_FILE = _ROOT / "etat_protege" / ".bash_guard_armed"
_AUDIT_LOG = _ROOT / "etat_protege" / ".bash_guard_audit.log"
_DEV_TTL_S = 1800  # 30 min

_dev_armed = False
try:
    if _ARM_FILE.exists():
        _age = time.time() - _ARM_FILE.stat().st_mtime
        if _age < _DEV_TTL_S:
            _dev_armed = True
except OSError:
    __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/bash_guard.py', 62, exc_info=True)

# ─────────────────────────────────────────────────────────────────────────
# LAYER 1 — DENYLIST SECRETS. Scan de la commande ENTIERE. Inconditionnel.
# ─────────────────────────────────────────────────────────────────────────
SECRET_PATTERNS = [
    (
        r"\bgit\b[^\n]*\bremote\b\s+(-v\b|--verbose\b|show\b|get-url\b)",
        "git remote -v/show/get-url imprime les URL remote (PAT embarque)",
    ),
    (
        r"\bgit\b[^\n]*\bconfig\b[^\n]*(--list\b|--get-regexp\b|(?:\s|^)-l(?:\s|$))",
        "git config --list/-l/--get-regexp dumpe la config (URL avec PAT)",
    ),
    (
        r"\bgit\b[^\n]*\bconfig\b[^\n]*--get\b[^\n]*\bremote\.",
        "git config --get remote.* imprime l'URL remote (PAT)",
    ),
    # Lecture d'un fichier de VALEURS. `show` couvre `git show HEAD:.git/config`.
    # `settings.local.json` est une valeur (NR 19/11) : bloque toujours.
    (
        r"(cat|type|more|head|tail|get-content|select-string|findstr|grep|show|\bgc\b)"
        r"\s+[^\n]*(\.env(\b|$)|\.git[\\/]config|\.mcp\.json|credentials\b|"
        r"settings\.local\.json|_token|_secret|\.key\b|\.pem\b|id_rsa)",
        "lecture d'un fichier de secrets (.env / .git config / .mcp.json / cle)",
    ),
    (
        r"(^|&&|\|\||;|\||\bthen\b)\s*(env|printenv)\s*($|&&|\|\||;|\||>)",
        "dump complet de l'environnement",
    ),
    (r"(get-childitem|gci|\bls\b|\bdir\b)\s+env:", "dump complet de l'environnement (PowerShell)"),
    (
        r"(echo|write-host|write-output|printf)\b[^\n]*\$[^\s]*"
        r"(token|secret|key|passw|api[_-]?key|\bpat\b)",
        "echo d'une variable contenant un secret",
    ),
    (
        r"https?://[^\s/@]+(?::[^\s/@]*)?@",
        "URL http(s) avec credentials embarques (userinfo) - "
        "utiliser un credential helper ou une variable, jamais en clair",
    ),
    (r"\bgh\b\s+auth\s+token\b", "gh auth token imprime le token GitHub en clair"),
    (
        r"\bgh\b\s+auth\s+status\b[^\n]*--show-token\b",
        "gh auth status --show-token imprime le token GitHub",
    ),
]
# Source suivie par le depot dont le NOM contient « secret » (.py/.md/.ts sous
# scripts/, tools/, app/, tests/) : c'est du code, pas une valeur (NR 19/11).
# Ces tokens sont neutralises AVANT la regle de lecture de fichiers de secrets
# UNIQUEMENT. Les noms de valeurs (.env, .key, credentials, _token, id_rsa...)
# ne sont jamais exemptes, meme sous ces dossiers. Hors de ces dossiers : rien.
_SOURCE_SECRET_OK = re.compile(
    r"(?<![\w.\-\\/])(?:\.[\\/])?(?:scripts|tools|app|tests)[\\/](?:[\w.\-]+[\\/])*"
    r"(?![\w.\-]*(?:credentials|_token|\.key\b|\.pem\b|id_rsa|\.env|settings\.local))"
    r"[\w.\-]*secret[\w.\-]*\.(?:py|md|ts)(?![\w.\-])"
)
_LECTURE_FICHIER_SECRET = SECRET_PATTERNS[3][0]


def _source_suivie(chemin: str) -> bool:
    """True seulement si `chemin` (relatif a ce depot) est SUIVI par git. Tout echec = False (ferme par defaut).

    Revue du 19/11 : la FORME d'un chemin ne prouve pas une source. Un `tools/notes_secret.md` non suivi,
    un chemin absolu qui se termine comme une source, une remontee `..` hors du depot restent bloques.
    """
    import os
    import subprocess

    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    relatif = chemin.replace("\\", "/")
    if relatif.startswith("./"):
        relatif = relatif[2:]
    try:
        r = subprocess.run(
            ["git", "-c", "safe.directory=*", "-C", racine, "ls-files", "--error-unmatch", "--",
             ":(icase)" + relatif],
            capture_output=True,
            timeout=5,
        )
        return r.returncode == 0
    except Exception:  # noqa: BLE001 -- git absent, delai, droits : pas de preuve, donc pas d'exemption
        return False


def _neutraliser_sources_suivies(texte: str) -> str:
    """Retire du texte les seuls chemins de sources SUIVIES ; les autres restent visibles de la regle."""
    return _SOURCE_SECRET_OK.sub(lambda m: " " if _source_suivie(m.group(0)) else m.group(0), texte)


# 08/12 (NR test_bash_guard_message_commit_nr) : le TEXTE d'un message git (-m / --message) n'est pas une lecture de
# fichier ; « journalise par type seul. NR test_..._get_secret » formait `type ... _secret` et refusait un commit.
# Seuls les messages SANS substitution sont neutralises : guillemets simples (inertes), ou doubles sans `$` ni backtick.
# `-m "$(cat <valeurs>)"` reste donc vu par la regle, meme couche 2 desarmee (mode dev).
_MESSAGE_GIT_INERTE = re.compile(r"""(?<!\S)(-m|--message)(=|\s+)('[^']*'|"[^"$`]*")""")


def _neutraliser_messages_git(texte: str) -> str:
    """Remplace le contenu des messages git inertes par '' ; le reste de la commande reste visible de la regle."""
    return _MESSAGE_GIT_INERTE.sub(lambda m: m.group(1) + m.group(2) + "''", texte)

for rx, why in SECRET_PATTERNS:
    _texte = (_neutraliser_messages_git(_neutraliser_sources_suivies(low)) if rx == _LECTURE_FICHIER_SECRET
              else low)
    if re.search(rx, _texte):
        print(
            f"[bash_guard] BLOCKED - fuite de secret.\n"
            f"  Raison : {why}\n"
            # La commande n'est PAS reaffichee : elle porte le secret que ce blocage protege, et stderr
            # remonte au transcript de l'agent (CodeQL py/clear-text-logging, NR test_bash_guard_blocage_secret_sans_echo).
            f"  Cmd : (masquee, {len(command)} car.)\n"
            f"  Regle absolue : aucun passthrough ne contourne cette couche.",
            file=sys.stderr,
        )
        sys.exit(2)

# ─────────────────────────────────────────────────────────────────────────
# LAYER 1.2 — DENYLIST BIOS/UEFI (inconditionnelle, meme en dev_armed).
# Consigne owner (CLAUDE.md 6.ter n°1) : aucun acces aux fonctions du BIOS
# depuis Windows (sans exception, meme en lecture seule).
# ─────────────────────────────────────────────────────────────────────────
BIOS_PATTERNS = [
    (r"\bwmic\s+bios\b", "wmic bios (acces BIOS/UEFI interdit)"),
    (
        r"\b(?:get-wmiobject|gwmi|get-ciminstance|gcim)\b[^\n]*\bwin32_bios\b",
        "WMI/CIM Win32_BIOS (acces BIOS/UEFI interdit)",
    ),
    (r"\bbcdedit\b[^\n]*\{fwbootmgr\}", "bcdedit {fwbootmgr} (acces firmware interdit)"),
    (r"\bshutdown\b[^\n]*(?:\s|^)/fw\b", "shutdown /fw (reboot vers firmware interdit)"),
    (
        r"\b(?:afuwin(?:x64)?|ez\s*flash|asus\s*update)\b",
        "outil flash BIOS ASUS (AFUWIN / EZ Flash / ASUS Update interdit)",
    ),
    (r"\bmountvol\b[^\n]*(?:\s|^)/s\b", "mountvol /s (montage partition EFI interdit)"),
    (r"\bset-firmware[a-z0-9_-]*\b", "Set-Firmware* (modification firmware interdite)"),
    (
        r"\b(?:set|get)firmwareenvironmentvariable(?:ex)?[aw]?\b",
        "API variables UEFI (*FirmwareEnvironmentVariable) interdite",
    ),
]


def check_bios_access(cmd: str) -> str | None:
    """Retourne un message de refus si `cmd` vise le BIOS/UEFI, sinon None."""
    cmd_low = (cmd or "").lower()
    for rx, why in BIOS_PATTERNS:
        if re.search(rx, cmd_low):
            return (
                f"[bash_guard] BLOCKED - acces BIOS/UEFI interdit.\n"
                f"  Consigne owner (CLAUDE.md 6.ter n°1) : aucun acces aux fonctions du BIOS depuis Windows.\n"
                f"  Raison : {why}\n"
                f"  Cmd : {cmd[:200]}"
            )
    return None


_bios_refus = check_bios_access(command)
if _bios_refus:
    print(_bios_refus, file=sys.stderr)
    sys.exit(2)

# ─────────────────────────────────────────────────────────────────────────
# LAYER 1.5 — MONITOR. L'outil `Monitor` execute du shell NATIF et reveille la
# boucle du client ; tant qu'aucun matcher ne le nommait, il echappait a toute
# cette politique. Passe-droit releve et ferme le 2026-09-13 sur directive
# owner (« plus de passe-droit sur la politique mise en place »).
#
# UNE seule forme est acceptee : le CLI de surveillance git-tracke, en lecture
# seule, dont le comportement est revu -- meme principe que `trusted_script`
# (« execute = exactement le code revu »). Pas de chainage, pas de substitution,
# pas de shell libre.
#
# Le bypass dev NE s'applique PAS ici, volontairement : il existe pour debloquer
# un shell local quand le hub est HS, pas pour rouvrir un canal d'execution non
# gouverne. Il est donc teste APRES ce bloc.
# ─────────────────────────────────────────────────────────────────────────
_MONITOR_OK = re.compile(
    r"^\s*\"?[^\"\n]*python[^\"\n]*\"?\s+"
    r"\"?[^\"\n]*forge_job_watch_cli\.py\"?\s+"
    # `--task` ajoute le 2026-09-22 : une TACHE M2M doit pouvoir reveiller la
    # boucle comme un job. Sans cet elargissement, `surveiller_tache` existait
    # et restait hors de portee de `Monitor` -- une capacite morte.
    # La forme reste CLOSE : un identifiant, jamais un chemin, et toujours le
    # meme script git-tracke en lecture seule.
    # `--pair [CLIENT]` ajoute le 2026-10-01 (owner : « lance un monitor en fonction du LLM qui le
    # lance ») : le rendu d'un pair cloud doit reveiller la boucle comme un job ou une tache. Le
    # client est un identifiant qui COMMENCE par un alphanumerique -- il ne peut donc pas avaler une
    # option (`--max-s`) ni porter un chemin ; meme script, toujours en lecture seule.
    # `--delegations [--de AGENT]` ajoute le 2026-10-22 (owner, choix multiple) : suivre TOUTES les delegations par un
    # seul Monitor ; l'agent est un identifiant, jamais un chemin ; meme script, lecture seule (tasks.db en mode=ro).
    # `--hub-restart` ajoute le 2026-11-09 (owner : « tu es cense recuperer automatiquement apres les ordres de
    # reboot hub ») : option SANS argument, meme script, lecture seule (pid :8766 + /health).
    # « : » admis le 2026-11-10 : `task assign` derive l'id de l'intent (`..._ci_local_:_arreter_..`) ;
    # sans lui le suivi gratuit d'une delegation etait refuse. « . » idem (intent « faux.py »). Toujours ni
    # `/`, `\` ni espace : sans separateur, un point ne designe aucun chemin.
    r"(?:--(?:job|task)\s+[A-Za-z0-9_:.]+|--pair(?:\s+[A-Za-z0-9][A-Za-z0-9-]*)?"
    # `--veille wj_..[,wj_..]` ajoute le 2026-11-16 (owner : « corrige ») : suivre les chaines de veille
    # approfondie ; identifiants `wj_` hexadecimaux seulement, jamais un chemin ; meme script, lecture seule.
    # `--listen` ajoute le 2026-12-08 (owner) : PUSH par subscriptions/listen, option SANS argument des seules
    # delegations, meme script, lecture seule.
    r"|--delegations(?:\s+--de\s+[A-Za-z0-9_]+)?(?:\s+--listen)?|--hub-restart"
    # `--ordre ordre-<hex>` ajoute le 2026-12-13 (owner : « tu devrais le monitorer a chaque fois ») : suivre une
    # decision deposee au tray ; identifiant hexadecimal strict, jamais un chemin ; meme script, lecture seule du
    # journal logs/ordres_bureau.jsonl. `cmd-<hex>` ajoute le 2026-12-17 : COMMANDE deposee au tray (journal des
    # commandes de forge_ordres_bureau), meme forme stricte, meme lecture seule.
    r"|--veille\s+wj_[0-9a-f]+(?:,wj_[0-9a-f]+)*|--ordre\s+(?:ordre|cmd)-[0-9a-f]{6,32})"
    r"(?:\s+--(?:barriere|flux))?"
    r"(?:\s+--[a-z-]+\s+\d+)*\s*$"
)

if (data.get("tool_name") or "").strip() == "Monitor":
    if re.search(r"\$\(|`", command) or not _MONITOR_OK.match(command):
        print(
            "[bash_guard] BLOCKED - Monitor hors politique.\n"
            "  Monitor execute du shell natif : une seule forme est sanctionnee,\n"
            "  le CLI de surveillance git-tracke (lecture seule).\n"
            '  Forme : "<LAFORGE_PYTHON>" "<repo>/tools/forge_job_watch_cli.py" '
            "--job <job_id> | --task <task_id> | --pair [client] | --delegations [--de AGENT] [--listen] | --hub-restart "
            "| --veille wj_a[,wj_b] | --ordre ordre-<hex>|cmd-<hex> "
            "[--barriere | --flux] [--gel-s N] [--max-s N] [--intervalle N]\n"
            f"  Cmd : {command[:200]}",
            file=sys.stderr,
        )
        sys.exit(2)
    sys.exit(0)

# 25/11 nuit (owner : « j'autorise le passthrough etroit » ; NR test_bash_guard_monitor_nom_outil_nr) : le CLI en
# service presente l'outil Monitor aux hooks avec tool_name='Bash' (mesure : refus « Outil : 'Bash' »), si bien que
# le bloc ci-dessus ne se declenchait plus. La forme CLOSE deja sanctionnee passe donc quel que soit le nom d'outil :
# meme regex, meme refus de substitution ; aucun chainage possible (regex ancree ^...$).
if not re.search(r"\$\(|`", command) and _MONITOR_OK.match(command):
    sys.exit(0)

# Si dev-mode arme : Layer 1 (secrets) a passe, on saute Layer 2 (routing).
if _dev_armed:
    try:
        _AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        with _AUDIT_LOG.open("a", encoding="utf-8") as _f:
            _f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} BYPASS {command[:300]}\n")
    except OSError:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/bash_guard.py', 170, exc_info=True)
    sys.exit(0)

# ─────────────────────────────────────────────────────────────────────────
# LAYER 2 — ROUTING. Chaque segment doit etre un passthrough sanctionne.
# ─────────────────────────────────────────────────────────────────────────
ALLOWED_RECOVERY = (
    "nssm restart nokidomcp",
    "nssm restart laforge-master",
    "nssm restart nokido",
)


# Substitution de COMMANDE : `$(...)` et backticks. Volontairement PAS `${...}`,
# qui est de l'expansion de variable et n'execute rien -- un garde qui crie a
# faux se fait desarmer.
_SUBSTITUTION_CMD = re.compile(r"\$\(|`")


# 5/11 (owner) : `git show > fichier` lisait le depot hors budget de recon. `git diff > patch` reste la voie d'integration.
_GIT_LECTURE_VERS_FICHIER = re.compile(
    r"(?:^|\s)(?:(?:show|grep|blame|cat-file)(?:\s.*)?|log\s(?:.*\s)?(?:-p|--patch)(?:\s.*)?)\s*(?<![0-9&])>(?!&)")


# ─────────────────────────────────────────────────────────────────────────
# GIT / GITHUB CENTRALISES (owner 6/11 : « tout ce qui touche a git et github
# centralise par nokido »). Source unique : app/forge_git_shell_guard.py
# ─────────────────────────────────────────────────────────────────────────
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

try:
    try:
        from app.forge_git_shell_guard import (
            refus_git_gh,
            _refus_git,
            _refus_gh,
            split_segments,
            _REFUS_PUSH,
            _REFUS_HOOKS,
            _REFUS_GH,
            _GH_GROUPES_LECTURE,
            _GH_VERBES_LECTURE,
            _GIT_OPTS_A_VALEUR,
            _GIT_CONFIG_SENSIBLE,
        )
    except ImportError:
        from nokido_agent.app.forge_git_shell_guard import (
            refus_git_gh,
            _refus_git,
            _refus_gh,
            split_segments,
            _REFUS_PUSH,
            _REFUS_HOOKS,
            _REFUS_GH,
            _GH_GROUPES_LECTURE,
            _GH_VERBES_LECTURE,
            _GIT_OPTS_A_VALEUR,
            _GIT_CONFIG_SENSIBLE,
        )
except Exception:
    # Fail-closed : refus de tout segment git/gh si l'import est impossible
    refus_git_gh = lambda seg: "garde git/gh indisponible (import forge_git_shell_guard echoue) : refuse (fail-closed)" if re.search(r"\b(git|gh)\b", seg, re.I) else None
    split_segments = lambda cmd: re.split(r"&&|\|\||;|\n", cmd)


def segment_ok(seg: str) -> bool:
    """Un segment shell est-il un passthrough autorise ?"""
    s = seg.strip()
    if not s:
        return True  # segment vide (chaînage) -> neutre
    sl = s.lower()
    # Hub : curl vers :8766 uniquement (plus de substring n'importe ou)
    if sl.startswith("curl") and ("127.0.0.1:8766" in sl or "localhost:8766" in sl):
        # SEUL passthrough ou la substitution reste admise : RULES_SHARED
        # prescrit `-H "Authorization: Bearer $(sed -n ... <cfg>)"` precisement
        # pour ne JAMAIS faire transiter le jeton en clair. L'interdire ici
        # pousserait a l'afficher : le remede serait pire que le mal.
        return True
    # LECON codex (depot ingere le 2026-08-30, prompts/templates/permissions/) :
    # une regle d'auto-approbation n'est PAS evaluee quand la commande porte une
    # substitution ou un wildcard, "to limit the scope of what an approved rule
    # allows". Le routage ci-dessous souffrait du meme trou : il concluait "ce
    # segment commence par git, donc il est sanctionne" sans jamais regarder le
    # reste, si bien que `git log --format=$(<commande arbitraire>)` passait --
    # et la substitution s'execute AVANT git. L'approbation portait sur le nom
    # du binaire, pas sur ce qui allait reellement tourner.
    # La substitution ne rend pas le segment interdit : elle lui retire le
    # BENEFICE de l'approbation automatique. Ecrire la commande en clair, ou
    # passer par le hub.
    if _SUBSTITUTION_CMD.search(s):
        return False
    # Dead-man's switch : recovery hub down via NSSM (admin, pas d'alternative)
    if any(sl.startswith(p) for p in ALLOWED_RECOVERY):
        return True
    # git / gh : le hub ne peut PAS les executer (sandbox = mauvais owner du
    # repo + pas de reseau sortant). LAYER 1 bloque deja les variantes qui
    # fuient un secret (remote -v, config --list/--get remote.*, gh auth token).
    if sl == "git" or sl.startswith("git ") or sl.startswith("git\t"):
        return not _GIT_LECTURE_VERS_FICHIER.search(re.sub(r'"[^"]*"|\'[^\']*\'', "''", sl))
    if sl == "gh" or sl.startswith("gh ") or sl.startswith("gh\t"):
        return True
    # echo : marqueur de sortie inoffensif. Rend lisible le chainage
    # `git ... && echo "---" && git ...`. LAYER 1 bloque deja `echo $TOKEN` ;
    # un echo simple n'execute aucune action a router vers le hub.
    if sl == "echo" or sl.startswith("echo ") or sl.startswith("echo\t"):
        return True
    # Windows Scheduled Tasks — UNIQUEMENT les taches nommees "Nokido-*".
    #   /run /query /end : declenchent/inspectent une tache pre-existante dont
    #     la commande est FIGEE a sa creation -> sur (cf. nssm restart Nokido*).
    #   /create : permis SEULEMENT via /xml pointant DANS le repo Nokido
    #     (XML versionne = revu en commit) ; jamais de /tr inline. Un attaquant
    #     ne peut donc declarer un executeur qu'avec du code deja commite (=
    #     deja sous controle user) -> aucune escalade.
    # SSH freebox@localhost — debug cert AdGuard VM DNS 2026-05-23
    if re.match(r"^ssh\s+(-[a-zA-Z]+\s+\S+\s+)*freebox@192\.168\.1\.166", sl):
        return True
    if sl.startswith("schtasks "):
        if not re.search(r'/tn\s+"?nokido-', sl):
            return False
        if "/create" in sl:
            # La CONTRAINTE ne bouge pas : XML dans le depot (versionne = revu au
            # commit), jamais de /tr inline -- c'est ce qui interdit de declarer un
            # executeur arbitraire. Seul le NOM du dossier est elargi : le
            # renommage LaForge -> Nokido a fige ce motif sur `\nokido\`, dossier
            # qui N'EXISTE PAS (mesure 2026-07-26 : la racine contient `LaForge`).
            # Le garde etait juste, sa cible fausse -- donc la seule route de
            # creation autorisee etait inatteignable, ce qui se lit a tort comme
            # « creer une tache est interdit ». Les deux noms sont acceptes pour
            # que la regle survive au renommage au lieu d'etre re-cassee par lui.
            return ("/tr" not in sl) and bool(
                re.search(r'/xml\s+"?%NOKIDO_WORKSPACE%\\(laforge|nokido)\\', sl)
            )
        return bool(re.search(r"/(run|query|end)\b", sl))
    return False


segments = split_segments(command)
for _seg in segments:
    _motif = refus_git_gh(_seg)
    if _motif:
        print(f"[bash_guard] BLOCKED - {_motif}\n  Cmd : {_seg.strip()[:200]}", file=sys.stderr)
        sys.exit(2)
if all(segment_ok(seg) for seg in segments):
    sys.exit(0)

# Le message DERIVE de ALLOWED_RECOVERY, il ne le paraphrase pas.
# Mesure 2026-08-16 (hub mort 18 min) : ce texte annoncait « nssm restart
# Nokido* » alors qu'AUCUN service ne porte ce nom -- le seul service Running
# est `LaForge-Master`, et `nssm restart laforge-master` etait DEJA autorise
# juste au-dessus. L'agent a essaye NokidoMCP/NokidoHub/Nokido, s'est fait
# refuser par le SCM, a conclu « aucune relance possible cote agent » et a rendu
# la main : 18 minutes de hub mort pour une commande qui passait.
# Un garde qui decrit ses regles de memoire finit par mentir sur ce qu'il permet.
_PASSTHROUGHS = ["curl vers :8766", "git (sans push)", "gh (lecture)", "schtasks /tn Nokido-*"] + list(ALLOWED_RECOVERY)
print(
    "[bash_guard] BLOCKED - execution directe interdite.\n"
    # 25/11 nuit : le tool_name RECU est affiche. Mesure : la forme Monitor sanctionnee passe avec
    # tool_name="Monitor" (rejeu job_48df33d6abd8) mais le CLI en service la refusait -> il envoie un AUTRE nom ;
    # sans l'afficher, le bloc Monitor ne pouvait pas etre recale sur le nom reel. Affichage seul, aucune regle changee.
    f"  Outil : {str(data.get('tool_name'))[:60]!r}\n"
    f"  Cmd : {command[:300]}\n"
    "  Regle : toute execution passe par le hub :8766 "
    "(outil MCP `run` du hub, action=shell/python).\n"
    "  Passthroughs (chaque segment doit en etre un) : " + " | ".join(_PASSTHROUGHS) + ".",
    file=sys.stderr,
)
sys.exit(2)
