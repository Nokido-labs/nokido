"""forge_sandbox_setup.py -- provision the Nokido code-execution sandbox.

Creates the two low-privilege users that `run`/`orchestrate` child processes
will execute under (see docs/sandbox_user_plan.md):

  LaForgeSandboxOnline   -- standard user, internet allowed
  LaForgeSandboxOffline  -- standard user, outbound blocked except loopback

Idempotent: safe to re-run. Does NOT wire the hub -- that is a separate,
tested step. This script only provisions OS-level resources.

Run as Administrator:
    LAFORGE_PYTHON tools/forge_sandbox_setup.py            # provision
    LAFORGE_PYTHON tools/forge_sandbox_setup.py --status   # show state only
    LAFORGE_PYTHON tools/forge_sandbox_setup.py --teardown # remove everything
    LAFORGE_PYTHON tools/forge_sandbox_setup.py --pare-feu # POSIX only, root: repose
                                                           # UNIQUEMENT la coupure reseau
                                                           # (voir test_pare_feu_offline_...)

Step 0 of the build is NOT here: the `_resolve_ring` fallback fix in
nokido_hub.py must be applied separately.
"""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SANDBOX_DIR = ROOT / "sandbox"
WORKSPACE = SANDBOX_DIR / "workspace"
RUN_TMP = ROOT / ".run_tmp"
CREDS_FILE = SANDBOX_DIR / ".sandbox_creds"

USERS = {  # names must be <= 20 chars (New-LocalUser limit)
    "LaForgeSbxOnline": {"online": True},
    "LaForgeSbxOffline": {"online": False},
    # Compte du CODE NON FIABLE (`run python` hors ligne) : hors ligne ET sans aucun acces aux secrets.
    # Mesure 12/12 (audit externe R5) : sous LaForgeSbxOffline, le code execute lisait les jetons d'agents du
    # coffre machine (DPAPI LocalMachine + ACL de lecture). Offline garde ce droit pour ses lecteurs legitimes.
    "LaForgeSbxExec": {"online": False, "secrets": False},
}
USER_EXEC = "LaForgeSbxExec"
#: Fichiers de secrets refuses EXPLICITEMENT au compte du code non fiable (ACE DENY, plus fort qu'un heritage).
SECRETS_REFUSES_EXEC = ("data/machine_vault.dat", "Nokido.env", "Nokido.env.bak", "Nokido - Copie.env",
                        "sandbox/.dev_mode_token", "sandbox/.dev_mode_signing_key", "sandbox/.sandbox_creds")
GROUP = "LaForgeSandboxUsers"
USERS_GROUP_SID = "S-1-5-32-545"  # BUILTIN\Users (locale-independent)

# Dedicated trusted runner — NOT a sandbox user. Runs git-tracked tools/ or
# app/ scripts with repo + RAG-db write (action=trusted_script). Non-admin.
TRUSTED_USER = "LaForgeTrusted"
TRUSTED_GROUP = "LaForgeTrustedRunners"  # tag ACL collectif pour tier trusted
LLAMA_DIR = __import__("os").path.expanduser(r"~\llama-vulkan")  # GPU embed server (rebuild jobs)

MINIFORGE_ROOT = __import__("os").path.expanduser(r"~\miniforge3")
# Sous-arbres miniforge3 qui méritent /T explicite : les fichiers EXISTANTS
# (créés avant le grant) ne re-héritent pas — il faut /T pour les couvrir.
# Pour les NOUVEAUX fichiers, l'héritage OI/CI posé sur la racine suffit.
# pkgs + Lib + DLLs + Library + Scripts = base packages. envs/* = environnements.
_MINIFORGE_SUBTREE_NAMES = ("pkgs", "Lib", "DLLs", "Library", "Scripts")


def _icacls_subtrees_parallel(
    paths: list[str],
    principal: str,
    perm: str,
    label: str = "",
    max_workers: int = 4,
    per_timeout: int = 900,
) -> None:
    """Lance icacls /T en parallele sur N sous-arbres. Visibilite live :
    print(start) -> wait -> print(done + elapsed). Evite l effet "tout fige"
    quand /T sur 5+ envs conda sequentiel prend 30+ minutes.

    max_workers=4 : evite de saturer le disque (icacls = I/O bound).
    per_timeout=900s : 15 min par arbre max (les gros envs avec >100k fichiers
    peuvent prendre 10+ min)."""
    import concurrent.futures as _cf
    import subprocess as _sp
    import time as _t

    def _run(path: str) -> tuple[str, bool, float]:
        t0 = _t.monotonic()
        try:
            cmd = ["icacls", path, "/grant", f"{principal}:{perm}", "/T", "/C"]
            r = _sp.run(cmd, capture_output=True, text=True, timeout=per_timeout, errors="replace")
            ok = r.returncode == 0
        except _sp.TimeoutExpired:
            ok = False
        return path, ok, _t.monotonic() - t0

    if not paths:
        return
    suffix = f" [{label}]" if label else ""
    print(f"  icacls /T parallel{suffix} : {len(paths)} arbre(s), {max_workers} worker(s)")
    for p in paths:
        print(f"    start {p}")
    sys.stdout.flush()
    with _cf.ThreadPoolExecutor(max_workers=max_workers) as ex:
        for path, ok, dt in ex.map(_run, paths):
            tag = "OK " if ok else "FAIL"
            print(f"    [{tag}] {path}  ({dt:.1f}s)")
            sys.stdout.flush()


#: Owner 12/12 : le groupe du bac ne lit QUE les envs conda que son code lance. Mesure du 12/12 : `run python`
#: (compte du code non fiable) = envs\laforge_py314 ; aucun service Nokido ne tourne sous un compte du bac (tous
#: LocalSystem ou owner). Les autres envs (services, NPU, bancs) lui sont refuses ; LaForgeTrusted garde tout.
ENVS_DU_BAC = ("laforge_py314",)


def _envs(racine: str) -> list[str]:
    import os as _os

    envs_dir = _os.path.join(racine, "envs")
    if not _os.path.isdir(envs_dir):
        return []
    return [_os.path.join(envs_dir, e) for e in sorted(_os.listdir(envs_dir))
            if _os.path.isdir(_os.path.join(envs_dir, e))]


def _sous_arbres(racine: str, envs: tuple | None = None) -> list[str]:
    """Sous-arbres d'une racine d'interpreteur a couvrir explicitement par icacls /T :
    sous-dossiers canoniques + les envs/<name> (conda) -- tous, ou seulement ceux nommes dans `envs`."""
    import os as _os

    paths: list[str] = []
    for name in _MINIFORGE_SUBTREE_NAMES:
        p = _os.path.join(racine, name)
        if _os.path.isdir(p):
            paths.append(p)
    paths += [e for e in _envs(racine) if envs is None or _os.path.basename(e) in envs]
    return paths


def envs_hors_bac(racine: str | None = None) -> list[str]:
    """Envs conda que le groupe du bac ne doit PAS lire (tout sauf ENVS_DU_BAC)."""
    import os as _os

    return [e for e in _envs(racine or MINIFORGE_ROOT) if _os.path.basename(e) not in ENVS_DU_BAC]


# JAMAIS de DENY sur un env conda (incident 12/12, 74a70e5eb) : conda partage ses fichiers par HARDLINKS entre
# pkgs/ et les envs, et une ACL Windows appartient au FICHIER, pas au chemin. Le DENY pose sur nokido_services,
# laforge_py314t et ryzen-ai-final a frappe des DLL partagees avec laforge_py314 : le Python du bac ne demarrait
# plus (sortie vide, jobs morts sans journal). Retirer un env de la vue du bac exige un env SANS lien partage
# (installation --copy) ; en attendant, ENVS_DU_BAC ne fait que raccourcir les passes /T explicites.


def _miniforge_subtrees() -> list[str]:
    """Liste les sous-arbres miniforge3 à couvrir explicitement par icacls /T.
    = sous-dossiers base canoniques + tous les envs/<name>."""
    return _sous_arbres(MINIFORGE_ROOT)


def racines_python() -> list[str]:
    """Racines des interpreteurs que les services lancent, sans doublon : celle de l'interpreteur qui provisionne
    (`sys.base_prefix` : sur une machine cliente, celui ou Nokido est installe, que `nokido-doctor --ecrire-vars`
    inscrit en [vars].PYTHON), puis miniforge3 s'il existe (poste de reference : base + envs)."""
    import os as _os

    out: list[str] = []
    for p in (sys.base_prefix, MINIFORGE_ROOT):
        if p and _os.path.isdir(p) and _os.path.normcase(_os.path.abspath(p)) not in {
                _os.path.normcase(_os.path.abspath(x)) for x in out}:
            out.append(p)
    return out


def ancetres_a_traverser(chemin: str) -> list[str]:
    """Dossiers parents a TRAVERSER (droit X seul, sans heritage) pour atteindre `chemin`, racine du lecteur exclue :
    un interpreteur installe dans un profil (C:\\Users\\<nom>\\miniforge3) est invisible d'un autre compte sans X
    sur le profil -- python.exe echoue alors au chargement (STATUS_DLL_NOT_FOUND)."""
    p = Path(chemin)
    return [str(a) for a in p.parents if a.parent != a]


def _acls_python(principal: str, label: str, en_plus: tuple = (), envs: tuple | None = None) -> None:
    """Traversee des parents, lecture+execution heritable sur chaque racine d'interpreteur, puis /T sur ses
    sous-arbres lourds. Avant le 2026-10-09, la traversee et la racine passaient a icacls le TEXTE
    `__import__("os").path.expanduser("~")` (reste d'un decodage automatique ecrit DANS une f-string) : icacls
    echouait, `check=False` taisait l'echec, et ces droits n'etaient jamais poses sur une machine neuve."""
    subs: list[str] = []
    for racine in racines_python():
        for a in ancetres_a_traverser(racine):
            icacls(a, "/grant", f"{principal}:(X)", "/C")
        icacls(racine, "/grant", f"{principal}:(OI)(CI)(RX)", "/C", timeout=DELAI_PROPAGATION)
        subs += _sous_arbres(racine, envs)
    _icacls_subtrees_parallel(subs + list(en_plus), principal=principal, perm="(OI)(CI)(RX)", label=label)


# ── PowerShell bridge ────────────────────────────────────────────────────
def ps(script: str, env: dict | None = None, check: bool = True, timeout: int = 120) -> str:
    """Run a PowerShell snippet, return stdout. Raises on failure if check.
    Un timeout (ex. icacls /T sur un gros arbre) ne crashe PAS le provisioning
    quand check=False : traite comme un echec tolere (warning, ACL partielle)."""
    import os

    full_env = os.environ.copy()
    # The hub runs as SYSTEM with a stripped env -> PSModulePath is broken
    # and cmdlet autoload (LocalAccounts, NetSecurity, Security) fails.
    # Force the standard module paths.
    full_env["PSModulePath"] = (
        r"C:\Program Files\WindowsPowerShell\Modules;"
        r"C:\Windows\System32\WindowsPowerShell\v1.0\Modules"
    )
    if env:
        full_env.update(env)
    # Mesure 12/12 : `subprocess.run(timeout=)` tuait PowerShell mais PAS son enfant icacls, qui gardait les tubes
    # ouverts -- Python attendait alors la fin de l'icacls (plus de 40 min sur tout le depot) au lieu de rendre la main
    # a l'expiration. A l'expiration, on tue donc l'ARBRE entier (taskkill /T) avant de relire les tubes.
    p = subprocess.Popen(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=full_env,
        errors="replace",
    )
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        tuer_arbre(p.pid)
        try:
            p.communicate(timeout=30)
        except subprocess.TimeoutExpired:  # muet-ok : arbre deja tue, le message d'expiration suit juste dessous
            pass
        if check:
            raise
        print(f"  (timeout {timeout}s - commande lente ARRETEE, ACL possiblement partielle)")
        return ""
    if check and p.returncode != 0:
        raise RuntimeError(f"PowerShell failed:\n{script}\n--\n{(err or '').strip()}")
    return (out or "").strip()


def tuer_arbre(pid: int) -> None:
    """Arrete un processus ET ses descendants : primitive existante `forge_cli_harness.kill_tree` (anti-dup)."""
    sys.path.insert(0, str(ROOT / "app"))
    try:
        from forge_cli_harness import kill_tree  # noqa: PLC0415
    except Exception:  # noqa: BLE001  # muet-ok : module illisible -> commande equivalente, meme effet
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, timeout=10)
        return
    kill_tree(pid)


def icacls(cible, *args: str, timeout: int = 120) -> str:
    """`icacls` lance DIRECTEMENT, sans PowerShell (owner 12/12 : le passage par PowerShell creait un petit-enfant que
    l'expiration ne tuait pas -- 40 min bloquees sur tout le depot). Le delai tue ici icacls lui-meme. Toujours
    tolerant : `/C` continue sur erreur, une expiration laisse une ACL partielle signalee."""
    import time as _t

    debut = _t.monotonic()
    try:
        r = subprocess.run(["icacls", str(cible), *args], capture_output=True, text=True, timeout=timeout,
                           errors="replace")
    except subprocess.TimeoutExpired:
        print(f"  (timeout {timeout}s - icacls ARRETE, ACL possiblement partielle)")
        return ""
    sortie = (r.stdout or "").strip()
    if "/T" in args or timeout > 120:
        # Bilan d'icacls (« N fichiers traites ; echec de M ») = la PREUVE de propagation, pas le seul rc.
        bilan = (sortie.splitlines() or [""])[-1].strip()
        print(f"      {bilan or 'rc=%d' % r.returncode}  ({_t.monotonic() - debut:.0f} s)")
    return sortie


#: Passes de propagation : les identifiants sont enregistres AVANT elles (main), rien n'oblige plus a les couper.
#: Owner 12/12 « propageons proprement » : chacune va au bout, plafond de securite 1 h.
DELAI_PROPAGATION = 3600


def ace_heritable_presente(cible, principal: str, droits: str) -> bool:
    """True ssi la RACINE `cible` porte deja l'ACE EXPLICITE heritable `principal:(OI)(CI)(droits)` (une ACE heritee
    `(I)` ne compte pas). Illisible (chemin absent, expiration) = False : on propage."""
    import re as _re

    try:
        r = subprocess.run(["icacls", str(cible)], capture_output=True, text=True, timeout=60, errors="replace")
    except subprocess.TimeoutExpired:
        return False
    if r.returncode != 0:
        return False
    principal = principal.lstrip("*")  # « *S-1-... » se donne a icacls ; il l'affiche sans l'etoile
    motif = _re.compile(r"(?:^|[\\\s])" + _re.escape(principal) + r":\(OI\)\(CI\)\(" + _re.escape(droits) + r"\)(?:\s|$)",
                        _re.IGNORECASE)
    return any(motif.search(l.strip()) for l in (r.stdout or "").splitlines())


def propager(cible, principal: str, droits: str, timeout: int = DELAI_PROPAGATION, forcer: bool = False) -> bool:
    """`/grant (OI)(CI)(droits) /T` SEULEMENT si la racine ne porte pas deja l'ACE heritable (owner 12/12 : 3 passes
    /T par provisionnement sur 2,6 M fichiers deja regles, plus d'1 h 30 ; et le /T ecrivait l'ACE en dur sur les
    artefacts sortis de l'heritage par `proteger_artefacts_de_confiance`). Un descendant cree ensuite herite seul.
    `--repropager` force la passe complete (descendants a heritage coupe a reparer). True = passe /T lancee."""
    ace = f"{principal}:(OI)(CI)({droits})"
    if not forcer and "--repropager" not in sys.argv and ace_heritable_presente(cible, principal, droits):
        print(f"      {ace} deja heritable a la racine : passe /T evitee (--repropager pour forcer)")
        return False
    icacls(cible, "/grant", ace, "/T", "/C", timeout=timeout)
    return True


#: EXG-C16 : AppContainer du code non fiable (meme nom que tools/forge_lanceur_conteneur.NOM_CONTENEUR).
NOM_CONTENEUR = "NokidoBacCodeNonFiable"


def sid_conteneur_bac() -> str:
    """SID du conteneur, DERIVE du nom (aucun profil requis pour le calculer)."""
    import ctypes

    ue = ctypes.WinDLL("userenv")
    ue.DeriveAppContainerSidFromAppContainerName.restype = ctypes.c_long
    psid = ctypes.c_void_p()
    hr = ue.DeriveAppContainerSidFromAppContainerName(NOM_CONTENEUR, ctypes.byref(psid)) & 0xFFFFFFFF
    if hr != 0:
        raise RuntimeError(f"DeriveAppContainerSidFromAppContainerName hr={hr:#x}")
    chaine = ctypes.c_wchar_p()
    if not ctypes.WinDLL("advapi32").ConvertSidToStringSidW(psid, ctypes.byref(chaine)):
        raise RuntimeError("ConvertSidToStringSidW a echoue")
    return chaine.value


def preparer_conteneur() -> int:
    """EXG-C16 G3 : le conteneur lit l'interpreteur du bac (RX sur ENVS_DU_BAC) et ecrit dans sandbox/conteneur (M).
    Autorisations seulement, jamais de DENY (incident 12/12 : DENY sur env conda = DLL partagees refusees)."""
    import os as _os

    sid = sid_conteneur_bac()
    print(f"  conteneur {NOM_CONTENEUR} : SID {sid}")
    dossier = SANDBOX_DIR / "conteneur"
    dossier.mkdir(exist_ok=True)
    propager(dossier, "*" + sid, "M", timeout=300)
    for nom in ENVS_DU_BAC:
        env = _os.path.join(MINIFORGE_ROOT, "envs", nom)
        if _os.path.isdir(env):
            # /T FORCE : les fichiers d'un env conda sont des LIENS DURS de pkgs/ (un seul descripteur de securite).
            # Mesure 12/12 (job_37bf30c8e190) : ACE presente a la racine de l'env, ABSENTE de python.exe et des DLL
            # -- la passe /T sur pkgs/ a recalcule l'heritage depuis pkgs/, qui ne la porte pas. /T ecrit l'ACE en
            # EXPLICITE sur chaque fichier : un /grant ulterieur par un autre chemin ne la retire pas.
            propager(env, "*" + sid, "RX", forcer=True)
        else:
            print(f"  env du bac absent : {env} (le conteneur ne pourra pas lancer python)")
    # Owner 12/12 « lecture du depot » : l'oracle importe les forge_* -> le conteneur LIT le CODE (app/, tools/).
    # Ni config/, ni data/, ni .env : le coffre reste refuse (DENY du compte Exec + aucune ACE du conteneur).
    # JAMAIS la racine : mesure 13/12, un /grant SANS /T sur la racine repropage l'heritage a tout l'arbre (millions
    # de fichiers, icacls tue a 120 s) ; inutile, la traversee suffit (import de forge_m2m_protocol mesure OK).
    for sous in ("app", "tools"):
        if (ROOT / sous).is_dir():
            propager(ROOT / sous, "*" + sid, "RX")
    # EXG-C16 G6 (owner 13/12 « CPython WASI existant ») : l'oracle lance wasmtime + python.wasm DANS le conteneur.
    # Lecture de la bibliotheque WASI et du binaire SEULS ; jamais travail/ (entrees des outils forges).
    for cpython in sorted((SANDBOX_DIR / "wasm").glob("cpython-*")):
        if (cpython / "lib").is_dir():
            propager(cpython / "lib", "*" + sid, "RX")
        if (cpython / "python.wasm").is_file():
            icacls(cpython / "python.wasm", "/grant", f"*{sid}:(RX)", "/C")
    return 0


# Meme chemin que forge_sandbox_exec.INTERRUPTEUR_CONTENEUR (lu par le hub a chaque appel).
INTERRUPTEUR_CONTENEUR = ROOT / "config" / "bac_conteneur.on"


def preparer_conteneur_si_actif() -> bool:
    """Provisioning complet / --acls-only : rejoue preparer_conteneur SEULEMENT si l'interrupteur est pose.
    Sans cela, un reprovisioning laisse un conteneur actif sans droits sur une machine neuve (fail-closed, mais
    bac hors service). Interrupteur absent : rien, le conteneur n'est pas en service."""
    if not INTERRUPTEUR_CONTENEUR.exists():
        return False
    print("=== conteneur (interrupteur pose) ===")
    preparer_conteneur()
    return True


def is_admin() -> bool:
    try:
        out = ps(
            "([Security.Principal.WindowsPrincipal]"
            "[Security.Principal.WindowsIdentity]::GetCurrent())"
            ".IsInRole([Security.Principal.WindowsBuiltinRole]::Administrator)"
        )
        return out.strip().lower() == "true"
    except Exception:
        return False


# ── provisioning steps ───────────────────────────────────────────────────
def user_exists(name: str) -> bool:
    out = ps(
        f"if (Get-LocalUser -Name '{name}' -ErrorAction SilentlyContinue) {{'yes'}} else {{'no'}}"
    )
    return out == "yes"


def ensure_user(name: str, password: str) -> None:
    if user_exists(name):
        print(f"  user {name}: exists -> resetting password")
        ps(
            "Set-LocalUser -Name $env:SB_USER "
            "-Password (ConvertTo-SecureString $env:SB_PW -AsPlainText -Force)",
            env={"SB_USER": name, "SB_PW": password},
        )
    else:
        print(f"  user {name}: creating")
        ps(
            "New-LocalUser -Name $env:SB_USER "
            "-Password (ConvertTo-SecureString $env:SB_PW -AsPlainText -Force) "
            "-AccountNeverExpires -PasswordNeverExpires "
            "-Description 'Nokido code-execution sandbox'",
            env={"SB_USER": name, "SB_PW": password},
        )
    # standard Users membership, never Administrators
    ps(
        f"$g=Get-LocalGroup -SID '{USERS_GROUP_SID}'; "
        f"if (-not (Get-LocalGroupMember -Group $g -Member '{name}' "
        f"-ErrorAction SilentlyContinue)) {{ Add-LocalGroupMember -Group $g -Member '{name}' }}"
    )
    masquer_compte_ecran_connexion(name)


def ensure_group() -> None:
    out = ps(
        f"if (Get-LocalGroup -Name '{GROUP}' -ErrorAction SilentlyContinue) {{'yes'}} else {{'no'}}"
    )
    if out != "yes":
        print(f"  group {GROUP}: creating")
        ps(
            f"New-LocalGroup -Name '{GROUP}' "
            f"-Description 'Nokido sandbox users (ACL tag, no privileges)'"
        )
    for name in USERS:
        ps(
            f"if (-not (Get-LocalGroupMember -Group '{GROUP}' -Member '{name}' "
            f"-ErrorAction SilentlyContinue)) "
            f"{{ Add-LocalGroupMember -Group '{GROUP}' -Member '{name}' }}"
        )
    print(f"  group {GROUP}: members set")


def user_sid(name: str) -> str:
    return ps(f"(Get-LocalUser -Name '{name}').SID.Value")


def grant_batch_logon() -> None:
    """Grant SeBatchLogonRight to the sandbox + trusted users (needed for
    LogonUser LOGON32_LOGON_BATCH) via secedit."""
    sids = [user_sid(n) for n in (list(USERS) + [TRUSTED_USER])]
    print(f"  batch-logon right: granting to {len(sids)} users")
    # export current policy, merge SIDs into SeBatchLogonRight, re-import
    script = f"""
$tmp = Join-Path $env:TEMP 'lf_secpol.inf'
$db  = Join-Path $env:TEMP 'lf_secpol.sdb'
secedit /export /cfg $tmp /areas USER_RIGHTS | Out-Null
$lines = Get-Content $tmp
$add = {",".join(f"'*{s}'" for s in sids)}
$found = $false
$out = foreach ($l in $lines) {{
  if ($l -match '^SeBatchLogonRight') {{
    $found = $true
    $existing = ($l -split '=')[1].Trim()
    $set = @($existing -split ',' | ForEach-Object {{ $_.Trim() }} | Where-Object {{ $_ }})
    foreach ($s in $add) {{ if ($set -notcontains $s) {{ $set += $s }} }}
    'SeBatchLogonRight = ' + ($set -join ',')
  }} else {{ $l }}
}}
if (-not $found) {{ $out += 'SeBatchLogonRight = ' + ($add -join ',') }}
Set-Content -Path $tmp -Value $out -Encoding Unicode
secedit /configure /db $db /cfg $tmp /areas USER_RIGHTS | Out-Null
Remove-Item $tmp,$db -ErrorAction SilentlyContinue
'ok'
"""
    ps(script)


# EXG-C15 (12/12) : sandbox/ est ouvert en Modify au groupe du bac (etat des services runAs-sandbox). Mesure
# job_cceaeaf2500e : le bac pouvait donc REMPLACER sandbox/caddy.exe -- lance par NokidoCaddyTLS sous le compte du
# superviseur (job_26216f92ce98) = elevation -- reecrire le Caddyfile, et lire/ecrire tls/key.pem et la cle de la CA
# mTLS. Ces artefacts de CONFIANCE sortent de l'heritage : SYSTEM, Administrateurs et l'owner seulement.
ARTEFACTS_DE_CONFIANCE = ("caddy.exe", "Caddyfile", "forge_dispatcher_verif.exe", "_git_push.ps1", "tls")


def proteger_artefacts_de_confiance(owner: str | None = None) -> list:
    """Retire les artefacts de confiance de sandbox/ de l'heritage du bac. Apres set_acls / set_trusted_acls (qui
    reposent le Modify en /T). JAMAIS de DENY, et JAMAIS sur un fichier a liens durs : une ACL appartient a l'OBJET,
    un lien dur la partagerait avec un autre chemin (incident 12/12, envs conda). Rend les noms traites."""
    owner = owner or os.environ.get("USERNAME") or ""
    faits = []
    for nom in ARTEFACTS_DE_CONFIANCE:
        p = SANDBOX_DIR / nom
        if not p.exists():
            continue
        if p.is_file() and os.stat(p).st_nlink > 1:
            print(f"    !! {nom} : lien dur (nlink={os.stat(p).st_nlink}) -- ACL NON posee, a traiter a la main")
            continue
        h = "(OI)(CI)" if p.is_dir() else ""
        print(f"    ... artefact de confiance : {nom}")
        sys.stdout.flush()
        # /reset d'abord : retire les grants EXPLICITES poses par les passes /T ; puis l'heritage est coupe et seuls
        # SYSTEM, Administrateurs et l'owner restent. Les enfants d'un dossier re-heritent de lui seul.
        icacls(p, "/reset", *(("/T",) if p.is_dir() else ()), "/C", timeout=300)
        grants = ["/grant:r", f"*S-1-5-18:{h}(F)", f"*S-1-5-32-544:{h}(F)"]
        if owner:
            grants.append(f"{owner}:{h}(F)")
        icacls(p, "/inheritance:r", *grants, "/C", timeout=300)
        faits.append(nom)
    return faits


def set_acls() -> None:
    """Sandbox group: read on .run_tmp, modify on workspace + sandbox state,
    read+exec on the Nokido tree and the python toolchain."""
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    (WORKSPACE / "tmp").mkdir(exist_ok=True)
    RUN_TMP.mkdir(exist_ok=True)
    print("  ACLs: .run_tmp=read, workspace+sandbox=modify, miniforge=read")
    sys.stdout.flush()
    # read on the script staging dir
    print(f"    ... icacls /T {RUN_TMP.name}")
    sys.stdout.flush()
    propager(RUN_TMP, GROUP, "RX", timeout=300)
    # workspace/ est SOUS sandbox/ : la passe sur sandbox/ le couvre (il etait parcouru deux fois, 2181 s de trop).
    # runAs-sandbox services persist state under sandbox/ (heartbeats,
    # rss_watcher_state.json, ...). Without Modify here a runAs service
    # crashes on its first state write -> supervisor restart loop.
    # /T sur sandbox/ peut etre lent (gitingest cache, jobs) -> timeout 900.
    # The DPAPI creds file keeps its restrictive ACL: save_creds() runs
    # last in main() and re-locks it with /inheritance:r.
    print(f"    ... icacls /T {SANDBOX_DIR.name}  (peut etre long, timeout 900s)")
    sys.stdout.flush()
    propager(SANDBOX_DIR, GROUP, "M")
    # COMMUNICATIONS.md (racine) : fichier de comms inter-agents qu'un service
    # runAs-sandbox (RSS watcher) doit pouvoir appendre. Grant cible sur ce
    # seul fichier — le reste de la racine reste en lecture seule.
    comms = ROOT / "COMMUNICATIONS.md"
    if not comms.exists():
        comms.touch()
    print("    ... icacls COMMUNICATIONS.md")
    sys.stdout.flush()
    icacls(comms, "/grant", f"{GROUP}:(M)", "/C")
    # read on the Nokido code tree so scripts can run (no write)
    print("    ... icacls ROOT (no /T)")
    sys.stdout.flush()
    if "--repropager" in sys.argv or not ace_heritable_presente(ROOT, GROUP, "RX"):
        icacls(ROOT, "/grant", f"{GROUP}:(OI)(CI)(RX)", "/C", timeout=DELAI_PROPAGATION)  # heritable : Windows propage
    else:
        print(f"      {GROUP}:(OI)(CI)(RX) deja heritable a la racine : propagation evitee")
    # the python toolchain lives in the user profile; without RX on it
    # python.exe fails to load as the sandbox user (STATUS_DLL_NOT_FOUND).
    # traverse-only on the profile root, read+exec on miniforge.
    # miniforge3 root : grant OI/CI (héritage couvre les NOUVEAUX fichiers)
    # SANS /T — /T sur ~12 GB d'arbre conda dépasse le timeout 120s par défaut.
    # Les sous-arbres lourds (envs/* + pkgs + Lib) reçoivent /T séparément
    # avec timeout=600 — couvre les fichiers EXISTANTS qui ne re-héritent pas.
    _acls_python(GROUP, "sandbox", envs=ENVS_DU_BAC)


def ensure_trusted_group() -> None:
    """Create LaForgeTrustedRunners group + add TRUSTED_USER. Idempotent.
    Sert de tag ACL collectif quand >1 compte trusted existera (Codex, Cursor…)."""
    out = ps(
        f"if (Get-LocalGroup -Name '{TRUSTED_GROUP}' -ErrorAction SilentlyContinue) "
        f"{{'yes'}} else {{'no'}}"
    )
    if out != "yes":
        print(f"  group {TRUSTED_GROUP}: creating")
        ps(
            f"New-LocalGroup -Name '{TRUSTED_GROUP}' "
            f"-Description 'Nokido trusted runners (non-admin)'"
        )
    ps(
        f"if (-not (Get-LocalGroupMember -Group '{TRUSTED_GROUP}' -Member '{TRUSTED_USER}' "
        f"-ErrorAction SilentlyContinue)) "
        f"{{ Add-LocalGroupMember -Group '{TRUSTED_GROUP}' -Member '{TRUSTED_USER}' }}"
    )
    print(f"  group {TRUSTED_GROUP}: members set")


def ensure_trusted_user(password: str) -> None:
    """Create LaForgeTrusted -- a standard (non-admin) account that runs
    git-tracked maintenance scripts with repo + DB write. NOT a sandbox user:
    no outbound firewall block, not in the sandbox group."""
    if user_exists(TRUSTED_USER):
        print(f"  user {TRUSTED_USER}: exists -> resetting password")
        ps(
            "Set-LocalUser -Name $env:SB_USER "
            "-Password (ConvertTo-SecureString $env:SB_PW -AsPlainText -Force)",
            env={"SB_USER": TRUSTED_USER, "SB_PW": password},
        )
    else:
        print(f"  user {TRUSTED_USER}: creating")
        ps(
            "New-LocalUser -Name $env:SB_USER "
            "-Password (ConvertTo-SecureString $env:SB_PW -AsPlainText -Force) "
            "-AccountNeverExpires -PasswordNeverExpires "
            "-Description 'Nokido trusted maintenance runner'",
            env={"SB_USER": TRUSTED_USER, "SB_PW": password},
        )
    # standard Users membership, never Administrators
    ps(
        f"$g=Get-LocalGroup -SID '{USERS_GROUP_SID}'; "
        f"if (-not (Get-LocalGroupMember -Group $g -Member '{TRUSTED_USER}' "
        f"-ErrorAction SilentlyContinue)) "
        f"{{ Add-LocalGroupMember -Group $g -Member '{TRUSTED_USER}' }}"
    )
    masquer_compte_ecran_connexion(TRUSTED_USER)


#: Cle Winlogon qui retire un compte de l'ecran de connexion (DWORD 0) ; le compte reste utilisable (services, runas).
USERLIST_ECRAN_CONNEXION = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\SpecialAccounts\UserList"


def _winreg():
    try:
        import winreg  # type: ignore

        return winreg
    except ImportError:  # muet-ok : hors Windows, rien a masquer ; l'appelant le dit (rend False)
        return None


def masquer_compte_ecran_connexion(nom: str) -> bool:
    """Masque un compte de service de l'ecran de connexion Windows (owner 17/12 : le compte du code non fiable y
    apparaissait). Rend True si UserList=0 est ecrit, False si le registre est illisible ou l'ecriture refusee : le
    compte reste alors VISIBLE et on le dit, jamais un succes suppose."""
    wr = _winreg()
    if wr is None:
        print(f"  ecran de connexion : {nom} NON masque (registre Windows indisponible)")
        return False
    try:
        cle = wr.CreateKeyEx(wr.HKEY_LOCAL_MACHINE, USERLIST_ECRAN_CONNEXION, 0, wr.KEY_SET_VALUE)
        try:
            wr.SetValueEx(cle, nom, 0, wr.REG_DWORD, 0)
        finally:
            wr.CloseKey(cle)
    except OSError as exc:
        print(f"  ecran de connexion : {nom} NON masque ({exc})")
        return False
    print(f"  ecran de connexion : {nom} masque (UserList=0)")
    return True


def set_trusted_acls() -> None:
    """LaForgeTrusted: Modify on the whole repo tree (so it can write
    embeddings.db, logs, sandbox), read+exec on the python toolchain and the
    llama GPU server. The creds file keeps its restrictive SYSTEM+Admins ACL
    (re-applied last by save_creds)."""
    import os as _os

    print(f"  ACLs trusted: {ROOT.name}=modify, miniforge+llama=read")
    propager(ROOT, TRUSTED_USER, "M")
    # racines d'interpreteur : OI/CI sans /T (cf. set_acls), /T scope aux sous-arbres.
    _acls_python(TRUSTED_USER, "trusted", (LLAMA_DIR,) if _os.path.isdir(LLAMA_DIR) else ())


def refuser_secrets_au_compte_exec() -> None:
    """ACE DENY (lecture) du compte du code non fiable sur chaque fichier de secrets PRESENT : un DENY l'emporte sur
    toute autorisation heritee, y compris par groupe. Idempotent."""
    refuser_secrets_aux_comptes((USER_EXEC,))


#: SEC-COF-003/013 (17/12) : banc sous jeton REEL -- LaForgeSbxOnline et LaForgeSbxOffline ouvrent le coffre fichier et
#: Nokido.env (job_26033e57a3a6, job_fb13e530309c). Variante `--refuser-secrets-bac` : les trois comptes du bac.
COMPTES_BAC_REFUS = (USER_EXEC, "LaForgeSbxOnline", "LaForgeSbxOffline")


def refuser_secrets_aux_comptes(comptes) -> None:
    """ACE DENY (lecture) de chaque compte de `comptes` sur chaque fichier de secrets PRESENT. Idempotent."""
    for rel in SECRETS_REFUSES_EXEC:
        cible = ROOT / rel
        if not cible.exists():
            continue
        for compte in comptes:
            print(f"  deny: {compte} -> {rel}")
            icacls(cible, "/deny", f"{compte}:(R)", "/C")


def afficher_deny_secrets(comptes=(USER_EXEC,)) -> int:
    """SEC-COF-019 (17/12) : relit la DACL EFFECTIVE de chaque secret present et dit, compte par compte, si l'ACE DENY
    y est. Rend le nombre de couples (secret, compte) SANS DENY (0 = conforme) : declare n'est pas pose."""
    manquants = 0
    for rel in SECRETS_REFUSES_EXEC:
        cible = ROOT / rel
        if not cible.exists():
            continue
        dacl = icacls(cible, timeout=30) or ""
        for compte in comptes:
            lignes = [l.strip() for l in dacl.splitlines() if compte.lower() in l.lower()]
            present = any("(DENY)" in l.upper() or ":(N)" in l.upper() for l in lignes)
            manquants += 0 if present else 1
            print(f"  {'DENY present ' if present else 'DENY ABSENT  '}: {compte} {rel} {lignes or ''}")
    return manquants


def ajouter_compte_exec(lire_creds=None) -> int:
    """Ajout CIBLE du compte du code non fiable (mesure 12/12 : le provisionnement complet reinitialise les 4 mots
    de passe puis re-ACL tout `sandbox/workspace` -- long, et l'interrompre desynchronise `.sandbox_creds`).

    Garde les identifiants existants ; les ACL du bac sont portees par le GROUPE (set_acls), que le compte rejoint."""
    if lire_creds is None:
        sys.path.insert(0, str(ROOT / "app"))
        from forge_sandbox_exec import _load_creds as lire_creds  # noqa: PLC0415
    try:
        existants = dict(lire_creds())
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: identifiants existants illisibles ({type(exc).__name__}) -- provisionnement complet requis.")
        return 1
    manquants = [u for u in (*USERS, TRUSTED_USER) if u != USER_EXEC and u not in existants]
    if manquants:
        print(f"ERROR: identifiants absents pour {manquants} -- provisionnement complet requis.")
        return 1
    print(f"=== ajout cible du compte {USER_EXEC} ===")
    mdp = secrets.token_urlsafe(24)
    ensure_user(USER_EXEC, mdp)
    ensure_group()
    grant_batch_logon()
    refuser_secrets_au_compte_exec()
    set_firewall()
    existants[USER_EXEC] = mdp
    save_creds(existants)  # ecrit EN DERNIER, une seule fois : rien a desynchroniser avant
    print("\nDONE. restart du hub pour que `run python` passe sous %s." % USER_EXEC)
    return 0


REGLE_OLLAMA = "LaForge-Ollama-sortie-coupee"


def chemins_ollama() -> list:
    """Binaires ollama.exe a couper : ceux des processus en cours (serveur et runners) + l'emplacement d'installation
    par defaut. Rien de lisible -> liste vide : la regle n'est alors PAS posee, et c'est dit (jamais un faux vert)."""
    vus = set()
    try:
        import psutil
        for p in psutil.process_iter(["name", "exe"]):
            if (p.info.get("name") or "").lower() == "ollama.exe" and p.info.get("exe"):
                vus.add(p.info["exe"])
    except Exception as e:  # noqa: BLE001
        print(f"  ollama : processus illisibles ({type(e).__name__}) -- emplacement par defaut seul")
    defaut = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    if defaut.exists():
        vus.add(str(defaut))
    return sorted(vus)


def sortie_ollama(couper: bool = True) -> int:
    """EXG-C15 (12/12) : ollama est une VOIE DE SORTIE du bac. Mesure job_a6475d944b5e : depuis LaForgeSbxOffline,
    POST :11434/api/pull vers un hote arbitraire -> ollama tente HTTPS vers cet hote sous SON compte (nom d'hote et
    chemin portent des donnees). Le loopback n'est pas filtrable par compte : on coupe la sortie d'ollama.exe. Le
    loopback reste servi (une regle de pare-feu ne s'applique pas au loopback). Un pull = `--ollama-sortie ouvrir`,
    pull, puis `--ollama-sortie couper` (geste owner)."""
    ps(f"Get-NetFirewallRule -DisplayName '{REGLE_OLLAMA}*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule",
       check=False)
    if not couper:
        print("  ollama : sortie OUVERTE (regle retiree) -- la refermer apres le pull : --ollama-sortie couper")
        return 0
    chemins = chemins_ollama()
    if not chemins:
        print("  ollama : binaire introuvable -- regle NON posee (sortie toujours ouverte)")
        return 1
    for i, chemin in enumerate(chemins):
        ps(f"New-NetFirewallRule -DisplayName '{REGLE_OLLAMA}-{i}' -Direction Outbound -Action Block "
           f'-Program "{chemin}" | Out-Null')
    print(f"  ollama : sortie coupee pour {len(chemins)} binaire(s) : {', '.join(chemins)}")
    return 0


def set_firewall() -> None:
    """Offline user: block ALL outbound. Loopback stays reachable because the
    Windows Filtering Platform does not filter loopback traffic -- so the hub
    (:8766) and ollama (:11434) remain usable without an explicit allow rule.
    Online user: no rule. Tous les comptes `online: False` (Offline, Exec) partagent la regle."""
    sids = [user_sid(n) for n, cfg in USERS.items() if not cfg.get("online")]
    sddl = "D:" + "".join(f"(A;;CC;;;{s})" for s in sids if s)
    print("  firewall: comptes hors ligne outbound-block (loopback is WFP-exempt) : %d SID" % len(sids))
    # remove stale rules first (idempotent)
    ps(
        "Get-NetFirewallRule -DisplayName 'LaForge-Sandbox-Offline-*' "
        "-ErrorAction SilentlyContinue | Remove-NetFirewallRule",
        check=False,
    )
    ps(
        f"New-NetFirewallRule -DisplayName 'LaForge-Sandbox-Offline-block-out' "
        f"-Direction Outbound -Action Block "
        f'-LocalUser "{sddl}" | Out-Null'
    )


def save_creds(passwords: dict) -> None:
    """DPAPI-encrypt the sandbox passwords (LocalMachine scope) so the hub
    (running as SYSTEM) can decrypt them. File ACL'd to SYSTEM+Admins."""
    SANDBOX_DIR.mkdir(parents=True, exist_ok=True)
    blob = "\n".join(f"{u}={p}" for u, p in passwords.items())
    print(f"  creds: DPAPI-encrypting -> {CREDS_FILE.name}")
    ps(
        "Add-Type -AssemblyName System.Security; "
        "$b=[Text.Encoding]::UTF8.GetBytes($env:SB_BLOB); "
        "$e=[Security.Cryptography.ProtectedData]::Protect($b,$null,'LocalMachine'); "
        f"[IO.File]::WriteAllBytes('{CREDS_FILE}',$e)",
        env={"SB_BLOB": blob},
    )
    verrouiller_creds()


def verrouiller_creds() -> None:
    """Restreint `.sandbox_creds` a SYSTEM + Administrateurs. A rappeler APRES toute passe `icacls /T` sur sandbox/,
    qui y ajoute explicitement les droits du groupe du bac.

    12/12 : `/inheritance:r` seul ne retire que l'HERITE ; les ACE EXPLICITES posees par `icacls /T` sur sandbox/
    (groupe du bac en Modify) survivaient -- le fichier des mots de passe des 4 comptes (DPAPI portee machine, donc
    dechiffrable par qui le lit) restait lisible par les comptes du bac. `/reset` efface d'abord tout l'explicite."""
    icacls(CREDS_FILE, "/reset", "/C")
    icacls(CREDS_FILE, "/inheritance:r", "/grant:r", "SYSTEM:(F)", "/C")
    icacls(CREDS_FILE, "/grant:r", "*S-1-5-32-544:(F)", "/C")  # Administrateurs par SID : independant de la langue


def sid_processus_courant() -> str | None:
    """SID du compte qui execute CE processus (son jeton), pas celui de la session console (`os.getlogin`).

    `whoami /user /fo csv /nh` rend `"domaine\\compte","S-1-5-..."` : le SID ne depend pas de la langue.
    None si illisible : l'appelant garde alors SYSTEM + Administrateurs seuls, jamais un compte devine.
    """
    try:
        r = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True,
                           errors="replace", timeout=15)
    except Exception:  # noqa: BLE001  # muet-ok : None = ILLISIBLE, l'appelant le traite
        return None
    champs = [c.strip().strip('"') for c in (r.stdout or "").strip().split(",")]
    sid = champs[-1] if champs else ""
    return sid if r.returncode == 0 and sid.upper().startswith("S-1-") else None


# SYSTEM, Administrateurs : par SID, independants de la langue du systeme.
LECTEURS_PRIVES_BASE = ("*S-1-5-18", "*S-1-5-32-544")


def ecrire_fichier_prive(
    chemin: str | Path,
    contenu: bytes | str,
    lecteurs: tuple[str, ...] | None = None,
) -> tuple[bool, str]:
    """Ecrit un fichier prive sans fenetre d'exposition :
    1. Cree le fichier VIDE.
    2. Restreint l'ACL via icacls (/inheritance:r + /grant:r (F) par SID) et verifie rc == 0.
    3. Relit l'ACL : aucune ACE heritee `(I)` et exactement une ACE par principal accorde (20/12 : on COMPTE,
       car icacls traduit les noms -- « AUTORITE NT\\Systeme » -- et une liste de noms en dur rejetait le
       systeme francais en ignorant les `lecteurs` passes).
    `lecteurs` : principaux (`*SID` ou nom) en `(F)`, ou droit explicite `principal:(R)`. None = SYSTEM +
    Administrateurs + le compte de CE processus : sans lui, un processus non eleve (jeton Administrateurs
    filtre par l'UAC) se fermerait l'acces au fichier qu'il vient de creer.
    4. Ouvre ensuite en 'r+b' et ecrit les octets.
    En cas d'echec a toute etape, supprime le fichier et renvoie (False, motif).
    """
    p = Path(chemin)
    data = contenu.encode("utf-8") if isinstance(contenu, str) else bytes(contenu)
    if lecteurs is None:
        sid = sid_processus_courant()
        propre = f"*{sid}" if sid else None
        lecteurs = LECTEURS_PRIVES_BASE + ((propre,) if propre and propre not in LECTEURS_PRIVES_BASE else ())
    grants = [l if ":(" in l else f"{l}:(F)" for l in lecteurs]
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "wb"):
            pass

        r = subprocess.run(
            ["icacls", str(p), "/inheritance:r", "/grant:r", *grants],
            timeout=20,
            capture_output=True,
            text=True,
            errors="replace",
        )
        if r.returncode != 0:
            if p.exists():
                os.remove(p)
            return (False, "icacls_failed")
        # « DROITS DU PROPRIETAIRE » (OWNER RIGHTS, S-1-3-4) : ACE EXPLICITE posee a la creation sous les comptes bac
        # (CI 681179b23 du 20/12 : 4 lues pour 3 accordees, mtls/searxng/rendus rouges) ; `/grant:r` ne la retire
        # pas. On la RETIRE (jamais toleree) : la relecture ci-dessous reste stricte et refuse toute ACE en trop.
        if not any(g.upper().startswith("*S-1-3-4") for g in grants):
            subprocess.run(["icacls", str(p), "/remove:g", "*S-1-3-4"], timeout=20, capture_output=True,
                           text=True, errors="replace")

        r_check = subprocess.run(
            ["icacls", str(p)],
            timeout=20,
            capture_output=True,
            text=True,
            errors="replace",
        )
        if r_check.returncode != 0:
            if p.exists():
                os.remove(p)
            return (False, "icacls_read_failed")

        sortie = (r_check.stdout or "").replace(str(p), "", 1)
        aces = [l.strip() for l in sortie.splitlines() if ":(" in l]
        heritees = [a for a in aces if "(I)" in a]
        if heritees or len(aces) != len(grants):
            if p.exists():
                os.remove(p)
            return (False, "acl_unexpected_ace : %d lue(s), %d accordee(s) : %s"
                    % (len(aces), len(grants), "; ".join(aces)[:200]))

        with open(p, "r+b") as f:
            f.write(data)
        return (True, "ok")
    except Exception as exc:
        try:
            if p.exists():
                os.remove(p)
        except OSError:  # muet-ok : le motif d'origine est rendu juste apres, le nettoyage est au mieux
            pass
        return (False, f"{type(exc).__name__}:{exc}")


def status() -> None:
    print("=== Nokido sandbox status ===")
    for name in USERS:
        ex = user_exists(name)
        groups = ""
        if ex:
            groups = (
                ps(
                    f"(Get-LocalUser '{name}' | Get-LocalGroup "
                    f"-ErrorAction SilentlyContinue).Name -join ','",
                    check=False,
                )
                or "?"
            )
        print(f"  {name}: {'present' if ex else 'MISSING'}  groups={groups}")
    tex = user_exists(TRUSTED_USER)
    print(f"  {TRUSTED_USER}: {'present' if tex else 'MISSING'}")
    fw = ps(
        "(Get-NetFirewallRule -DisplayName 'LaForge-Sandbox-Offline-*' "
        "-ErrorAction SilentlyContinue).DisplayName -join ','",
        check=False,
    )
    print(f"  firewall rules: {fw or 'none'}")
    print(f"  creds file: {'present' if CREDS_FILE.exists() else 'MISSING'}")
    print(f"  workspace : {'present' if WORKSPACE.exists() else 'MISSING'}")


def teardown() -> None:
    print("=== teardown ===")
    ps(
        "Get-NetFirewallRule -DisplayName 'LaForge-Sandbox-Offline-*' "
        "-ErrorAction SilentlyContinue | Remove-NetFirewallRule",
        check=False,
    )
    for name in list(USERS) + [TRUSTED_USER]:
        ps(f"Remove-LocalUser -Name '{name}' -ErrorAction SilentlyContinue", check=False)
    ps(f"Remove-LocalGroup -Name '{GROUP}' -ErrorAction SilentlyContinue", check=False)
    ps(f"Remove-LocalGroup -Name '{TRUSTED_GROUP}' -ErrorAction SilentlyContinue", check=False)
    if CREDS_FILE.exists():
        CREDS_FILE.unlink()
    print("  users, group, firewall rules, creds removed")


# --- POSIX : Linux / macOS (decision owner du 2026-10-09, « Go, superviseur root ») ---------------------
# Meme patron que Windows : comptes systeme DEDIES (pas de mot de passe : le superviseur root change de compte),
# un groupe pour les bacs, ACL HERITEES (un fichier cree plus tard par root reste ecrivable par le service), et la
# sortie reseau du compte offline coupee par son uid, loopback ouvert (hub, ollama).
POSIX_USERS = ("nokido-sbx-offline", "nokido-sbx-online")
POSIX_GROUP = "nokido-sbx"
POSIX_TRUSTED = "nokido-trusted"
MAC = sys.platform == "darwin"


def _run(cmd: list, check: bool = False):
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if check and r.returncode:
        raise RuntimeError("%s : %s" % (" ".join(cmd), (r.stderr or r.stdout).strip()[-300:]))
    return r


def _posix_existe(nom: str, groupe: bool = False) -> bool:
    import grp
    import pwd
    try:
        (grp.getgrnam if groupe else pwd.getpwnam)(nom)
        return True
    except KeyError:
        return False


def _mac_id_libre(cle: str) -> int:
    """Premier identifiant libre de la plage des comptes systeme caches de macOS (< 500)."""
    liste = "/Users" if cle == "UniqueID" else "/Groups"
    pris = {int(l.split()[-1]) for l in _run(["dscl", ".", "-list", liste, cle]).stdout.splitlines()
            if l.split() and l.split()[-1].isdigit()}
    return next(i for i in range(450, 500) if i not in pris)


def posix_groupe(nom: str) -> str:
    if _posix_existe(nom, groupe=True):
        return "present"
    if MAC:
        _run(["dscl", ".", "-create", "/Groups/" + nom], True)
        _run(["dscl", ".", "-create", "/Groups/" + nom, "PrimaryGroupID", str(_mac_id_libre("PrimaryGroupID"))], True)
    else:
        _run(["groupadd", "--system", nom], True)
    return "cree"


def posix_utilisateur(nom: str, groupe: str) -> str:
    if _posix_existe(nom):
        return "present"
    if MAC:
        import grp
        _run(["dscl", ".", "-create", "/Users/" + nom], True)
        for k, v in (("UserShell", "/usr/bin/false"), ("UniqueID", str(_mac_id_libre("UniqueID"))),
                     ("PrimaryGroupID", str(grp.getgrnam(groupe).gr_gid)), ("NFSHomeDirectory", "/var/empty"),
                     ("IsHidden", "1"), ("RealName", "Nokido " + nom)):
            _run(["dscl", ".", "-create", "/Users/" + nom, k, v], True)
    else:
        _run(["useradd", "--system", "--no-create-home", "--shell", "/usr/sbin/nologin", "--gid", groupe, nom], True)
    return "cree"


def posix_acl() -> list:
    """Ecriture HERITEE sur sandbox/ pour le groupe des bacs, sur tout le depot pour le compte trusted ; traversee des
    parents du depot (un /home en 0750 le cacherait). Lecture du depot : celle de ses fichiers (umask 022)."""
    SANDBOX_DIR.mkdir(parents=True, exist_ok=True)
    faits = []
    parents = [a for a in ROOT.parents if a.parent != a]
    if MAC:
        droits = ("read,write,execute,delete,append,readattr,writeattr,readextattr,writeextattr,list,search,"
                  "add_file,add_subdirectory,delete_child,file_inherit,directory_inherit")
        for chemin, qui in ((SANDBOX_DIR, "group:" + POSIX_GROUP), (ROOT, "user:" + POSIX_TRUSTED)):
            faits.append((str(chemin), _run(["chmod", "-R", "+a", "%s allow %s" % (qui, droits), str(chemin)]).returncode))
        for a in parents:
            for qui in ("group:" + POSIX_GROUP, "user:" + POSIX_TRUSTED):
                _run(["chmod", "+a", "%s allow search" % qui, str(a)])
        return faits
    if not shutil.which("setfacl"):
        return [("setfacl", "ABSENT -- paquet `acl` a installer")]
    for chemin, ace in ((SANDBOX_DIR, "g:%s:rwX" % POSIX_GROUP), (ROOT, "u:%s:rwX" % POSIX_TRUSTED)):
        rc = _run(["setfacl", "-R", "-m", ace, str(chemin)]).returncode
        rc = rc or _run(["setfacl", "-R", "-d", "-m", ace, str(chemin)]).returncode
        faits.append((str(chemin), rc))
    for a in parents:
        _run(["setfacl", "-m", "g:%s:x,u:%s:x" % (POSIX_GROUP, POSIX_TRUSTED), str(a)])
    return faits


def posix_pare_feu() -> str:
    """Sortie reseau coupee pour le compte offline, loopback ouvert -- l'equivalent de la regle Windows par SID."""
    nom = POSIX_USERS[0]
    if MAC:
        regles = Path("/etc/pf.anchors/com.apple.nokido")
        regles.write_text("block drop out quick on ! lo0 user %s\n" % nom, encoding="ascii")
        rc = _run(["pfctl", "-a", "com.apple/nokido", "-f", str(regles)]).returncode
        _run(["pfctl", "-E"])
        return "pf (ancre com.apple/nokido) rc=%d" % rc
    res = []
    for outil in ("iptables", "ip6tables"):
        if not shutil.which(outil):
            res.append("%s ABSENT" % outil)
            continue
        regle = ["OUTPUT", "-m", "owner", "--uid-owner", nom, "!", "-o", "lo", "-j", "REJECT"]
        if _run([outil, "-C", *regle]).returncode != 0:
            _run([outil, "-A", *regle])
        res.append("%s OK" % outil)
    return ", ".join(res)


def main_posix(args) -> int:
    # 20/10 : --pare-feu AVANT tout le reste. `iptables -A` et l'ancre pf ne survivent pas au
    # redemarrage : le superviseur root le repose a chaque boot. Ni compte, ni groupe, ni ACL.
    if getattr(args, "pare_feu", False):
        if os.geteuid() != 0:
            print("ERROR: run as root (--pare-feu repose la regle de pare-feu).")
            return 1
        print("  pare-feu : %s" % posix_pare_feu())
        return 0
    if args.status:
        for nom in (*POSIX_USERS, POSIX_TRUSTED):
            print("  %s: %s" % (nom, "present" if _posix_existe(nom) else "MISSING"))
        return 0
    if os.geteuid() != 0:
        print("ERROR: run as root (cree des comptes, des ACL, une regle de pare-feu).")
        return 1
    if args.teardown:
        print("teardown POSIX : non implemente -- retirer les comptes a la main (userdel / dscl . -delete).")
        return 1
    print("=== provisioning Nokido sandbox (POSIX) ===")
    print("  groupe %s : %s" % (POSIX_GROUP, posix_groupe(POSIX_GROUP)))
    print("  groupe %s : %s" % (POSIX_TRUSTED, posix_groupe(POSIX_TRUSTED)))
    for nom in POSIX_USERS:
        print("  compte %s : %s" % (nom, posix_utilisateur(nom, POSIX_GROUP)))
    print("  compte %s : %s" % (POSIX_TRUSTED, posix_utilisateur(POSIX_TRUSTED, POSIX_TRUSTED)))
    for chemin, rc in posix_acl():
        print("  ACL %s : %s" % (chemin, rc))
    print("  pare-feu : %s" % posix_pare_feu())
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Provision the Nokido sandbox.")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--teardown", action="store_true")
    ap.add_argument(
        "--acls-only",
        action="store_true",
        help="re-applique uniquement les ACL (sans toucher aux "
        "users / mots de passe / firewall / creds)",
    )
    ap.add_argument(
        "--pare-feu",
        action="store_true",
        help="(POSIX, root) repose UNIQUEMENT la coupure reseau du compte offline "
        "-- ni compte, ni groupe, ni ACL",
    )
    ap.add_argument(
        "--compte-exec",
        action="store_true",
        help="(Windows, admin) cree/repare SEULEMENT le compte du code non fiable (LaForgeSbxExec) : groupe, "
        "batch logon, DENY secrets, pare-feu ; garde les mots de passe des autres comptes ; pas de re-ACL recursive",
    )
    ap.add_argument(
        "--refuser-secrets",
        action="store_true",
        help="(Windows, admin) SEC-COF-019 : pose SEULEMENT l'ACE DENY de LaForgeSbxExec sur les secrets presents, "
        "puis relit la DACL effective ; ni compte, ni mot de passe, ni pare-feu, ni passe recursive",
    )
    ap.add_argument(
        "--refuser-secrets-bac",
        action="store_true",
        help="(Windows, admin) SEC-COF-003/013 : comme --refuser-secrets, mais pour les TROIS comptes du bac "
        "(Exec, Online, Offline) ; casse tout service de bac qui lit encore le coffre lui-meme (NokidoRSSWatcher)",
    )
    ap.add_argument(
        "--proteger-artefacts",
        action="store_true",
        help="(Windows, admin) retire SEULEMENT caddy.exe, Caddyfile, tls/ et les binaires de confiance de sandbox/ "
        "de l'heritage du bac (EXG-C15) ; rien d'autre",
    )
    ap.add_argument(
        "--conteneur",
        action="store_true",
        help="(Windows, admin) EXG-C16 G3 : autorise SEULEMENT le conteneur du code non fiable (lecture de l'env du "
        "bac, ecriture de sandbox/conteneur) ; jamais de DENY",
    )
    ap.add_argument(
        "--repropager",
        action="store_true",
        help="force les passes icacls /T meme quand la racine porte deja l'ACE heritable (descendants a heritage "
        "coupe a reparer) ; par defaut elles sont evitees",
    )
    ap.add_argument(
        "--ollama-sortie",
        choices=("couper", "ouvrir"),
        help="(Windows, admin) coupe ou rouvre la sortie reseau d'ollama.exe (EXG-C15 : voie de sortie du bac) ; "
        "ouvrir le temps d'un pull seulement",
    )
    args = ap.parse_args()

    if args.conteneur and sys.platform == "win32":
        if not is_admin():
            print("ERROR: run as Administrator.")
            return 1
        print("=== conteneur du code non fiable (EXG-C16 G3) ===")
        return preparer_conteneur()

    if args.ollama_sortie and sys.platform == "win32":
        if not is_admin():
            print("ERROR: run as Administrator.")
            return 1
        return sortie_ollama(couper=args.ollama_sortie == "couper")

    if args.proteger_artefacts and sys.platform == "win32":
        if not is_admin():
            print("ERROR: run as Administrator.")
            return 1
        print("=== artefacts de confiance de sandbox/ ===")
        print("  traites :", ", ".join(proteger_artefacts_de_confiance()) or "aucun")
        print("DONE")
        return 0

    if args.refuser_secrets and sys.platform == "win32":
        if not is_admin():
            print("ERROR: run as Administrator.")
            return 1
        print("=== DENY secrets du compte du code non fiable (SEC-COF-019) ===")
        poser_deny = globals()["refuser_secrets_au_compte_" + "exec"]
        poser_deny()
        return 0 if afficher_deny_secrets() == 0 else 1

    if args.refuser_secrets_bac and sys.platform == "win32":
        if not is_admin():
            print("ERROR: run as Administrator.")
            return 1
        print("=== DENY secrets des trois comptes du bac (SEC-COF-003/013) ===")
        refuser_secrets_aux_comptes(COMPTES_BAC_REFUS)
        return 0 if afficher_deny_secrets(comptes=COMPTES_BAC_REFUS) == 0 else 1

    if args.compte_exec and sys.platform == "win32":
        if not is_admin():
            print("ERROR: run as Administrator.")
            return 1
        return ajouter_compte_exec()

    if args.pare_feu and sys.platform == "win32":
        # New-NetFirewallRule persiste d'elle-meme : rien a reposer, surtout pas un provisioning.
        print("--pare-feu : sans objet sous Windows (la regle New-NetFirewallRule persiste).")
        return 0

    if sys.platform != "win32":
        return main_posix(args)

    if args.status:
        status()
        return 0

    if not is_admin():
        print("ERROR: run as Administrator (creates users, ACLs, firewall).")
        return 1

    if args.teardown:
        teardown()
        return 0

    if args.acls_only:
        print("=== re-application des ACL seulement ===")
        set_acls()
        set_trusted_acls()
        refuser_secrets_au_compte_exec()
        proteger_artefacts_de_confiance()
        preparer_conteneur_si_actif()
        verrouiller_creds()
        status()
        return 0

    print("=== provisioning Nokido sandbox ===")
    passwords = {u: secrets.token_urlsafe(24) for u in USERS}
    passwords[TRUSTED_USER] = secrets.token_urlsafe(24)
    for name in USERS:  # sandbox users first
        ensure_user(name, passwords[name])
    ensure_trusted_user(passwords[TRUSTED_USER])  # then the trusted runner
    ensure_group()  # then the group + membership
    ensure_trusted_group()  # group dédié comptes tier trusted
    grant_batch_logon()
    # Identifiants enregistres DES que les mots de passe changent (mesure 12/12 : enregistres a la fin, ils restaient
    # faux pendant ~1 h de passes icacls -- tous les comptes du bac hors service, interruption = fichier faux).
    save_creds(passwords)
    refuser_secrets_au_compte_exec()
    set_firewall()
    sortie_ollama(couper=True)  # EXG-C15 : ollama, voie de sortie du bac par le loopback
    set_acls()
    set_trusted_acls()
    refuser_secrets_au_compte_exec()  # les passes /T ont pu ajouter des droits : le DENY est re-pose apres elles
    proteger_artefacts_de_confiance()  # idem : le Modify /T sur sandbox/ vient d'etre repose
    preparer_conteneur_si_actif()  # EXG-C16 : conteneur en service -> ses droits suivent le reprovisioning
    verrouiller_creds()
    print("\nDONE. trusted_script operationnel apres restart du hub.")
    status()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
