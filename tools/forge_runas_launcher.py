"""forge_runas_launcher.py — de-privilege + Job-Object launcher for the
Nokido supervisor `runAs` field.

The Deno supervisor (proxy_deno/core/supervisor.ts) spawns THIS wrapper for
any service whose ServiceDef carries one of :
  sandbox-online  — LaForgeSbxOnline low-priv user (loopback + outbound)
  sandbox-offline — LaForgeSbxOffline low-priv user (loopback only)
  interactive     — active console user session via WTSQueryUserToken
                    (GUI-needing services : Playwright Firefox, OAuth flow…)
  trusted         — LaForgeTrusted, compte de CONFIANCE deja provisionne par
                    tools/forge_sandbox_setup.py (SEC-COF-016) ; identifiants
                    absents ou illisibles -> REFUS, jamais de repli bac/interactive

In all cases the wrapper :
  1. spawns the real command via the matching pywin32 helper,
  2. inside a Job Object with KILL_ON_JOB_CLOSE,
  3. waits on the child and exits with the child's exit code.

When the supervisor kills this wrapper (restart / shutdown), the wrapper
process exits, its job handle closes, and Windows kills the child too —
no orphans. The child inherits this wrapper's stdout/stderr, so the
supervisor's per-service log pipe keeps working unchanged.

The supervisor sets cwd + env on THIS process; both spawn helpers propagate
them to the child.

Usage (argv as the supervisor builds it):
  forge_runas_launcher.py <sandbox-online|sandbox-offline|interactive|trusted> \\
                          <cmd> [args...]
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nokido_agent.app.forge_sandbox_exec import (
    USER_TRUSTED,
    CompteExecIndisponible,
    SandboxError,
    _load_creds,
    spawn_as_interactive_jobbed,
    spawn_as_sandbox_jobbed,
)

_MODES = ("sandbox-online", "sandbox-offline", "interactive", "trusted")
#: Modes de BAC (comptes du code non fiable ou de l'entree non fiable) : un lecteur de secret privilegie n'y a pas sa
#: place (SEC-COF-016) -- `recenser_lecteurs_secret_sous_bac` les mesure, sans rien basculer.
_MODES_BAC = ("sandbox-offline", "sandbox-online")


# --- MODE DE CONFIANCE (17/12, SEC-COF-016) -------------------------------------------------------------------------
#
# `trusted` lance le service sous le compte de confiance DEJA provisionne par tools/forge_sandbox_setup.py
# (TRUSTED_USER = LaForgeTrusted, mot de passe dans `.sandbox_creds` via save_creds) : ce lanceur ne cree ni ne
# reinitialise aucun compte, il relit les identifiants par la lecture existante (`_load_creds`). Absents ou
# illisibles -> REFUS nomme, JAMAIS de repli sur un compte de bac ni sur `interactive` (motif de SEC-COF-017).
class CompteConfianceIndisponible(CompteExecIndisponible):
    """SEC-COF-016 : les identifiants du compte de confiance sont absents ou illisibles ; le service `trusted` est
    REFUSE plutot que lance sous un compte de bac (qui partagerait le principal du code non fiable) ou interactive."""


def compte_de_confiance(creds=None) -> str:
    """Le compte du mode `trusted` (USER_TRUSTED), ou CompteConfianceIndisponible. Illisible n'est pas absent."""
    try:
        connus = creds if creds is not None else _load_creds()
    except Exception as exc:  # noqa: BLE001 -- illisible : refus DIT illisible (UNKNOWN != NO)
        raise CompteConfianceIndisponible(
            f"RUNAS_CONFIANCE_ILLISIBLE : identifiants illisibles depuis ce processus ({type(exc).__name__}) -- "
            f"presence de {USER_TRUSTED} INCONNUE ; service trusted REFUSE (aucun repli bac/interactive)") from None
    if not connus.get(USER_TRUSTED):
        raise CompteConfianceIndisponible(
            f"RUNAS_CONFIANCE_ABSENT : {USER_TRUSTED} non provisionne ; service trusted REFUSE (aucun repli "
            f"bac/interactive) -- geste owner : tools/forge_sandbox_setup.py en console admin")
    return USER_TRUSTED


_MARQUEURS_SECRET = ("get_secret", "forge_secrets", "machine_vault", "vault_get")


#: Lanceurs qui MEDIENT (SEC-COF-022) : sous SYSTEM ils lisent les seuls secrets du profil et lancent le serveur sous un
#: compte de bac -- une entree exposee sans runAs mais lancee par eux n'est PAS sous SYSTEM.
_LANCEURS_MEDIATEURS = ("tools/forge_bridge_launch.py",)
#: Comptes de service admis pour un service NSSM : tout autre (compte humain, owner) est signale.
_COMPTES_SERVICE = ("localsystem", "nt authority\\system", "nt authority\\localservice", "nt authority\\networkservice")
#: Valeur `Start` du registre : seul `desactive` sort du recensement (un service manuel peut etre demarre).
_DEMARRAGES = {0: "boot", 1: "systeme", 2: "auto", 3: "manuel", 4: "desactive"}


def lire_services_nssm() -> list:
    """Services NSSM declares au registre (ImagePath contenant nssm) : [{nom, compte}] -- compte = ObjectName. Lisible
    par un compte de bac (mesure 17/12, job_16dae46d5136). Hors Windows : []. Leve si la racine est illisible."""
    if os.name != "nt":
        return []
    import winreg

    sortie = []
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services") as racine:
        i = 0
        while True:
            try:
                nom = winreg.EnumKey(racine, i)
            except OSError:
                break
            i += 1
            try:
                with winreg.OpenKey(racine, nom) as k:
                    if "nssm" not in str(winreg.QueryValueEx(k, "ImagePath")[0]).lower():
                        continue
                    try:
                        compte = str(winreg.QueryValueEx(k, "ObjectName")[0])
                    except OSError as exc:
                        compte = "ILLISIBLE(%s)" % type(exc).__name__
                    try:
                        demarrage = _DEMARRAGES.get(int(winreg.QueryValueEx(k, "Start")[0]), "inconnu")
                    except (OSError, ValueError, TypeError):
                        demarrage = "ILLISIBLE"
                    sortie.append({"nom": nom, "compte": compte, "demarrage": demarrage})
            except OSError:  # muet-ok : cle sans ImagePath lisible = pas un service NSSM reconnaissable
                continue
    return sortie


def _compte_humain(compte: str) -> bool:
    bas = compte.strip().lower()
    if bas.startswith("illisible"):
        return False  # illisible n'est pas « humain » : rapporte a part par l'appelant si besoin
    nom = bas.rsplit("\\", 1)[-1]
    return bas not in _COMPTES_SERVICE and not nom.startswith("laforge")


def recenser_exposition_principaux(services_toml=None, *, texte_toml=None, nssm=None, lire_nssm=None) -> dict:
    """Recensement MESURE (lecture seule, 17/12, famille SEC-COF-016/022) : (1) entrees `ingress:*` de services.toml
    sans runAs ni lanceur mediateur = lancees sous SYSTEM ; (2) services NSSM sous un compte ni service ni LaForge*
    (compte humain/owner) ; (3) services NSSM aussi declares au superviseur (deux voies de lancement). Registre
    illisible -> `nssm: ILLISIBLE`, listes NSSM a None (jamais vides). NR test_recensement_exposition_principaux_nr."""
    import tomllib

    if texte_toml is None:
        texte_toml = Path(services_toml).read_text(encoding="utf-8")
    doc = tomllib.loads(texte_toml)
    services = doc.get("service", [])
    ingress = [{"service": s.get("name"), "intention": s.get("intention")} for s in services
               if str(s.get("intention") or "").startswith("ingress:") and not s.get("runAs")
               and not any(str(a).replace("\\", "/") in _LANCEURS_MEDIATEURS for a in s.get("args") or [])]
    r = {"ingress_sous_systeme": ingress, "nssm": "LU", "nssm_sous_compte_humain": None, "nssm_double_lancement": None}
    if nssm is None:
        try:
            nssm = (lire_nssm or lire_services_nssm)()
        except Exception as exc:  # noqa: BLE001 -- illisible n'est pas « aucun »
            r["nssm"] = "ILLISIBLE"
            r["nssm_erreur"] = type(exc).__name__
            return r
    noms_superviseur = {str(s.get("name")) for s in services}
    actifs = [e for e in nssm if e.get("demarrage") != "desactive"]  # illisible/inconnu restent : jamais rangés sains
    r["nssm_desactives"] = len(nssm) - len(actifs)
    r["nssm_sous_compte_humain"] = [e for e in actifs if _compte_humain(e["compte"])]
    r["nssm_double_lancement"] = [e for e in actifs if e["nom"] in noms_superviseur]
    return r


def recenser_lecteurs_secret_sous_bac(services_toml=None, racine=None, *, texte_toml=None, lire_script=None) -> dict:
    """Recensement MESURE (lecture seule) : nombre de services par mode runAs, et les services declares sous un mode
    de bac dont le script lance (premier `.py` des args) lit un secret au coffre (marqueurs `_MARQUEURS_SECRET`,
    critere STATIQUE). Ne bascule rien : la bascule vers `trusted` est un geste owner (services.toml + redemarrage).
    `texte_toml` / `lire_script(chemin_relatif) -> str` remplacent les lectures disque (NR sur fixture inline)."""
    import tomllib

    if texte_toml is None:
        texte_toml = Path(services_toml).read_text(encoding="utf-8")
    if lire_script is None:
        def lire_script(rel):
            try:
                return (Path(racine) / rel).read_text(encoding="utf-8", errors="replace")
            except OSError:
                return ""
    doc = tomllib.loads(texte_toml)
    modes: dict = {}
    lecteurs = []
    for s in doc.get("service", []):
        mode = s.get("runAs")
        if not mode:
            continue
        modes[mode] = modes.get(mode, 0) + 1
        if mode not in _MODES_BAC:
            continue
        script = next((a for a in s.get("args") or [] if str(a).endswith(".py")), "")
        texte = lire_script(script) if script else ""
        vus = [m for m in _MARQUEURS_SECRET if m in texte]
        if vus:
            lecteurs.append({"service": s.get("name"), "runAs": mode, "script": script, "marqueurs": vus})
    return {"modes": modes, "lecteurs_sous_bac": lecteurs}

# --- SECRETS DU SUPERVISEUR : plus transmis (2026-09-28) ------------------------------------
#
# Decision owner : jeton court injecte par le superviseur. Mesure du jour : le superviseur
# (LocalSystem) porte le jeton maitre et le secret JWT dans son environnement NSSM, et ce
# lanceur les recopiait dans l'environnement du service lance sous un AUTRE compte. On
# retire, AVANT de lancer : les noms reserves du guichet, tout `FORGE_TOKEN_*`, les jetons du
# pont et du hub, la cle d'integrite, et tout jeton court HERITE. Un service lit ses secrets
# au guichet (`get_secret`) ; celui qui declare `NOKIDO_IDENTITE` (services.toml) recoit le
# jeton court de cette identite (`tools/forge_jeton_lanceur.py`, TPM d'abord) et le renouvelle
# par echange RFC 8693. Plan : C:/tmp/plan_jeton_court_lanceur_2026-09-28.md, etape D.
_JETONS_JAMAIS_TRANSMIS = frozenset({"FORGE_BRIDGE_TOKEN", "LAFORGE_HUB_TOKEN", "HUB_TOKEN",
                                     "NOKIDO_HMAC_KEY", "NOKIDO_JETON_COURT"})


def _a_retirer(nom: str, reserves: frozenset) -> bool:
    return nom in reserves or nom in _JETONS_JAMAIS_TRANSMIS or nom.startswith("FORGE_TOKEN_")


def _emettre_jeton(identite: str) -> tuple:
    """(code, jeton, chemin) par l'auxiliaire du lanceur -- charge par son chemin : ce
    lanceur tourne comme script, sans paquet `tools`."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "forge_jeton_lanceur", Path(__file__).resolve().parent / "forge_jeton_lanceur.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.emettre(identite)


# --- JETON PROJETE (2026-09-28) -------------------------------------------------------------
#
# Motif des jetons projetes de comptes de service Kubernetes. Mesure du jour : un service peu
# bavard laissait expirer son jeton injecte (il ne le renouvelait qu'en appelant le hub dans
# les 5 dernieres minutes du bail) et retombait sur le secret statique. Le LANCEUR, vivant
# tant que le service vit, renouvelle le jeton PAR TPM avant expiration et l'ecrit dans un
# fichier lisible par le SEUL compte du service ; le service le relit (`forge_agent_credential`).
RACINE_JETONS = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "NokidoJetons"
ENV_JETON_FICHIER = "NOKIDO_JETON_FICHIER"
_MARGE_PROJECTION_S = 600.0      # renouvelle quand il reste moins de 10 min
_PERIODE_VERIF_S = 60.0
_PROPRIETAIRES_SURS = ("S-1-5-18", "S-1-5-32-544")    # SYSTEM, Administrateurs
_PROJECTION: dict = {}           # identite, chemin, jeton -- pose par _preparer_environnement


def _proprietaire(chemin) -> str:
    try:
        import win32security

        sd = win32security.GetFileSecurity(str(chemin), win32security.OWNER_SECURITY_INFORMATION)
        return win32security.ConvertSidToStringSid(sd.GetSecurityDescriptorOwner())
    except Exception:  # noqa: BLE001 -- illisible : jamais « sur » par defaut
        return ""


def _racine_sure(racine) -> str:
    """'' si la racine des jetons projetes est sure, sinon le motif.

    Creee par l'OWNER, comme NokidoCles : ProgramData laisse tout compte creer un
    sous-dossier -- un compte bac a sable aurait pu la pre-creer a son profit."""
    racine = Path(racine)
    if not racine.is_dir():
        return f"{racine} absente (a creer par l'owner)"
    proprio = _proprietaire(racine)
    if proprio not in _PROPRIETAIRES_SURS:
        return f"proprietaire inattendu de {racine} ({proprio or 'ILLISIBLE'})"
    return ""


def _sid_du_processus(proc) -> str:
    """SID du COMPTE du processus lance, lu dans son jeton (le lanceur est SYSTEM). ''."""
    try:
        import win32security

        jeton = win32security.OpenProcessToken(proc, win32security.TOKEN_QUERY)
        sid, _attr = win32security.GetTokenInformation(jeton, win32security.TokenUser)
        return win32security.ConvertSidToStringSid(sid)
    except Exception:  # noqa: BLE001
        return ""


def _compte_du_service(proc, spawned: dict):
    """Compte a qui accorder la lecture du jeton projete : le SID reel lu dans le jeton du
    processus ; sinon un NOM de compte ; jamais une etiquette (`interactive-sid...`, rendue
    en mode interactive) -- pas de projection plutot qu'une ACL fausse."""
    sid = _sid_du_processus(proc)
    if sid:
        return "*" + sid
    nom = str((spawned or {}).get("sandbox_user") or "")
    return nom if nom and not nom.startswith(("interactive-", "current-user")) else None


def _preparer_dossier(dossier, compte) -> bool:
    """Dossier du service, DACL protegee : SYSTEM controle total, le compte du service en
    lecture, personne d'autre (heritage coupe)."""
    if not compte:
        return False
    Path(dossier).mkdir(parents=False, exist_ok=True)
    # errors="replace" : icacls ecrit dans la page OEM de la console (cp850 sur un Windows francais) ; un octet
    # indecodable levait UnicodeDecodeError et faisait tomber le lanceur au lieu de rendre un rc.
    r = subprocess.run(["icacls", str(dossier), "/inheritance:r", "/grant:r",
                        "*S-1-5-18:(OI)(CI)F", f"{compte}:(OI)(CI)R"],
                       capture_output=True, text=True, errors="replace")
    return r.returncode == 0


def _ecrire_jeton(chemin, jeton: str) -> None:
    """Ecriture ATOMIQUE : le service ne lit jamais un fichier a moitie ecrit."""
    chemin = Path(chemin)
    provisoire = chemin.with_name(chemin.name + ".tmp")
    provisoire.write_text(jeton, encoding="ascii")
    os.replace(provisoire, chemin)


def _boucle_projection(identite: str, chemin, jeton: str, vivant, attendre=None) -> None:
    """Tant que le service vit : renouvelle (TPM d'abord) quand il reste moins de 10 min.
    Un refus est DIT ; le jeton en place n'est jamais remplace par un vide."""
    import time

    from nokido_agent.app.forge_agent_credential import _reste_du_jeton

    attendre = attendre or time.sleep
    while vivant():
        if _reste_du_jeton(jeton) < _MARGE_PROJECTION_S:
            try:
                code, neuf, preuve = _emettre_jeton(identite)
            except Exception as exc:  # noqa: BLE001
                code, neuf, preuve = 4, "", f"auxiliaire en echec ({type(exc).__name__})"
            if code == 0 and neuf:
                _ecrire_jeton(chemin, neuf)
                jeton = neuf
                sys.stderr.write(f"[runas_launcher] jeton projete renouvele pour {identite} ({preuve})\n")
            else:
                sys.stderr.write(f"[runas_launcher] REFUS ({code}) du renouvellement projete pour "
                                 f"{identite} : {preuve}\n")
        attendre(_PERIODE_VERIF_S)


def _demarrer_projection(compte, vivant) -> str:
    """Apres le lancement : dossier restreint, jeton initial, fil de renouvellement."""
    if not _PROJECTION:
        return ""
    ident, chemin, jeton = _PROJECTION["identite"], _PROJECTION["chemin"], _PROJECTION["jeton"]
    if not _preparer_dossier(chemin.parent, compte):
        return f"jeton projete NON demarre pour {ident} : dossier non restreint (compte {compte or '?'})"
    _ecrire_jeton(chemin, jeton)
    import threading

    threading.Thread(target=_boucle_projection, args=(ident, chemin, jeton, vivant),
                     daemon=True, name="jeton-projete").start()
    return f"jeton projete demarre pour {ident}"


def _preparer_environnement(environ) -> str:
    """Retire les secrets herites ; injecte le jeton court de l'identite declaree.

    Rend un message pour stderr -- des NOMS et un chemin de preuve, jamais une valeur."""
    try:
        from nokido_agent.app.forge_secrets import NOMS_RESERVES
    except Exception:  # noqa: BLE001 -- guichet illisible : on retire quand meme ce qu'on sait
        NOMS_RESERVES = frozenset()
    retires = sorted(k for k in list(environ) if _a_retirer(k, NOMS_RESERVES))
    for k in retires:
        environ.pop(k, None)
    # Sorties de l'enfant en UTF-8 (15/10) : un service Python lance sous runAs ecrivait ses pipes en
    # cp1252, et son journal (relu en UTF-8) affichait « Aucune tǽche pending » (NokidoTaskExecutorAntigravity).
    # `setdefault` : un service qui declare son propre encodage le garde.
    environ.setdefault("PYTHONIOENCODING", "utf-8")
    message = f"{len(retires)} secret(s) herite(s) retire(s)"
    identite = (environ.get("NOKIDO_IDENTITE") or "").strip().upper()
    if not identite:
        return message + " ; aucune identite declaree (NOKIDO_IDENTITE)"
    try:
        code, jeton, chemin = _emettre_jeton(identite)
    except Exception as exc:  # noqa: BLE001
        code, jeton, chemin = 4, "", f"auxiliaire en echec ({type(exc).__name__})"
    if code == 0 and jeton:
        environ["NOKIDO_IDENTITE"] = identite
        environ["NOKIDO_JETON_COURT"] = jeton
        _PROJECTION.clear()
        motif = _racine_sure(RACINE_JETONS)
        if motif:
            environ.pop(ENV_JETON_FICHIER, None)
            return message + f" ; jeton court injecte pour {identite} ({chemin}) ; PAS de projection : {motif}"
        fichier = RACINE_JETONS / f"{identite}-{os.getpid()}" / "jeton"
        environ[ENV_JETON_FICHIER] = str(fichier)
        _PROJECTION.update(identite=identite, chemin=fichier, jeton=jeton)
        return message + f" ; jeton court injecte pour {identite} ({chemin}) ; projection prevue"
    return message + f" ; REFUS ({code}) du jeton court pour {identite} : {chemin}"


# --- POSIX : Linux / macOS (decision owner du 2026-10-09, « Go, superviseur root ») --------------
# Meme patron que Windows : des comptes systeme DEDIES (crees par tools/forge_sandbox_setup.py), un superviseur en
# root (equivalent de SYSTEM), un enfant qui meurt avec son lanceur. Mesure 4 : sous Linux et macOS les 10 services
# runAs mouraient sur `No module named 'win32event'` -- ce lanceur n'avait qu'une branche Windows.
UTILISATEURS_POSIX = {"sandbox-offline": "nokido-sbx-offline", "sandbox-online": "nokido-sbx-online",
                      "trusted": "nokido-trusted"}  # POSIX_TRUSTED de forge_sandbox_setup (absent -> REFUS, l. getpwnam)


def utilisateur_posix(mode: str, environ) -> str | None:
    """Le compte d'un mode runAs hors Windows ; `interactive` = l'utilisateur qui a installe (NOKIDO_UTILISATEUR,
    pose par l'installeur), jamais root."""
    if mode == "interactive":
        nom = (environ.get("NOKIDO_UTILISATEUR") or "").strip()
        return nom if nom and nom != "root" else None
    return UTILISATEURS_POSIX[mode]


def _mourir_avec_le_parent() -> None:
    """Linux : SIGKILL a l'enfant si le lanceur meurt -- l'equivalent du Job Object KILL_ON_JOB_CLOSE. Appele APRES le
    changement de compte (un changement d'uid efface ce reglage)."""
    if sys.platform.startswith("linux"):
        import ctypes
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, 9)  # PR_SET_PDEATHSIG, SIGKILL


def main_posix(mode: str, argv: list) -> int:
    if os.geteuid() != 0:
        sys.stderr.write(f"[runas_launcher] REFUS : runAs exige le superviseur en root (equivalent de SYSTEM, owner "
                         f"2026-10-09) ; uid courant {os.geteuid()}\n")
        return 1
    nom = utilisateur_posix(mode, os.environ)
    if not nom:
        sys.stderr.write("[runas_launcher] REFUS : mode interactive sans NOKIDO_UTILISATEUR (jamais root)\n")
        return 1
    import pwd
    import signal

    try:
        pw = pwd.getpwnam(nom)
    except KeyError:
        sys.stderr.write(f"[runas_launcher] REFUS : compte {nom} absent -- tools/forge_sandbox_setup.py (root)\n")
        return 1
    sys.stderr.write(f"[runas_launcher] {_preparer_environnement(os.environ)}\n")
    env = dict(os.environ, HOME=pw.pw_dir if os.path.isdir(pw.pw_dir) else "/tmp", USER=nom, LOGNAME=nom)
    proc = subprocess.Popen(argv, user=pw.pw_uid, group=pw.pw_gid, extra_groups=[], env=env, cwd=os.getcwd(),
                            preexec_fn=_mourir_avec_le_parent)
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: proc.terminate())
    sys.stdout.write(f"[runas_launcher] {mode} pid={proc.pid} user={nom} cmd={' '.join(argv)[:160]}\n")
    sys.stdout.flush()
    return proc.wait()


def main() -> int:
    if len(sys.argv) < 3:
        sys.stderr.write(f"usage: forge_runas_launcher.py <{'|'.join(_MODES)}> <cmd> [args...]\n")
        return 2

    mode = sys.argv[1].strip().lower()
    if mode not in _MODES:
        sys.stderr.write(f"[runas_launcher] unknown runAs mode: {mode}\n")
        return 2
    if os.name != "nt":
        return main_posix(mode, sys.argv[2:])
    command = subprocess.list2cmdline(sys.argv[2:])
    compte = None
    if mode == "trusted":
        # AVANT _preparer_environnement : aucun jeton court emis pour un lancement refuse.
        try:
            compte = compte_de_confiance()
        except CompteConfianceIndisponible as exc:
            sys.stderr.write(f"[runas_launcher] REFUS trusted : {exc}\n")
            return 1
    sys.stderr.write(f"[runas_launcher] {_preparer_environnement(os.environ)}\n")

    import win32event
    import win32process

    try:
        if mode == "trusted":
            # Branche PROPRE : tomber dans le `else` lancerait sous LaForgeSbxOffline (repli interdit).
            # Environnement EXPLICITE (la primitive n'herite plus) : celui que _preparer_environnement a filtre.
            spawned = spawn_as_sandbox_jobbed(command, cwd=os.getcwd(), user=compte, environ=os.environ)
        elif mode == "interactive":
            spawned = spawn_as_interactive_jobbed(command, cwd=os.getcwd())
        else:
            online = mode == "sandbox-online"
            spawned = spawn_as_sandbox_jobbed(command, online=online, environ=os.environ)
    except SandboxError as exc:
        sys.stderr.write(f"[runas_launcher] {mode} spawn failed: {exc}\n")
        return 1
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write(f"[runas_launcher] unexpected: {exc}\n")
        return 1

    job = spawned["_job"]  # keep referenced — closing it kills the child
    proc = spawned["_proc"]
    if _PROJECTION:
        _vivant = lambda: win32event.WaitForSingleObject(proc, 0) == win32event.WAIT_TIMEOUT  # noqa: E731
        sys.stderr.write(f"[runas_launcher] {_demarrer_projection(_compte_du_service(proc, spawned), _vivant)}\n")
    sys.stdout.write(
        f"[runas_launcher] {mode} pid={spawned['pid']} "
        f"user={spawned.get('sandbox_user', '?')} cmd={command[:160]}\n"
    )
    sys.stdout.flush()

    # Block until the child exits, then exit with its code. If the supervisor
    # kills THIS process instead, `job` is released -> the child is killed.
    win32event.WaitForSingleObject(proc, win32event.INFINITE)
    code = win32process.GetExitCodeProcess(proc)
    if _PROJECTION:
        # Le service est mort : son jeton projete ne doit pas lui survivre sur le disque.
        import shutil

        shutil.rmtree(_PROJECTION["chemin"].parent, ignore_errors=True)
    return int(code) if job else int(code)  # `job` ref kept alive until here


if __name__ == "__main__":
    sys.exit(main())
