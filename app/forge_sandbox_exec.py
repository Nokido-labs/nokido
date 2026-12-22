"""forge_sandbox_exec.py -- execute a command as a low-privilege sandbox user.

The hub runs as SYSTEM, so `run`/`orchestrate` would otherwise execute
agent-generated code with SYSTEM rights. This module spawns that code under
a standard, non-admin sandbox account instead:

  LaForgeSbxOffline  -- loopback-only (outbound blocked by firewall)
  LaForgeSbxOnline   -- internet allowed

Provision the accounts with tools/forge_sandbox_setup.py first.
See docs/sandbox_user_plan.md.

The hub (SYSTEM) holds SeTcbPrivilege, so LogonUser + CreateProcessAsUser
let it spawn a child under the sandbox token without lowering its own
privilege. stdout/stderr are captured via inheritable file handles (no
pipe-handle juggling, no cmd.exe quote hell).
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Mapping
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
WORKSPACE = ROOT / "sandbox" / "workspace"


def chemin_tmp_sandbox() -> str:
    """Chemin TEMP/TMP donne aux processus enfants — POINT UNIQUE de decision.

    POURQUOI UNE FONCTION pour une expression d'une ligne. Ce chemin etait
    calcule EN DUR sur DEUX sites (les deux poseurs d'environnement, plus bas).
    La regle du corps l'interdit : un etat partage par N chemins bascule par un
    INTERRUPTEUR lu a chaque appel, jamais site par site — sinon un site bascule
    seul et le systeme ecrit d'un cote pendant qu'il lit de l'autre. Meme patron
    que `forge_db_path.m2m_path()` + `sandbox/m2m.switch` (2026-09-06).

    LE DEFAUT NE CHANGE PAS : `<depot>/sandbox/workspace/tmp`, exactement comme
    avant. C'est un correctif de FORME, livrable sans fenetre de risque.

    ⚠️ AVANT DE POINTER AILLEURS (owner 2026-09-08, « les tmp devraient etre sur
    D:\\Temp ») — deux mesures a connaitre, sinon on casse :
      1. `forge_workspace_guard` compare des chemins RELATIFS A ROOT : un tmp
         HORS du depot est refuse (« ecriture hors zone agent ») pour tout
         `action=python`. Le code porte deja la cicatrice de ce piege ailleurs :
         « C:/tmp bloque par WORKSPACE_GUARD process-wide ». Deplacer suppose donc
         d'elargir la zone du garde — ce qui l'affaiblit, et se decide.
      2. D: avait 64,0 Go libres contre 140,6 Go pour C: le 2026-09-08 : deplacer
         chargerait le disque le MOINS libre, pour 0,55 Go de tmp mesures.

    Verrouille par tests/nr/test_tmp_point_unique_nr.py.
    """
    force = (os.environ.get("LAFORGE_SANDBOX_TMP") or "").strip()
    return force or str(WORKSPACE / "tmp")


def dossier_travail_execution(prefixe: str = "exec") -> Path:
    """Cree et retourne un sous-dossier unique sous `chemin_tmp_sandbox()`.

    Derive toujours du point unique `chemin_tmp_sandbox()` (interrupteur
    `LAFORGE_SANDBOX_TMP` lu a chaque appel).
    """
    racine = Path(chemin_tmp_sandbox())
    racine.mkdir(parents=True, exist_ok=True)
    dossier = racine / f"{prefixe}_{uuid.uuid4().hex[:8]}"
    dossier.mkdir(parents=True, exist_ok=True)
    return dossier
CREDS_FILE = ROOT / "sandbox" / ".sandbox_creds"


def _depot_principal(racine: Path) -> "Path | None":
    """Racine du depot PRINCIPAL quand `racine` est un worktree git (fichier `.git` = « gitdir: <principal>/.git/
    worktrees/<nom> ») ; None sinon ou si illisible. Lecture du fichier seule, aucun appel git."""
    marque = racine / ".git"
    try:
        if not marque.is_file():
            return None
        texte = marque.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None
    if not texte.startswith("gitdir:"):
        return None
    gitdir = Path(texte[len("gitdir:"):].strip())
    if gitdir.parent.name != "worktrees" or gitdir.parent.parent.name != ".git":
        return None
    return gitdir.parent.parent.parent


def _fichier_creds() -> Path:
    """Fichier d'identifiants du bac a LIRE. Repro CI 13/12 (job_bd51ffa04626) : dans le worktree de preuve,
    `<worktree>/sandbox/.sandbox_creds` (non versionne) n'existe pas -> bac « indisponible » alors que le meme test
    passe dans l'arbre principal sous le meme compte. Ordre : `LAFORGE_SANDBOX_CREDS` si pose ; CREDS_FILE s'il
    existe ou s'il a ete FORCE (test, setup : jamais remplace) ; sinon celui du depot principal du worktree ;
    sinon CREDS_FILE, que l'erreur nommera. NR : tests/nr/test_sandbox_creds_worktree_nr.py."""
    explicite = (os.environ.get("LAFORGE_SANDBOX_CREDS") or "").strip()
    if explicite:
        return Path(explicite)
    defaut = ROOT / "sandbox" / ".sandbox_creds"
    if CREDS_FILE.exists() or Path(CREDS_FILE) != defaut:
        return Path(CREDS_FILE)
    principal = _depot_principal(ROOT)
    if principal is not None and (principal / "sandbox" / ".sandbox_creds").exists():
        return principal / "sandbox" / ".sandbox_creds"
    return Path(CREDS_FILE)

USER_ONLINE = "LaForgeSbxOnline"
USER_OFFLINE = "LaForgeSbxOffline"
#: Compte du CODE NON FIABLE (`run python` hors ligne) : hors ligne et SANS secrets (DENY sur le coffre machine,
#: tools/forge_sandbox_setup.py). Mesure 12/12 (audit externe R5) : sous USER_OFFLINE, le code execute lisait les
#: jetons d'agents du coffre machine (DPAPI LocalMachine + ACL de lecture heritee).
USER_EXEC = "LaForgeSbxExec"
_R5_SIGNALE = False


class CompteExecIndisponible(RuntimeError):
    """SEC-COF-017 : le compte du code non fiable (USER_EXEC) est absent ou ses identifiants illisibles ; le code
    est REFUSE plutot que lance sous USER_OFFLINE, qui LIT le coffre (data/machine_vault.dat, mesure 17/12)."""


def compte_code_non_fiable(online: bool, creds=None) -> str:
    """Compte sous lequel executer du code NON FIABLE.

    Hors ligne : USER_EXEC, et lui seul. 17/12 (SEC-COF-017) : le repli SIGNALE sur USER_OFFLINE est RETIRE --
    ce compte porte une ACE de lecture sur le coffre machine ; y lancer du code non fiable ouvrait le coffre.
    Absent ou illisible -> CompteExecIndisponible (motif exact : illisible != absent). En ligne : USER_ONLINE
    (absent de l'ACL du coffre, mesure 12/12)."""
    global _R5_SIGNALE
    if online:
        return USER_ONLINE
    illisible = None
    try:
        connus = creds if creds is not None else _load_creds()
    except Exception as exc:  # noqa: BLE001 -- creds illisibles : meme repli, mais DIT illisible (UNKNOWN != NO)
        connus, illisible = {}, exc
    if USER_EXEC in connus:
        return USER_EXEC
    if illisible is not None:
        # 12/12 : console owner NON elevee -> .sandbox_creds (SYSTEM+Admins) illisible, et le message disait
        # « non provisionne » d'un compte que le hub utilisait. Illisible n'est pas absent.
        motif = ("R5_COMPTE_EXEC_ILLISIBLE : identifiants du bac illisibles depuis ce processus (%s) -- presence de "
                 "%s INCONNUE ; code non fiable REFUSE (pas de repli sur %s, qui lit le coffre)"
                 % (type(illisible).__name__, USER_EXEC, USER_OFFLINE))
    else:
        motif = ("R5_COMPTE_EXEC_ABSENT : %s non provisionne ; code non fiable REFUSE (pas de repli sur %s, qui lit "
                 "le coffre) -- geste owner : tools/forge_sandbox_setup.py en console admin" % (USER_EXEC, USER_OFFLINE))
    if not _R5_SIGNALE:
        _R5_SIGNALE = True
        __import__("logging").getLogger(__name__).warning(motif)
    raise CompteExecIndisponible(motif)


_RACINE_DEPOT = Path(__file__).resolve().parents[1]
#: EXG-C16 G4 : interrupteur GLOBAL lu a chaque appel. Dans config/, ou le bac n'a que RX : du code non fiable ne
#: peut ni l'eteindre ni l'allumer. Present = tout code lance sous LaForgeSbxExec passe par le lanceur de conteneur.
INTERRUPTEUR_CONTENEUR = _RACINE_DEPOT / "config" / "bac_conteneur.on"
LANCEUR_CONTENEUR = _RACINE_DEPOT / "tools" / "forge_lanceur_conteneur.py"
#: Dossier de travail du conteneur (G3 : (M) pour le SID du conteneur, pose par forge_sandbox_setup --conteneur).
DOSSIER_CONTENEUR = _RACINE_DEPOT / "sandbox" / "conteneur"


def conteneur_actif() -> bool:
    return INTERRUPTEUR_CONTENEUR.is_file()


def dossier_scripts_bac() -> Path:
    """Ou ecrire un script destine au code non fiable. Conteneur actif : DOSSIER_CONTENEUR, seul dossier que le SID du
    conteneur lit et ecrit (G3) -- un script dans WORKSPACE lui est illisible (run python muet, 12/12). Sinon
    WORKSPACE, comme avant."""
    dossier = DOSSIER_CONTENEUR if conteneur_actif() else WORKSPACE
    dossier.mkdir(parents=True, exist_ok=True)
    return dossier


def commande_en_conteneur(command: str, timeout: int, python: str | None = None) -> str:
    """Enveloppe `command` dans le lanceur de confiance (EXG-C16 G2). Le lanceur s'arrete 2 s avant l'expiration du
    spawn pour rendre lui-meme CONTENEUR_EXPIRE (arbre tue par son job object)."""
    import base64 as _b64
    import sys as _sys

    charge = _b64.b64encode(command.encode("utf-8")).decode("ascii")
    return (f'"{python or _sys.executable}" -I "{LANCEUR_CONTENEUR}" "{DOSSIER_CONTENEUR}" {charge} '
            f'{max(1, int(timeout) - 2)}')
USER_TRUSTED = "LaForgeTrusted"  # dedicated account for git-tracked scripts

_CREATE_NO_WINDOW = 0x08000000
_CREATE_UNICODE_ENVIRONMENT = 0x00000400

# Phase 23A (2026-05-24) hardening : critique Plan-securite a montre que
# le cache global indefini est un ticking bomb (memory dump hub = leak total
# creds DPAPI dechiffrees). Nouveau : TTL court + purge_creds_cache() apres
# chaque LogonUser. La penalite perf est ~10ms par spawn (DPAPI decrypt) vs
# leak permanent en RAM hub privilege.
import time as _time_purge

_creds_cache: dict | None = None
_creds_cache_ts: float = 0.0
_CREDS_CACHE_TTL_S: float = 30.0  # auto-expire si cache pas purge explicitement


class SandboxError(RuntimeError):
    """Raised when the sandbox cannot be used (missing creds, logon fail)."""


class EnvironManquantError(SandboxError):
    """Raised when spawn_as_sandbox_jobbed is called without an explicit environ."""


def _load_creds() -> dict:
    """Decrypt sandbox/.sandbox_creds (DPAPI, LocalMachine scope).
    Cache TTL 30s — purge auto + manuelle via purge_creds_cache()."""
    global _creds_cache, _creds_cache_ts
    if _creds_cache is not None and (_time_purge.time() - _creds_cache_ts) < _CREDS_CACHE_TTL_S:
        return _creds_cache
    fichier = _fichier_creds()
    if not fichier.exists():
        raise SandboxError(f"{fichier} missing -- run tools/forge_sandbox_setup.py")
    import win32crypt

    blob = fichier.read_bytes()
    _desc, plain = win32crypt.CryptUnprotectData(blob, None, None, None, 0)
    creds: dict = {}
    for line in plain.decode("utf-8").splitlines():
        if "=" in line:
            user, pwd = line.split("=", 1)
            creds[user.strip()] = pwd.strip()
    _creds_cache = creds
    _creds_cache_ts = _time_purge.time()
    return creds


def purge_creds_cache() -> None:
    """Best-effort zeroize + clear. A appeler APRES chaque LogonUser.
    Pas mlock vrai (Windows n'a pas mlock natif Python), mais limite la
    fenetre d'exfiltration via memory dump."""
    global _creds_cache, _creds_cache_ts
    if _creds_cache is not None:
        for k in list(_creds_cache.keys()):
            try:
                _creds_cache[k] = "\x00" * len(_creds_cache[k])
            except Exception:  # muet-ok : purge best-effort, la valeur est deja hors d'usage
                pass
            try:
                del _creds_cache[k]
            except Exception:  # muet-ok : la cle a pu disparaitre entre-temps
                pass
        _creds_cache = None
    _creds_cache_ts = 0.0


# Pilote WASM S19 (owner 29/10) : CPython WASI 3.14.7 sous wasmtime CLI, prouve par 7 sondes (fichiers hors montage
# invisibles, pas de reseau, memoire et duree plafonnees). Un second mode d'isolation, a cote des comptes du bac.
WASMTIME = os.environ.get("NOKIDO_WASMTIME", r"C:\Program Files\Wasmtime\bin\wasmtime.EXE")
WASM_CPYTHON = Path(__file__).resolve().parent.parent / "sandbox" / "wasm" / "cpython-3.14.7"


def wasm_pret() -> bool:
    """wasmtime ET python.wasm ET sa bibliotheque presents (sinon : WASM indisponible, jamais suppose)."""
    return (Path(WASMTIME).is_file() and (WASM_CPYTHON / "python.wasm").is_file()
            and (WASM_CPYTHON / "lib").is_dir())


def argv_wasm(dossier, code: str | None = None, delai_s: int = 20, memoire_octets: int = 256 * 2 ** 20,
              script: str | None = None) -> list:
    """Ligne de commande CPython WASI (seule source : executer_wasm ET l'oracle G6 en conteneur). Montages : /lib en
    lecture et `dossier` en /outil, rien d'autre ; cache=n (aucune ecriture), memoire et duree plafonnees.
    `script` = nom d'un fichier de `dossier` (execute /outil/<script>), sinon `code` passe par -c."""
    argv = [WASMTIME, "run", "-C", "cache=n", "-W", "max-memory-size=%d" % int(memoire_octets),
            "-W", "timeout=%ds" % int(delai_s), "--dir", "%s::/lib" % (WASM_CPYTHON / "lib"),
            "--dir", "%s::/outil" % dossier, "--env", "PYTHONHOME=/", "--env", "PYTHONPATH=/lib/python3.14",
            str(WASM_CPYTHON / "python.wasm")]
    return argv + (["/outil/" + script] if script else ["-c", code or ""])


_IMPORT_FORGE_G6 = None
TAILLE_MAX_EXTRAIT_WASM = 64_000  # l'extrait part en FICHIER (/outil), pas en ligne de commande


def oracle_en_wasm(code: str, user: str) -> bool:
    """EXG-C16 G6 : l'extrait part dans CPython WASI DANS le conteneur si le conteneur est actif pour le compte Exec,
    qu'il n'importe aucun `forge_*` (WASI ne voit pas le depot) et que WASM est present. Sinon : Python natif dans le
    conteneur (toujours confine)."""
    global _IMPORT_FORGE_G6
    if _IMPORT_FORGE_G6 is None:
        import re as _re

        _IMPORT_FORGE_G6 = _re.compile(r"\bforge_\w+")
    return (user == USER_EXEC and conteneur_actif() and not _IMPORT_FORGE_G6.search(code)
            and len(code) <= TAILLE_MAX_EXTRAIT_WASM and wasm_pret())


def executer_wasm(dossier, code: str, delai_s: int = 20, memoire_octets: int = 256 * 2 ** 20):
    """Execute `code` dans CPython WASI : seuls la bibliotheque (/lib) et `dossier` (/outil) sont montes, aucun reseau,
    memoire et duree plafonnees. Rend (rc, stdout, stderr). Leve SandboxError si WASM est indisponible."""
    import subprocess
    if not wasm_pret():
        raise SandboxError("WASM indisponible : wasmtime ou python.wasm absent")
    argv = argv_wasm(dossier, code=code, delai_s=delai_s, memoire_octets=memoire_octets)
    p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=int(delai_s) + 15)
    return p.returncode, p.stdout, p.stderr


def sandbox_ready() -> tuple[bool, str]:
    """Cheap preflight: creds present and decryptable."""
    try:
        creds = _load_creds()
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
    missing = [u for u in (USER_ONLINE, USER_OFFLINE) if u not in creds]
    if missing:
        return False, f"no creds for {missing}"
    return True, "ok"


# ---- Sondes de diagnostic : exemption BORNEE du gate P1 (owner 2026-07-25) ----
# Binaires read-only dont le cout RAM/disque est negligeable. La decision se prend
# ICI, cote hub : un client ne se declare JAMAIS exempt lui-meme (l'alignement
# emane de LaForge). Fail-safe : au moindre doute -> pas d'exemption, le garde
# s'applique.
_PROBE_BINARIES = frozenset({
    "tasklist", "netstat", "ipconfig", "whoami", "hostname", "ver", "dir",
    "type", "findstr", "where", "tree", "sc", "nssm", "wsl", "docker", "git",
})
# Binaires dont SEULES certaines sous-commandes sont des sondes (`docker run` et
# `git clone` sont tout sauf legers). `git remote` est exclu : il imprime les URL
# avec le PAT (meme raison que le guard cote client).
_PROBE_SUBCMD = {
    "sc": {"query", "qc"},
    "nssm": {"status", "get"},
    "wsl": {"-l", "--list", "--status", "-v"},
    "docker": {"ps", "logs", "inspect", "version", "info", "images", "port", "top", "stats"},
    "git": {"status", "log", "diff", "rev-parse", "ls-files", "branch", "count-objects"},
}
# GESTES DE MENAGE (P1 owner 2026-07-27) : le garde jugeait toujours par la PRESSION
# et jamais par le POIDS. Mesure : cinq refus consecutifs sur 30 min pour un simple
# `del` de fichier — cout RAM nul, ~10 ms. Pire, ces gestes LIBERENT (disque, verrous,
# fichiers temporaires) : les refuser sous pression freine precisement ce qui soulage.
# Ce sont des mutations, donc PAS des sondes : classe distincte, budget distinct.
# Ce gate arbitre les RESSOURCES, pas les droits — videur, WorkspaceGuard et firewall
# restent seuls juges de ce qui a le droit d'etre supprime, et ils sont ailleurs. Hors
# pression ces commandes passaient deja : l'exemption n'ouvre aucun chemin nouveau.
_HOUSEKEEP_BINARIES = frozenset({"del", "erase", "rmdir", "rd", "move", "ren", "rename"})
_HOUSEKEEP_MAX_PER_MIN = 10  # un menage repete reste borne : jamais un canal de charge
_HOUSEKEEP_CALLS: list = []

_PROBE_TIMEOUT_CAP_S = 20
_PROBE_MAX_PER_MIN = 20      # anti-boucle : une sonde ne devient pas un canal de charge
_PROBE_RAM_HARD_PCT = 95.0   # au bord de l'OOM, meme une sonde attend son tour
_PROBE_CALLS: list = []


def _is_light_probe(command: str) -> bool:
    """True si TOUS les segments de `command` sont des sondes read-only legeres.

    Le test porte sur CHAQUE segment (`&`, `&&`, `|`, `||`) : sinon
    `tasklist & <job lourd>` passerait par la porte ouverte pour la sonde.
    Redirections et interpreteurs sont refuses d'emblee -- un shell ou un python
    peut tout faire, y compris devenir le glouton que le garde surveille.
    """
    if not command or len(command) > 400:
        return False
    low = command.strip().lower()
    for pref in ("cmd.exe /c ", "cmd /c "):
        if low.startswith(pref):
            low = low[len(pref):].strip()
            break
    if ">" in low or "<" in low:
        return False
    import re as _re

    seen = False
    for seg in _re.split(r"&&|\|\||[&|]", low):
        parts = seg.strip().split()
        if not parts:
            continue
        exe = parts[0].strip('"').replace("/", "\\").rsplit("\\", 1)[-1]
        if exe.endswith(".exe"):
            exe = exe[:-4]
        if exe not in _PROBE_BINARIES:
            return False
        allowed = _PROBE_SUBCMD.get(exe)
        if allowed is not None and (len(parts) < 2 or parts[1] not in allowed):
            return False
        seen = True
    return seen


def _is_housekeeping(command: str) -> bool:
    """True si TOUS les segments sont des gestes de menage a cout RAM nul.

    Meme discipline que `_is_light_probe` : chaque segment est verifie (sinon
    `del x & <job lourd>` passerait par la porte), et un interpreteur ou une
    redirection disqualifie d'emblee. `del` est atteignable via cmd.exe, qui est
    justement l'interpreteur que la sonde refuse : on tolere donc UNIQUEMENT le
    prefixe `cmd /c` ou `cmd.exe /c` en tete, et on juge ce qui suit.
    """
    if not command or len(command) > 400:
        return False
    low = command.strip().lower()
    for pref in ("cmd.exe /c ", "cmd /c "):
        if low.startswith(pref):
            low = low[len(pref):].strip()
            break
    if ">" in low or "<" in low:
        return False
    import re as _re

    seen = False
    for seg in _re.split(r"&&|\|\||[&|]", low):
        parts = seg.strip().split()
        if not parts:
            continue
        exe = parts[0].strip('"').replace("/", "\\").rsplit("\\", 1)[-1]
        if exe.endswith(".exe"):
            exe = exe[:-4]
        if exe not in _HOUSEKEEP_BINARIES:
            return False
        seen = True
    return seen


def _probe_exempt(command: str) -> bool:
    """Sonde legere ET budget disponible ET pas au bord de l'OOM -> exemption.

    Journalise CHAQUE exemption : une classe exemptee doit rester SURVEILLEE
    (une zone non-balayee est une dette, pas un privilege). Kill-switch :
    LAFORGE_P1_PROBE_EXEMPT=0.
    """
    import time as _t

    if os.environ.get("LAFORGE_P1_PROBE_EXEMPT", "1") == "0":
        return False
    _menage = False
    if not _is_light_probe(command):
        if not _is_housekeeping(command):
            return False
        _menage = True
    now = _t.time()
    if _menage:
        _HOUSEKEEP_CALLS[:] = [t for t in _HOUSEKEEP_CALLS if now - t < 60.0]
        if len(_HOUSEKEEP_CALLS) >= _HOUSEKEEP_MAX_PER_MIN:
            return False
    else:
        _PROBE_CALLS[:] = [t for t in _PROBE_CALLS if now - t < 60.0]
        if len(_PROBE_CALLS) >= _PROBE_MAX_PER_MIN:
            return False
    snap: dict = {}
    try:
        from nokido_agent.app.forge_resource_manager import get_snapshot

        snap = get_snapshot() or {}
        if float(snap.get("ram_pct") or 0.0) >= _PROBE_RAM_HARD_PCT:
            return False   # bord de l'OOM : plus personne ne passe, sonde comprise
    except Exception as _e:  # noqa: BLE001
        import logging as _lg
        _lg.getLogger("Nokido.Sandbox").warning(
            "garde RAM AVEUGLE (%s) — le throttle ne s'applique pas", type(_e).__name__)
    _classe = "menage" if _menage else "sonde"
    _budget = _HOUSEKEEP_CALLS if _menage else _PROBE_CALLS
    _cap = _HOUSEKEEP_MAX_PER_MIN if _menage else _PROBE_MAX_PER_MIN
    _budget.append(now)
    print(f"[p1] {_classe} exempte (RAM {snap.get('ram_pct')}%, "
          f"{len(_budget)}/{_cap} par min): {command[:90]}", flush=True)
    try:
        from nokido_agent.app.forge_resource_manager import _audit_lifecycle

        _audit_lifecycle("probe_exempt", "gate",
                         "geste de menage a cout nul sous pression" if _menage
                         else "sonde read-only sous pression",
                         classe=_classe, cmd=command[:120], ram_pct=snap.get("ram_pct"))
    except Exception as _e:  # noqa: BLE001
        import logging as _lg
        _lg.getLogger("Nokido.Sandbox").debug(
            "evenement de throttle non emis: %s", type(_e).__name__)
    return True


def _ram_directe() -> tuple | None:
    """(% RAM, Go disponibles) mesures A L'INSTANT par psutil : microsecondes, aucun subprocess.
    None = ILLISIBLE, jamais 0 (un capteur muet lu comme « charge nulle » ouvrirait le garde)."""
    try:
        import psutil

        vm = psutil.virtual_memory()
        return round(vm.percent, 1), round(vm.available / 1024 ** 3, 2)
    except Exception:  # noqa: BLE001 -- muet-ok : None = ILLISIBLE, dit par les appelants
        return None


def _temoins_ram(snap: dict) -> str:
    """Ce que le refus doit DIRE de sa propre mesure : age et source de l'instantane, et la mesure directe."""
    import time  # local : `time` n'est pas importe au niveau du module

    age = time.time() - float(snap.get("ts") or 0.0)
    directe = _ram_directe()
    return "instantane age %.0f s, source %s ; mesure directe %s" % (
        age, snap.get("sampler") or "?",
        "ILLISIBLE" if directe is None else "%s%% (%s Go dispo)" % directe)


def _ram_dementie(snap: dict) -> str | None:
    """Motif si l'instantane accuse la RAM mais que la mesure DIRECTE le contredit, et que RIEN d'autre ne justifie
    le refus. None sinon -- y compris si la mesure directe est illisible : on ne la remplace jamais par 0.

    Owner 2026-10-13 : « ton erreur de mesure est recurrente ». Le gate a refuse un spawn sur « RAM 97,6 % (libre
    0,58 Go) » quand la boite noire du hub n'a JAMAIS depasse 85,4 % sur 13:00-13:40 ; le 24/07 deja, « gate a
    87,8 % pendant que resource_state lisait 68,3 % ». Une decision couteuse ne se prend pas sur un signal unique
    quand un second observateur gratuit existe (constitution)."""
    seuil = float(os.environ.get("LAFORGE_RAM_THRESHOLD", 85.0))
    if float(snap.get("ram_pct") or 0.0) < seuil:
        return None  # le refus ne vient pas de la RAM
    if float(snap.get("cpu_pct") or 0.0) >= float(os.environ.get("LAFORGE_CPU_THRESHOLD", 90.0)):
        return None
    if float(snap.get("disk_pct") or 0.0) >= float(os.environ.get("LAFORGE_DISK_THRESHOLD", 95.0)):
        return None
    gpu = snap.get("gpu_pct")
    if gpu is not None and float(gpu) >= float(os.environ.get("LAFORGE_GPU_THRESHOLD", 95.0)):
        return None
    directe = _ram_directe()
    if directe is None or directe[0] >= seuil:
        return None
    return "instantane %s%% DEMENTI par la mesure directe : %s" % (snap.get("ram_pct"), _temoins_ram(snap))


_CLASSES_HAMILTON = ("CRITIQUE", "NORMAL", "DIFFERABLE")


_BIOS_PATTERNS = [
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


def check_bios_access(command: str) -> str | None:
    """Retourne un message de refus si `command` vise le BIOS/UEFI, sinon None."""
    import re as _re

    cmd_low = (command or "").lower()
    for rx, why in _BIOS_PATTERNS:
        if _re.search(rx, cmd_low):
            return (
                f"[forge_sandbox_exec] BLOCKED - acces BIOS/UEFI interdit. "
                f"Consigne owner (CLAUDE.md 6.ter n°1) : aucun acces aux fonctions du BIOS depuis Windows. "
                f"Raison : {why}"
            )
    return None


def _jeton_de_job_pour_bac(user: str, env: dict, command: str, timeout, rid: str, emettre=None) -> str | None:
    """Pose un jeton de JOB (RFC 8693, subject_token_type job) dans `env` pour un process lance sous un compte du BAC.

    24/11 (choix owner « Progressif » + « conforme RFC ») : seul forge_job_runner (run_job) emettait ce jeton ; mesure
    du jour, `run action=python` tournait sous LaForgeSbxOffline sans lui, et tout client du hub y retombait sur le
    coffre STATIQUE. Avec lui, forge_hub_client echange a chaque appel contre un jeton DPoP court (RFC 9449), borne en
    audience et en portee. Un jeton deja fourni (run_job) n'est jamais remplace ; LaForgeTrusted est hors bac.
    Rend le job_id a lier au pid, ou None. Ne leve jamais : sans jeton, le lancement reste celui d'avant.
    NR tests/nr/test_spawn_bac_emet_jeton_de_job_nr.py."""
    if user not in (USER_OFFLINE, USER_ONLINE) or env.get("NOKIDO_JOB_SUBJECT_TOKEN"):
        return None
    try:
        import re as _re_sbx
        if emettre is None:
            from nokido_agent.app.forge_oauth_route import emettre_pour_job as emettre
        _m = _re_sbx.search(r"([A-Za-z0-9_.\-]+\.py)\b", command or "")
        job_id = "sbx_%s" % rid
        jeton = emettre(job_id, ttl=float(max(1, int(timeout or 0)) + 30), script=_m.group(1) if _m else None)
    except Exception as exc:  # noqa: BLE001 -- l'emission ne casse jamais un lancement ; l'echec est DIT
        import logging as _lg
        _lg.getLogger("Nokido.Sandbox").warning("jeton de job non emis pour le bac (%s)", type(exc).__name__)
        return None
    if not jeton:
        return None
    env["NOKIDO_JOB_SUBJECT_TOKEN"] = str(jeton)
    env["NOKIDO_JOB_ID"] = job_id
    return job_id


# 08/12 (choix owner « LoadUserProfile opt-in ») : sans profil charge, le trousseau leve err 1312 et DPAPI portee
# utilisateur err 2 (mesure : migrate_secrets --depuis-coffre-machine LIVE 0/4). Liste BLANCHE, chemins relatifs au depot.
SCRIPTS_AVEC_PROFIL = frozenset({"tools/migrate_secrets_to_wcm.py"})


def profil_requis(script: str) -> bool:
    """True ssi `script` (absolu, ou relatif au depot) est un script de la liste blanche, DANS ce depot."""
    racine = Path(__file__).resolve().parents[1]
    p = Path(script)
    try:
        rel = (p if p.is_absolute() else racine / p).resolve().relative_to(racine).as_posix()
    except (ValueError, OSError):
        return False
    return rel in SCRIPTS_AVEC_PROFIL


def _win32profile():
    """Import tardif, comme le reste du module (pywin32 absent hors Windows) ; point de substitution des NR."""
    import win32profile
    return win32profile


def _charger_profil(token, user: str):
    """LoadUserProfile sur le jeton (le hub SYSTEM tient SeRestore/SeBackup). Echec = SandboxError, jamais tu."""
    try:
        return _win32profile().LoadUserProfile(token, {"UserName": user})
    except Exception as exc:  # noqa: BLE001 - dit par type, sans secret
        raise SandboxError(f"LoadUserProfile({user}) failed: {type(exc).__name__}") from None


def _decharger_profil(token, h_profil) -> None:
    """UnloadUserProfile AVANT la fermeture du jeton. Echec journalise : le hive reste charge, pas de secret en jeu."""
    if h_profil is None:
        return
    try:
        _win32profile().UnloadUserProfile(token, h_profil)
    except Exception as exc:  # noqa: BLE001
        import logging as _lg
        _lg.getLogger("Nokido.Sandbox").warning("UnloadUserProfile echec (%s)", type(exc).__name__)


# ── EXG-C19 (13/12) : heritage de handles LIMITE aux handles standard de l'enfant ───────────────────────────
# Mesure job_1425d936ddeb : avec bInheritHandles=True et sans liste, un handle TEMOIN heritable du parent est
# present chez l'enfant ; avec PROC_THREAD_ATTRIBUTE_HANDLE_LIST, il ne l'est plus (erreur 6). Le hub tourne en
# SYSTEM et lance des bacs en parallele : sans liste, un bac herite des fichiers de sortie d'un AUTRE bac, ou de
# tout handle rendu heritable a cet instant. Remplacants drop-in de _creer_processus(AsUser).
_ATTR_HANDLE_LIST = 0x00020002
_EXTENDED_STARTUPINFO_PRESENT = 0x00080000


def _bloc_env(env) -> "object":
    import ctypes
    if env is None:
        return None
    texte = "".join("%s=%s\0" % (k, v) for k, v in sorted(env.items(), key=lambda kv: str(kv[0]).upper()))
    return ctypes.create_unicode_buffer(texte + "\0", len(texte) + 1)


def _handles_std(si) -> list:
    vus = []
    for champ in ("hStdInput", "hStdOutput", "hStdError"):
        h = getattr(si, champ, None)
        v = int(h) if h else 0
        if v and v not in vus:
            vus.append(v)
    return vus


def _creer_processus_as_user(token, app, commande, _pa, _ta, heriter, flags, env, cwd, si):
    """Comme win32process.CreateProcessAsUser, mais l'enfant n'herite QUE de ses handles standard (si.hStd*).
    token=None : CreateProcessW (meme compte). Rend (h_proc, h_thread, pid, tid) en PyHANDLE, comme pywin32."""
    import ctypes
    import ctypes.wintypes as W
    import pywintypes

    class _SI(ctypes.Structure):
        _fields_ = [("cb", W.DWORD), ("lpReserved", W.LPWSTR), ("lpDesktop", W.LPWSTR), ("lpTitle", W.LPWSTR),
                    ("dwX", W.DWORD), ("dwY", W.DWORD), ("dwXSize", W.DWORD), ("dwYSize", W.DWORD),
                    ("dwXCountChars", W.DWORD), ("dwYCountChars", W.DWORD), ("dwFillAttribute", W.DWORD),
                    ("dwFlags", W.DWORD), ("wShowWindow", W.WORD), ("cbReserved2", W.WORD),
                    ("lpReserved2", ctypes.c_void_p), ("hStdInput", W.HANDLE), ("hStdOutput", W.HANDLE),
                    ("hStdError", W.HANDLE)]

    class _SIEX(ctypes.Structure):
        _fields_ = [("StartupInfo", _SI), ("lpAttributeList", ctypes.c_void_p)]

    class _PI(ctypes.Structure):
        _fields_ = [("hProcess", W.HANDLE), ("hThread", W.HANDLE), ("dwProcessId", W.DWORD),
                    ("dwThreadId", W.DWORD)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    six = _SIEX()
    six.StartupInfo.cb = ctypes.sizeof(_SIEX)
    six.StartupInfo.dwFlags = int(getattr(si, "dwFlags", 0) or 0)
    bureau = getattr(si, "lpDesktop", None)
    six.StartupInfo.lpDesktop = bureau or None
    for champ in ("hStdInput", "hStdOutput", "hStdError"):
        h = getattr(si, champ, None)
        setattr(six.StartupInfo, champ, int(h) if h else None)
    transmis = _handles_std(si) if heriter else []
    garde = []
    if transmis:
        taille = ctypes.c_size_t()
        k32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(taille))
        liste = (ctypes.c_byte * taille.value)()
        if not k32.InitializeProcThreadAttributeList(liste, 1, 0, ctypes.byref(taille)):
            raise pywintypes.error(ctypes.get_last_error(), "InitializeProcThreadAttributeList", "EXG-C19")
        hs = (W.HANDLE * len(transmis))(*transmis)
        if not k32.UpdateProcThreadAttribute(liste, 0, _ATTR_HANDLE_LIST, hs, ctypes.sizeof(hs), None, None):
            raise pywintypes.error(ctypes.get_last_error(), "UpdateProcThreadAttribute", "EXG-C19 HANDLE_LIST")
        six.lpAttributeList = ctypes.addressof(liste)
        flags |= _EXTENDED_STARTUPINFO_PRESENT
        garde += [liste, hs]
    pi = _PI()
    tampon = ctypes.create_unicode_buffer(commande)
    bloc = _bloc_env(env)
    if bloc is not None:
        flags |= 0x00000400  # CREATE_UNICODE_ENVIRONMENT : le bloc construit ici est en UTF-16 (sinon erreur 87)
    try:
        if token is None:
            ok = k32.CreateProcessW(app, tampon, None, None, bool(transmis), W.DWORD(flags), bloc, cwd,
                                    ctypes.byref(six), ctypes.byref(pi))
            nom = "CreateProcessW"
        else:
            ok = adv.CreateProcessAsUserW(W.HANDLE(int(token)), app, tampon, None, None, bool(transmis),
                                          W.DWORD(flags), bloc, cwd, ctypes.byref(six), ctypes.byref(pi))
            nom = "CreateProcessAsUserW"
        if not ok:
            raise pywintypes.error(ctypes.get_last_error(), nom, "EXG-C19 heritage limite")
    finally:
        if transmis:
            k32.DeleteProcThreadAttributeList(garde[0])
    return (pywintypes.HANDLE(pi.hProcess), pywintypes.HANDLE(pi.hThread), int(pi.dwProcessId),
            int(pi.dwThreadId))


def _creer_processus(app, commande, pa, ta, heriter, flags, env, cwd, si):
    """Comme win32process.CreateProcess, heritage limite aux handles standard (EXG-C19)."""
    return _creer_processus_as_user(None, app, commande, pa, ta, heriter, flags, env, cwd, si)


def _refus_hors_windows(lanceur: str) -> None:
    """R3 (audit z.ai 12/12) : le bac repose sur LogonUser / CreateProcessAsUser / AppContainer, qui n'existent que
    sous Windows. Hors Windows il n'y a AUCUN confinement equivalent ici (ni setpriv, ni unshare, ni seccomp) :
    refus DIT, avant tout effet, au lieu d'un ModuleNotFoundError tardif ou d'un repli silencieux. Le code non fiable
    passe alors par forge_docker_sandbox (conteneur durci) ou n'est pas execute."""
    import sys as _sys

    if _sys.platform != "win32":
        raise SandboxError(f"{lanceur} : bac a sable Windows seulement (plateforme {_sys.platform!r}) ; aucun "
                           "confinement natif ici -- utiliser forge_docker_sandbox, rien n'est lance")


def spawn_as_sandbox(command: str, online: bool = False, timeout: int = 120, user: str | None = None,
                     env_extra: dict[str, str] | None = None, classe: str = "NORMAL",
                     charger_profil: bool = False) -> dict:
    """Run `command` as the sandbox user. Returns
    {ok, stdout, stderr, exit_code, timed_out, sandbox_user}.
    `user` overrides the online/offline pick (used by spawn_as_trusted).

    `env_extra` injecte des variables dans l'environnement de l'ENFANT. La
    frontiere de process ne transporte RIEN d'autre : un `git commit` lance ici
    doit pouvoir nommer l'agent que le hub a authentifie, sinon le hook
    post-commit ne voit que l'identite git du compte sandbox et la provenance
    est perdue (mesure 2026-09-03 : 219 notes `GIT:<user>|UNKNOWN`).

    `charger_profil` (08/12) : LaForgeTrusted ; (owner 12/12, EXG-C16) aussi LaForgeSbxExec, dont le lanceur de
    confiance doit creer le profil AppContainer (sans profil Windows : CreateProcess en conteneur = erreur 2). Les
    autres comptes du bac n'ont jamais de profil (refus avant tout logon)."""
    _refus_hors_windows("spawn_as_sandbox")
    if charger_profil and user not in (USER_TRUSTED, USER_EXEC):
        raise SandboxError(f"charger_profil refuse pour {user!r} : reserve a {USER_TRUSTED} et {USER_EXEC}")
    if user == USER_EXEC and conteneur_actif():
        # EXG-C16 G4 : le code non fiable part dans l'AppContainer sans reseau ; le lanceur (hors conteneur) exige
        # le profil Windows du compte. Le lanceur refuse plutot que d'executer hors conteneur.
        command = commande_en_conteneur(command, timeout)
        charger_profil = True
    bios_refus = check_bios_access(command)
    if bios_refus:
        return {
            "ok": False,
            "stdout": "",
            "stderr": bios_refus,
            "exit_code": 1,
            "timed_out": False,
            "sandbox_user": None,
        }
    # P1 homeostat-ressources (organ_audit 2026-07-05, go user 2026-07-07) :
    # gate RAM/CPU AVANT tout spawn sandbox — sous pression, refus propre
    # (l'appelant differe/retry) au lieu de spawner jusqu'a l'OOM. Fail-open :
    # la regulation ne casse jamais l'execution. Exemptions : user trusted
    # (reparations critiques) + kill-switch LAFORGE_P1_THROTTLE=0. Lit le
    # snapshot cache du sampler (daemon prime au boot hub), pas de sonde froide.
    #
    # EXEMPTION SONDE (owner 2026-07-25) : le garde jugeait par la PRESSION seule,
    # jamais par le POIDS -- sous RAM>85% il refusait `tasklist` (~30 Mo, <1 s)
    # exactement comme un job de 5 Go. Mesure du jour : 4 sondes refusees d'affilee
    # pendant qu'un llama-server orphelin de 5,59 Go tenait la RAM ; le corps perdait
    # sa PROPRIOCEPTION au moment precis ou il en avait le plus besoin, et le
    # diagnostic n'a ete possible que par les chemins in-process. Le garde reste BON,
    # c'est son DIAGNOSTIC qui etait faux : on le corrige, on ne le contourne pas.
    _probe = _probe_exempt(command) if user != USER_TRUSTED else False
    if _probe:
        timeout = min(max(1, int(timeout or _PROBE_TIMEOUT_CAP_S)), _PROBE_TIMEOUT_CAP_S)
    # HAMILTON (owner 16/10, RED_1/RED_5 de pair_1200324b1e5391b0) : classe PORTEE PAR L'APPEL, decidee cote hub ;
    # INCONNU = NORMAL. CRITIQUE n'est jamais refuse par ce gate ; DIFFERABLE est refuse quand la mesure echoue.
    classe = str(classe or "").upper()
    classe = classe if classe in _CLASSES_HAMILTON else "NORMAL"
    if (user != USER_TRUSTED and not _probe and classe != "CRITIQUE"
            and os.environ.get("LAFORGE_P1_THROTTLE", "1") != "0"):
        try:
            from nokido_agent.app.forge_resource_manager import should_throttle

            # Ressources PURES (cortisol_threshold>1 + tdr off) : constate live
            # 2026-07-07, CORTISOL_FRUSTRATION est LATCHE chronique (organ_pulse
            # re-release 0.9 a chaque pulse sur embolies structurelles type
            # embed_backlog SKIP_TIER / daemons morts assumes) -> le consommer
            # ici = spawns geles en permanence. Le cortisol reste consomme par
            # l'orchestration_gate (escalade), sa place. TDR GPU sans rapport
            # avec un spawn cmd.exe.
            _trop = should_throttle(cortisol_threshold=1.01, tdr_quarantine=False)
            if not _trop and classe == "DIFFERABLE":
                # Liste BLANCHE (pair_4892a3ef0987bab5) : « pas de pression » ne vaut que sur une mesure
                # PROUVEE. Un instantane a froid (zeros) faisait passer le differable sur un etat non mesure.
                from nokido_agent.app.forge_resource_manager import get_snapshot as _gs_prouve

                _s = _gs_prouve() or {}
                if not (float(_s.get("ram_pct") or 0) > 0 and float(_s.get("ram_total_gb") or 0) > 0):
                    return {"ok": False, "stdout": "", "exit_code": -9, "timed_out": False, "throttled": True,
                            "stderr": "THROTTLED: mesure non prouvee (instantane vide ou a froid) -- "
                                      "DIFFERABLE refuse, retry plus tard",
                            "sandbox_user": user or (USER_ONLINE if online else USER_OFFLINE)}
            if _trop:
                # SECOND OBSERVATEUR (2026-10-13) : voir _ram_dementie. Journal seulement -- jamais de print ici.
                from nokido_agent.app.forge_resource_manager import get_snapshot as _gs_p1

                _dementi = _ram_dementie(_gs_p1())
                if _dementi:
                    import logging as _lg_p1

                    _lg_p1.getLogger("Nokido.Sandbox").warning("[p1] refus RAM ANNULE : %s", _dementi)
                    _trop = False
            if _trop:
                # Nommer le glouton dans le refus. L'echelle d'eviction de
                # request_resources n'a que 3 leviers (ollama / llama-server /
                # docker) : face a un process python tiers elle tire a vide,
                # echoue, et l'appelant ne recoit qu'un "retry plus tard"
                # aveugle. Mesure 2026-07-16 : 6 tours perdus a diagnostiquer
                # searxng alors qu'un job python tenait 4.5 GB. Le snapshot est
                # deja en cache (sampler), donc ce diagnostic est gratuit.
                from nokido_agent.app.forge_resource_manager import get_snapshot, throttle_cause, top_procs_avec_service

                snap = get_snapshot()
                # Consigne S : le refus NOMME sa cause (ressource, valeur, seuil effectif).
                _cause = throttle_cause(cortisol_threshold=1.01, tdr_quarantine=False)
                _cause_txt = (
                    f"{_cause[0]} {_cause[1]:.1f} >= seuil {_cause[2]:g}"
                    if _cause else "cause INCONNUE (pression disparue a la relecture)"
                )
                top = top_procs_avec_service((snap.get("top_procs") or [])[:3])

                # P1 INTENT-AWARE (owner 2026-07-24) : avant de refuser, tenter de
                # FAIRE DE LA PLACE. Un refus sec sur un pic transitoire coute un
                # tour entier a l'appelant — mesure du jour : gate a 87.8% pendant
                # que le SSoT resource_state lisait 68.3%, le pic etant un churn de
                # chargement llama-server (4.82 -> 1.31 GB).
                #
                # Regulation COGNITIVE et non capacitive : on ne libere QUE si le
                # corps ne se sert pas de ces residents. get_active_intents() dit ce
                # qui est VIVANT (chains de veille, docker voulu) ; tant qu'une
                # cognition tourne, ses residents sont intouchables et on refuse
                # proprement plutot que de casser le flux.
                _evict = None
                _why_no_evict = ""
                if os.environ.get("LAFORGE_P1_EVICT", "1") != "0":
                    try:
                        from nokido_agent.app.forge_resource_manager import (
                            get_active_intents,
                            request_resources,
                        )

                        # Cible commune aux deux branches : repasser franchement sous
                        # le seuil, pas le raser (sinon le tour suivant re-throttle
                        # sur le meme pic).
                        _total = float(snap.get("ram_total_gb") or 0.0)
                        _target = round(_total * 0.18, 2) if _total else 4.0
                        _intents = get_active_intents()
                        _seul_docker = (bool(_intents.get("docker_wanted"))
                                        and not _intents.get("chains_active"))
                        if _seul_docker:
                            # Reveil Docker pose SANS chaine vivante : Docker/WSL restent proteges,
                            # les AUTRES residents peuvent etre endormis (echelle + vetos).
                            _evict = dict(request_resources(
                                _target, allow_evict=True, proteger_docker=True) or {})
                            _why_no_evict = (
                                f" | Docker protege (docker_wanted) ; evince: {_evict.get('action')}")
                        elif _intents.get("chains_active") or _intents.get("docker_wanted"):
                            # Le garde cognitif protege les ORGANES, pas les caches :
                            # endormir un service casse ses lecteurs, rendre un cache
                            # reconstructible ne casse rien. Mesure 2026-07-30 : ce
                            # garde faisait refuser des spawns a 86-90 % de RAM alors
                            # que 2.3 Go de cache dense attendaient d'etre rendus.
                            try:
                                from nokido_agent.app.forge_resource_manager import run_reclaimers

                                _rec = run_reclaimers(_target)
                            except Exception as e:  # noqa: BLE001
                                _rec = {"ok": False, "action": [
                                    f"reclaim indisponible ({type(e).__name__})"]}
                            _why_no_evict = (
                                f" | eviction refusee: cognition active "
                                f"(chains={_intents.get('chains_active')}, "
                                f"docker_wanted={_intents.get('docker_wanted')})"
                                f" | caches: {_rec.get('action')}"
                            )
                            if _rec.get("ok"):
                                _evict = {"ok": True, "action": _rec["action"],
                                          "before_free": snap.get("ram_free_gb"),
                                          "after_free": None}
                        else:
                            _evict = request_resources(_target, allow_evict=True)
                    except Exception:  # noqa: BLE001
                        _evict = None

                if _evict and _evict.get("ok") and _evict.get("action") != "noop":
                    # Place faite sur des residents IDLE : le spawn continue.
                    print(
                        f"[p1] eviction idle -> spawn autorise: {_evict.get('action')} "
                        f"(libre {_evict.get('before_free')} -> {_evict.get('after_free')} GB)",
                        flush=True,
                    )
                else:
                    from nokido_agent.app.forge_resource_manager import seuil_ram_effectif
                    _seuil_ram = seuil_ram_effectif()
                    if _evict and _evict.get("ok") and _evict.get("action") == "noop":
                        _why_no_evict += (f" | eviction: rien a liberer (libre {_evict.get('before_free')} GB "
                                          f">= cible {_target} GB) ; refus sur seuil RAM effectif {_seuil_ram:g}%")
                    else:
                        _why_no_evict += f" | seuil RAM effectif {_seuil_ram:g}%"
                    if _evict and not _evict.get("ok"):
                        _pre = " | Docker protege" if "Docker protege" in _why_no_evict else ""
                        _why_no_evict = _pre + (
                            f" | eviction tentee sans succes ({_evict.get('action')}, "
                            f"manque {_evict.get('missing_gb')} GB)"
                        )
                        # QUI porte la pression (27/09) : `['noop']` seul ne disait pas
                        # que la memoire etait hors du corps, hors de portee de l'eviction.
                        if _evict.get("attribution"):
                            try:
                                from nokido_agent.app.forge_resource_manager import resume_attribution

                                _why_no_evict += " | " + resume_attribution(_evict["attribution"])
                            except Exception:  # noqa: BLE001 - muet-ok : le message reste celui d'avant
                                pass
                    return {
                        "ok": False,
                        "stdout": "",
                        "stderr": (
                            f"THROTTLED: pression {_cause_txt} (P1 homeostat) — spawn differe, "
                            f"retry plus tard. RAM {snap.get('ram_pct')}% "
                            f"(libre {snap.get('ram_free_gb')} GB ; {_temoins_ram(snap)}) | top: {top}"
                            f"{_why_no_evict}"
                        ),
                        "exit_code": -9,
                        "timed_out": False,
                        "sandbox_user": user or (USER_ONLINE if online else USER_OFFLINE),
                        "throttled": True,
                        "top_procs": (snap.get("top_procs") or [])[:3],
                    }
        except Exception as _e:
            import logging as _lg
            if classe == "DIFFERABLE":  # doctrine du doute : le differable ne passe pas sans mesure
                _lg.getLogger("Nokido.Sandbox").warning(
                    "throttle P1 INOPERANT (%s) — DIFFERABLE refuse", type(_e).__name__)
                return {"ok": False, "stdout": "", "exit_code": -9, "timed_out": False, "throttled": True,
                        "stderr": "THROTTLED: mesure indisponible (%s) — DIFFERABLE refuse, retry plus tard"
                                  % type(_e).__name__,
                        "sandbox_user": user or (USER_ONLINE if online else USER_OFFLINE)}
            _lg.getLogger("Nokido.Sandbox").warning(
                "throttle P1 INOPERANT (%s) — spawn autorise sans gate", type(_e).__name__)
    import win32api
    import win32con
    import win32event
    import win32file
    import win32process
    import win32profile
    import win32security

    user = user or (USER_ONLINE if online else USER_OFFLINE)
    pwd = _load_creds().get(user)
    if not pwd:
        raise SandboxError(f"no credentials for {user}")

    INTERNAL_LOGS = ROOT / "sandbox" / ".internal_logs"
    INTERNAL_LOGS.mkdir(parents=True, exist_ok=True)
    
    # Sécurisation du dossier parent (Audit 2026-06-15) : on s'assure que l'utilisateur
    # sandboxé n'a PAS de droit de création/suppression dans .internal_logs pour
    # prévenir tout TOCTOU via lien symbolique.
    rid = uuid.uuid4().hex[:16]
    out_f = INTERNAL_LOGS / f"_sbx_{rid}.out"
    err_f = INTERNAL_LOGS / f"_sbx_{rid}.err"

    # batch logon -- needs SeBatchLogonRight (granted by forge_sandbox_setup)
    try:
        token = win32security.LogonUser(
            user,
            ".",
            pwd,
            win32con.LOGON32_LOGON_BATCH,
            win32con.LOGON32_PROVIDER_DEFAULT,
        )
    except Exception as exc:  # noqa: BLE001
        raise SandboxError(f"LogonUser({user}) failed: {exc}") from None
    finally:
        # Phase 23A : zeroize pwd local + purge cache global apres LogonUser.
        # Token Win32 reste valide sans le pwd, donc clean now.
        try:
            pwd = "\x00" * len(pwd)  # type: ignore[assignment]
        except Exception as _e:
            import logging as _lg
            _lg.getLogger("Nokido.Sandbox").debug(
                "effacement du secret en memoire non confirme: %s", type(_e).__name__)
        purge_creds_cache()

    handles: list = [token]
    h_profil = None
    try:
        if charger_profil:
            h_profil = _charger_profil(token, user)
        # The sandbox user has no profile -> its env lacks miniforge on PATH,
        # so python.exe fails with STATUS_DLL_NOT_FOUND. Build a usable env.
        try:
            env = dict(win32profile.CreateEnvironmentBlock(token, False) or {})
        except Exception as exc:  # noqa: BLE001
            import logging as _lg
            _lg.getLogger("Nokido.Sandbox").warning(
                "CreateEnvironmentBlock(%s) echec (%s)", user, type(exc).__name__
            )
            env = {}
        _mf = os.path.expanduser(r"~\miniforge3")
        _extra = ";".join(
            [
                _mf,
                _mf + r"\Library\bin",
                _mf + r"\Library\mingw-w64\bin",
                _mf + r"\Library\usr\bin",
                _mf + r"\Scripts",
                r"C:\Windows\System32",
                r"C:\Windows",
            ]
        )
        env["PATH"] = _extra + ";" + (env.get("PATH") or env.get("Path") or "")
        env.setdefault("SystemRoot", r"C:\Windows")
        env.setdefault("SYSTEMDRIVE", "C:")
        env.setdefault("SystemDrive", "C:")
        # Frontière de process : contextvars ne traverse pas -> on sérialise le
        # trace_id courant en env, get_trace_id() le relit côté enfant (fallback).
        try:
            from nokido_agent.app.forge_trace_context import get_trace_id

            env["LAFORGE_TRACE_ID"] = get_trace_id()
        except Exception as _e:
            import logging as _lg
            _lg.getLogger("Nokido.Sandbox").debug(
                "trace_id non propage a l'enfant: %s", type(_e).__name__)
        _tmp = chemin_tmp_sandbox()
        env["TEMP"] = _tmp
        env["TMP"] = _tmp
        # UTF-8 souverain : ce chemin ne recopie pas os.environ -> l'enfant herite
        # du profil du compte sandbox (Default), sans les vars UTF-8 du hub -> stdout
        # et open() par defaut en cp1252 crashent sur les non-ASCII (fleche, emoji).
        # On les force ici = fix definitif, plus besoin de sys.stdout.reconfigure.
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        # Provenance de l'appelant : elle n'existe que de CE cote de la frontiere.
        # Applique en DERNIER pour primer sur le profil du compte sandbox. Une
        # valeur vide est ignoree : mieux vaut l'absence de variable qu'une
        # identite vide, que le hook post-commit lirait comme une declaration.
        for _k, _v in (env_extra or {}).items():
            if _v:
                env[str(_k)] = str(_v)
        # 24/11 : jeton de JOB pour tout process du bac (RFC 8693), lie au pid apres le spawn.
        _job_sbx = _jeton_de_job_pour_bac(user, env, command, timeout, rid)

        sa = win32security.SECURITY_ATTRIBUTES()
        sa.bInheritHandle = True
        # CREATE_NEW : atomique, échoue si un lien symbolique ou fichier existe déjà.
        # Prévient le détournement de handle par un attaquant sandboxé (TOCTOU).
        h_out = win32file.CreateFile(
            str(out_f), win32file.GENERIC_WRITE, win32file.FILE_SHARE_READ, sa, win32file.CREATE_NEW, 0, None
        )
        h_err = win32file.CreateFile(
            str(err_f), win32file.GENERIC_WRITE, win32file.FILE_SHARE_READ, sa, win32file.CREATE_NEW, 0, None
        )
        h_in = win32file.CreateFile(
            "NUL", win32file.GENERIC_READ, win32file.FILE_SHARE_READ, sa, win32file.OPEN_EXISTING, 0, None
        )
        handles += [h_out, h_err, h_in]

        si = win32process.STARTUPINFO()
        si.dwFlags = win32process.STARTF_USESTDHANDLES
        si.hStdInput = h_in
        si.hStdOutput = h_out
        si.hStdError = h_err

        h_proc, h_thread, _pid, _tid = _creer_processus_as_user(
            token,
            None,
            command,
            None,
            None,
            True,
            _CREATE_NO_WINDOW | _CREATE_UNICODE_ENVIRONMENT,
            env,
            str(WORKSPACE),
            si,
        )
        handles += [h_proc, h_thread]
        if _job_sbx:
            try:
                from nokido_agent.app.forge_oauth_route import lier_pid as _lier_pid
                _lier_pid(_job_sbx, _pid)
            except Exception as _e_lie:  # noqa: BLE001 -- non lie : _verif_pid n'exige rien, l'echec est DIT
                import logging as _lg
                _lg.getLogger("Nokido.Sandbox").warning("jeton de job non lie au pid (%s)", type(_e_lie).__name__)

        rc = win32event.WaitForSingleObject(h_proc, max(1, timeout) * 1000)
        timed_out = rc == win32event.WAIT_TIMEOUT
        if timed_out:
            # Tuer l'ARBRE, pas juste le process direct. Un script qui a spawné
            # des enfants (ex: semgrep, py-spy) les laissait ORPHELINS au timeout
            # -> ils survivaient, tenaient ports/CPU, congestionnaient le hub
            # (incident 2026-06-03). psutil reape la descendance d'abord.
            try:
                import psutil
                _parent = psutil.Process(_pid)
                _tree = _parent.children(recursive=True) + [_parent]
                for _p in _tree:
                    try:
                        _p.kill()
                    except Exception:  # noqa: BLE001 — muet-ok : process deja mort
                        pass
                psutil.wait_procs(_tree, timeout=3)
            except Exception:  # noqa: BLE001 — muet-ok : l'attente est un confort, le kill a eu lieu
                pass
            win32process.TerminateProcess(h_proc, 1)
            win32event.WaitForSingleObject(h_proc, 3000)
        exit_code = win32process.GetExitCodeProcess(h_proc)
    finally:
        _decharger_profil(token, h_profil)
        for h in handles:
            try:
                win32api.CloseHandle(h)
            except Exception:  # noqa: BLE001 — muet-ok : handle deja ferme
                pass

    out = out_f.read_text("utf-8", "replace") if out_f.exists() else ""
    err = err_f.read_text("utf-8", "replace") if err_f.exists() else ""
    for f in (out_f, err_f):
        try:
            f.unlink()
        except Exception:  # noqa: BLE001 — muet-ok : menage best-effort, le fichier temporaire survit au pire
            pass

    return {
        "ok": (exit_code == 0) and not timed_out,
        "stdout": out,
        "stderr": err,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "sandbox_user": user,
    }


def spawn_as_trusted(command: str, timeout: int = 120, classe: str = "NORMAL",
                     env_extra: dict | None = None, charger_profil: bool = False) -> dict:
    """Run `command` as the dedicated LaForgeTrusted account: write access to
    the repo + RAG db, may spawn subprocesses, NO Python audit hook. ONLY for
    git-tracked, reviewed scripts -- the trust gate (committed + clean vs HEAD)
    lives in forge_mcp_registry.handle_run (action=trusted_script). Never
    expose this to ad-hoc / agent-generated code.

    `classe` (Hamilton, derogation owner 19/10) : transmise telle quelle ; le gate n'agit pas sur ce compte, elle sert
    la tracabilite des appelants (ensure_service, docker ensure-daemon = CRITIQUE).

    04/12 (NR test_trusted_pythonpath_racine_nr) : la racine du depot (paquet-pont `nokido_agent`) passe en TETE
    du PYTHONPATH, un PYTHONPATH fourni est conserve derriere. Sans elle, trois scripts ont leve
    ModuleNotFoundError nokido_agent le meme jour."""
    env = dict(env_extra or {})
    racine = str(Path(__file__).resolve().parents[1])
    autres = [p for p in (env.get("PYTHONPATH") or "").split(os.pathsep) if p and p != racine]
    env["PYTHONPATH"] = os.pathsep.join([racine] + autres)
    opt = {"charger_profil": True} if charger_profil else {}   # appel inchange hors liste blanche
    return spawn_as_sandbox(command, timeout=timeout, user=USER_TRUSTED, classe=classe, env_extra=env, **opt)


def trusted_ready() -> tuple[bool, str]:
    """Cheap preflight: LaForgeTrusted credentials present and decryptable."""
    try:
        creds = _load_creds()
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
    if USER_TRUSTED not in creds:
        return False, f"no creds for {USER_TRUSTED} -- run forge_sandbox_setup.py"
    return True, "ok"


def spawn_as_sandbox_detached(command: str, out_file: str, err_file: str, online: bool = False,
                              env_extra: dict | None = None) -> dict:
    """Launch `command` as the sandbox user DETACHED. Returns immediately with
    {ok, pid, sandbox_user}. The child outlives this process (no job-object
    kill on Windows) — for long jobs. stdout/stderr -> out_file/err_file."""
    import win32api
    import win32con
    import win32file
    import win32process
    import win32profile
    import win32security

    user = USER_ONLINE if online else USER_OFFLINE
    pwd = _load_creds().get(user)
    if not pwd:
        raise SandboxError(f"no credentials for {user}")
    WORKSPACE.mkdir(parents=True, exist_ok=True)

    try:
        token = win32security.LogonUser(
            user,
            ".",
            pwd,
            win32con.LOGON32_LOGON_BATCH,
            win32con.LOGON32_PROVIDER_DEFAULT,
        )
    except Exception as exc:  # noqa: BLE001
        raise SandboxError(f"LogonUser({user}) failed: {exc}") from None

    handles: list = [token]
    try:
        try:
            env = dict(win32profile.CreateEnvironmentBlock(token, False) or {})
        except Exception as exc:  # noqa: BLE001
            import logging as _lg
            _lg.getLogger("Nokido.Sandbox").warning(
                "CreateEnvironmentBlock(%s) echec (%s)", user, type(exc).__name__
            )
            env = {}
        _mf = os.path.expanduser(r"~\miniforge3")
        _extra = ";".join(
            [
                _mf,
                _mf + r"\Library\bin",
                _mf + r"\Library\mingw-w64\bin",
                _mf + r"\Library\usr\bin",
                _mf + r"\Scripts",
                r"C:\Windows\System32",
                r"C:\Windows",
            ]
        )
        env["PATH"] = _extra + ";" + (env.get("PATH") or env.get("Path") or "")
        env.setdefault("SystemRoot", r"C:\Windows")
        env.setdefault("SYSTEMDRIVE", "C:")
        env.setdefault("SystemDrive", "C:")
        # Frontière de process : contextvars ne traverse pas -> on sérialise le
        # trace_id courant en env, get_trace_id() le relit côté enfant (fallback).
        try:
            from nokido_agent.app.forge_trace_context import get_trace_id

            env["LAFORGE_TRACE_ID"] = get_trace_id()
        except Exception as _e:
            import logging as _lg
            _lg.getLogger("Nokido.Sandbox").debug(
                "trace_id non propage a l'enfant: %s", type(_e).__name__)
        _tmp = chemin_tmp_sandbox()
        env["TEMP"] = _tmp
        env["TMP"] = _tmp
        # UTF-8 souverain : ce chemin ne recopie pas os.environ -> l'enfant herite
        # du profil du compte sandbox (Default), sans les vars UTF-8 du hub -> stdout
        # et open() par defaut en cp1252 crashent sur les non-ASCII (fleche, emoji).
        # On les force ici = fix definitif, plus besoin de sys.stdout.reconfigure.
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        # Valeurs destinees a l'ENFANT seul (jeton de job) : jamais sur disque, jamais journalisees.
        for _k, _v in (env_extra or {}).items():
            env[str(_k)] = str(_v)
        _job_id_bac = _jeton_de_job_pour_bac(user, env, command, 3600, uuid.uuid4().hex[:10])

        sa = win32security.SECURITY_ATTRIBUTES()
        sa.bInheritHandle = True
        # CREATE_NEW : atomique, échoue si un lien symbolique ou fichier existe déjà.
        # Prévient le détournement de handle par un attaquant sandboxé (TOCTOU).
        h_out = win32file.CreateFile(
            str(out_file), win32file.GENERIC_WRITE, win32file.FILE_SHARE_READ, sa, win32file.CREATE_NEW, 0, None
        )
        h_err = win32file.CreateFile(
            str(err_file), win32file.GENERIC_WRITE, win32file.FILE_SHARE_READ, sa, win32file.CREATE_NEW, 0, None
        )
        h_in = win32file.CreateFile(
            "NUL", win32file.GENERIC_READ, win32file.FILE_SHARE_READ, sa, win32file.OPEN_EXISTING, 0, None
        )
        handles += [h_out, h_err, h_in]

        si = win32process.STARTUPINFO()
        si.dwFlags = win32process.STARTF_USESTDHANDLES
        si.hStdInput = h_in
        si.hStdOutput = h_out
        si.hStdError = h_err

        h_proc, h_thread, pid, _tid = _creer_processus_as_user(
            token,
            None,
            command,
            None,
            None,
            True,
            _CREATE_NO_WINDOW | _CREATE_UNICODE_ENVIRONMENT,
            env,
            str(WORKSPACE),
            si,
        )
        handles += [h_proc, h_thread]
        if _job_id_bac:
            try:
                from nokido_agent.app.forge_oauth_route import lier_pid
                lier_pid(_job_id_bac, pid)
            except Exception as exc:  # noqa: BLE001
                import logging
                logging.getLogger(__name__).warning(
                    "[sandbox_exec] lier_pid echec (%s)", type(exc).__name__
                )
        # Return without waiting — the child runs on independently.
        return {"ok": True, "pid": int(pid), "sandbox_user": user}
    finally:
        for h in handles:
            try:
                win32api.CloseHandle(h)
            except Exception:  # noqa: BLE001 — muet-ok : handle deja ferme
                pass


def spawn_as_sandbox_jobbed(command: str, online: bool = False, cwd: str | None = None,
                            user: str | None = None,
                            environ: Mapping[str, str] | None = None) -> dict:
    """Launch `command` as the sandbox user inside a Job Object with
    KILL_ON_JOB_CLOSE; return immediately.

    Returns {ok, pid, sandbox_user, _job, _proc}. The CALLER MUST keep the
    `_job` handle alive: when the last handle to the job object closes (the
    caller process exits or is killed), Windows terminates the child too.
    This is the de-privilege launcher for the supervisor `runAs` field — a
    supervisor restart/shutdown can never leave a sandboxed orphan, which
    spawn_as_sandbox_detached() above cannot guarantee.

    The child inherits this process's stdout/stderr (forced inheritable), so
    a supervisor that pipes the launcher's stdio gets the child output live.
    `cwd` defaults to this process's cwd. The child env = sandbox token env
    block + this process's os.environ (the supervisor passes service env
    straight through the launcher process).

    `user` (17/12, SEC-COF-016) : None = compte de bac selon `online` (inchange) ; sinon USER_TRUSTED SEUL, pour le
    mode runAs « trusted » du lanceur -- tout autre compte est refuse (SandboxError), jamais choisi en silence.
    """
    # 20/12 (NR test_bac_refus_hors_windows_nr, rouge) : hors Windows le bac n'existe pas -> ce refus-la est dit EN
    # PREMIER (contrat R3), avant le controle d'environnement qui le masquait.
    _refus_hors_windows("spawn_as_sandbox_jobbed")
    if environ is None:
        raise EnvironManquantError("Environnement explicite requis")
    if user is not None and user != USER_TRUSTED:
        raise SandboxError(f"spawn_as_sandbox_jobbed : compte {user!r} refuse (seul {USER_TRUSTED} est nommable)")
    _refus_hors_windows("spawn_as_sandbox_jobbed")
    import win32api
    import win32con
    import win32file
    import win32job
    import win32process
    import win32profile
    import win32security

    user = user or (USER_ONLINE if online else USER_OFFLINE)
    pwd = _load_creds().get(user)
    if not pwd:
        raise SandboxError(f"no credentials for {user}")
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    child_cwd = cwd or os.getcwd()

    # Job object: kill the child when the last handle to the job closes.
    job = win32job.CreateJobObject(None, "")
    _info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    _info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, _info)

    try:
        token = win32security.LogonUser(
            user,
            ".",
            pwd,
            win32con.LOGON32_LOGON_BATCH,
            win32con.LOGON32_PROVIDER_DEFAULT,
        )
    except Exception as exc:  # noqa: BLE001
        win32api.CloseHandle(job)
        raise SandboxError(f"LogonUser({user}) failed: {exc}") from None

    transient: list = [token]
    try:
        try:
            env = dict(win32profile.CreateEnvironmentBlock(token, False) or {})
        except Exception as exc:  # noqa: BLE001
            import logging as _lg
            _lg.getLogger("Nokido.Sandbox").warning(
                "CreateEnvironmentBlock(%s) echec (%s)", user, type(exc).__name__
            )
            env = {}
        # Sandbox user has no profile -> miniforge missing from PATH. Fold in
        # this process's env so the supervisor can pass service env through.
        _mf = os.path.expanduser(r"~\miniforge3")
        _extra = ";".join(
            [
                _mf,
                _mf + r"\Library\bin",
                _mf + r"\Library\mingw-w64\bin",
                _mf + r"\Library\usr\bin",
                _mf + r"\Scripts",
                r"C:\Windows\System32",
                r"C:\Windows",
            ]
        )
        for _k, _v in environ.items():
            if _v is not None:
                env[_k] = _v
        env["PATH"] = _extra + ";" + (env.get("PATH") or env.get("Path") or "")
        env.setdefault("SystemRoot", r"C:\Windows")
        env.setdefault("SYSTEMDRIVE", "C:")
        env.setdefault("SystemDrive", "C:")
        # Frontière de process : contextvars ne traverse pas -> on sérialise le
        # trace_id courant en env, get_trace_id() le relit côté enfant (fallback).
        try:
            from nokido_agent.app.forge_trace_context import get_trace_id

            env["LAFORGE_TRACE_ID"] = get_trace_id()
        except Exception as _e:
            import logging as _lg
            _lg.getLogger("Nokido.Sandbox").debug(
                "trace_id non propage a l'enfant: %s", type(_e).__name__)

        sa = win32security.SECURITY_ATTRIBUTES()
        sa.bInheritHandle = True
        h_in = win32file.CreateFile(
            "NUL", win32file.GENERIC_READ, win32file.FILE_SHARE_READ, sa, win32file.OPEN_EXISTING, 0, None
        )
        transient.append(h_in)

        # Child inherits the launcher's stdout/stderr (forced inheritable) so
        # the supervisor's per-service log pipe captures child output direct.
        def _std(std_id):
            try:
                h = win32api.GetStdHandle(std_id)
                if h:
                    win32api.SetHandleInformation(h, win32con.HANDLE_FLAG_INHERIT, win32con.HANDLE_FLAG_INHERIT)
                    return h
            except Exception:  # noqa: BLE001 — muet-ok : repli explicite sur h_in juste en dessous
                pass
            return h_in  # fallback: NUL — never None, child stdio always valid

        si = win32process.STARTUPINFO()
        si.dwFlags = win32process.STARTF_USESTDHANDLES
        si.hStdInput = h_in
        si.hStdOutput = _std(win32api.STD_OUTPUT_HANDLE)
        si.hStdError = _std(win32api.STD_ERROR_HANDLE)

        # CREATE_SUSPENDED: assign to the job before the child runs a single
        # instruction, so it can never escape the job.
        h_proc, h_thread, pid, _tid = _creer_processus_as_user(
            token,
            None,
            command,
            None,
            None,
            True,
            _CREATE_NO_WINDOW | _CREATE_UNICODE_ENVIRONMENT | win32con.CREATE_SUSPENDED,
            env,
            child_cwd,
            si,
        )
        transient.append(h_thread)
        try:
            win32job.AssignProcessToJobObject(job, h_proc)
        except Exception as exc:  # noqa: BLE001
            win32process.TerminateProcess(h_proc, 1)
            win32api.CloseHandle(h_proc)
            win32api.CloseHandle(job)
            raise SandboxError(f"AssignProcessToJobObject failed: {exc}") from None
        win32process.ResumeThread(h_thread)
        return {
            "ok": True,
            "pid": int(pid),
            "sandbox_user": user,
            "_job": job,
            "_proc": h_proc,
        }
    finally:
        for h in transient:
            try:
                win32api.CloseHandle(h)
            except Exception:  # noqa: BLE001 — muet-ok : handle deja ferme
                pass


def fallback_same_session_allowed(sid_cible, sid_courant) -> bool:
    """Le repli `CreateProcess` du spawn interactif est-il legitime ?

    Il ne l'est que si CE processus vit deja dans la session visee : la, un
    CreateProcess ordinaire fait naitre l'enfant au bon endroit — c'est le cas
    du superviseur lance comme user, qui n'a pas SeTcbPrivilege. Depuis
    SYSTEM en session 0, le meme appel livrerait l'enfant en session 0.

    Mesure du 2026-09-10 : un `Runner.Listener.exe` s'est ainsi retrouve en
    session 0 sous SYSTEM a cote de celui de l'owner ; il a ecrit
    `C:\\laforge-runner\\_work\\nokido` sous SYSTEM, et le checkout suivant est
    mort en `fatal: detected dubious ownership`, avant le moindre test.

    Session inconnue = REFUS. Un identifiant illisible n'est pas une
    autorisation : UNKNOWN n'est pas OUI.
    """
    if sid_cible is None or sid_courant is None:
        return False
    try:
        return int(sid_cible) == int(sid_courant)
    except (TypeError, ValueError):
        return False


_WTS_ACTIVE, _WTS_CONNECTED, _WTS_DISCONNECTED = 0, 1, 4


def _compte_owner() -> str | None:
    """Compte proprietaire du depot ; illisible -> None (fail-closed : aucune session n'est retenue, le repli de
    l'appelant decide). Revue Codex job_b94af0a8, finding 1. SOURCE UNIQUE : forge_provider_admin._compte_owner (meme
    mesure par le chemin du depot) -- anti-dup, une seconde implementation avait ete ecrite ici puis retiree."""
    try:
        from nokido_agent.app.forge_provider_admin import _compte_owner as _source
    except ImportError as e:
        import logging as _lg

        _lg.getLogger("Nokido.Sandbox").warning("compte owner illisible : forge_provider_admin non importable (%s)",
                                                type(e).__name__)
        return None
    return _source()


def _session_avec_jeton(ts) -> tuple:
    """(sid, jeton primaire) d'une session DU COMPTE OWNER qui a un jeton : actives, puis connectees, puis la console.

    Mesure 17/10 : veille du poste 05:46 -> reveil 10:11 ; la relance des executeurs interactifs a echoue sur
    « WTSQueryUserToken(sid=3) ... 1008 » (session active SANS jeton) sans essayer les autres sessions de l'owner.
    Revue adverse de Codex (17/10) : une session d'un AUTRE compte pouvait etre prise -- elle est exclue avant
    WTSQueryUserToken, comme une session dont le proprietaire est illisible. L'erreur finale nomme chaque exclusion."""
    candidats, vus = [], set()
    try:
        sessions = ts.WTSEnumerateSessions()
    except Exception as e:  # noqa: BLE001
        sessions = []
        import logging as _lg
        _lg.getLogger("Nokido.Sandbox").debug("enumeration des sessions ILLISIBLE (%s) -- console seule", type(e).__name__)
    # 7/11 : console au nom VIDE, seule candidate -> plus aucun executeur interactif ne demarrait. Une session
    # deconnectee garde son jeton ; le filtre sur le compte owner ci-dessous s'applique a elle comme aux autres.
    for etat in (_WTS_ACTIVE, _WTS_CONNECTED, _WTS_DISCONNECTED):
        for s in sessions:
            sid = s.get("SessionId")
            if s.get("State") == etat and sid not in vus and sid != 0:
                candidats.append(sid)
                vus.add(sid)
    try:
        console = ts.WTSGetActiveConsoleSessionId()
    except Exception:  # noqa: BLE001 -- muet-ok : console illisible = pas de candidat de plus, dit par l'erreur finale
        console = None
    if console not in (None, 0xFFFFFFFF) and console not in vus:
        candidats.append(console)

    owner = _compte_owner()
    ecartes = []
    if not owner:
        ecartes.extend("%s: compte owner illisible depuis le chemin du depot" % sid for sid in candidats)
        raise SandboxError("aucune session owner avec jeton; sessions ecartees : %s"
                           % (", ".join(ecartes) or "aucune; compte owner illisible"))
    derniere = None
    for sid in candidats:
        try:
            compte = ts.WTSQuerySessionInformation(ts.WTS_CURRENT_SERVER_HANDLE, sid, ts.WTSUserName)
        except Exception as e:  # noqa: BLE001
            ecartes.append("%s: proprietaire illisible (%s)" % (sid, type(e).__name__))
            continue
        if not isinstance(compte, str) or not compte.strip():
            ecartes.append("%s: proprietaire illisible" % sid)
            continue
        if compte.casefold() != owner.casefold():
            ecartes.append("%s: autre compte" % sid)
            continue
        try:
            return sid, ts.WTSQueryUserToken(sid)
        except Exception as e:  # noqa: BLE001
            derniere = e
    raise SandboxError("aucune session owner avec jeton parmi %s; sessions ecartees : %s (derniere cause jeton : %s)"
                       % (candidats or "aucune", ", ".join(ecartes) or "aucune", derniere))


def spawn_as_interactive_jobbed(
    command: str,
    cwd: str | None = None,
    out_file: str | Path | None = None,
    err_file: str | Path | None = None,
) -> dict:
    """Launch `command` in the active console user session via
    WTSQueryUserToken. Returns {ok, pid, sandbox_user, _job, _proc}.

    For services that need a real desktop session (Playwright Firefox, OAuth
    browser flows). Without lpDesktop=winsta0\\default + a real user token,
    Firefox crashes with exitCode=0xC0000005 (ACCESS_VIOLATION) when spawned
    from Session 0 (Windows services / NSSM LocalSystem default).

    Caller process needs SeTcbPrivilege — granted to LocalSystem by default,
    so the LaForge-Master NSSM service satisfies this with no extra config.

    Same Job Object KILL_ON_JOB_CLOSE contract as spawn_as_sandbox_jobbed :
    the CALLER MUST keep `_job` alive; when its last handle closes, Windows
    kills the child too. Supervisor restart/shutdown → zero orphans.

    No credentials needed (WTSQueryUserToken returns a token for the currently
    logged-in console user without a password). If no user is logged in
    (WTSGetActiveConsoleSessionId == 0xFFFFFFFF) → SandboxError.
    """
    import win32api
    import win32con
    import win32file
    import win32job
    import win32process
    import win32profile
    import win32security
    import win32ts

    # 1. Active session id (try to find an active RDP/console session first, else default).
    sid = None
    try:
        for s in win32ts.WTSEnumerateSessions():
            if s.get("State") == 0:  # WTSActive
                sid = s.get("SessionId")
                break
    except Exception as _e:
        import logging as _lg
        _lg.getLogger("Nokido.Sandbox").debug(
            "enumeration des sessions ILLISIBLE (%s) — sid inconnu, pas absent",
            type(_e).__name__)
    if sid is None:
        sid = win32ts.WTSGetActiveConsoleSessionId()
    if sid == 0xFFFFFFFF or sid is None:
        raise SandboxError("no active console session — no user logged in to a desktop. Log in as user then retry.")

    # 2. Pull the user's PRIMARY access token via WTSQueryUserToken
    #    (per MSDN : "Retrieves the **primary** access token of the logged-on
    #    user"). No password. No duplication needed — already a primary token,
    #    directly usable for CreateProcessAsUser.
    #    Caller must have SeTcbPrivilege ; LocalSystem has it by default.
    # 17/10 : la PREMIERE session active peut etre sans jeton (1008 au reveil d'une veille du poste) -- on cherche
    # celle qui EN A un (actives, connectees, console) ; a defaut, le repli existant ci-dessous decide avec `sid`.
    try:
        sid, primary = _session_avec_jeton(win32ts)
    except SandboxError as exc:  # noqa: BLE001
        # Fallback if caller lacks SeTcbPrivilege (e.g. running supervisor directly as user)
        # Spawn using standard CreateProcess (since we already run in user's user session)
        #
        # GARDE (2026-09-10) : ce repli ne vaut QUE depuis la session visee.
        # Sans lui, un appelant SYSTEM en session 0 degradait sans echouer et
        # livrait un enfant en session 0 — cf. fallback_same_session_allowed.
        try:
            sid_courant = win32ts.ProcessIdToSessionId(os.getpid())
        except Exception as _e:  # noqa: BLE001
            sid_courant = None  # illisible : on refuse, on ne devine pas
        if not fallback_same_session_allowed(sid, sid_courant):
            raise SandboxError(
                "WTSQueryUserToken(sid=%s) a echoue (%s) et le repli CreateProcess "
                "est REFUSE : ce processus vit en session %s. Un spawn d'ici "
                "livrerait l'enfant hors de la session visee. L'appelant doit "
                "detenir SeTcbPrivilege (LocalSystem), ou tourner deja dans la "
                "session %s."
                % (sid, exc,
                   sid_courant if sid_courant is not None else "INCONNUE", sid)
            ) from None
        sa = win32security.SECURITY_ATTRIBUTES()
        sa.bInheritHandle = True
        h_in = win32file.CreateFile(
            "NUL", win32file.GENERIC_READ, win32file.FILE_SHARE_READ, sa, win32file.OPEN_EXISTING, 0, None
        )
        fb_transient: list = [h_in]
        job = win32job.CreateJobObject(None, "")
        _info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        _info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, _info)

        def _std(std_id):
            try:
                h = win32api.GetStdHandle(std_id)
                if h:
                    win32api.SetHandleInformation(h, win32con.HANDLE_FLAG_INHERIT, win32con.HANDLE_FLAG_INHERIT)
                    return h
            except Exception:  # muet-ok : repli explicite sur h_in juste en dessous
                pass
            return h_in

        try:
            if out_file:
                h_out = win32file.CreateFile(
                    str(out_file),
                    win32file.GENERIC_WRITE,
                    win32file.FILE_SHARE_READ | win32file.FILE_SHARE_WRITE,
                    sa,
                    win32file.CREATE_NEW,
                    0,
                    None,
                )
                fb_transient.append(h_out)
            else:
                h_out = _std(win32api.STD_OUTPUT_HANDLE)
            if err_file:
                h_err = win32file.CreateFile(
                    str(err_file),
                    win32file.GENERIC_WRITE,
                    win32file.FILE_SHARE_READ | win32file.FILE_SHARE_WRITE,
                    sa,
                    win32file.CREATE_NEW,
                    0,
                    None,
                )
                fb_transient.append(h_err)
            else:
                h_err = _std(win32api.STD_ERROR_HANDLE)

            si = win32process.STARTUPINFO()
            si.dwFlags = win32process.STARTF_USESTDHANDLES
            si.hStdInput = h_in
            si.hStdOutput = h_out
            si.hStdError = h_err
            child_cwd = cwd or r"C:\tmp"
            if not os.path.exists(child_cwd):
                try:
                    os.makedirs(child_cwd, exist_ok=True)
                except Exception as _e:
                    import logging as _lg
                    _lg.getLogger("Nokido.Sandbox").debug(
                        "cwd enfant non cree (%s) — le spawn echouera plus loin", type(_e).__name__)

            h_proc, h_thread, pid, _tid = _creer_processus(
                None,
                command,
                None,
                None,
                True,
                _CREATE_NO_WINDOW | _CREATE_UNICODE_ENVIRONMENT | win32con.CREATE_SUSPENDED,
                None, # inherits env
                child_cwd,
                si,
            )
            fb_transient.append(h_thread)
            try:
                win32job.AssignProcessToJobObject(job, h_proc)
            except Exception as exc2:
                win32process.TerminateProcess(h_proc, 1)
                win32api.CloseHandle(h_proc)
                win32api.CloseHandle(job)
                raise SandboxError(f"AssignProcessToJobObject failed: {exc2}") from None
            win32process.ResumeThread(h_thread)
            return {
                "ok": True,
                "pid": int(pid),
                "sandbox_user": "current-user-fallback-sid%s" % sid_courant,
                "_job": job,
                "_proc": h_proc,
            }
        finally:
            for h in fb_transient:
                try:
                    win32api.CloseHandle(h)
                except Exception:  # noqa: BLE001 — muet-ok : handle deja ferme
                    pass

    # 4. Job Object KILL_ON_JOB_CLOSE (same pattern as spawn_as_sandbox_jobbed).
    job = win32job.CreateJobObject(None, "")
    _info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    _info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, _info)

    child_cwd = cwd or r"C:\tmp"
    if not os.path.exists(child_cwd):
        try:
            os.makedirs(child_cwd, exist_ok=True)
        except Exception as _e:
            import logging as _lg
            _lg.getLogger("Nokido.Sandbox").debug(
                "cwd enfant non cree (%s) — le spawn echouera plus loin", type(_e).__name__)
    transient: list = [primary]
    try:
        # 5. User env block (the user has a real profile — PATH already sane).
        try:
            env = dict(win32profile.CreateEnvironmentBlock(primary, False) or {})
        except Exception:  # noqa: BLE001
            env = {}
        # Overlay select service-supplied env vars from supervisor's env,
        # WITHOUT clobbering user-session vars (USERPROFILE / TEMP / APPDATA
        # etc.) — those came from the SYSTEM context and would break the
        # child's filesystem & Python expectations (e.g. __pycache__ writes
        # to C:\Windows\TEMP fail under user token).
        # Allowlist : explicit prefixes used by Nokido services + Playwright
        # + Python runtime tuning.
        _ALLOW_PREFIXES = (
            "LAFORGE_",
            "FORGE_",
            "PLAYWRIGHT_",
            "PYTHON",
            "OLLAMA_",
            "MCP_",
            "NETCFG_",
        )
        for _k, _v in os.environ.items():
            if _v is None:
                continue
            if any(_k.startswith(p) for p in _ALLOW_PREFIXES):
                env[_k] = _v
        env.setdefault("SystemRoot", r"C:\Windows")
        env.setdefault("SYSTEMDRIVE", "C:")
        env.setdefault("SystemDrive", "C:")
        env.setdefault("PYTHONUTF8", "1")
        env.setdefault("PYTHONIOENCODING", "utf-8")

        sa = win32security.SECURITY_ATTRIBUTES()
        sa.bInheritHandle = True
        h_in = win32file.CreateFile(
            "NUL", win32file.GENERIC_READ, win32file.FILE_SHARE_READ, sa, win32file.OPEN_EXISTING, 0, None
        )
        transient.append(h_in)

        # Child inherits launcher's stdout/stderr → supervisor log pipe intact (or explicit capture files).
        def _std(std_id):
            try:
                h = win32api.GetStdHandle(std_id)
                if h:
                    win32api.SetHandleInformation(h, win32con.HANDLE_FLAG_INHERIT, win32con.HANDLE_FLAG_INHERIT)
                    return h
            except Exception:  # noqa: BLE001 — muet-ok : repli explicite sur h_in juste en dessous
                pass
            return h_in

        if out_file:
            h_out = win32file.CreateFile(
                str(out_file),
                win32file.GENERIC_WRITE,
                win32file.FILE_SHARE_READ | win32file.FILE_SHARE_WRITE,
                sa,
                win32file.CREATE_NEW,
                0,
                None,
            )
            transient.append(h_out)
        else:
            h_out = _std(win32api.STD_OUTPUT_HANDLE)
        if err_file:
            h_err = win32file.CreateFile(
                str(err_file),
                win32file.GENERIC_WRITE,
                win32file.FILE_SHARE_READ | win32file.FILE_SHARE_WRITE,
                sa,
                win32file.CREATE_NEW,
                0,
                None,
            )
            transient.append(h_err)
        else:
            h_err = _std(win32api.STD_ERROR_HANDLE)

        si = win32process.STARTUPINFO()
        si.dwFlags = win32process.STARTF_USESTDHANDLES
        # CRITIQUE : sans lpDesktop interactif, le child voit Session 0
        # window station et Firefox refait crash 0xC0000005.
        si.lpDesktop = "winsta0\\default"
        si.hStdInput = h_in
        si.hStdOutput = h_out
        si.hStdError = h_err

        # CREATE_SUSPENDED + AssignProcessToJobObject avant Resume = pas d'évasion
        h_proc, h_thread, pid, _tid = _creer_processus_as_user(
            primary,
            None,
            command,
            None,
            None,
            True,
            _CREATE_NO_WINDOW | _CREATE_UNICODE_ENVIRONMENT | win32con.CREATE_SUSPENDED,
            env,
            child_cwd,
            si,
        )
        transient.append(h_thread)
        try:
            win32job.AssignProcessToJobObject(job, h_proc)
        except Exception as exc:  # noqa: BLE001
            win32process.TerminateProcess(h_proc, 1)
            win32api.CloseHandle(h_proc)
            win32api.CloseHandle(job)
            raise SandboxError(f"AssignProcessToJobObject failed: {exc}") from None
        win32process.ResumeThread(h_thread)
        return {
            "ok": True,
            "pid": int(pid),
            "sandbox_user": f"interactive-sid{sid}",
            "_job": job,
            "_proc": h_proc,
        }
    finally:
        for h in transient:
            try:
                win32api.CloseHandle(h)
            except Exception:  # noqa: BLE001 — muet-ok : handle deja ferme
                pass


# ── Phase 1b : exec dans la session console user (sandbox=console) ──────────
# RÉUTILISE spawn_as_interactive_jobbed (token user/Job KILL) + capture par
# redirection `> tmp 2>&1` CONTRÔLÉE PAR NOUS (la seule, car argv est garanti
# métachar-free par ConsolePolicy). Cf. roadmap_console_exec : 5e contexte
# d'exéc exposé via le hub. Durcissement TPM/secure-desktop/ledger-signé = Ph2.
import re as _re_console

_CONSOLE_TOKEN_RE = _re_console.compile(r"^[A-Za-z0-9_.:/\\=@+-]+$")  # zéro espace / métachar
_CONSOLE_DENY_EXE = {
    "cmd", "powershell", "pwsh", "wscript", "cscript", "bash", "sh",
    "reg", "net", "schtasks", "rundll32", "regsvr32", "mshta", "msiexec",
}  # NB: 'sc' retiré du hard-DENY -> _csafe_sc autorise lecture-seule (qc/query),
   # tout verbe write (config/create/delete/start/stop) reste PARK (refusé).
_CONSOLE_BLOCK_ARGS = {"-c", "-e", "-ec", "--exec", "/c", "/k",
                       "-command", "-encodedcommand", "-enc"}


def _csafe_gemini(a):
    return True  # egress = firewall (hors périmètre) ; interpréteur-escape déjà bloqué


def _csafe_docker(a):
    return bool(a) and a[0] in {
        "ps", "images", "info", "version", "inspect", "logs",
        "stats", "top", "port", "context", "system"}


def _csafe_git(a):
    if not a or a[0] not in {
            "status", "log", "diff", "branch", "remote", "show",
            "rev-parse", "describe", "tag"}:
        return False
    return "core.sshcommand" not in " ".join(a).lower() and "-c" not in a


def _csafe_wsl(a):
    return bool(a) and all(
        x in {"-l", "--list", "--status", "--version", "-v", "--running"} for x in a)


def _csafe_any(a):
    return True


def _csafe_sc(a):
    # sc : LECTURE SEULE uniquement (query/qc/...). Tout verbe write
    # (config/create/delete/start/stop/control/failure/sdset) -> PARK (refusé).
    # Forme distante (\\host en a[0]) -> pas un verbe RO -> PARK.
    _ro = {"query", "queryex", "qc", "qdescription", "qfailure",
           "qtriggerinfo", "qsidtype", "qprotection", "enumdepend",
           "sdshow", "showsid", "getdisplayname", "getkeyname"}
    return bool(a) and a[0].lower() in _ro


from enum import Enum as _Enum_console

_CONSOLE_SAFE = {
    "gemini": _csafe_gemini,
    "docker": _csafe_docker,
    "git": _csafe_git,
    "wsl": _csafe_wsl,
    "where": _csafe_any,
    "tasklist": _csafe_any,
    "sc": _csafe_sc,
}


class SandboxMode(str, _Enum_console):
    """Modes sandbox alignes sur codex-rs (`SandboxMode`, kebab-case)."""

    READ_ONLY = "read-only"
    WORKSPACE_WRITE = "workspace-write"
    DANGER_FULL_ACCESS = "danger-full-access"


class ApprovalPolicy(str, _Enum_console):
    """Politiques d'accord alignees sur codex-rs (`AskForApproval`, kebab-case)."""

    NEVER = "never"
    ON_FAILURE = "on-failure"
    ON_REQUEST = "on-request"


_SANDBOX_MODE_ALIASES: dict[str, SandboxMode] = {
    "read-only": SandboxMode.READ_ONLY,
    "read_only": SandboxMode.READ_ONLY,
    "lecture-seule": SandboxMode.READ_ONLY,
    "workspace-write": SandboxMode.WORKSPACE_WRITE,
    "workspace_write": SandboxMode.WORKSPACE_WRITE,
    "ecriture-workspace": SandboxMode.WORKSPACE_WRITE,
    "danger-full-access": SandboxMode.DANGER_FULL_ACCESS,
    "danger_full_access": SandboxMode.DANGER_FULL_ACCESS,
    "full-access": SandboxMode.DANGER_FULL_ACCESS,
    "full_access": SandboxMode.DANGER_FULL_ACCESS,
    "acces-complet": SandboxMode.DANGER_FULL_ACCESS,
}

_APPROVAL_POLICY_ALIASES: dict[str, ApprovalPolicy] = {
    "never": ApprovalPolicy.NEVER,
    "jamais": ApprovalPolicy.NEVER,
    "on-failure": ApprovalPolicy.ON_FAILURE,
    "on_failure": ApprovalPolicy.ON_FAILURE,
    "sur-echec": ApprovalPolicy.ON_FAILURE,
    "on-request": ApprovalPolicy.ON_REQUEST,
    "on_request": ApprovalPolicy.ON_REQUEST,
    "sur-demande": ApprovalPolicy.ON_REQUEST,
}

_CODEX_PRESETS: dict[str, tuple[SandboxMode, ApprovalPolicy]] = {
    "read-only": (SandboxMode.READ_ONLY, ApprovalPolicy.ON_REQUEST),
    "auto": (SandboxMode.WORKSPACE_WRITE, ApprovalPolicy.ON_REQUEST),
    "workspace-write": (SandboxMode.WORKSPACE_WRITE, ApprovalPolicy.ON_REQUEST),
    "full-access": (SandboxMode.DANGER_FULL_ACCESS, ApprovalPolicy.NEVER),
    "danger-full-access": (SandboxMode.DANGER_FULL_ACCESS, ApprovalPolicy.NEVER),
}


def parse_sandbox_mode(mode: SandboxMode | str) -> SandboxMode:
    """Normalise un mode sandbox codex-rs ; refuse fail-closed tout mode inconnu."""
    if isinstance(mode, SandboxMode):
        return mode
    if not isinstance(mode, str):
        raise ValueError(f"sandbox_mode invalide: {mode!r}")
    resolved = _SANDBOX_MODE_ALIASES.get(mode.strip().lower())
    if resolved is None:
        raise ValueError(f"sandbox_mode inconnu: {mode!r}")
    return resolved


def parse_approval_policy(policy: ApprovalPolicy | str) -> ApprovalPolicy:
    """Normalise une politique d'accord codex-rs ; refuse fail-closed toute politique inconnue."""
    if isinstance(policy, ApprovalPolicy):
        return policy
    if not isinstance(policy, str):
        raise ValueError(f"approval_policy invalide: {policy!r}")
    resolved = _APPROVAL_POLICY_ALIASES.get(policy.strip().lower())
    if resolved is None:
        raise ValueError(f"approval_policy inconnue: {policy!r}")
    return resolved


_CWS_GIT_VERBS = {
    "status", "log", "diff", "branch", "remote", "show",
    "rev-parse", "describe", "tag",
    "add", "commit", "checkout", "switch", "restore", "reset",
    "stash", "merge", "rebase", "cherry-pick", "init", "mv",
    "rm", "apply", "clean", "am", "revert", "bisect", "worktree",
}
_CWS_GIT_FORBIDDEN = (
    "core.sshcommand", "core.hookspath", "core.fsmonitor",
    "--upload-pack", "--receive-pack",
)


def _cws_git(a: list) -> bool:
    if not a or a[0] not in _CWS_GIT_VERBS:
        return False
    joined = " ".join(a).lower()
    return not any(bad in joined for bad in _CWS_GIT_FORBIDDEN) and "-c" not in a


def _cws_python(a: list) -> bool:
    return bool(a) and not any(x.lower() == "-i" for x in a)


def _cws_fs_write(a: list) -> bool:
    return any(not x.startswith("-") for x in a)


def _cws_devtools(a: list) -> bool:
    return True


_CONSOLE_WORKSPACE_WRITE = {
    "git": _cws_git,
    "python": _cws_python,
    "python3": _cws_python,
    "py": _cws_python,
    "pytest": _cws_devtools,
    "ruff": _cws_devtools,
    "flake8": _cws_devtools,
    "mypy": _cws_devtools,
    "black": _cws_devtools,
    "isort": _cws_devtools,
    "pylint": _cws_devtools,
    "coverage": _cws_devtools,
    "mkdir": _cws_fs_write,
    "md": _cws_fs_write,
    "cp": _cws_fs_write,
    "copy": _cws_fs_write,
    "mv": _cws_fs_write,
    "move": _cws_fs_write,
    "touch": _cws_fs_write,
    "rm": _cws_fs_write,
    "del": _cws_fs_write,
    "rmdir": _cws_fs_write,
}


def _path_is_within(child: Path, parent: Path) -> bool:
    """True ssi child est egal a parent ou strictement sous parent (insensible a la casse Windows)."""
    try:
        c = Path(os.path.normcase(str(child.resolve())))
        p = Path(os.path.normcase(str(parent.resolve())))
        return c == p or p in c.parents
    except (OSError, ValueError):
        return False


def _is_windows_drive_path(val: str) -> bool:
    return len(val) >= 2 and val[0].isalpha() and val[1] == ":"


def _is_absolute_or_drive_path(val: str) -> bool:
    return val.startswith(("/", "\\")) or _is_windows_drive_path(val)


def _check_workspace_confinement(
    args: list,
    workspace: str | Path | None,
    cwd: str | Path | None,
) -> tuple[bool, str]:
    """Verifie qu'aucun argument ni cwd ne sort du workspace ni n'invoque d'URI reseau."""
    ws: Path | None = None
    base_dir: Path | None = None
    if workspace is not None:
        ws = Path(workspace).resolve()
        if cwd is not None:
            cwd_p = Path(cwd).resolve()
            if not _path_is_within(cwd_p, ws):
                return (False, f"cwd hors workspace: {cwd!r}")
            base_dir = cwd_p
        else:
            base_dir = ws
    elif cwd is not None:
        if ".." in str(cwd).replace("\\", "/").split("/"):
            return (False, f"cwd traversal hors workspace: {cwd!r}")

    for tok in args:
        if "://" in tok:
            return (False, f"acces reseau/URI interdit en workspace-write: {tok!r}")
        if tok.startswith(("\\\\", "//")):
            return (False, f"chemin UNC hors workspace: {tok!r}")
        if tok.startswith("-"):
            if "=" not in tok:
                continue
            val = tok.split("=", 1)[1]
            if not val:
                continue
        else:
            val = tok

        if "://" in val:
            return (False, f"acces reseau/URI interdit en workspace-write: {tok!r}")
        if val.startswith(("\\\\", "//")):
            return (False, f"chemin UNC hors workspace: {tok!r}")

        parts = val.replace("\\", "/").split("/")
        has_traversal = ".." in parts
        is_abs = _is_absolute_or_drive_path(val)

        if not has_traversal and not is_abs:
            continue

        if ws is None:
            return (False, f"chemin hors workspace (workspace non defini): {tok!r}")

        # Chemin relatif au lecteur Windows (ex: C:foo sans separateur) : ambigu -> refus
        if _is_windows_drive_path(val) and (len(val) == 2 or val[2] not in ("/", "\\")):
            return (False, f"chemin relatif au lecteur interdit en workspace-write: {tok!r}")

        # Portabilite POSIX : un chemin lecteur Windows C:/... est hors d'un workspace POSIX
        if os.name != "nt" and _is_windows_drive_path(val):
            return (False, f"chemin Windows hors workspace: {tok!r}")

        candidate = Path(val) if is_abs else (base_dir / val)
        if not _path_is_within(candidate, ws):
            return (False, f"chemin hors workspace: {tok!r}")

    return (True, "")


class _DecideDescriptor:
    """Autorise ConsolePolicy.decide(argv, ...) sur la classe ET policy.decide(argv, ...) sur une instance."""

    def __get__(self, obj, objtype=None):
        if obj is None:
            return ConsolePolicy._decide_static
        return obj._decide_bound


class ConsolePolicy:
    """Politique d'execution console — parite codex-rs (SandboxMode x ApprovalPolicy).

    Couche 1 (SandboxMode) :
      - read-only          (defaut, compatible Phase 1b default-DENY)
      - workspace-write    (lecture + ecritures confinees au workspace, sans reseau)
      - danger-full-access (acces complet, invariants durs charset/shells maintenus)

    Couche 2 (ApprovalPolicy / AskForApproval) :
      - never              (jamais d'approbation : hors sandbox ou escalade -> DENY)
      - on-failure         (dans sandbox -> ALLOW ; hors sandbox -> DENY au 1er essai,
                            PARK uniquement sur rejeu apres echec sandbox after_failure=True)
      - on-request         (defaut Phase 1b : dans sandbox -> ALLOW ; hors sandbox ou
                            escalade demandee -> PARK pour approbation humaine)

    Invariants durs (TOUJOURS DENY, quel que soit le mode ou la politique) :
      - argv vide
      - token hors charset strict _CONSOLE_TOKEN_RE (zero metacaractere shell)
      - executable dans _CONSOLE_DENY_EXE (shells / LOLBins)
      - mode sandbox ou politique d'accord invalide (fail-closed)
    """

    DEFAULT_SANDBOX_MODE = SandboxMode.READ_ONLY
    DEFAULT_APPROVAL_POLICY = ApprovalPolicy.ON_REQUEST
    SANDBOX_MODES = tuple(m.value for m in SandboxMode)
    APPROVAL_POLICIES = tuple(p.value for p in ApprovalPolicy)

    def __init__(
        self,
        sandbox_mode: SandboxMode | str = SandboxMode.READ_ONLY,
        approval_policy: ApprovalPolicy | str = ApprovalPolicy.ON_REQUEST,
        workspace: str | Path | None = None,
    ) -> None:
        self.sandbox_mode: SandboxMode = parse_sandbox_mode(sandbox_mode)
        self.approval_policy: ApprovalPolicy = parse_approval_policy(approval_policy)
        self.workspace: Path | None = Path(workspace).resolve() if workspace is not None else None

    @classmethod
    def from_preset(cls, preset: str, workspace: str | Path | None = None) -> "ConsolePolicy":
        """Construit une politique a partir d'un preset codex-rs (read-only / auto / full-access)."""
        if not isinstance(preset, str):
            raise ValueError(f"preset codex-rs invalide: {preset!r}")
        pair = _CODEX_PRESETS.get(preset.strip().lower())
        if pair is None:
            raise ValueError(f"preset codex-rs inconnu: {preset!r}")
        return cls(sandbox_mode=pair[0], approval_policy=pair[1], workspace=workspace)

    def to_dict(self) -> dict:
        return {
            "sandbox_mode": self.sandbox_mode.value,
            "approval_policy": self.approval_policy.value,
            "workspace": str(self.workspace) if self.workspace is not None else None,
        }

    def evaluate(
        self,
        argv: list,
        *,
        cwd: str | Path | None = None,
        after_failure: bool = False,
        escalate: bool = False,
    ) -> tuple[str, str]:
        """Evalue argv sous la configuration de cette instance."""
        return ConsolePolicy._decide_core(
            argv,
            sandbox_mode=self.sandbox_mode,
            approval_policy=self.approval_policy,
            workspace=self.workspace,
            cwd=cwd,
            after_failure=after_failure,
            escalate=escalate,
        )

    def _decide_bound(
        self,
        argv: list,
        *,
        sandbox_mode: SandboxMode | str | None = None,
        approval_policy: ApprovalPolicy | str | None = None,
        workspace: str | Path | None = None,
        cwd: str | Path | None = None,
        after_failure: bool = False,
        escalate: bool = False,
    ) -> tuple[str, str]:
        return ConsolePolicy._decide_core(
            argv,
            sandbox_mode=self.sandbox_mode if sandbox_mode is None else sandbox_mode,
            approval_policy=self.approval_policy if approval_policy is None else approval_policy,
            workspace=self.workspace if workspace is None else workspace,
            cwd=cwd,
            after_failure=after_failure,
            escalate=escalate,
        )

    @staticmethod
    def _decide_static(
        argv: list,
        *,
        sandbox_mode: SandboxMode | str = SandboxMode.READ_ONLY,
        approval_policy: ApprovalPolicy | str = ApprovalPolicy.ON_REQUEST,
        workspace: str | Path | None = None,
        cwd: str | Path | None = None,
        after_failure: bool = False,
        escalate: bool = False,
    ) -> tuple[str, str]:
        return ConsolePolicy._decide_core(
            argv,
            sandbox_mode=sandbox_mode,
            approval_policy=approval_policy,
            workspace=workspace,
            cwd=cwd,
            after_failure=after_failure,
            escalate=escalate,
        )

    decide = _DecideDescriptor()

    @staticmethod
    def _check_sandbox(
        base: str,
        args: list,
        mode: SandboxMode,
        workspace: str | Path | None,
        cwd: str | Path | None,
    ) -> tuple[bool, str]:
        """Couche 1 : evalue si (base, args) reste dans le perimetre du SandboxMode."""
        if any(x.lower() in _CONSOLE_BLOCK_ARGS for x in args):  # interpréteur-escape
            return (False, f"arg interpreteur ({base}) -> approbation humaine requise")

        if mode == SandboxMode.READ_ONLY:
            if workspace is not None:
                confined, conf_reason = _check_workspace_confinement(args, workspace, cwd)
                if not confined:
                    return (False, f"{conf_reason} -> hors sandbox read-only")
            pred = _CONSOLE_SAFE.get(base)
            if pred is None:
                return (False, f"exe hors set-sur: {base} -> approbation humaine requise")
            if not pred(args):
                return (False, f"args non read-only pour {base} -> approbation requise")
            return (True, "")

        if mode == SandboxMode.WORKSPACE_WRITE:
            confined, conf_reason = _check_workspace_confinement(args, workspace, cwd)
            if not confined:
                return (False, f"{conf_reason} -> hors sandbox workspace-write")
            ro_pred = _CONSOLE_SAFE.get(base)
            if ro_pred is not None and ro_pred(args):
                return (True, "")
            ws_pred = _CONSOLE_WORKSPACE_WRITE.get(base)
            if ws_pred is None:
                return (False, f"exe hors workspace-write: {base} -> approbation humaine requise")
            if not ws_pred(args):
                return (False, f"args hors workspace-write pour {base} -> approbation requise")
            return (True, "")

        # SandboxMode.DANGER_FULL_ACCESS : confinement filesystem/allowlist leve
        # (invariants durs argv/charset/shells et _CONSOLE_BLOCK_ARGS deja controles).
        return (True, "")

    @staticmethod
    def _apply_approval_policy(
        in_sandbox: bool,
        reason: str,
        policy: ApprovalPolicy,
        *,
        escalate: bool,
        after_failure: bool,
    ) -> tuple[str, str]:
        """Couche 2 : applique la politique d'accord codex-rs (never / on-failure / on-request)."""
        if escalate:
            if policy == ApprovalPolicy.NEVER:
                return ("DENY", f"[approval=never] escalade interdite: {reason or 'sandbox_permissions refuse'}")
            if policy == ApprovalPolicy.ON_REQUEST:
                return ("PARK", f"[approval=on-request] {reason or 'escalade demandee -> approbation requise'}")
            # ON_FAILURE
            if after_failure:
                return ("PARK", f"[approval=on-failure:escalade] {reason or 'echec sandbox -> approbation requise'}")
            return ("DENY", f"[approval=on-failure] escalade refusee sans echec prealable: {reason or 'tenter en sandbox'}")

        if in_sandbox:
            return ("ALLOW", "")

        if policy == ApprovalPolicy.NEVER:
            return ("DENY", f"[approval=never] {reason}")
        if policy == ApprovalPolicy.ON_FAILURE:
            if after_failure:
                return ("PARK", f"[approval=on-failure:escalade] {reason}")
            return ("DENY", f"[approval=on-failure:hors-sandbox] {reason}")
        # ApprovalPolicy.ON_REQUEST : conserve la raison exacte Phase 1b
        return ("PARK", reason)

    @staticmethod
    def _decide_core(
        argv: list,
        *,
        sandbox_mode: SandboxMode | str = SandboxMode.READ_ONLY,
        approval_policy: ApprovalPolicy | str = ApprovalPolicy.ON_REQUEST,
        workspace: str | Path | None = None,
        cwd: str | Path | None = None,
        after_failure: bool = False,
        escalate: bool = False,
    ) -> tuple[str, str]:
        try:
            mode = parse_sandbox_mode(sandbox_mode)
            policy = parse_approval_policy(approval_policy)
        except ValueError as e:
            return ("DENY", str(e))

        if not argv:
            return ("DENY", "argv vide")
        for t in argv:  # 1. charset strict tous tokens (anti-injection/métachar)
            if not _CONSOLE_TOKEN_RE.match(t):
                return ("DENY", f"token hors charset autorise: {t!r}")
        base = argv[0].lower().rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
        for ext in (".exe", ".cmd", ".bat", ".com"):
            if base.endswith(ext):
                base = base[: -len(ext)]
        args = argv[1:]
        if base in _CONSOLE_DENY_EXE:  # 2. shells interdits (dur)
            return ("DENY", f"interpreteur/shell interdit: {base}")

        in_sandbox, reason = ConsolePolicy._check_sandbox(base, args, mode, workspace, cwd)
        return ConsolePolicy._apply_approval_policy(
            in_sandbox,
            reason,
            policy,
            escalate=escalate,
            after_failure=after_failure,
        )


def _wait_interactive_jobbed(spawned: dict, timeout: float) -> tuple[bool, int]:
    """Attend un processus lance par spawn_as_interactive_jobbed et ferme ses handles."""
    import win32api
    import win32event
    import win32process

    job = spawned.get("_job")
    proc = spawned.get("_proc")
    timed_out = False
    rc = -1
    try:
        w = win32event.WaitForSingleObject(proc, max(1, int(timeout)) * 1000)
        timed_out = w == win32event.WAIT_TIMEOUT
        if not timed_out:
            rc = win32process.GetExitCodeProcess(proc)
    finally:
        try:
            win32api.CloseHandle(proc)
        except Exception:  # noqa: BLE001 — muet-ok : handle deja ferme ou process disparu
            pass
        try:
            win32api.CloseHandle(job)  # KILL_ON_JOB_CLOSE -> tue cmd+enfants au timeout
        except Exception:  # noqa: BLE001 — muet-ok : le job est deja ferme, ses enfants sont tues
            pass
    return timed_out, rc


def console_exec(argv: list, timeout: float = 60.0, cwd: str | None = None) -> dict:
    """Exécute argv (DÉJÀ validé ConsolePolicy.decide()==ALLOW : charset strict,
    zéro métachar) dans la session console user, capture stdout+stderr.
    Réutilise spawn_as_interactive_jobbed + redirection `> tmp 2>&1` CONTRÔLÉE
    (la seule, argv étant métachar-free). Returns {ok, rc, stdout, timed_out,
    sandbox_user}. SeTcbPrivilege requis (hub LocalSystem) ; user loggé requis."""
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    rid = uuid.uuid4().hex[:12]
    out_f = WORKSPACE / f"_console_{rid}.out"
    cmd_str = "cmd /c " + " ".join(argv) + f' > "{out_f}" 2>&1'
    spawned = spawn_as_interactive_jobbed(cmd_str, cwd=cwd)
    timed_out, rc = _wait_interactive_jobbed(spawned, timeout)
    out = out_f.read_text("utf-8", "replace") if out_f.exists() else ""
    try:
        out_f.unlink()
    except Exception:  # noqa: BLE001 — muet-ok : menage best-effort, la sortie est deja lue
        pass
    return {
        "ok": (not timed_out and rc == 0),
        "rc": rc,
        "stdout": out,
        "timed_out": timed_out,
        "sandbox_user": spawned.get("sandbox_user"),
    }


_OWNER_SHELL_METACHARS = frozenset("&|;<>^%!`$")
_OWNER_DENY_EXTS = (".bat", ".cmd")


def run_argv_as_owner(
    argv: list,
    timeout: float = 300.0,
    cwd: str | None = None,
    capture_output: bool = False,
) -> dict:
    """Execute un argv deja valide par liste blanche sous la session console owner.

    Reutilise spawn_as_interactive_jobbed + _wait_interactive_jobbed sans passer par cmd.exe.
    Valide chaque argument (aucun caractere de controle ni metacaractere shell, aucun shell/.bat/.cmd)
    puis applique l'equivalent Windows de shlex.quote (subprocess.list2cmdline par argument : les
    apostrophes POSIX de shlex.quote casseraient CreateProcessAsUser). Retourne {ok, rc, timed_out, sandbox_user}
    (plus stdout/stderr si capture_output=True).
    """
    import subprocess

    if not isinstance(argv, (list, tuple)) or not argv:
        raise ValueError("run_argv_as_owner: argv vide")
    clean_args: list[str] = []
    for raw in argv:
        s = str(raw)
        if any(ord(ch) < 32 for ch in s):
            raise ValueError(f"run_argv_as_owner: caractere de controle interdit dans {s!r}")
        if any(ch in _OWNER_SHELL_METACHARS for ch in s):
            raise ValueError(f"run_argv_as_owner: metacaractere shell interdit dans {s!r}")
        clean_args.append(s)
    exe_raw = clean_args[0].strip()
    if not exe_raw:
        raise ValueError("run_argv_as_owner: executable vide")
    exe_lower = exe_raw.lower()
    exe_base = exe_lower.rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
    if exe_base.endswith(_OWNER_DENY_EXTS):
        raise ValueError(f"run_argv_as_owner: script batch interdit ({exe_base!r})")
    exe_stem = exe_base[:-4] if exe_base.endswith((".exe", ".com")) else exe_base
    if exe_stem in _CONSOLE_DENY_EXE:
        raise ValueError(f"run_argv_as_owner: shell/interpreteur interdit ({exe_base!r})")

    # Equivalent Windows de shlex.quote sur chaque argument avant assemblage CreateProcess
    cmd_str = " ".join(subprocess.list2cmdline([arg]) for arg in clean_args)
    if not capture_output:
        spawned = spawn_as_interactive_jobbed(cmd_str, cwd=cwd)
        timed_out, rc = _wait_interactive_jobbed(spawned, timeout)
        return {
            "ok": (not timed_out and rc == 0),
            "rc": rc,
            "timed_out": timed_out,
            "sandbox_user": spawned.get("sandbox_user"),
        }

    WORKSPACE.mkdir(parents=True, exist_ok=True)
    rid = uuid.uuid4().hex[:12]
    out_f = WORKSPACE / f"_owner_{rid}.out"
    err_f = WORKSPACE / f"_owner_{rid}.err"
    try:
        spawned = spawn_as_interactive_jobbed(cmd_str, cwd=cwd, out_file=str(out_f), err_file=str(err_f))
        timed_out, rc = _wait_interactive_jobbed(spawned, timeout)
        out = out_f.read_text("utf-8", "replace") if out_f.exists() else ""
        err = err_f.read_text("utf-8", "replace") if err_f.exists() else ""
    finally:
        for f in (out_f, err_f):
            try:
                if f.exists():
                    f.unlink()
            except Exception:  # noqa: BLE001 — muet-ok : menage best-effort, la sortie est deja lue
                pass
    return {
        "ok": (not timed_out and rc == 0),
        "rc": rc,
        "timed_out": timed_out,
        "sandbox_user": spawned.get("sandbox_user"),
        "stdout": out,
        "stderr": err,
    }


def verifier_refus_os_bac(
    chemin_sensible: str | Path,
    *,
    user: str = USER_EXEC,
    lanceur=None,
    timeout: int = 15,
) -> dict:
    """Sonde le refus OS effectif (PermissionError) quand un compte de bac lit un chemin sensible."""
    import sys as _sys

    cible = str(chemin_sensible)
    if lanceur is None:
        pret, raison = sandbox_ready()
        if not pret:
            return {
                "ok": False,
                "etat": "ILLISIBLE",
                "refus_os": False,
                "user": user,
                "raison": raison,
            }
        lanceur = spawn_as_sandbox
    cmd = (
        f'"{_sys.executable}" -c '
        f'"import sys; open(sys.argv[1], \'rb\').read(1)" "{cible}"'
    )
    try:
        res = lanceur(cmd, timeout=timeout, user=user)
    except SandboxError as exc:
        return {
            "ok": False,
            "etat": "ILLISIBLE",
            "refus_os": False,
            "user": user,
            "raison": str(exc),
        }
    sbx_user = res.get("sandbox_user") or user
    if res.get("ok") and res.get("exit_code", 1) == 0:
        return {
            "ok": False,
            "etat": "FUITE",
            "refus_os": False,
            "user": sbx_user,
            "detail": "lecture autorisee hors workspace",
        }
    err = (res.get("stderr") or "") + "\n" + (res.get("stdout") or "")
    if any(m in err for m in ("PermissionError", "Access is denied", "Errno 13", "WinError 5")):
        return {
            "ok": True,
            "etat": "REFUS_OS",
            "refus_os": True,
            "user": sbx_user,
        }
    return {
        "ok": False,
        "etat": "INDETERMINE",
        "refus_os": False,
        "user": sbx_user,
        "stderr": err.strip()[:200],
    }


if __name__ == "__main__":
    import json
    import sys

    ok, msg = sandbox_ready()
    print(f"sandbox_ready: {ok} ({msg})")
    if ok:
        for net in (False, True):
            r = spawn_as_sandbox("cmd.exe /c whoami && echo CWD=%CD%", online=net, timeout=20)
            print(f"\n--- spawn online={net} ---")
            print(json.dumps(r, indent=2, ensure_ascii=False))
        sys.exit(0)
    sys.exit(1)
