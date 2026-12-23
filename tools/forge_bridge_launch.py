"""Lance la passerelle MCP avec ses secrets lus au COFFRE, jamais depuis le TOML.

__FORGE_COLOR__ = "reseau/ingress : lanceur de la passerelle MCP exposee a ChatGPT"

DEFAUT PAYE LE 2026-09-14, ET C'EST CELUI-CI QUI A COUTE LE PLUS CHER EN TEMPS.
La passerelle a ete relancee a la main sans `NOKIDO_BRIDGE_OAUTH_APPARIEMENT`.
Or `forge_bridge_oauth.code_d_appariement()` est fail-closed par construction :

    attendu vide  ->  `if not attendu or not compare_digest(...)`  ->  403

Le consentement refusait donc TOUT code, y compris le bon. Cote operateur le
message est « Code errone » : il accuse la saisie, alors que la cause est une
variable absente du processus. Un fail-closed est la bonne decision de securite,
mais il rend le diagnostic muet quand on oublie de nourrir le serveur -- et la
seule facon de ne plus l'oublier est de ne plus dependre de la memoire de celui
qui lance.

POURQUOI LE SERVEUR NE LIT PAS LE COFFRE LUI-MEME. C'est deliberé et documenté
dans `forge_bridge_oauth` : « le processus qui LANCE le serveur lit le coffre ;
le serveur, lui, ne connait que son environnement et ne peut donc pas en
extraire autre chose ». C'est une frontiere d'autorite, pas une commodite : on
la respecte en mettant la lecture ICI, dehors.

Meme patron que `forge_tunnel_client_launch` (relais) et que le jeton GitHub du
pont : coffre -> environnement du SEUL sous-processus -> execution. Aucun secret
en argument (une cmdline se lit), aucun secret dans `services.toml` (il est
versionne, et le depot passe en public).

CE FICHIER N'AGIT PAS A L'IMPORT.

MEDIATION (17/12, SEC-COF-022, choix owner « Médier »). Quand CE lanceur tourne sous le principal de CONFIANCE
(runAs `trusted`, `LaForgeTrusted`), il lit les SEULS secrets du profil, puis lance le SERVEUR sous un compte de BAC
(`--compte-bac`, defaut : github -> sandbox-online, pair -> sandbox-offline) par `spawn_as_sandbox_jobbed`
(primitive existante), environnement de l'enfant = liste blanche non secrete + valeurs du profil. Identifiants du
bac absents ou illisibles, principal illisible, spawn en echec, compte effectif inattendu -> REFUS nomme, JAMAIS de
repli (le serveur ne tourne jamais sous le compte de confiance). Hors principal de confiance : comportement inchange.

API ajoutee depuis le 2026-09-22 (premiere ligne de la docstring de chaque symbole) :
- `valeurs_pair` — Les secrets du connecteur des pairs, lus au coffre sous LEURS noms, poses sous ceux du serveur.
- `compte_courant` — Nom du compte du JETON de ce processus (jamais USERNAME : l'environnement ment sous runAs).
- `CompteBacIndisponible` — SEC-COF-022 : identifiants du compte de bac absents ou illisibles ; serveur REFUSE.
- `compte_bac` — Le compte de bac du serveur, ou CompteBacIndisponible. Illisible n'est pas absent.
- `environnement_mediee` — Environnement de l'enfant en mode medie : liste blanche NON secrete + valeurs du profil.
- `lancer_dans_le_bac` — Lance le serveur sous le compte de bac et attend sa fin ; rend son code de sortie.
"""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys

# Variables lues au coffre et transmises au serveur. La premiere est EXIGEE :
# sans elle le consentement refuse tout, donc la passerelle est inutilisable.
# Les trois suivantes sont optionnelles -- elles decrivent un client pre-inscrit,
# pour un connecteur qui ne sait pas s'enregistrer dynamiquement, et le module
# les exige ENSEMBLE ou pas du tout.
EXIGEE = "NOKIDO_BRIDGE_OAUTH_APPARIEMENT"
OPTIONNELLES = (
    "NOKIDO_BRIDGE_OAUTH_CLIENT_ID",
    "NOKIDO_BRIDGE_OAUTH_CLIENT_SECRET",
    "NOKIDO_BRIDGE_OAUTH_REDIRECT",
)

# Variables dont le NOM au coffre DIFFERE de celui attendu par le pont.
# {nom attendu par le pont: nom sous lequel le coffre le garde}
#
# DEFAUT MESURE le 2026-09-14. Le pont lit `NOKIDO_BRIDGE_GITHUB_TOKEN`
# (forge_github_bridge:322) tandis que le coffre garde le jeton sous
# `GITHUB_TOKEN` -- celui-la meme qui sert a publier. Sans ce pont nominal, le
# service demarre parfaitement, s'authentifie, accorde le consentement... et
# n'a AUCUN jeton pour appeler GitHub. L'appelant voit alors
#
#     owner = Nokido-labs   repositories visibles = 0
#
# et conclut a un probleme de DROITS sur l'organisation -- diagnostic plausible
# (il a deja ete vrai le 2026-09-11, un PAT fine-grained ne s'etend pas a une
# org) mais faux ici : il n'y avait pas de jeton du tout. Un nom qui differe
# d'un cote a l'autre ne se voit dans aucun journal.
ALIAS_COFFRE = {
    "NOKIDO_BRIDGE_GITHUB_TOKEN": "GITHUB_TOKEN",
    "NOKIDO_BRIDGE_CAPABILITY_KEY": "NOKIDO_BRIDGE_CAPABILITY_KEY",
}
PORT_PAR_DEFAUT = 8791

# PROFILS (2026-09-28, connecteur des pairs cloud). Le patron est le meme -- coffre ->
# environnement du SEUL sous-processus -- et le profil `github` reste le defaut, inchange.
# Le connecteur des pairs a SES secrets, jamais ceux du pont : un autre code d'appariement
# (choisi par l'owner, jamais genere par un agent), une autre clef de signature, un autre
# registre de clients. {nom attendu par le serveur: nom au coffre}.
PROFIL_PAIR = {
    "exigee": ("NOKIDO_BRIDGE_OAUTH_APPARIEMENT", "NOKIDO_PAIR_OAUTH_APPARIEMENT"),
    "alias": {"NOKIDO_BRIDGE_CAPABILITY_KEY": "NOKIDO_PAIR_CAPABILITY_KEY"},
    "registre": ("sandbox", "pair_oauth_clients.json"),
    "script": "forge_pair_mcp.py",
    "port": 8793,
}


def racine() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parent.parent


def lire(nom: str):
    """Rend la valeur du coffre, ou None. Ne journalise JAMAIS la valeur."""
    chemin_app = str(racine() / "app")
    if chemin_app not in sys.path:
        sys.path.insert(0, chemin_app)
    try:
        from forge_secrets import get_secret
    except Exception:  # noqa: BLE001 — muet-ok : l'absence est DITE par decider_lancement
        return None
    try:
        return get_secret(nom)
    except Exception:  # noqa: BLE001 — muet-ok : idem
        return None


def decider_lancement(valeurs: dict):
    """Rend (autorise, motif). Le motif ne contient AUCUNE valeur, meme tronquee."""
    if not (valeurs.get(EXIGEE) or "").strip():
        return False, (
            f"REFUS : {EXIGEE} introuvable au coffre. Le consentement est "
            f"fail-closed : sans cette valeur il refuserait TOUT code, y compris "
            f"le bon, en affichant « Code errone » a l'operateur. Poser la valeur "
            f"au coffre, puis relancer."
        )
    presents = [n for n in OPTIONNELLES if (valeurs.get(n) or "").strip()]
    if presents and len(presents) != len(OPTIONNELLES):
        manquants = [n for n in OPTIONNELLES if n not in presents]
        return False, (
            "REFUS : client pre-inscrit INCOMPLET — manque " + ", ".join(manquants)
            + ". Le module les exige ENSEMBLE : un identifiant sans secret ouvrirait "
              "sans authentifier, sans redirection declaree laisserait la "
              "redirection libre."
        )
    quoi = "appariement" + (" + client pre-inscrit" if presents else " seul")
    return True, f"secrets lus au coffre ({quoi})"


# Ou vivent les clients inscrits dynamiquement, quand personne ne l'a dit.
REGISTRE_PAR_DEFAUT = ("sandbox", "bridge_oauth_clients.json")


def environnement(valeurs: dict, base=None, registre=REGISTRE_PAR_DEFAUT) -> dict:
    """Seul canal admis pour les secrets : l'environnement du sous-processus.

    DEFAUT PAYE le 2026-09-14, DEUX FOIS DANS LA MEME SOIREE. Le serveur EXIGE
    `NOKIDO_BRIDGE_OAUTH_CLIENTS` explicitement -- c'est la bonne decision cote
    serveur, qui ne doit pas deviner ou ecrire. Mais elle n'etait posee que dans
    `services.toml` : un lancement par tout autre chemin (`run_job`, une console)
    partait donc SANS registre, les clients inscrits vivaient en memoire, et
    l'appelant recevait des heures plus tard

        error: invalid_request
        "Client ID '<uuid>' not found"

    alors que son identifiant etait bel et bien sur le disque. Le serveur ne
    devine pas ; le LANCEUR, lui, sait ou est la racine -- c'est son travail.
    Poser la valeur ICI supprime la dependance a la memoire de celui qui lance,
    sans toucher au contrat du serveur. Une valeur deja presente est RESPECTEE.
    """
    env = dict(os.environ if base is None else base)
    for nom, val in valeurs.items():
        if val:
            env[nom] = str(val)
    if not (env.get("NOKIDO_BRIDGE_OAUTH_CLIENTS") or "").strip():
        env["NOKIDO_BRIDGE_OAUTH_CLIENTS"] = str(racine().joinpath(*registre))
    # Site utilisateur masque UNIQUEMENT pour l'interprete de base miniforge (sys.executable) ; valeur deja posee
    # respectee. Les envs (laforge_py314...) restent inchanges (decision owner 22/10).
    if sys.executable.replace("\\", "/").rstrip("/").lower().endswith("/miniforge3/python.exe"):
        env.setdefault("PYTHONNOUSERSITE", "1")
    return env


def commande(port: int = PORT_PAR_DEFAUT, passerelle: str = "github") -> list:
    """Ligne de commande — volontairement SANS le moindre secret."""
    if passerelle == "pair":
        return [sys.executable, str(racine() / "tools" / PROFIL_PAIR["script"]), "--port", str(port)]
    return [sys.executable, str(racine() / "tools" / "forge_github_bridge_mcp.py"),
            "--transport", "http", "--port", str(port)]


# --- MEDIATION SOUS LE PRINCIPAL DE CONFIANCE (17/12, SEC-COF-022) ----------------------------------------------------
#
# USER_TRUSTED de app/forge_sandbox_exec.py (Windows) et POSIX_TRUSTED de forge_sandbox_setup (NR : egalite verifiee).
COMPTES_DE_CONFIANCE = ("LaForgeTrusted", "nokido-trusted")
COMPTES_BAC = {"sandbox-online": True, "sandbox-offline": False}  # mode runAs -> online
# Seul ce qui n'est PAS un secret traverse vers l'enfant (liste BLANCHE : une liste noire laisserait passer tout nom
# inconnu -- jeton court du lanceur, cle posee par le superviseur). Le bloc d'environnement du compte de bac (TEMP,
# USERPROFILE...) est pose par spawn_as_sandbox_jobbed lui-meme.
# Reglages NON secrets lus par les serveurs (grep environ des 4 modules serveur, 17/12) : sans eux le serveur
# demarrerait sans revocations, sans filtre IP, sans URL publique. NOKIDO_BRIDGE_HABILITATION (borne stdio) n'en est
# PAS : c'est une habilitation, pas un reglage.
_ENV_ADMIS = frozenset({
    "PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE",
    "NOKIDO_BRIDGE_OAUTH_CLIENTS", "NOKIDO_PAIR_PUBLIC_URL", "NOKIDO_BRIDGE_PUBLIC_URL",
    "NOKIDO_PAIR_JOURNAL_CONSENTEMENT", "NOKIDO_PAIR_ETAT_DEMANDES", "NOKIDO_OAUTH_PASSERELLE",
    "NOKIDO_BRIDGE_OAUTH", "NOKIDO_BRIDGE_OAUTH_DUREE_S", "NOKIDO_BRIDGE_OAUTH_DUREE_SUITE_S",
    "NOKIDO_BRIDGE_REVOKED", "NOKIDO_BRIDGE_IP_FILTER", "NOKIDO_BRIDGE_ALLOWED_IPS",
    "NOKIDO_BRIDGE_TRUSTED_PROXIES", "NOKIDO_BRIDGE_EXIGER_HABILITATION", "NOKIDO_BRIDGE_TRANSPORT",
    "NOKIDO_BRIDGE_HTTP_PORT",
})
_ENV_ADMIS_PREFIXES = ("PYTHON",)


def _sandbox_exec():
    """app/forge_sandbox_exec, importe a la demande (branche medie seulement)."""
    if str(racine()) not in sys.path:
        sys.path.insert(0, str(racine()))
    from nokido_agent.app import forge_sandbox_exec
    return forge_sandbox_exec


#: Choix owner 17/12 « superviseur SYSTEM » : LaForge-Master (supervisor.ts) est un service NSSM LocalSystem (registre
#: ObjectName, job_16dae46d5136) ; un service SANS runAs est lance par lui sous ce compte. SYSTEM lit .sandbox_creds et
#: detient les privileges de CreateProcessAsUser, ce que LaForgeTrusted n'a pas : il est donc principal mediateur.
SID_SYSTEME = "S-1-5-18"


def jeton_systeme() -> bool:
    """Le JETON de ce processus est-il LocalSystem ? Compare le SID, jamais le nom (localise : « Systeme » sur un
    Windows francais -- une comparaison par nom laisserait le serveur expose sous SYSTEM). Hors Windows : False (aucune
    mediation sous root). Leve si illisible."""
    if os.name != "nt":
        return False
    import win32api
    import win32security
    jeton = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32security.TOKEN_QUERY)
    try:
        sid = win32security.GetTokenInformation(jeton, win32security.TokenUser)[0]
    finally:
        jeton.Close()
    return win32security.ConvertSidToStringSid(sid) == SID_SYSTEME


def compte_courant() -> str:
    """Nom du compte du JETON de ce processus (jamais USERNAME : l'environnement ment sous runAs).

    Le lanceur runAs replie l'environnement du superviseur (SYSTEM) par-dessus celui du compte lance : `USERNAME` et
    `getpass.getuser()` nommeraient le mauvais principal. Leve si illisible."""
    if os.name == "nt":
        import win32api
        return str(win32api.GetUserName())
    import pwd
    return pwd.getpwuid(os.geteuid()).pw_name


def _identifiants_bac() -> dict:
    return _sandbox_exec()._load_creds()


def _purger_creds() -> None:
    """Phase 23A (forge_sandbox_exec l.185) : identifiants dechiffres purges apres usage -- ce lanceur vit aussi
    longtemps que le serveur ; le mot de passe de LaForgeTrusted ne doit pas y rester en memoire."""
    try:
        _sandbox_exec().purge_creds_cache()
    except Exception:  # noqa: BLE001 — muet-ok : purge best-effort, le cache expire de lui-meme (TTL 30 s)
        pass


class CompteBacIndisponible(RuntimeError):
    """SEC-COF-022 : identifiants du compte de bac absents ou illisibles ; serveur REFUSE.

    Jamais de repli : lancer le serveur sous le compte de confiance lui donnerait le coffre."""


def compte_bac(online: bool) -> str:
    """Le compte de bac du serveur, ou CompteBacIndisponible. Illisible n'est pas absent."""
    fse = _sandbox_exec()
    compte = fse.USER_ONLINE if online else fse.USER_OFFLINE
    try:
        connus = _identifiants_bac()
        present = bool(connus.get(compte))
    except Exception as exc:  # noqa: BLE001 -- illisible : refus DIT illisible (UNKNOWN != NO)
        raise CompteBacIndisponible(
            f"MEDIATION_BAC_ILLISIBLE : identifiants du bac illisibles depuis ce processus ({type(exc).__name__}) -- "
            f"presence de {compte} INCONNUE ; serveur REFUSE (aucun repli sous le compte de confiance)") from None
    finally:
        _purger_creds()
    if not present:
        raise CompteBacIndisponible(
            f"MEDIATION_BAC_ABSENT : {compte} non provisionne ; serveur REFUSE (aucun repli sous le compte de "
            f"confiance) -- geste owner : tools/forge_sandbox_setup.py en console admin")
    return compte


def environnement_mediee(valeurs: dict, base=None, registre=REGISTRE_PAR_DEFAUT) -> dict:
    """Environnement de l'enfant en mode medie : liste blanche NON secrete + valeurs du profil."""
    source = os.environ if base is None else base
    admis = {k: v for k, v in source.items()
             if k.upper() in _ENV_ADMIS or k.upper().startswith(_ENV_ADMIS_PREFIXES)}
    return environnement(valeurs, base=admis, registre=registre)


class _EnvironSeul:
    """`os.environ` remplace par `env` le temps du spawn : spawn_as_sandbox_jobbed replie os.environ dans l'enfant
    (forge_sandbox_exec, bloc d'environnement) ; ce processus ne fait que lancer et attendre. Restaure a la sortie."""

    def __init__(self, env: dict):
        self.env, self.avant = env, None

    def __enter__(self):
        self.avant = dict(os.environ)
        os.environ.clear()
        os.environ.update(self.env)

    def __exit__(self, *_exc):
        os.environ.clear()
        os.environ.update(self.avant)


def _spawn_bac(commande: str, online: bool = False, cwd=None, user=None) -> dict:
    return _sandbox_exec().spawn_as_sandbox_jobbed(commande, online=online, cwd=cwd, user=user,
                                                   environ=os.environ)  # explicite : celui pose par _EnvironSeul


def _attendre_enfant(spawned: dict) -> int:
    import win32event
    import win32process
    win32event.WaitForSingleObject(spawned["_proc"], win32event.INFINITE)
    return int(win32process.GetExitCodeProcess(spawned["_proc"]))


def _abandonner(spawned: dict) -> None:
    """Ferme le job (KILL_ON_JOB_CLOSE) : l'enfant lance sous un compte inattendu meurt."""
    job = (spawned or {}).get("_job")
    if job is not None:
        try:
            import win32api
            win32api.CloseHandle(job)
        except Exception:  # noqa: BLE001 — muet-ok : le refus est dit par l'appelant
            pass


def lancer_dans_le_bac(cmd: list, env: dict, online: bool, attendu: str) -> int:
    """Lance le serveur sous le compte de bac et attend sa fin ; rend son code de sortie.

    Leve CompteBacIndisponible si le spawn echoue ou si le compte effectif differe de `attendu` (aucun repli)."""
    commande_txt = subprocess.list2cmdline([str(c) for c in cmd])
    try:
        with _EnvironSeul(env):
            spawned = _spawn_bac(commande_txt, online=online, cwd=str(racine()))
    except Exception as exc:  # noqa: BLE001 -- motif sans valeur : le type et le message de la primitive
        raise CompteBacIndisponible(f"MEDIATION_SPAWN_ECHEC sous {attendu} : {type(exc).__name__}: {exc}") from None
    finally:
        _purger_creds()
    effectif = str((spawned or {}).get("sandbox_user") or "")
    if effectif != attendu:
        _abandonner(spawned)
        raise CompteBacIndisponible(f"MEDIATION_COMPTE_INATTENDU : serveur sous {effectif or '?'} au lieu de "
                                    f"{attendu} ; enfant abandonne (job ferme)")
    print(f"serveur lance sous {effectif} (pid {spawned.get('pid')})", file=sys.stderr)
    return _attendre_enfant(spawned)


def valeurs_pair() -> dict:
    """Les secrets du connecteur des pairs, lus au coffre sous LEURS noms, poses sous ceux du serveur."""
    attendu, au_coffre = PROFIL_PAIR["exigee"]
    valeurs = {attendu: lire(au_coffre)}
    for attendu, au_coffre in PROFIL_PAIR["alias"].items():
        valeurs[attendu] = lire(au_coffre)
    return valeurs


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Lance la passerelle MCP avec les secrets du coffre.")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--passerelle", choices=("github", "pair"), default="github",
                    help="github (defaut, inchange) ou pair (connecteur des pairs cloud)")
    ap.add_argument("--dry-run", action="store_true",
                    help="verifie les secrets et imprime la commande, sans lancer")
    ap.add_argument("--compte-bac", choices=tuple(COMPTES_BAC), default=None,
                    help="mode medie (lanceur sous le compte de confiance) : compte de bac du serveur ; defaut "
                         "github -> sandbox-online, pair -> sandbox-offline")
    a = ap.parse_args(argv)

    # SEC-COF-022 : le principal est lu dans le JETON, AVANT toute lecture du coffre. Illisible -> refus (on ne sait
    # pas si l'on est le compte de confiance : lancer en direct pourrait mettre le serveur sous ce compte).
    try:
        principal = compte_courant()
        systeme = jeton_systeme()
    except Exception as exc:  # noqa: BLE001
        print(f"REFUS : MEDIATION_PRINCIPAL_ILLISIBLE ({type(exc).__name__}) -- compte de ce lanceur inconnu ; "
              f"serveur non lance (aucun repli)", file=sys.stderr)
        return 1
    medie = systeme or principal.lower() in {c.lower() for c in COMPTES_DE_CONFIANCE}
    online = COMPTES_BAC[a.compte_bac] if a.compte_bac else (a.passerelle == "github")
    # Nom distinct : la boucle des alias du profil github rebinde `attendu` plus bas (defaut vu au NR, 17/12).
    compte_serveur = None
    if medie:
        try:
            compte_serveur = compte_bac(online)  # AVANT le coffre : aucun secret lu pour un lancement refuse
        except CompteBacIndisponible as exc:
            print(f"REFUS : {exc}", file=sys.stderr)
            return 1
        print(f"mediation : lanceur sous {principal}, serveur sous {compte_serveur}", file=sys.stderr)

    def _lancer(cmd, valeurs, registre):
        if not medie:
            return subprocess.call(cmd, env=environnement(valeurs, registre=registre), cwd=str(racine()))
        try:
            return lancer_dans_le_bac(cmd, environnement_mediee(valeurs, registre=registre), online,
                                      compte_serveur)
        except CompteBacIndisponible as exc:
            print(f"REFUS : {exc}", file=sys.stderr)
            return 1

    if a.passerelle == "pair":
        valeurs = valeurs_pair()
        cle = "NOKIDO_BRIDGE_CAPABILITY_KEY"
        if not (valeurs.get(cle) or "").strip():
            print("AVERTISSEMENT : NOKIDO_PAIR_CAPABILITY_KEY introuvable au coffre -- clef ephemere : "
                  "les habilitations mourront au redemarrage (les pairs devront reconsentir).",
                  file=sys.stderr)
        autorise, motif = decider_lancement(valeurs)
        if not autorise:
            motif = motif.replace(EXIGEE, "NOKIDO_PAIR_OAUTH_APPARIEMENT (code choisi par l'owner)")
        print(motif, file=sys.stderr)
        if not autorise:
            return 2
        env = environnement(valeurs, registre=PROFIL_PAIR["registre"])
        cmd = commande(a.port or PROFIL_PAIR["port"], "pair")
        print("registre des clients OAuth :", env["NOKIDO_BRIDGE_OAUTH_CLIENTS"], file=sys.stderr)
        print("lancement :", " ".join(cmd), file=sys.stderr)
        if a.dry_run:
            print("DRY-RUN : rien n'a ete lance", file=sys.stderr)
            return 0
        return _lancer(cmd, valeurs, PROFIL_PAIR["registre"])

    a.port = a.port or PORT_PAR_DEFAUT
    valeurs = {nom: lire(nom) for nom in (EXIGEE,) + OPTIONNELLES}
    for attendu, au_coffre in ALIAS_COFFRE.items():
        valeurs[attendu] = lire(au_coffre)
    manquants = [n for n in ALIAS_COFFRE if not (valeurs.get(n) or "").strip()]
    if manquants:
        # NON bloquant : le pont demarre, mais il faut DIRE ce qu'il ne pourra
        # pas faire. Un service qui repond sans pouvoir travailler produit un
        # verdict « 0 resultat » que l'appelant impute a des droits manquants.
        print("AVERTISSEMENT : " + ", ".join(manquants) + " introuvable(s) au "
              "coffre — les appels GitHub echoueront et l'appelant lira « 0 "
              "depot », ce qui ressemble a un defaut de droits.", file=sys.stderr)
    autorise, motif = decider_lancement(valeurs)
    print(motif, file=sys.stderr)
    if not autorise:
        return 2

    env = environnement(valeurs)
    print("registre des clients OAuth :", env["NOKIDO_BRIDGE_OAUTH_CLIENTS"],
          file=sys.stderr)

    cmd = commande(a.port)
    print("lancement :", " ".join(cmd), file=sys.stderr)
    if a.dry_run:
        print("DRY-RUN : rien n'a ete lance", file=sys.stderr)
        return 0
    return _lancer(cmd, valeurs, REGISTRE_PAR_DEFAUT)


if __name__ == "__main__":
    sys.exit(main())
