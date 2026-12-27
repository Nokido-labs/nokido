"""tools/forge_dist_publish.py — recurring publish of one version into the
persistent, SEPARATE distribution repo (nokido-dist). Idempotent, SemVer
tag, push to GitHub (cible verifiee) ; Codeberg en miroir OPT-IN.

Division of labour (anti-dup) :
  - launch_public_mirror.py  -> ONE-SHOT bootstrap (births the public repo,
    single clean-slate commit, eSoleau IP filing). Run ONCE.
  - forge_release_assets.py  -> the downloadable assets (source tarball +
    int8 RAG Knowledge Pack + SHA256SUMS) attached to a Release.
  - THIS                     -> the RECURRING version sync. Snapshot the
    curated beta tip into the persistent dist clone, commit vX.Y.Z on TOP of
    the previous version (history ACCUMULATES), tag, push both remotes.

Model : one commit + one SemVer tag per version. Users `git pull` to update ;
diffs/changelog work. Heavy assets stay OUT of git (attached to the Release).
The dist clone is a SEPARATE repo -> its pushes are NOT subject to the source
repo's egress gate.

Usage :
  LAFORGE_PYTHON tools/forge_dist_publish.py --version 0.1.0
  LAFORGE_PYTHON tools/forge_dist_publish.py --version 0.1.1 --push
  LAFORGE_PYTHON tools/forge_dist_publish.py --version 0.2.0 --with-assets --push
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import datetime as _dt
import tarfile
from pathlib import Path

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

ROOT = Path(__file__).resolve().parent.parent  # source repo (Nokido)
TMP = Path("C:/tmp") if sys.platform == "win32" else Path("/tmp")
logger = logging.getLogger(__name__)

# 2026-07-17 : repos RENOMMES laforge-dist -> nokido-dist des deux cotes (GitHub l'etait
# depuis le 08/07 ; Codeberg renomme ce jour via l'API, releases v0.1.0/v0.2.0 preservees).
# Les DEUX forges redirigent l'ancien nom (verifie : l'API Codeberg resout encore
# laforge-dist en 200) -- mais une redirection est un FILET, pas une adresse : elle meurt
# si quelqu'un recree un repo au vieux nom, et le push partirait alors ailleurs EN SILENCE.
# On pointe donc le nom canonique. Cf blackboard CLAUDE_ram_churn_boot_2026-07-17 pour la
# demonstration de ce qu'un lookup perime coute quand personne ne le voit.
DEFAULT_DIST_PATH = TMP / "nokido-dist"
# 2026-09-30 (owner) : la VITRINE publique est GitHub `Nokido-labs/nokido` (ex-nokido-dist,
# renomme ce jour, id 1276398399 inchange ; l'ancien nom redirige). L'atelier source est
# `Nokido-labs/nokido-private`. Le promoteur vise la VITRINE ; le dist-manifest ne nomme
# jamais l'atelier (SOURCE_PUBLIEE).
# 2026-09-20 (owner) : la cible VERIFIEE etait GitHub `Nokido-labs/nokido-dist`.
# Codeberg etait declare « primary (sovereign) » alors qu'il n'est PAS lisible
# depuis ce poste — mesure du jour : `git ls-remote` y demande une
# authentification (« could not read Username »), donc son etat reel est
# INDETERMINE : ni vide, ni porteur. Or `ensure_dist_repo` clone le PREMIER
# remote qui PORTE un historique : laisser une autorite qu'on ne sait pas lire
# en tete, c'est accepter qu'elle gagne le jour ou elle repond. Codeberg devient
# donc OPT-IN (`--with-codeberg`), miroir et non autorite.
#
# `Nokido-labs/nokido-dist` redirige vers `Nokido-labs/nokido` depuis le renommage
# (meme id 1276398399) : on ecrit l'identite CANONIQUE plutot que de dependre d'une
# redirection historique qui peut cesser un jour.
DIST_REPO_GITHUB = "Nokido-labs/nokido"
CODEBERG_URL = "https://codeberg.org/user/nokido-dist.git"   # miroir opt-in (nom Codeberg inchange)
# `source.repository` du dist-manifest.json, qui part AVEC la vitrine publique.
# 2026-09-30 : `Nokido-labs/nokido` y designerait la vitrine elle-meme (ou ce sha
# n'existe pas), et le nom de l'atelier prive n'a pas a y figurer. La preuve de
# provenance est `source.sha` + la certification CI, pas un nom de depot.
SOURCE_PUBLIEE = "atelier prive (non publie)"
DEFAULT_REMOTES = {
    "github": "https://github.com/%s.git" % DIST_REPO_GITHUB,  # cible VERIFIEE
}
# IDENTITE DE PUBLICATION — pseudonyme, jamais l'identite civile.
#
# Mesure du 2026-09-20 sur le distant : 4 commits publies sur 5 portaient
# l'identite civile, le seul correct (2026-07-09) ayant visiblement ete fait A
# LA MAIN. L'outil, lui, l'a toujours eue en dur -- donc chaque promotion
# outillee REGRESSE vers l'identite civile, et la convention ne tenait que
# lorsqu'un humain court-circuitait l'outil. Meme motif que le hostname trouve
# le meme soir : une regle appliquee a la main la ou l'outil fait l'inverse.
#
# Le commit ET le tag annote portent ces valeurs (deux sites, L701 et L724) :
# corriger l'un sans l'autre laisserait l'identite dans l'objet-tag.
AUTHOR_NAME = "user"
# Adresse PSEUDONYME. L'ancienne etait une adresse personnelle (mesuree : ni
# `noreply`, ni liee au pseudonyme), et elle est publiee dans les memes commits
# que l'identite civile. La forme `<handle>@users.noreply.github.com` est
# l'adresse de confidentialite standard de la forge : elle rattache l'auteur au
# compte sans exposer de boite reelle.
AUTHOR_EMAIL = "user@users.noreply.github.com"
# RETIREE le 2026-09-20 : adresse personnelle, remplacee par la ligne ci-dessus.
# Elle avait d'abord ete laissee APRES la nouvelle, donc Python gardait l'ancienne
# et le correctif ne changeait RIEN tout en se relisant comme correct.
# Elle demeure dans l'historique git : retirer de HEAD n'est pas un scrub.
# (Le commentaire la citait encore en clair : retire le 2026-09-30 -- un
# commentaire publie EST une publication.)
SEMVER = re.compile(r"^\d+\.\d+\.\d+([.\-+].+)?$")

# Documents ou un titulaire IDENTIFIABLE est requis (decision owner 2026-09-30) :
# le nom civil y reste. Partout ailleurs, sa presence REFUSE la publication.
IDENTITE_AUTORISEE = frozenset({
    "NOTICE", "docs/CLA.md", "COMMERCIAL.md", "COMMERCIAL.fr.md", "docs/COMMERCIAL_LICENSE.md",
    # Archives le 2026-10-26 (decision owner) : memes documents, nouveau chemin.
    "docs/archive/COMMERCIAL.md", "docs/archive/COMMERCIAL.fr.md",
})


_CRED_RE = re.compile(r"(https?://)[^/@\s]*@")


def _sans_secret(s: str) -> str:
    """Retire un credential d'une URL avant tout affichage.

    La sortie de ce script part dans un journal de job, archive ET indexe en
    RAG : une URL complete imprimee la-dedans est un secret publie (mesure
    2026-09-19). Depuis le 2026-09-20 la voie « PAT dans l'URL » est SUPPRIMEE
    (cf. `_refuser_credential_dans_url`) : ce filtre reste en defense en
    profondeur, pour qu'un futur glissement ne publie rien.
    """
    return _CRED_RE.sub(r"\1***@", s or "")


def _refuser_credential_dans_url(nom: str, url: str) -> None:
    """Un credential dans l'URL est INTERDIT, pas seulement decourage.

    Owner 2026-09-20 : cette voie est supprimee, pas rendue non-defaut. Un PAT
    place la finit dans `git remote`, dans `.git/config` et dans argv — trois
    endroits qu'on ne revoque pas, et dont deux survivent au processus. Le
    laisser possible, c'est accepter qu'un appel futur le reprenne par accident.
    """
    if _CRED_RE.search(url or ""):
        raise SystemExit(
            "[auth] REFUS : l'URL du remote %s porte un credential. Cette voie "
            "est SUPPRIMEE — le jeton passe par l'environnement du sous-processus "
            "git, jamais par l'URL (elle finirait dans .git/config et dans argv)."
            % nom)


# Le helper ne repond qu'a git, et il lit le jeton dans l'ENVIRONNEMENT : la
# ligne de commande porte le nom de la variable, JAMAIS sa valeur.
_GIT_CRED_HELPER = ('!f() { test "$1" = get || exit 0; echo username=x; '
                    'echo "password=$GH_TOKEN"; }; f')
# `credential.helper=` vide REINITIALISE la liste heritee avant d'ajouter la
# notre : sans ce premier `-c`, le gestionnaire du compte reste dans la chaine
# et retente un prompt qu'aucun job detache ne peut satisfaire (mesure du jour).
_GIT_AUTH = ["-c", "credential.helper=",
             "-c", "credential.helper=" + _GIT_CRED_HELPER]

# `safe.directory` sur TOUTES les commandes du clone dist, pas seulement sur
# celles du depot source. Mesure du 2026-09-20 : le clone est cree par le compte
# d'un job deporte (SID …-1008) tandis que la publication, qui exige des
# variables d'environnement qu'un `run_job` ne transmet pas, tourne sous un
# autre compte (…-1009). git refuse alors en « detected dubious ownership ».
#
# J'avais ecrit l'INVERSE dans un NR une heure plus tot — « les commandes du
# clone dist n'en ont pas besoin, il appartient au compte qui l'a clone ». Vrai
# tant qu'UN SEUL compte fait tout ; faux des que la chaine en traverse deux, ce
# que la porte de publication impose precisement. Une justification qui tient
# par coincidence se lit comme une regle.
_GIT_DIST = ["git", "-c", "safe.directory=*"]


def _jeton_github() -> str:
    """Jeton du COFFRE, en memoire du parent — fail-closed, et qui DIT pourquoi.

    ABSENT et ILLISIBLE sont distingues : un coffre qu'on n'a pas su lire n'est
    pas un coffre vide. Les deux refusent, mais pas pour la meme raison, et le
    remede n'est pas le meme.

    Pourquoi refuser plutot que continuer : sans credential, la lecture du
    remote echoue, le remote est classe ILLISIBLE, et c'est precisement l'etat
    ou un `git init` fabriquerait un historique ORPHELIN. Mieux vaut s'arreter
    ici, en nommant la cause, que trois etapes plus loin sur un symptome.
    """
    try:
        if str(ROOT / "app") not in sys.path:
            sys.path.insert(0, str(ROOT / "app"))
        from forge_secrets import get_secret
    except Exception as e:  # noqa: BLE001
        raise SystemExit(
            "[auth] REFUS : coffre INJOIGNABLE (%s). Le depot dist est PRIVE : "
            "sans jeton, rien ne peut etre lu ni publie." % type(e).__name__)
    for cle in ("GH_TOKEN", "GITHUB_TOKEN"):
        try:
            jeton = get_secret(cle)
        except Exception as e:  # noqa: BLE001
            raise SystemExit("[auth] REFUS : coffre ILLISIBLE sur %s (%s)"
                             % (cle, type(e).__name__))
        if jeton:
            print("[auth] jeton lu au coffre (cle %s) — injecte en ENV, "
                  "jamais en URL ni en argv" % cle)
            return jeton
    raise SystemExit(
        "[auth] REFUS : aucun jeton (GH_TOKEN, GITHUB_TOKEN) dans le coffre. "
        "Le depot dist est PRIVE ; sans credential la lecture du remote echoue, "
        "et c'est exactement l'etat ou un `git init` fabriquerait un orphelin.")


def _env_git(base=None) -> dict:
    """Environnement des sous-processus git : jeton + aucun prompt possible."""
    env = dict(base if base is not None else os.environ)
    env["GH_TOKEN"] = _jeton_github()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    return env


def run(cmd, cwd=None, check=True, capture=False, env=None):
    print(f"  $ {_sans_secret(' '.join(cmd))}")
    r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env,
                       capture_output=capture, text=True, encoding="utf-8",
                       errors="replace")
    if check and r.returncode != 0:
        err = _sans_secret((r.stderr or "") if capture else "")[-800:].strip()
        if err:
            sys.stderr.write(err + "\n")
        raise SystemExit("command failed (%d): %s%s"
                         % (r.returncode, _sans_secret(' '.join(cmd)),
                            (" | stderr: " + err) if err else ""))
    return r


def _etat_distant(url: str):
    """('PORTE' | 'VIDE' | 'ILLISIBLE', detail) — un REFUS n'est pas un VIDE.

    Mesure 2026-09-19 : Codeberg refuse tant que le depot est prive (quota), le
    clone echoue, et l'ancien code lisait cet echec comme 'empty/absent remote'
    avant de faire `git init`. Resultat mesure : historique ORPHELIN dans
    C:/tmp/nokido-dist (merge-base rc=1, commit racine independant) qu'aucun push
    non force ne peut publier -- pendant que github/main portait bien v0.2.0.
    """
    # SONDE AUTHENTIFIEE ET NON INTERACTIVE.
    #
    # CORRECTION du 2026-09-20 : j'avais d'abord retire le credential helper en
    # ecrivant qu'« une lecture publique n'en a pas besoin ». C'etait FAUX —
    # `Nokido-labs/nokido-dist` est PRIVE. Ma lecture reussie depuis un autre
    # canal etait authentifiee par un gestionnaire d'identifiants en cache : je
    # n'avais pas eu a taper de mot de passe et j'en avais conclu qu'aucune
    # authentification n'avait eu lieu. Mesure qui tranche, meme compte, meme
    # URL : `git -c credential.helper= ls-remote` rend « could not read
    # Username ». Le manque n'etait donc pas une forme d'appel, c'etait un
    # CREDENTIAL.
    #
    # Le jeton vient du coffre et ne vit que dans l'ENV du sous-processus.
    r = run(["git", *_GIT_AUTH, "ls-remote", "--heads", url],
            check=False, capture=True, env=_env_git())
    if r.returncode != 0:
        return "ILLISIBLE", _sans_secret((r.stderr or r.stdout or "").strip())[:200]
    return ("VIDE" if not (r.stdout or "").strip() else "PORTE"), ""


def _sha_distant(url: str, ref: str):
    """sha de `ref` sur le distant, "" si absente, None si on n'a pas pu lire."""
    r = run(["git", *_GIT_AUTH, "ls-remote", url, ref], check=False,
            capture=True, env=_env_git())
    if r.returncode != 0:
        return None
    ligne = (r.stdout or "").strip().split("\n")[0].strip()
    return ligne.split("\t")[0] if ligne else ""


def ensure_dist_repo(dist: Path, remotes: dict) -> None:
    """Reutilise le clone, sinon clone le PREMIER remote qui PORTE un historique.

    `git init` n'est fait que si TOUS les remotes sont PROUVES vides. Un seul
    remote illisible suffit a refuser : initialiser par-dessus un historique
    qu'on n'a pas pu lire fabrique un orphelin, et l'orphelin ne se voit qu'au
    push, des semaines plus tard.
    """
    for _nom, _url in remotes.items():
        _refuser_credential_dans_url(_nom, _url)
    if not (dist / ".git").exists():
        if dist.exists():
            shutil.rmtree(dist)
        essais, repris = [], None
        for name, url in remotes.items():
            etat, detail = _etat_distant(url)
            if etat == "PORTE":
                # Meme forme que la sonde : depot PRIVE, jeton par l'ENV.
                rc = run(["git", *_GIT_AUTH, "clone", url, str(dist)],
                         check=False, env=_env_git()).returncode
                if rc == 0:
                    repris = name
                    break
                etat, detail = "ILLISIBLE", "clone rc=%d malgre des refs presentes" % rc
            essais.append((name, etat, detail))
        if repris is None:
            if any(e != "VIDE" for _n, e, _d in essais):
                raise SystemExit(
                    "[dist] REFUS : impossible de partir d'un historique connu.\n"
                    + "\n".join("    %-10s %-10s %s" % (n, e, d) for n, e, d in essais)
                    + "\n  Un remote ILLISIBLE n'est PAS un remote vide. `git init` ici "
                      "fabriquerait un historique orphelin, impossible a publier sans "
                      "--force. Rendre le remote lisible, ou le retirer de la liste.")
            print("[dist] tous les remotes sont PROUVES vides -> premiere publication")
            dist.mkdir(parents=True, exist_ok=True)
            run([*_GIT_DIST, "init", "-b", "main"], cwd=dist)
        else:
            print("[dist] historique repris depuis %s" % repris)
    for name, url in remotes.items():
        has = run([*_GIT_DIST, "remote", "get-url", name], cwd=dist,
                  check=False, capture=True).returncode == 0
        run([*_GIT_DIST, "remote", "set-url" if has else "add", name, url],
            cwd=dist)
    run([*_GIT_DIST, "fetch", "--all", "--tags"], cwd=dist, check=False)


def _charger_politique_publique():
    """Charge le juge unique (`forge_git_egress`) et le profil `public` (fail-closed)."""
    try:
        from nokido_agent.app import forge_git_egress as _eg
    except Exception:
        import sys as _s
        if str(ROOT / "app") not in _s.path:
            _s.path.insert(0, str(ROOT / "app"))
        import forge_git_egress as _eg  # type: ignore[no-redef]
    profil = (_eg.load_manifest().get("profiles") or {}).get("public")
    if not profil:
        raise RuntimeError("profil « public » absent du manifeste — publication refusee")
    motifs = profil.get("blocked_paths") or []
    # IP_CLEARANCE : documents LIBERES nommement (owner 2026-09-30).
    degages = set((profil.get("ip_clearance") or {}).keys())
    return _eg, profil, motifs, degages


def _appliquer_politique_publique(dist: Path) -> None:
    """Retire de l'arbre extrait TOUT chemin bloque par le profil public.

    POURQUOI C'EST ICI ET PAS AILLEURS. Le push de ce dist va vers un depot
    SEPARE (nokido-dist) : il n'est donc PAS soumis au gate egress du depot
    source (`forge_git_egress`), qui ne tourne que sur un push d'origin. Sans
    cette etape, `git archive` (export-ignore seul) recopierait des fichiers que
    la politique de publication interdit -- docs/ip, .agents, config env-
    specifique, seed, etc. -- et ils partiraient au public sans qu'aucun garde
    ne les voie. On applique donc ICI la MEME autorite, `blocked_paths` du profil
    public, avec le MEME `_path_blocked` que le gate : un seul juge.

    FAIL-CLOSED : politique illisible -> on refuse de publier (RuntimeError).
    """
    _eg, profil, motifs, degages = _charger_politique_publique()

    def _fichiers_hors_git():
        for racine, dossiers, fichiers in os.walk(dist):
            if ".git" in dossiers:
                dossiers.remove(".git")   # ne jamais descendre dans .git
            for nom in fichiers:
                ap = Path(racine) / nom
                yield ap, ap.relative_to(dist).as_posix()

    retires = 0
    par_regle: dict = {}
    for ap, rel in list(_fichiers_hors_git()):
        r = _eg._path_blocked(rel, motifs, degages)
        if r:
            ap.unlink()
            retires += 1
            cle = str(r if isinstance(r, str) else "?")
            par_regle[cle] = par_regle.get(cle, 0) + 1
    print(f"[politique] {retires} fichier(s) retire(s) par blocked_paths "
          f"(profil public) : {par_regle}")

    # Defense : plus AUCUN chemin bloque ne subsiste dans l'arbre a publier.
    restants = [rel for _ap, rel in _fichiers_hors_git()
                if _eg._path_blocked(rel, motifs, degages)]
    if restants:
        raise RuntimeError("chemins bloques survivants dans le dist : %s" % restants[:10])

    # Un test qui importe un module retire par le juge unique serait orphelin en CI publique.
    _retirer_tests_orphelins(dist, motifs=motifs, degages=degages, _eg=_eg)

    # Cap de taille du profil : un fichier trop gros ne part pas en silence.
    cap = int(profil.get("max_file_bytes") or 0)
    if cap:
        trop = [rel for ap, rel in _fichiers_hors_git() if ap.stat().st_size > cap]
        if trop:
            raise RuntimeError("fichier(s) au-dessus du cap public %d o : %s" % (cap, trop[:10]))


# ---------------------------------------------------------------------------
# Generisation des chemins owner -> variables d'environnement.
# Le depot de REFERENCE n'est JAMAIS touche : ce transform s'applique au
# SNAPSHOT dist (clone separe), APRES blocked_paths, avant commit/push.
# Convention (owner 2026-09-15) : variables d'env -- elles s'expansent dans les
# lanceurs .bat/.ps1, et restent des placeholders lisibles dans .py/.md.
# ---------------------------------------------------------------------------
# ordre = specificite DECROISSANTE ; separateurs \, / et \\ captes par [\\/]+
# Limite AVANT un nom de machine : pas de lettre ni de chiffre juste avant (un
# `_` ou un `-` comptent comme limite -- `\b` ne voyait pas `user_DESKTOP-...`), OU
# un echappement litteral `\n` / `\t` / `\r` (lookbehind de largeur fixe 2).
_AVANT_NOM = r"(?:(?<=\\[ntr])|(?<![A-Za-z0-9]))"
_GEN_SUBS = [
    (re.compile(r"C:[\\/]+Users[\\/]+user[\\/]+Script python IA[\\/]+Nokido", re.I), "%NOKIDO_ROOT%"),
    (re.compile(r"C:[\\/]+Users[\\/]+user[\\/]+Script python IA", re.I), "%NOKIDO_WORKSPACE%"),
    (re.compile(r"C:[\\/]+Users[\\/]+user", re.I), "%USERPROFILE%"),
    # SEPARATEUR CONSERVE (lookahead) : mesure du 15/12, `"%NOKIDO_DATA%\\"` force changeait le SENS du code publie
    # (`"%NOKIDO_DATA%/faiss_index.bin"` -> saut de page `\f`, `"%NOKIDO_DATA%/RAG"` -> echappement invalide, JSON `\e` invalides).
    (re.compile(r"\bV:(?=[\\/])(?!\\[ntr])", re.I), "%NOKIDO_DATA%"),
    # Lecteur NU devant un saut (job_ec4842cf1830, refus du controle de sens) : `"# lit %NOKIDO_DATA%\n"` -- dans le TEXTE
    # l'echappement `\n`, dans la VALEUR un vrai saut. Les deux formes, pour que texte et valeur restent d'accord.
    (re.compile(r"\bV:(?=\\[ntr]|[\n\t\r])"), "%NOKIDO_DATA%"),
    (re.compile(r"\b192\.168\.\d{1,3}\.\d{1,3}\b"), "localhost"),
    (re.compile(r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"), "localhost"),
    (re.compile(r"\b172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}\b"), "localhost"),
    (re.compile(r"\bNaarob\b", re.I), "user"),
    # Le NOM DE MACHINE, trouve dans l'arbre PUBLIE par la verification J' du
    # 2026-09-20 : 4 fichiers du dist portaient le hostname reel, alors que
    # d'autres portaient deja `DESKTOP-…` ou `DESKTOP-XXXX`. La regle existait
    # donc dans les tetes et avait ete appliquee A LA MAIN par endroits, jamais
    # outillee — c'est la forme la plus trompeuse d'une convention : elle a
    # l'air tenue partout ou on regarde.
    #
    # MOTIF generique et non litteral : inscrire le hostname ici le ferait
    # entrer dans la source publiee (comme `user` y est deja), et ne
    # couvrirait que CETTE machine. Un motif couvre aussi la suivante.
    # `(?!XXXX)` : le motif recomptait son propre remplacant a chaque passe.
    # `_AVANT_NOM` : un echappement LITTERAL (`\n`, `\t`, `\r` ecrits dans un JSON
    # serialise) colle son `n`/`t`/`r` au nom -- `\b` n'y voit alors aucune limite.
    # Mesure du 2026-09-30 : perf_history/ami_py312_baseline.json portait
    # `\\n\\tDESKTOP-.../user`, rate par la generisation ET la defense residuelle.
    (re.compile(_AVANT_NOM + r"DESKTOP-(?!XXXX\b)[A-Z0-9]{4,}\b"), "DESKTOP-XXXX"),
    # La MEME machine en minuscules : `whoami` rend `desktop-xxxxxxx\compte`.
    # Mesure du 2026-09-30 : v0.20.2 publiee le portait dans 9 fichiers, le motif
    # majuscule seul le laissait passer. Insensible a la casse mais BORNE a la
    # forme des noms generes par Windows (7 caracteres dont un chiffre) : sans
    # borne, `Claude-Desktop-03052026` ou `claude-desktop-stdio` seraient reecrits.
    (re.compile(_AVANT_NOM + r"desktop-(?=[a-z0-9]{0,6}\d)[a-z0-9]{7}\b", re.I), "desktop-xxxx"),
    # SID d'une machine/compte local (S-1-5-21-<3 blocs>-<rid>) : l'identifie autant
    # que son nom (meme ligne, meme fichier, meme date). Les SID bien connus
    # (S-1-5-18, S-1-5-32-544...) ne designent aucune machine et restent intacts.
    (re.compile(r"\bS-1-5-21-\d{6,10}-\d{6,10}-\d{6,10}(?:-\d+)?\b"), "S-1-5-21-XXXX"),
    # TAILNET Tailscale et sous-domaine DuckDNS. Mesure du 2026-10-17 : le dist v0.20.12 publie portait le
    # tailnet de l'owner dans proxy_deno/core/services.toml -- aucun motif ne le couvrait. Motifs GENERIQUES
    # (une valeur reelle ici entrerait dans la source publiee). Les remplacants ne se re-comptent pas : `XXXX`
    # n'est pas hexadecimal, et `www` comme le remplacant sont exclus du motif DuckDNS.
    (re.compile(r"\btail[0-9a-f]{4,}\.ts\.net\b", re.I), "tailXXXX.ts.net"),
    (re.compile(r"\b(?!(?:www|XXXX)\.duckdns\.org\b)[a-z0-9-]+\.duckdns\.org\b", re.I), "XXXX.duckdns.org"),
]
# apres coup, plus AUCUN de ces marqueurs ne doit subsister en clair (defense)
_GEN_RESIDUEL = re.compile(
    r"C:[\\/]+Users[\\/]+user|\bV:[\\/]|\bNaarob\b|\b192\.168\.\d{1,3}\.\d{1,3}\b|"
    r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b|\b172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}\b|"
    r"(?:(?<=\\[ntr])|(?<![A-Za-z0-9]))desktop-(?=[a-z0-9]{0,6}\d)[a-z0-9]{7}\b|"
    r"\bS-1-5-21-\d{6,10}-\d{6,10}-\d{6,10}|"
    r"\btail[0-9a-f]{4,}\.ts\.net\b|\b(?!(?:www|XXXX)\.duckdns\.org\b)[a-z0-9-]+\.duckdns\.org\b", re.I)
# Fichiers EPINGLES par vendor.lock : seuls les motifs OWNER comptent comme residus. Les IPv4 privees d'un bundle
# tiers (versions v8 `10.x.y.z` dans babel.min.js, faker ipv4 de redoc) ne sont pas des donnees owner (revue 18/12).
_GEN_RESIDUEL_OWNER = re.compile(
    r"C:[\\/]+Users[\\/]+user|\bV:[\\/]|\bNaarob\b|"
    r"(?:(?<=\\[ntr])|(?<![A-Za-z0-9]))desktop-(?=[a-z0-9]{0,6}\d)[a-z0-9]{7}\b|"
    r"\bS-1-5-21-\d{6,10}-\d{6,10}-\d{6,10}|"
    r"\btail[0-9a-f]{4,}\.ts\.net\b|\b(?!(?:www|XXXX)\.duckdns\.org\b)[a-z0-9-]+\.duckdns\.org\b", re.I)
_GEN_BIN_EXT = {
    ".gif", ".png", ".jpg", ".jpeg", ".webm", ".webp", ".ico", ".pdf", ".zip",
    ".gz", ".tar", ".7z", ".db", ".sqlite", ".npz", ".npy", ".prof", ".pyc",
    ".pyd", ".dll", ".so", ".exe", ".bin", ".woff", ".woff2", ".ttf", ".mp4", ".jar",
}
_GEN_NOTE = (
    "# Chemins & variables d'environnement\n\n"
    "Ce depot public est generalise : les chemins specifiques a la machine\n"
    "d'origine sont remplaces par des variables d'environnement, a definir\n"
    "pour votre poste.\n\n"
    "| Variable | Role | Exemple |\n"
    "|---|---|---|\n"
    "| `%NOKIDO_ROOT%` | racine du depot Nokido | `C:\\Nokido` ou `~/nokido` |\n"
    "| `%NOKIDO_WORKSPACE%` | dossier parent (workspace) | `C:\\dev` |\n"
    "| `%NOKIDO_DATA%` | stockage donnees (embeddings, RAG) | `D:\\NokidoData` |\n"
    "| `%USERPROFILE%` | profil utilisateur (natif Windows) | `C:\\Users\\vous` |\n\n"
    "Les lanceurs `.bat`/`.ps1` expansent ces variables au runtime. Dans le\n"
    "code Python et la doc, ce sont des placeholders a adapter (ou via\n"
    "`os.path.expandvars`).\n"
)


# URL publiques DECLAREES (DIST-URL-001) : la generisation les laisse intactes et le
# controle des residus ne les compte pas. Toute URL non declaree portant le nom
# owner reste generalisee / refusee (fail-closed).
_GEN_URLS_PUBLIQUES_AUTORISEES: tuple[str, ...] = (
    "https://codeberg.org/Naarob/nokido-public",
)
_GEN_URL_PUBLIQUE_RX = re.compile(
    "|".join(
        re.escape(u) + r"(?:/[^\s\"'`<>()\[\]]*)?(?=[\s\"'`<>()\[\]]|$)"
        for u in _GEN_URLS_PUBLIQUES_AUTORISEES
    ),
    re.I,
)


def generiser_texte(txt: str) -> tuple[str, int]:
    """Remplace les marqueurs machine par des variables d'env. Pur, testable."""
    preserves: list[str] = []

    def _masquer(m: re.Match[str]) -> str:
        preserves.append(m.group(0))
        return f"\x00__NOKIDO_PUB_URL_{len(preserves) - 1}__\x00"

    if preserves is not None:
        txt = _GEN_URL_PUBLIQUE_RX.sub(_masquer, txt)
    n = 0
    for rx, repl in _GEN_SUBS:
        # remplacement par CALLABLE : le template re interprete '\' (bad escape
        # sur %NOKIDO_DATA%\). Un callable rend la chaine LITTERALE.
        txt, k = rx.subn(lambda _m, _r=repl: _r, txt)
        n += k
    for idx, val in enumerate(preserves):
        txt = txt.replace(f"\x00__NOKIDO_PUB_URL_{idx}__\x00", val)
    return txt, n


def _chaines_json(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _chaines_json(k)
            yield from _chaines_json(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _chaines_json(v)


def _chaines_python(src: str):
    """Constantes str d'un source Python, dans l'ordre ; None si illisible ou s'il emet un avertissement de syntaxe."""
    import ast
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        try:
            arbre = ast.parse(src)
        except (SyntaxError, SyntaxWarning, ValueError):
            return None
    return [n.value for n in ast.walk(arbre) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def _chaines_json_texte(t: str):
    try:
        return list(_chaines_json(json.loads(t)))
    except ValueError:
        return None


_GEN_MARQUEUR = re.compile(r"(?<!%)%[A-Z][A-Z_]{3,}%(?!%)")


def _format_casse(src: str):
    """Premier format `"..." % x` d'un source Python ou un marqueur `%NOM%` casse la substitution (« %N » n'est pas
    un format), ou None. Couvre le litteral, la concatenation et la constante nommee du meme fichier."""
    def _texte(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            return n.value
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            g, d = _texte(n.left), _texte(n.right)
            return None if g is None or d is None else g + d
        return None

    try:
        noeuds = list(ast.walk(ast.parse(src)))
    except (SyntaxError, ValueError):
        return None
    constantes = {c.id: _texte(n.value) for n in noeuds if isinstance(n, ast.Assign)
                  for c in n.targets if isinstance(c, ast.Name)}
    for n in noeuds:
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod):
            t = constantes.get(n.left.id) if isinstance(n.left, ast.Name) else _texte(n.left)
            m = _GEN_MARQUEUR.search(t or "")
            if m:
                return "ligne %d : %s" % (n.lineno, m.group(0))
    return None


def _controle_generisation(suffixe: str, avant: str, apres: str):
    """None si la generisation n'a change le SENS d'aucune chaine (constante Python, valeur JSON), sinon le motif.

    Invariant : chaque chaine APRES == generiser_texte(chaine AVANT). Un fichier deja illisible avant n'est pas juge
    ici (la defense residuelle le relit) ; lisible avant et illisible apres = refus.
    """
    lecteurs = {".py": _chaines_python, ".json": _chaines_json_texte}
    if suffixe not in lecteurs:
        return None
    a = lecteurs[suffixe](avant)
    if a is None:
        return None
    b = lecteurs[suffixe](apres)
    if b is None:
        return "illisible apres generisation (lisible avant)"
    attendu = [generiser_texte(s)[0] for s in a]
    if b != attendu:
        diff = next(((x, y) for x, y in zip(attendu, b) if x != y), (len(attendu), len(b)))
        return "sens change : %r au lieu de %r" % (diff[1], diff[0])
    if suffixe == ".py" and not _format_casse(avant):
        casse = _format_casse(apres)
        if casse:
            return "format Python casse par le marqueur insere (%s) : sortir le chemin du format" % casse
    return None


def _charger_vendored_lock(racine: Path) -> dict[str, str]:
    """Lit vendor.lock et retourne {path_posix: sha256} des bundles epingles."""
    lock_path = racine / "vendor.lock"
    if not lock_path.is_file():
        return {}
    try:
        data = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"vendor.lock illisible ou JSON invalide : {lock_path}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("vendored", []), list):
        raise RuntimeError(f"vendor.lock structure invalide : {lock_path}")
    res: dict[str, str] = {}
    for entry in data.get("vendored", []):
        if not isinstance(entry, dict) or not entry.get("path") or not entry.get("sha256"):
            raise RuntimeError(f"entree vendor.lock invalide (path ou sha256 manquant) : {entry!r}")
        res[str(entry["path"])] = str(entry["sha256"])
    return res


def _generiser_chemins_owner(dist: Path) -> None:
    """Generise le SNAPSHOT dist (repo source INTACT). Applique APRES
    blocked_paths. Fail-closed si un chemin owner absolu subsiste en clair."""
    vendored_paths = set(_charger_vendored_lock(dist))
    if not vendored_paths:
        vendored_paths = set(_charger_vendored_lock(ROOT))

    def _fichiers_hors_git():
        for racine, dossiers, fichiers in os.walk(dist):
            if ".git" in dossiers:
                dossiers.remove(".git")
            for nom in fichiers:
                yield Path(racine) / nom

    modifies = occ = 0
    binaires_marques: list = []
    illisibles: list = []
    sens_changes: list = []
    residuels: list = []
    for ap in _fichiers_hors_git():
        rel = ap.relative_to(dist).as_posix()
        if rel in vendored_paths:
            try:
                if b"user" in ap.read_bytes():
                    raise RuntimeError(f"donnee owner dans fichier epingle : {rel}")
            except OSError as e:
                raise RuntimeError(f"fichier epingle illisible : {rel} ({type(e).__name__})") from e
            continue
        if ap.suffix.lower() in _GEN_BIN_EXT:
            try:
                if b"user" in ap.read_bytes():
                    binaires_marques.append(ap.relative_to(dist).as_posix())
            except OSError as e:
                illisibles.append([ap.relative_to(dist).as_posix(), type(e).__name__])
            continue
        try:
            txt = ap.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            # Non transformable sans risque (encodage inconnu) : NOMME, et la defense residuelle le relit.
            illisibles.append([ap.relative_to(dist).as_posix(), type(e).__name__])
            continue
        if "\x00" in txt:
            continue
        neuf, k = generiser_texte(txt)
        if k:
            motif = _controle_generisation(ap.suffix.lower(), txt, neuf)
            if motif:
                sens_changes.append([ap.relative_to(dist).as_posix(), motif])
                continue
            ap.write_text(neuf, encoding="utf-8")
            modifies += 1
            occ += k
    if sens_changes:
        raise RuntimeError("generisation refusee, le sens du code ou des donnees changerait : %s" % sens_changes[:10])
    (dist / "PATHS.md").write_text(_GEN_NOTE, encoding="utf-8")
    print(f"[generisation] {modifies} fichier(s), {occ} marqueur(s) machine "
          f"-> variables d'env ; note PATHS.md ecrite")
    if binaires_marques:
        print("[generisation] AVERTISSEMENT binaires marques (non transformables) : "
              f"{binaires_marques}")
    if illisibles:
        print("[generisation] AVERTISSEMENT %d fichier(s) non transformables, relus par la defense : %s"
              % (len(illisibles), illisibles[:20]))

    residuels: list = []
    for ap in _fichiers_hors_git():
        rel = ap.relative_to(dist).as_posix()
        # Le CHEMIN aussi. Mesure du 2026-09-30 : 3 sorties Cython suivies sous
        # `app/build_cython/Users/<owner>/...` sont parties dans v0.20.2 et
        # v0.20.3 -- seuls les CONTENUS etaient lus. Un nom de fichier ne se
        # generise pas (il casserait les references) : il se REFUSE, et la
        # correction passe par blocked_paths.
        mp = _GEN_RESIDUEL.search(rel)
        if mp:
            residuels.append([rel, "nom de fichier"])
            continue
        if ap.suffix.lower() in _GEN_BIN_EXT or ap.name == "PATHS.md":
            continue
        try:
            # errors="replace" : les marqueurs sont ASCII, un texte mal encode ne les cache pas. Mesure du
            # 2026-10-17 : un latin-1 portant un chemin owner passait la defense en silence. Plus de saut sur
            # octet NUL non plus : un binaire hors liste qui porte un marqueur est une fuite, pas un detail.
            txt = ap.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            residuels.append([rel, "ILLISIBLE (%s) : rien ne prouve qu'il est propre" % type(e).__name__])
            continue
        rx_residuel = _GEN_RESIDUEL_OWNER if rel in vendored_paths else _GEN_RESIDUEL
        m = rx_residuel.search(_GEN_URL_PUBLIQUE_RX.sub("", txt))
        if m:
            residuels.append([ap.relative_to(dist).as_posix(), m.group(0)])
    if residuels:
        raise RuntimeError("chemins owner residuels apres generisation : %s"
                           % residuels[:10])


# Workflows qui PARTENT dans le dist, malgre l'export-ignore de
# `.github/workflows/` : le dist est l'EDITEUR TestPyPI (owner 2026-09-30), il
# doit donc porter son workflow de publication. Liste BLANCHE : la CI
# self-hosted et le reste de `.github/workflows/` restent hors du dist.
# installation-complete.yml (2026-10-07) : acceptation de l'installation complete sur runners heberges vierges.
# stats-publiques.yml (owner 2026-10-13) : petite statistique en bas du README, produite sur le depot public.
# miroirs-publics.yml (owner 2026-10-14) : chaque version publiee part aussi vers Codeberg, GitLab, SourceForge et
# le Space HF, sur runner heberge (secrets du depot public poses par l'owner).
WORKFLOWS_DIST = (".github/workflows/release.yml", ".github/workflows/installation-complete.yml",
                  ".github/workflows/stats-publiques.yml", ".github/workflows/miroirs-publics.yml",
                  # suite pure sur runner heberge du depot public (P1 14/10) : observation, aucun secret
                  ".github/workflows/suite-pure.yml",
                  # CLA (owner 02/12) : les PR externes arrivent sur le PUBLIC, qui n'avait aucun controle ICLA
                  # (modele AGPLv3 + commercial). Signatures sur la branche `cla-signatures`, que push_remotes
                  # ne touche pas (HEAD:main + tag seulement).
                  ".github/workflows/cla.yml",
                  # scans BLOQUANTS gitleaks + semgrep sur push/PR (audit externe z.ai v2, A30-2, 15/12)
                  ".github/workflows/scan-securite.yml",
                  # analyse de flux CodeQL sur main/next + hebdo (decision owner 19/12, static_analysis_often/_fixed :
                  # le prive n'a pas GHAS, le public n'avait jamais analyse)
                  ".github/workflows/codeql.yml")


def _embarquer_workflows_dist(rev: str, dist: Path) -> None:
    """Rapporte les workflows de `WORKFLOWS_DIST` depuis `rev` — le SHA PROMU,
    jamais le worktree : l'archive et le workflow doivent decrire le meme
    commit. Un workflow absent de `rev` fait echouer la promotion (check=True) :
    un editeur sans workflow de publication ne publierait rien, en silence."""
    for rel in WORKFLOWS_DIST:
        # `--` : l'argument est une REVISION. Sans lui, git fait d'abord un stat() de `<sha>:<rel>` comme fichier du
        # worktree ; au-dela de 260 caracteres -> « failed to stat ... Filename too long », rc 128 (repro CI 13/12,
        # bloc 8, NR tests/nr/test_dist_workflows_chemin_long_nr.py).
        r = run(["git", "-c", "safe.directory=*", "-C", str(ROOT), "show",
                 f"{rev}:{rel}", "--"], capture=True)
        cible = dist / rel
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(r.stdout, encoding="utf-8", newline="")
        print(f"[sync] workflow embarque : {rel}")


def _fichiers_portant(dist: Path, motifs, autorises=frozenset(), binaires=False) -> list:
    """Fichiers du dist dont le nom ou le contenu porte un motif. Un fichier illisible est rendu : non regarde n'est pas propre.

    `binaires=True` lit aussi les binaires comme du texte : voit l'ASCII en clair, pas un contenu compresse."""
    trouves = []
    for racine, dossiers, fichiers in os.walk(dist):
        if ".git" in dossiers:
            dossiers.remove(".git")
        for nom in fichiers:
            ap = Path(racine) / nom
            rel = ap.relative_to(dist).as_posix()
            if rel in autorises:
                continue
            if any(m.search(rel) for m in motifs):
                trouves.append(rel + " (nom de fichier)")
                continue
            if not binaires and ap.suffix.lower() in _GEN_BIN_EXT:
                continue
            try:
                txt = ap.read_bytes().decode("utf-8", "replace")
            except OSError:
                trouves.append(rel + " (illisible)")
                continue
            if any(m.search(txt) for m in motifs):
                trouves.append(rel)
    return trouves


def _sans_motifs(valeur, motifs):
    """JSON sans ce qui porte un motif. Cle : l'entree part. Valeur texte : tout l'objet part (None). Texte d'une liste : il part."""
    def touche(texte) -> bool:
        return any(m.search(str(texte)) for m in motifs)
    if isinstance(valeur, dict):
        sortie = {}
        for k, v in valeur.items():
            if touche(k):
                continue
            if isinstance(v, str) and touche(v):
                return None
            w = _sans_motifs(v, motifs)
            if w is not None or v is None:
                sortie[k] = w
        return sortie
    if isinstance(valeur, list):
        sortie = []
        for v in valeur:
            if isinstance(v, str) and touche(v):
                continue
            w = _sans_motifs(v, motifs)
            if w is not None or v is None:
                sortie.append(w)
        return sortie
    return valeur


def _caviarder_sujets(dist: Path) -> None:
    """Nettoie les documents GENERES nommes par `caviarder` : les corriger a la source serait ecrase a la generation suivante.

    Texte : les lignes portant un motif partent. JSON : voir `_sans_motifs`. Un Python qui ne compile plus, ou un JSON
    entierement retire, refuse la publication. Le controle `_verifier_sujets_prives` passe ensuite sur tout l'arbre."""
    try:
        from nokido_agent.app import forge_git_egress as _eg
    except Exception:
        sys.path.insert(0, str(ROOT / "app"))
        import forge_git_egress as _eg  # type: ignore[no-redef]
    sujets = _eg.sujets_prives()
    motifs = [re.compile(m, re.IGNORECASE) for m in sujets["mots"] + sujets["retirer"]]
    vendored_paths = set(_charger_vendored_lock(dist)) or set(_charger_vendored_lock(ROOT))
    touches = 0
    for racine, dossiers, fichiers in os.walk(dist):
        if ".git" in dossiers:
            dossiers.remove(".git")
        for nom in fichiers:
            ap = Path(racine) / nom
            rel = ap.relative_to(dist).as_posix()
            if not _eg._path_blocked(rel, sujets["caviarder"]):
                continue
            texte = ap.read_text(encoding="utf-8")
            if not any(m.search(texte) for m in motifs):
                continue
            if rel in vendored_paths:
                raise RuntimeError("[sujets] fichier epingle vendor.lock non modifiable : %s" % rel)
            if ap.suffix.lower() == ".json":
                obj = _sans_motifs(json.loads(texte), motifs)
                if obj is None:
                    raise RuntimeError("[sujets] caviardage : tout %s serait retire" % rel)
                nouveau = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
            else:
                nouveau = "".join(l for l in texte.splitlines(keepends=True) if not any(m.search(l) for m in motifs))
            if ap.suffix.lower() == ".py":
                try:
                    ast.parse(nouveau)
                except SyntaxError as e:
                    raise RuntimeError("[sujets] caviardage : %s ne compile plus (%s)" % (rel, e)) from e
            ap.write_text(nouveau, encoding="utf-8", newline="")
            touches += 1
    print(f"[sujets] {touches} document(s) genere(s) caviarde(s)")


def _verifier_sujets_prives(dist: Path) -> None:
    """Fail-closed : un mot de `config/sujets_prives.txt` dans l'arbre a publier refuse la publication -- contenus, noms,
    binaires. Liste absente, incomplete ou invalide : refus aussi, sans elle rien ne garantit que le sujet ne part pas."""
    try:
        from nokido_agent.app import forge_git_egress as _eg
    except Exception:
        sys.path.insert(0, str(ROOT / "app"))
        import forge_git_egress as _eg  # type: ignore[no-redef]
    sujets = _eg.sujets_prives()
    if sujets["erreurs"] or not sujets["chemins"] or not sujets["mots"]:
        raise RuntimeError("[sujets] liste privee absente, incomplete ou invalide (config/sujets_prives.txt) "
                           ": publication refusee %s" % sujets["erreurs"][:5])
    trouves = _fichiers_portant(dist, [re.compile(m, re.IGNORECASE) for m in sujets["mots"]], binaires=True)
    print(f"[sujets] {len(trouves)} fichier(s) portant un sujet prive")
    if trouves:
        raise RuntimeError("sujet prive dans l'arbre a publier (%d) : %s" % (len(trouves), trouves[:15]))


def _verifier_identite_civile(dist: Path, motifs=None) -> None:
    """Fail-closed : l'identite civile de l'owner hors `IDENTITE_AUTORISEE` refuse
    la publication -- contenus ET noms de fichiers.

    Mesure du 2026-09-30, avant le passage en public : 28 fichiers du dist la
    portaient, dont du code (motifs de caviardage, identifiant Kaggle en dur) --
    aucun garde ne la cherchait. Les motifs viennent de la liste PRIVEE
    (`forge_git_egress.identites_privees`), jamais du code publie. Liste vide ou
    illisible -> refus : sans elle, rien ne garantit que le nom ne part pas.
    """
    if motifs is None:
        try:
            from nokido_agent.app import forge_git_egress as _eg
        except Exception:
            sys.path.insert(0, str(ROOT / "app"))
            import forge_git_egress as _eg  # type: ignore[no-redef]
        motifs = _eg.identites_privees()
        if not motifs:
            raise RuntimeError("[identite] liste privee vide ou illisible (config/identites_privees.txt) "
                               ": publication refusee")
    trouves = _fichiers_portant(dist, motifs, IDENTITE_AUTORISEE)
    print(f"[identite] {len(trouves)} fichier(s) portant l'identite civile hors documents juridiques")
    if trouves:
        raise RuntimeError("identite civile hors documents juridiques : %s" % trouves[:15])


def _scanner_secrets(dist: Path) -> None:
    """Fail-closed : un signal ROUGE (secret) sur un fichier du dist refuse la
    publication. MEME juge que le gate egress (`forge_git_egress.scan_files`),
    profil public et sa liste blanche `secret_allow` (fixtures epinglees par
    chemin + label).

    Owner 2026-09-30 : dist « pleinement fonctionnel, pas bride » -- la politique
    ne bloque plus config/clients, cline_mcp_settings, jea, seed... Le push du dist
    ne passe PAS par le gate egress (depot separe) : sans ce scan, un jeton dans
    une config rouverte partirait sans qu'aucun garde ne le voie. Les signaux
    JAUNES (entropie, fuite hote/IP) sont COMPTES, pas bloquants : empreintes et
    polices en produisent a foison. Aucune valeur n'est affichee, seuls les chemins.
    """
    try:
        from nokido_agent.app import forge_git_egress as _eg
    except Exception:
        sys.path.insert(0, str(ROOT / "app"))
        import forge_git_egress as _eg  # type: ignore[no-redef]
    profil = (_eg.load_manifest().get("profiles") or {}).get("public")
    if not profil:
        raise RuntimeError("profil « public » absent du manifeste — publication refusee")
    rouges, jaunes, lus, relus_remplaces = [], 0, 0, 0
    for racine, dossiers, fichiers in os.walk(dist):
        if ".git" in dossiers:
            dossiers.remove(".git")
        for nom in fichiers:
            ap = Path(racine) / nom
            if ap.suffix.lower() in _GEN_BIN_EXT:
                continue
            try:
                txt = ap.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                # Non UTF-8 (latin-1...) : un secret y reste un secret. Relu et
                # scanne pareil, jamais saute en silence ; compte dans [secrets].
                try:
                    txt = ap.read_text(encoding="utf-8", errors="replace")
                except OSError:  # muet-ok : illisible, hors portee
                    continue
                relus_remplaces += 1
            except OSError:  # muet-ok : illisible, hors portee d'un scan de texte
                continue
            rel = ap.relative_to(dist).as_posix()
            lus += 1
            pire, _constats = _eg.scan_files({rel: txt}, profil)
            if pire == _eg.pg.Severity.RED:
                rouges.append(rel)
            elif pire == _eg.pg.Severity.YELLOW:
                jaunes += 1
    print(f"[secrets] {lus} fichier(s) texte scannes : {len(rouges)} ROUGE(s), "
          f"{jaunes} jaune(s) (entropie / hote, non bloquants), "
          f"{relus_remplaces} non-UTF-8 relu(s) avec remplacement")
    if rouges:
        raise RuntimeError("secret(s) dans le dist, publication refusee : %s" % rouges[:15])


def _est_try_import_optionnel(noeud) -> bool:
    """True si un bloc `try` attrape ImportError / ModuleNotFoundError / Exception (ou except nu)."""
    for h in noeud.handlers:
        if h.type is None:
            return True
        cibles = h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]
        for c in cibles:
            if isinstance(c, ast.Name) and c.id in ("ImportError", "ModuleNotFoundError", "Exception", "BaseException"):
                return True
    return False


def _iter_imports_obligatoires(noeud: ast.AST):
    """Parcourt tout l'AST en ignorant uniquement le corps d'un `try` qui gere ImportError."""
    if isinstance(noeud, (ast.Import, ast.ImportFrom)):
        yield noeud
        return
    try_types = (ast.Try, ast.TryStar) if hasattr(ast, "TryStar") else (ast.Try,)
    if isinstance(noeud, try_types) and _est_try_import_optionnel(noeud):
        for enfant in (*noeud.handlers, *noeud.orelse, *noeud.finalbody):
            yield from _iter_imports_obligatoires(enfant)
        return
    for enfant in ast.iter_child_nodes(noeud):
        yield from _iter_imports_obligatoires(enfant)


def _candidats_chemins_module(module: str) -> list[str]:
    """Traduit un nom de module Python en chemins candidats a soumettre au juge unique `_path_blocked`."""
    parties = [p for p in (module or "").split(".") if p]
    if not parties:
        return []
    explicite_depot = False
    if parties[0] == "nokido_agent":
        explicite_depot = True
        parties = parties[1:]
        if not parties:
            return []
    candidats: list[str] = []
    if parties[0] in ("app", "tools"):
        for i in range(2, len(parties) + 1):
            rel = "/".join(parties[:i])
            candidats.append(rel + ".py")
            candidats.append(rel + "/__init__.py")
    elif explicite_depot:
        for i in range(1, len(parties) + 1):
            rel = "/".join(parties[:i])
            candidats.append(rel + ".py")
            candidats.append(rel + "/__init__.py")
    elif len(parties) == 1:
        nom = parties[0]
        if nom not in sys.stdlib_module_names:
            candidats.extend((f"app/{nom}.py", f"tools/{nom}.py", f"{nom}.py"))
    return candidats


# Cumul des tests retires comme orphelins sur TOUTE la construction du dist : `_appliquer_politique_publique` en retire
# deja (essai a blanc 19/12 : 6 orphelins retires au 1er appel, le 2e dans `sync_snapshot` rendait une liste vide et
# ces 6 tests restaient « absents sans raison »). Remis a zero au debut de `sync_snapshot`.
_ORPHELINS_RETIRES: list = []


def _retirer_tests_orphelins(
    dist: Path,
    *,
    motifs: list[str] | None = None,
    degages: set[str] | None = None,
    _eg=None,
) -> list:
    """REL-DIST-IMPORT-001 (docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md, R5.4 bis) : retire du dist, et DIT, chaque
    `tests/**/*.py` dont un import vise un module du depot exclu par le juge unique (`_path_blocked`) ou absent du
    dist (module prive retire par export-ignore, politique ou sujets prives) : sans cela la Suite pure publique est
    rouge par construction (revue CI 15/12, run 49577664939, 6 tests). Seuls les modules du depot sont juges ; un
    module tiers ne l'est jamais ; un import protege par `try` (optionnel) est tolere ; un fichier illisible est
    laisse a la suite, qui le dira."""
    if _eg is None or motifs is None:
        _eg, _profil, motifs, degages_defaut = _charger_politique_publique()
        if degages is None:
            degages = degages_defaut
    elif degages is None:
        degages = set()

    noms = set()
    for racine, dossiers, fichiers in os.walk(dist):
        if ".git" in dossiers:
            dossiers.remove(".git")
        noms.update(dossiers)
        noms.update(f[:-3] for f in fichiers if f.endswith(".py"))

    def _present(module: str):
        parties = [p for p in module.split(".") if p]
        if parties[:1] == ["nokido_agent"]:
            parties = parties[1:]
        if not parties:
            return None
        if parties[0] in ("app", "tools"):
            base = dist.joinpath(*parties)
            return base.with_suffix(".py").is_file() or (base.is_dir() and any(base.rglob("*.py")))
        if len(parties) == 1 and parties[0].startswith("forge_"):
            return parties[0] in noms
        return None  # tiers ou stdlib : jamais juge

    def _est_fichier_py(module: str) -> bool:
        parties = [p for p in module.split(".") if p]
        if parties[:1] == ["nokido_agent"]:
            parties = parties[1:]
        return bool(parties) and parties[0] in ("app", "tools") and dist.joinpath(*parties).with_suffix(".py").is_file()

    def _paquet(module: str) -> bool:
        """Le module importe est-il un PAQUET (dossier) ? Seul un paquet a des sous-modules ; `from m import forge_f`
        sur un module fichier importe un ATTRIBUT (mesure 15/12 : forge_tool_forger.forge_call_dynamic)."""
        parties = [p for p in module.split(".") if p]
        if parties[:1] == ["nokido_agent"]:
            parties = parties[1:]
        return bool(parties) and parties[0] in ("app", "tools") and dist.joinpath(*parties).is_dir()

    def _module_bloque(module: str) -> bool:
        if _present(module) is True:
            return False
        return any(_eg._path_blocked(cand, motifs, degages) for cand in _candidats_chemins_module(module))

    retires = []
    for chemin in sorted((dist / "tests").rglob("*.py")) if (dist / "tests").is_dir() else []:
        try:
            arbre = ast.parse(chemin.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError, ValueError) as e:
            print(f"[dist] test non juge (illisible, laisse a la suite : {type(e).__name__}) : "
                  f"{chemin.relative_to(dist).as_posix()}")
            continue
        manquants = []
        # Passe 1 : juge unique `_path_blocked` sur tout l'AST (hors `try/except ImportError`).
        for noeud in _iter_imports_obligatoires(arbre):
            if isinstance(noeud, ast.Import):
                manquants += [a.name for a in noeud.names if _module_bloque(a.name)]
            elif isinstance(noeud, ast.ImportFrom) and not noeud.level and noeud.module:
                if _module_bloque(noeud.module):
                    manquants.append(noeud.module)
                    continue
                if (
                    noeud.module in ("app", "tools", "nokido_agent")
                    or noeud.module.startswith(("app.", "tools.", "nokido_agent."))
                ) and not _est_fichier_py(noeud.module):
                    for a in noeud.names:
                        if a.name == "*":
                            continue
                        sub = "%s.%s" % (noeud.module, a.name)
                        if _module_bloque(sub):
                            manquants.append(sub)
        # Passe 2 : modules du depot absents du dist (export-ignore ou arbre factice), premier niveau.
        for noeud in arbre.body:
            if isinstance(noeud, ast.Import):
                manquants += [a.name for a in noeud.names if _present(a.name) is False]
            elif isinstance(noeud, ast.ImportFrom) and not noeud.level and noeud.module:
                if _present(noeud.module) is False:
                    manquants.append(noeud.module)
                    continue
                for a in noeud.names if _paquet(noeud.module) else ():
                    if a.name.startswith(("forge_", "banc_")) and _present("%s.%s" % (noeud.module, a.name)) is False:
                        manquants.append("%s.%s" % (noeud.module, a.name))
        manquants = list(dict.fromkeys(manquants))
        if manquants:
            rel = chemin.relative_to(dist).as_posix()
            chemin.unlink()
            retires.append(rel)
            modules_str = ", ".join(manquants)
            logger.info("Test exclu : %s — module manquant : %s", rel, modules_str)
            print(f"[dist] test retire (module absent du dist : {modules_str}) : {rel}")
            _ORPHELINS_RETIRES.append(rel)
    print(f"[dist] {len(retires)} test(s) orphelin(s) retire(s) (REL-DIST-IMPORT-001)")
    return retires


def _declarer_retraits_suite_pure(dist: Path, orphelins: list, *, motifs=None, degages=None, _eg=None) -> dict:
    """Ecrit `tests/nr/_retraits_publication.txt` (`chemin  # raison`) dans le dist : chaque test de PURE_TESTS absent
    du dist PARCE QUE la publication l'a retire (orphelin d'un module prive, chemin bloque par la politique publique)
    est DIT, avec sa raison. Un absent dont la raison n'est pas prouvee n'y figure PAS : la suite pure publique le
    dira « ABSENT SANS RAISON » et restera incomplete (on ne cache pas un test sous la publication)."""
    import importlib.util
    # Le lecteur de listes est un OUTIL, pris a cote de ce module : `ROOT` designe le depot SOURCE de la promotion
    # (redirige vers un depot factice par les NR, qui ne porte pas forcement tools/forge_suite_pure_portable.py ;
    # CI 681179b23 du 20/12, 7 NR de promotion rouges).
    spec = importlib.util.spec_from_file_location("forge_suite_pure_portable",
                                                  Path(__file__).resolve().parent / "forge_suite_pure_portable.py")
    portable = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(portable)
    ci_local = dist / "tools" / "ci_local.py"
    if not ci_local.is_file():
        print("[dist] retraits suite pure : tools/ci_local.py absent du dist, rien a declarer")
        return {}
    pure, _isoles = portable.lire_listes(ci_local)
    if _eg is None or motifs is None:
        _eg, _profil, motifs, degages_defaut = _charger_politique_publique()
        if degages is None:
            degages = degages_defaut
    orphelins = set(orphelins or ()) | set(_ORPHELINS_RETIRES)
    retraits = {}
    for t in pure:
        if (dist / t).exists():
            continue
        if t in orphelins:
            retraits[t] = "importe un module prive absent du dist (REL-DIST-IMPORT-001)"
        elif _eg._path_blocked(t, motifs, degages or set()):
            retraits[t] = "retire par la politique publique (blocked_paths)"
    cible = dist / "tests" / "nr" / "_retraits_publication.txt"
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_text("# Ecrit par forge_dist_publish : tests de PURE_TESTS retires par la publication, avec raison.\n"
                     + "".join("%s  # %s\n" % (t, r) for t, r in sorted(retraits.items())), encoding="utf-8")
    print(f"[dist] {len(retraits)} retrait(s) de la suite pure declare(s) avec raison (tests/nr/_retraits_publication.txt)")
    return retraits


def sync_snapshot(branch: str, dist: Path, *, changelog_source: Path | None = None) -> None:
    """Replace dist working tree with the curated beta snapshot (export-ignore
    PUIS blocked_paths du profil public -- le push dist contourne le gate egress)."""
    _ORPHELINS_RETIRES.clear()
    for entry in dist.iterdir():
        if entry.name == ".git":
            continue
        shutil.rmtree(entry) if entry.is_dir() else entry.unlink()
    tar_tmp = TMP / "_dist_snapshot.tar"
    print(f"[sync] git archive {branch} (honors export-ignore)")
    # `-c safe.directory=*` : SANS lui, cette commande meurt en « detected
    # dubious ownership » des qu'elle tourne sous un compte qui n'est pas le
    # proprietaire du depot -- c'est-a-dire dans TOUT job detache. Mesure du
    # 2026-09-19 : rc=128, et la construction du dist s'arretait la, si bien
    # que le gate de scrub du profil public ne pouvait meme pas etre MESURE.
    #
    # La portee est volontairement locale a cet appel (`-c`), jamais `--global`
    # : on leve la garde de git pour lire CE depot, pas pour la machine.
    run(["git", "-c", "safe.directory=*", "-C", str(ROOT), "archive", "--format=tar", branch,
         "-o", str(tar_tmp)])
    with tarfile.open(tar_tmp) as t:
        t.extractall(dist, filter="data")
    tar_tmp.unlink()
    # Si un CHANGELOG régénéré (D4) a été produit avant le snapshot, on l'injecte
    # AVANT la politique publique et les gardes (généralisation, identité, secrets)
    # pour qu'il passe sous TOUS les gardes comme le reste de l'arbre.
    if changelog_source is not None and Path(changelog_source).is_file():
        shutil.copy2(changelog_source, dist / "CHANGELOG.md")
    # AVANT la politique publique : le workflow embarque se juge comme tout
    # autre fichier (chemins bloques, cap de taille).
    _embarquer_workflows_dist(branch, dist)
    _appliquer_politique_publique(dist)
    _generiser_chemins_owner(dist)
    _verifier_identite_civile(dist)
    _caviarder_sujets(dist)
    _verifier_sujets_prives(dist)
    orphelins = _retirer_tests_orphelins(dist)  # APRES les gardes qui retirent les modules prives
    _declarer_retraits_suite_pure(dist, orphelins)
    _scanner_secrets(dist)


def _nom_du_paquet(source_sha: str | None = None) -> str | None:
    """Nom du paquet declare dans le `pyproject.toml` de la SOURCE promue."""
    return _version_declaree("pyproject.toml", r'^name\s*=\s*"([^"]+)"', source_sha)


def _sha_du_depot(chemin: Path) -> str | None:
    """HEAD d'un depot, ou None — jamais '' pour dire « inconnu »."""
    r = run(["git", "-c", "safe.directory=*", "-C", str(chemin), "rev-parse", "HEAD"],
            capture=True, check=False)
    sha = (r.stdout or "").strip()
    return sha if r.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", sha) else None


def _revision_du_promoteur() -> str:
    """Avec QUEL promoteur la promotion a ete faite — pour la REJOUER.

    Ce n'est PAS une condition de certification du produit : le promoteur n'est
    pas le sujet promu (owner 2026-09-20). Un arbre de promoteur MODIFIE est
    signale : une promotion faite depuis du code non commite n'est pas rejouable,
    et le taire laisserait croire l'inverse.
    """
    sha = _sha_du_depot(ROOT)
    if sha is None:
        return "ILLISIBLE"
    sale = run(["git", "-c", "safe.directory=*", "-C", str(ROOT), "status",
                "--porcelain", "--untracked-files=no"], capture=True, check=False)
    return sha + ("+arbre_modifie" if (sale.stdout or "").strip() else "")


# 21/10 (decision owner, 0.20.14) : un commit dont l'ecart avec un ancetre CERTIFIE ne touche que ces lignes et
# fichiers HERITE de sa preuve -- jamais implicite (--certification-heritee-de), toujours DIT dans la certification.
HERITAGE_LIGNES = {"pyproject.toml": re.compile(r'^version = "'),
                   "nokido_agent/__init__.py": re.compile(r'^__version__ = "')}
HERITAGE_LIBRES = ("CHANGELOG.md",)
HERITAGE_PREFIXES = (".github/workflows/",)


def heritage_de_preuve(depot, certifie: str, cible: str) -> tuple:
    """(ok, raison, fichiers) : `certifie` est ANCETRE de `cible` et CHAQUE ligne changee est une ligne de version
    (HERITAGE_LIGNES), ou dans CHANGELOG.md / .github/workflows/. Sinon la raison NOMME le fichier ou la ligne.
    NR test_certification_heritee_diff_restreint_nr."""
    def _g(*a):
        r = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(depot), *a], capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        return r.returncode, r.stdout

    if _g("merge-base", "--is-ancestor", certifie, cible)[0] != 0:
        return False, "%s n'est pas un ancetre de %s" % (certifie[:12], cible[:12]), []
    fichiers = [f for f in _g("diff", "--name-only", certifie, cible)[1].splitlines() if f.strip()]
    for f in fichiers:
        if f in HERITAGE_LIBRES or f.startswith(HERITAGE_PREFIXES):
            continue
        motif = HERITAGE_LIGNES.get(f)
        if motif is None:
            return False, "fichier hors du diff restreint : %s" % f, fichiers
        diff = _g("diff", "-U0", certifie, cible, "--", f)[1]
        lignes = [x[1:] for x in diff.splitlines() if x[:1] in "+-" and not x.startswith(("+++", "---"))]
        hors = [x for x in lignes if not motif.match(x)]
        if hors:
            return False, "%s : ligne hors version modifiee (%r)" % (f, hors[0][:80]), fichiers
    return True, "", fichiers


def verdict_preuve_promotion(dossier, source_sha: str, herite_de=None, certifications=None) -> dict:
    """PROOF-PROMO-001 (matrice §8, owner 15/12) : la PUBLICATION exige une preuve CI CERTIFIEE du sha promu.

    Mesure 15/12 (job_d3353e51f889) : `_lire_certification` LIT la preuve sans la juger, et rendait `ABSENTE` sans
    refuser. Le juge est celui de la promotion, `dist_promotion.certifications` -> `forge_ci_proof.certifie()` :
    AUCUN critere recopie ici. Avec heritage, c'est la preuve de l'ancetre qui est jugee (`_lire_certification` a deja
    refuse un heritage hors diff restreint). Ne leve pas : `exiger_preuve_promotion` refuse ou le DIT.
    `certifications` : point d'injection des NR (test_publication_sans_preuve_valide_refusee_nr).
    """
    sha_preuve = herite_de or source_sha
    base = {"ok": False, "sha_preuve": sha_preuve, "preuve": None,
            "juge": "dist_promotion.certifications -> forge_ci_proof.certifie()"}
    if not dossier:
        return dict(base, motif="aucune preuve fournie (--certification) : une publication sans preuve est refusee")
    d = Path(dossier)
    if not d.is_absolute():
        d = ROOT / d
    art = d if (d / "ci_proof.json").is_file() else d / "artefacts"
    if not (art / "ci_proof.json").is_file():
        return dict(base, motif="ci_proof.json absent de %s : un dossier sans preuve CI n'est pas une preuve"
                                % "/".join(art.parts[-2:]))
    if certifications is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("dist_promotion_juge", ROOT / "tools" / "dist_promotion.py")
        dp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dp)
        certifications = dp.certifications
    certs = {Path(c).resolve() for c in certifications(sha_preuve, art.resolve().parent.parent)}
    nom = "/".join(art.parts[-2:])
    if art.resolve() not in certs:
        return dict(base, motif="la preuve %s n'est pas certifiee pour %s (motif du juge dit ci-dessus)"
                                % (nom, sha_preuve[:12]))
    # FERMETURE_167 lot 1 (15/12) : le manifeste porte de quoi RE-JUGER la preuve au push (nom + empreintes des
    # octets signes), jamais un booleen seul (forge_release_chaine._refus_preuve_du_lot). Fuite 15/12 : le manifeste
    # est une piece PUBLIQUE de la release ; il portait le chemin absolu local (nom d'utilisateur compris). Il ne
    # porte plus que le nom RELATIF a la racine des preuves du workflow, d'ou le push reconstruit le chemin.
    import hashlib
    empreintes = {}
    for f in ("ci_proof.json", "ci_proof.jws"):
        try:
            empreintes[f] = hashlib.sha256((art / f).read_bytes()).hexdigest()
        except OSError:
            empreintes[f] = None
    return dict(base, ok=True, motif="", preuve=nom, empreintes=empreintes,
                juge="dist_promotion.certifications -> signature PRV-001 + forge_ci_proof.certifie()")


def exiger_preuve_promotion(verdict: dict, push: bool) -> None:
    """Publication reelle (`--push`) : refus AVANT toute mutation. A blanc : le refus a venir est DIT."""
    if verdict.get("ok"):
        print("[preuve] certifiee par %s : %s (sha %s)"
              % (verdict.get("juge"), verdict.get("preuve"), str(verdict.get("sha_preuve"))[:12]))
        return
    if push:
        raise SystemExit("[preuve] PUBLICATION REFUSEE (PROOF-PROMO-001) : %s" % verdict.get("motif"))
    print("[preuve] la publication serait REFUSEE (PROOF-PROMO-001) : %s" % verdict.get("motif"))


CANAUX_PREUVES_REQUISES = {
    "stable_public": ("ci_proof", "slsa_provenance", "in_toto", "tuf"),
    "prerelease": ("ci_proof", "slsa_provenance", "in_toto", "tuf"),
    "proprietaire": ("ci_proof", "in_toto", "composition_lock"),
}
_ETATS_PREUVE_SAINS = frozenset({"VERIFIED", "PASS", "CERTIFIE", "VALIDE_TIERS"})


def verifier_preuves_canal(canal: str, preuves: dict | None, *, jwks: dict | None = None) -> dict:
    """DIST-GATE-001 : aucune version installable sur un canal tant que toutes les preuves requises
    (SLSA, in-toto, TUF, ci_proof) ne sont pas TOUTES verifiees (liste blanche)."""
    requis = CANAUX_PREUVES_REQUISES.get(canal)
    if not requis:
        return {"ok": False, "verdict": "BLOQUE", "canal": canal,
                "manquantes": [], "invalides": [], "motif": f"canal inconnu : {canal!r}"}
    p_map = preuves if isinstance(preuves, dict) else {}
    manquantes, invalides, verifiees = [], [], []
    sh = None
    if jwks is not None:
        try:
            from nokido_agent.app import forge_signature_hub as sh
        except ImportError:
            from app import forge_signature_hub as sh
    for nom in requis:
        val = p_map.get(nom)
        if not val:
            manquantes.append(nom)
            continue
        if isinstance(val, dict) and "payloadType" in val and "signatures" in val:
            if not jwks or sh is None:
                invalides.append(f"{nom}: jwks requis pour verifier DSSE")
                continue
            _stmt, motif = sh.verifier_dsse(val, jwks, payload_type_attendu=sh.DSSE_PAYLOAD_TYPE_INTOTO)
            if motif:
                invalides.append(f"{nom}: {motif}")
                continue
            verifiees.append(nom)
            continue
        if isinstance(val, dict):
            etat = str(val.get("etat") or val.get("verdict") or "").upper()
            if val.get("ok") is True and (not etat or etat in _ETATS_PREUVE_SAINS):
                verifiees.append(nom)
            else:
                invalides.append(f"{nom}: etat={etat or val.get('ok')!r}")
            continue
        invalides.append(f"{nom}: format non verifie")

    if manquantes or invalides:
        details = []
        if manquantes:
            details.append("manquante(s): " + ", ".join(manquantes))
        if invalides:
            details.append("invalide(s): " + ", ".join(invalides))
        return {"ok": False, "verdict": "BLOQUE", "canal": canal,
                "manquantes": manquantes, "invalides": invalides,
                "motif": f"DIST-GATE-001 ({canal}) : " + " ; ".join(details)}
    return {"ok": True, "verdict": "INSTALLABLE", "canal": canal,
            "manquantes": [], "invalides": [], "verifiees": verifiees, "motif": ""}


def exiger_preuves_canal(canal: str, preuves: dict | None, *, jwks: dict | None = None, push: bool = False) -> dict:
    """DIST-GATE-001 : bloque l'installation/promotion si une preuve du canal manque."""
    v = verifier_preuves_canal(canal, preuves, jwks=jwks)
    if not v["ok"] and push:
        raise SystemExit(v["motif"])
    return v


def _lire_certification(dossier, source_sha: str, herite_de=None, depot=None) -> dict:
    """Preuves de certification de S, PAR PORTEE — chacune dit ce qu'elle etablit.

    Mesure 2026-09-20 : le registre de generation annonce « toutes les suites
    FOURNIES sont vertes » et n'en contient QU'UNE (`ruff critique`). Les 10 909
    tests vivent dans les JUnit. Un champ unique `ci_proof_hash` aurait donc
    herite d'un libelle qui promet bien plus que sa charge.

    REFUSE si des registres existent mais qu'aucun ne porte sur S : une preuve
    qui n'est pas celle de la source promue ne certifie pas cette source.
    """
    import hashlib
    import json as _json
    heritage = None
    if herite_de:
        ok, raison, fichiers = heritage_de_preuve(depot or ROOT, herite_de, source_sha)
        if not ok:
            raise SystemExit("[certification] heritage REFUSE depuis %s : %s" % (herite_de[:12], raison))
        heritage = {"de": herite_de, "vers": source_sha, "fichiers": fichiers,
                    "PORTEE": "preuve de l'ancetre certifie ; l'ecart ne touche que version, CHANGELOG et workflows"}
        source_sha = herite_de  # les registres portent sur l'ancetre certifie
    if not dossier:
        return {"etat": "ABSENTE",
                "motif": "aucun --certification fourni : cette promotion n'est "
                         "adossee a aucune preuve lisible",
                "generation_proof": None, "junit_proof": None}
    # Un chemin RELATIF se resout contre la RACINE du depot, comme tous les
    # autres chemins declaratifs de cet outil (`pyproject.toml`,
    # `.git-publish-rules.json`). Sans cette regle, le meme argument marchait a
    # la main et echouait en job detache, dont le repertoire courant n'est pas
    # la racine — mesure du 2026-09-20. Le refus NOMME les deux chemins : « non
    # trouve » sans dire OU l'on a cherche n'est pas un diagnostic.
    d = Path(dossier)
    if not d.is_absolute():
        d = ROOT / d
    if not d.is_dir():
        raise SystemExit(
            "[certification] dossier introuvable.\n"
            "  demande : %s\n  resolu  : %s\n"
            "  (un chemin relatif est resolu contre la racine du depot)"
            % (dossier, d))

    def emp(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()

    # On parcourt TOUS les registres, sans s'arreter au premier qui correspond.
    # Avec un `break`, la liste des illisibles ne couvrait que ceux examines
    # AVANT la correspondance : un denominateur partiel qui se lit comme complet
    # (trouve par son propre NR, 2026-09-20). Le balayage complet permet en
    # outre de voir si PLUSIEURS registres pretendent porter sur la meme source.
    registres = sorted(d.glob("generations/GEN-*.json"))
    gen, registres_illisibles, correspondants = None, [], []
    for f in registres:
        try:
            o = _json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as ex:
            # Un registre CORROMPU se NOMME. Le commentaire precedent disait
            # « compte plus bas » — il ne l'etait pas : la promesse tenait dans
            # le commentaire et nulle part dans le code.
            registres_illisibles.append("%s (%s)" % (f.name, type(ex).__name__))
            continue
        if (o.get("depot") or {}).get("sha") == source_sha:
            correspondants.append(f.name)
            if gen is None:
                gen = {"fichier": f.name, "sha256": emp(f),
                       "statut": o.get("statut"),
                       "suites_declarees": sorted((o.get("tests") or {}).keys()),
                       "PORTEE": "identite du commit, proprete de l'arbre et "
                                 "environnement ; les suites LISTEES ici, pas plus"}
    if registres and gen is None:
        raise SystemExit(
            "[certification] REFUS : %d registre(s) de generation presents, "
            "AUCUN ne porte sur %s%s. Une preuve qui n'est pas celle de la "
            "source promue ne certifie pas cette source."
            % (len(registres), source_sha[:12],
               (" — dont ILLISIBLES : %s" % ", ".join(registres_illisibles))
               if registres_illisibles else ""))

    tot = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    lus, illisibles = [], []
    for f in sorted(d.glob("**/*junit*.xml")):
        try:
            tete = f.read_text(encoding="utf-8", errors="replace")[:1500]
        except OSError as e:
            illisibles.append("%s (%s)" % (f.name, type(e).__name__))
            continue
        mm = re.search(r"<testsuite\b[^>]*", tete)
        if not mm:
            illisibles.append("%s (pas de <testsuite>)" % f.name)
            continue
        vals = {}
        for k in tot:
            r2 = re.search(k + r'="(\d+)"', mm.group(0))
            vals[k] = int(r2.group(1)) if r2 else 0
            tot[k] += vals[k]
        lus.append(dict(fichier=f.name, sha256=emp(f), **vals))
    junit = None
    if lus:
        junit = {"rapports": lus, "collectes": tot["tests"],
                 "executes": tot["tests"] - tot["skipped"], "skipped": tot["skipped"],
                 "failures": tot["failures"], "errors": tot["errors"],
                 "illisibles": illisibles,
                 "PORTEE": "comptes de tests de CE run ; ne dit rien des gates "
                           "non-test"}
    return {"etat": "LUE" if (gen or junit) else "ABSENTE", "heritage": heritage,
            # 1/11 : le manifeste part avec la vitrine publique et echappe a la generisation (ecrit hors de l'arbre) --
            # nom RELATIF de la preuve seulement (v0.20.15 publiee portait le chemin local complet).
            "dossier": "/".join(Path(d).parts[-2:]), "generation_proof": gen, "junit_proof": junit,
            "registres_lus": len(registres),
            "registres_illisibles": registres_illisibles,
            "registres_correspondants": correspondants,
            "NON_COUVERT": [
                "les gates non-test (lint, secrets, licence, anatomie...) ne "
                "sont pas comptes ici : leur verdict vit dans le journal de CI",
                "un rapport absent du dossier n'est pas un rapport vert",
            ]}


def write_dist_manifest(chemin, *, depot_source, source_sha, version, dist_commit,
                        certification, assets_manifest, profil,
                        lot_demande="INCONNU") -> Path:
    """Relie S -> preuves -> D -> artefacts. Ecrit APRES D, jamais avant.

    Les empreintes d'artefacts ne sont PAS recalculees : elles viennent du
    RELEASE_MANIFEST produit par le build, donc de valeurs OBSERVEES. Recalculer
    ici ferait un second instrument la ou il en faut un seul.
    """
    import json as _json
    arts, art_etat = {}, "LU"
    if not Path(assets_manifest).exists():
        # ABSENT n'est pas ILLISIBLE : sans --with-assets, aucun artefact n'a
        # ete construit. Les confondre ferait chercher une panne la ou il n'y a
        # qu'une etape non demandee.
        art_etat = "ABSENT (aucun artefact construit : --with-assets non demande)"
    else:
        try:
            rm = _json.loads(Path(assets_manifest).read_text(encoding="utf-8"))
            arts = {a["name"]: a.get("sha256") for a in (rm.get("assets") or [])}
        except (OSError, ValueError, KeyError, TypeError) as e:
            art_etat = "ILLISIBLE(%s)" % type(e).__name__

    # Derniere defense : un build CORRECT mais issu du MAUVAIS paquet. On ne
    # refuse que sur une version LUE et DIFFERENTE — un nom qui ne porte aucune
    # version n'est pas une incoherence, c'est une absence, et on la DIT.
    portent, muets = {}, []
    for nom in arts:
        v = re.search(r"[-_](\d+\.\d+\.\d+)", nom)
        (portent.__setitem__(nom, v.group(1)) if v else muets.append(nom))
    divergents = {n: v for n, v in portent.items() if v != version}
    if divergents:
        raise SystemExit(
            "[manifest] REFUS : artefact(s) portant une AUTRE version que "
            "--version %s : %s. Publier ainsi livrerait un paquet sous une "
            "identite qui n'est pas la sienne." % (version, divergents))

    m = {
        "schema": 1,
        "source": {"repository": depot_source, "sha": source_sha},
        "package": {"name": _nom_du_paquet(source_sha),
                    "version": _version_du_paquet(source_sha),
                    "version_demandee": version,
                    "lues_depuis": "source.sha"},
        "certification": certification,
        "promotion": {"promoter_revision": _revision_du_promoteur(),
                      "profile": profil,
                      "promu_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(),
                      "NOTE": "le promoteur n'est pas le sujet promu : cette "
                              "revision sert a REJOUER la promotion, elle ne "
                              "certifie rien du produit"},
        "dist": {"commit": dist_commit, "tag": "v%s" % version},
        "artifacts": {"etat": art_etat, "source": str(assets_manifest),
                      "sha256": arts, "sans_version_dans_le_nom": muets,
                      "lot_demande": lot_demande},
        "NON_VERIFIE": [
            "metadonnees internes des artefacts (aucun wheel/sdist n'est "
            "produit ici) : le lien paquet<->artefact repose sur le nom et sur "
            "l'identite lue dans source.sha",
        ],
    }
    dest = Path(chemin)
    dest.write_text(_json.dumps(m, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    print("[manifest] dist-manifest.json : S=%s -> D=%s (%d artefact(s), "
          "certification=%s)"
          % (source_sha[:12], (dist_commit or "INCONNU")[:12], len(arts),
             certification.get("etat")))
    return dest


SOURCES_REL = Path("distribution") / "SOURCES.md"
_RE_SOURCE_SHA = re.compile(r"(?<=source\s)[0-9a-f]{40}")
_RE_SOURCES_LIGNE = re.compile(r"^\|\s*([^|\s]+)\s*\|\s*([0-9a-f]{40})\s*\|\s*([^|]+?)\s*\|$")
_SOURCES_ENTETE = (
    "# Sources de distribution (provenance)\n\n"
    "Table de correspondance entre chaque tag public (`Nokido-labs/nokido`) et le SHA\n"
    "du dépôt privé de développement (voir `MIRROR.md`). Mise à jour automatiquement\n"
    "par `tools/forge_dist_publish.py` à chaque snapshot.\n\n"
    "| Tag | SHA source privé | Date |\n"
    "|---|---|---|\n"
)

NOTE_PROVENANCE_CHANGELOG = "les SHA cités sont ceux du dépôt privé de développement (MIRROR.md)"
_RE_CHANGELOG_SECTION = re.compile(r"<!--\s*changelog:\s*([0-9a-f]{4,40})\.\.([0-9a-f]{4,40})\s*-->")
_RE_CHANGELOG_ENTREE = re.compile(r"^\s*-\s+\S", re.MULTILINE)

VERIFICATIONS_AUXILIAIRES = (
    ("llms_txt", "tools/forge_llms_txt.py"),
    ("docs_index", "tools/forge_docs_index.py"),
)


def _message_snapshot(version: str, source_sha: str | None = None) -> str:
    """Message canonique du commit de snapshot dist — source unique de vérité pour D3."""
    return (
        f"v{version} — Nokido distribution snapshot\n\n"
        f"Curated snapshot of source {source_sha or 'INCONNU'} "
        f"(export-ignore applied). Heavy assets (source tarball, int8 RAG "
        f"Knowledge Pack) are attached to the Release for tag v{version}."
    )


def extraire_sha_message(message: str) -> str | None:
    """D3 : extrait le SHA source (40 hex) du message « Curated snapshot of source <sha> »."""
    m = _RE_SOURCE_SHA.search(message or "")
    return m.group(0) if m else None


def _lignes_sources(texte: str) -> list[tuple[str, str, str]]:
    """Lit les lignes de données (tag, sha, date) d'une table `distribution/SOURCES.md`."""
    lignes: list[tuple[str, str, str]] = []
    for raw in (texte or "").splitlines():
        m = _RE_SOURCES_LIGNE.match(raw.strip())
        if m:
            lignes.append((m.group(1), m.group(2), m.group(3).strip()))
    return lignes


def mettre_a_jour_sources(
    dist: Path,
    version: str,
    source_sha: str | None = None,
    *,
    message: str | None = None,
    date_iso: str | None = None,
    sources_rel: Path = SOURCES_REL,
) -> Path:
    """D3 : écrit ou met à jour `distribution/SOURCES.md` dans `dist` (exporté dans le dist).

    - Extrait le SHA depuis « Curated snapshot of source <sha> » (regex `(?<=source\\s)[0-9a-f]{40}`).
    - Préserve l'historique des tags déjà présents dans `HEAD:distribution/SOURCES.md` du clone dist.
    - Garantit l'unicité des tags :
      * même tag avec un SHA différent -> refus nommé (`SystemExit`) ;
      * même tag avec le même SHA -> idempotent (conserve la ligne et sa date d'origine,
        permettant la relance `--push` après un dry-run) ;
      * nouveau tag -> ajoute `| <tag> | <sha> | <date ISO> |`.
    - Refuse (`SystemExit`) si le SHA source (40 hex) est absent du message.
    """
    tag = version if str(version).startswith("v") else f"v{version}"
    msg = message if message is not None else _message_snapshot(tag.lstrip("v"), source_sha)
    sha = extraire_sha_message(msg)
    if not sha:
        raise SystemExit(
            f"[sources] REFUS : SHA source introuvable (40 hex) dans le message de snapshot pour {tag}"
        )

    dist_path = Path(dist)
    cible = dist_path / sources_rel
    ordre_tags: list[str] = []
    par_tag: dict[str, tuple[str, str]] = {}

    def _absorber(texte: str, origine: str) -> None:
        for t, s, d in _lignes_sources(texte):
            if t in par_tag:
                if par_tag[t][0] != s:
                    raise SystemExit(
                        f"[sources] REFUS : conflit de provenance pour le tag {t} "
                        f"dans {origine} ({par_tag[t][0][:12]} != {s[:12]})."
                    )
                continue
            par_tag[t] = (s, d)
            ordre_tags.append(t)

    # Récupère les entrées précédentes depuis HEAD du dépôt dist (car sync_snapshot efface le working tree)
    if (dist_path / ".git").exists():
        r = run([*_GIT_DIST, "show", f"HEAD:{sources_rel.as_posix()}"],
                cwd=dist_path, capture=True, check=False)
        if r.returncode == 0 and r.stdout:
            _absorber(r.stdout, f"HEAD:{sources_rel.as_posix()}")

    if cible.is_file():
        _absorber(cible.read_text(encoding="utf-8", errors="replace"), str(cible))

    if tag in par_tag:
        sha_existant, date_existante = par_tag[tag]
        if sha_existant != sha:
            raise SystemExit(
                f"[sources] REFUS : le tag {tag} existe déjà dans {cible} "
                f"avec un autre SHA ({sha_existant[:12]} != {sha[:12]} ; unicité du tag violée)."
            )
        corps = _SOURCES_ENTETE + "".join(
            f"| {t} | {par_tag[t][0]} | {par_tag[t][1]} |\n" for t in ordre_tags
        )
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(corps, encoding="utf-8")
        print(f"[sources] {cible} inchangé (idempotent) : {tag} -> {sha[:12]} ({date_existante})")
        return cible

    date_str = date_iso or _dt.datetime.now(_dt.timezone.utc).date().isoformat()
    par_tag[tag] = (sha, date_str)
    ordre_tags.append(tag)
    corps = _SOURCES_ENTETE + "".join(
        f"| {t} | {par_tag[t][0]} | {par_tag[t][1]} |\n" for t in ordre_tags
    )
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_text(corps, encoding="utf-8")
    print(f"[sources] {cible} mis à jour : {tag} -> {sha[:12]} ({date_str})")
    return cible


def _assurer_entete_changelog(
    chemin: Path,
    *,
    repli_tmp: Path | None = None,
) -> tuple[Path, str]:
    """Préfixe `CHANGELOG.md` avec la ligne de provenance des SHA (MIRROR.md) si absente."""
    texte = chemin.read_text(encoding="utf-8")
    if NOTE_PROVENANCE_CHANGELOG in texte:
        return chemin, texte
    ligne = f"> Note : {NOTE_PROVENANCE_CHANGELOG}."
    lignes = texte.splitlines(keepends=True)
    if lignes and lignes[0].startswith("# "):
        idx = 1
        while idx < len(lignes) and not lignes[idx].strip():
            idx += 1
        neuf = "".join(lignes[:1]) + "\n" + ligne + "\n\n" + "".join(lignes[idx:])
    else:
        neuf = ligne + "\n\n" + texte
    try:
        chemin.write_text(neuf, encoding="utf-8")
        return chemin, neuf
    except OSError:
        if repli_tmp is None:
            raise
        repli_tmp.parent.mkdir(parents=True, exist_ok=True)
        repli_tmp.write_text(neuf, encoding="utf-8")
        return repli_tmp, neuf


def _charger_module_outil(nom: str, chemin: Path):
    """Charge un outil sibling `tools/<nom>.py` sans dépendre du sys.path courant."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(nom, chemin)
    if spec is None or spec.loader is None:
        raise SystemExit(f"[pipeline] REFUS : impossible de charger {chemin}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _commits_depuis_racine_changelog(mod, jusqua: str, racine: Path):
    """Lit les commits depuis la racine du dépôt quand aucun `origin/<branche>` ni marqueur n'existe."""
    sortie = mod.git("log", "--no-merges", "--reverse", "--format=%h%x1f%s", jusqua, racine=racine)
    if sortie is None:
        return None
    out = []
    for ligne in sortie.splitlines():
        if "\x1f" in ligne:
            sha, sujet = ligne.split("\x1f", 1)
            if not mod.est_commit_de_changelog(sujet):
                out.append((sha, sujet))
    return out


def regenerer_et_verifier_changelog(
    version: str,
    source_sha: str,
    *,
    racine: Path = ROOT,
    changelog_path: Path | None = None,
    depuis: str | None = None,
    script: Path | None = None,
) -> Path:
    """D4 : régénère `CHANGELOG.md` via `tools/forge_changelog.py` AVANT le snapshot.

    - Utilise les primitives de `tools/forge_changelog.py` sur `racine` (sans modifier l'outil).
    - Garantit la ligne d'en-tête « les SHA cités sont ceux du dépôt privé de développement (MIRROR.md) ».
    - Refuse nommément (`SystemExit`) si le CHANGELOG résultant ne contient aucune entrée pour la version.
    """
    racine = Path(racine)
    gen = Path(script) if script is not None else (racine / "tools" / "forge_changelog.py")
    if not gen.is_file():
        raise SystemExit(
            f"[changelog] REFUS : générateur introuvable pour v{version} : {gen}"
        )
    mod = _charger_module_outil("forge_changelog", gen)
    cible = Path(changelog_path) if changelog_path is not None else (racine / "CHANGELOG.md")
    repli_tmp = (TMP / f"CHANGELOG_v{version}.md") if changelog_path is None else None
    texte_existant = cible.read_text(encoding="utf-8") if cible.is_file() else ""
    branche = mod._branche(racine=racine)

    depuis_resolu = depuis
    depuis_racine = False
    if not depuis_resolu:
        candidat = f"origin/{branche}"
        if mod.git("rev-parse", "--verify", candidat, racine=racine) is not None:
            depuis_resolu = candidat
        else:
            fin_existante = mod.derniere_fin(texte_existant)
            if (
                fin_existante
                and mod.git("rev-parse", "--verify", f"{fin_existante}^{{commit}}", racine=racine) is not None
            ):
                depuis_resolu = fin_existante
            else:
                depuis_racine = True

    if depuis_racine:
        liste = _commits_depuis_racine_changelog(mod, source_sha, racine)
    else:
        liste = mod.commits(depuis_resolu, source_sha, racine=racine)
    if liste is None:
        raise SystemExit(
            f"[changelog] REFUS : git illisible pour v{version} ({depuis_resolu or 'ROOT'}..{source_sha})"
        )

    if liste:
        if depuis_racine:
            racines = (
                mod.git("rev-list", "--max-parents=0", "--abbrev-commit", source_sha, racine=racine) or ""
            ).splitlines()
            debut = racines[0].strip() if racines else liste[0][0]
        else:
            debut = (mod.git("rev-parse", "--short", depuis_resolu, racine=racine) or depuis_resolu).strip()
        fin = (mod.git("rev-parse", "--short", source_sha, racine=racine) or source_sha[:9]).strip()
        section = mod.rendre_section(liste, debut, fin, branche, _dt.date.today().isoformat())
        nouveau, _ecrit = mod.inserer(texte_existant, section)
        try:
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_text(nouveau, encoding="utf-8")
        except OSError as exc:
            if repli_tmp is None:
                raise SystemExit(
                    f"[changelog] REFUS : écriture impossible pour v{version} dans {cible} ({exc})"
                )
            repli_tmp.parent.mkdir(parents=True, exist_ok=True)
            repli_tmp.write_text(nouveau, encoding="utf-8")
            cible = repli_tmp

    if not cible.is_file():
        raise SystemExit(
            f"[changelog] REFUS : version v{version} sans entrée dans {cible} (fichier absent)."
        )
    cible, texte = _assurer_entete_changelog(cible, repli_tmp=repli_tmp)
    sections = list(_RE_CHANGELOG_SECTION.finditer(texte))
    if not sections:
        if not _RE_CHANGELOG_ENTREE.search(texte):
            raise SystemExit(
                f"[changelog] REFUS : version v{version} sans entrée dans {cible} "
                f"(aucune entrée pour {source_sha[:12]})."
            )
    else:
        debut_top = sections[0].start()
        fin_top = sections[1].start() if len(sections) > 1 else len(texte)
        bloc_top = texte[debut_top:fin_top]
        if not _RE_CHANGELOG_ENTREE.search(bloc_top):
            raise SystemExit(
                f"[changelog] REFUS : version v{version} sans entrée dans sa section "
                f"de tête ({cible})."
            )
    print(f"[changelog] v{version} régénéré et vérifié ({cible})")
    return cible


def verifier_fraicheur_auxiliaire(
    racine: Path = ROOT,
    *,
    scripts=VERIFICATIONS_AUXILIAIRES,
) -> dict[str, str]:
    """Lance `--check` sur `forge_llms_txt.py` et `forge_docs_index.py` s'ils existent.

    - Script absent : loggue `script <nom> absent, contrôle sauté` et renvoie `SAUTE`.
    - Script présent et rc == 0 : renvoie `OK`.
    - Script présent et rc != 0 : refus nommé (`SystemExit`).
    """
    racine = Path(racine)
    resultats: dict[str, str] = {}
    for cle, rel in scripts:
        chemin = racine / rel
        if not chemin.is_file():
            print(f"[fraicheur] script {chemin.name} absent, contrôle sauté")
            resultats[cle] = "SAUTE"
            continue
        r = subprocess.run(
            [sys.executable, str(chemin), "--check"],
            cwd=str(racine),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        if r.returncode != 0:
            detail = (r.stdout or r.stderr or "").strip()
            raise SystemExit(
                f"[fraicheur] REFUS : {chemin.name} --check a échoué (rc={r.returncode})"
                + (f"\n{detail}" if detail else "")
            )
        print(f"[fraicheur] {chemin.name} --check : OK")
        resultats[cle] = "OK"
    return resultats


_RE_REVU_LE = re.compile(r"<!--\s*revu-le:\s*(\d{4}-\d{2}-\d{2})\s*-->")
SEUIL_REVUE_JOURS = 60
_WIKI_PAGES_GENEREES = frozenset({"20-Modules-Reference.md", "20-Modules-Reference.fr.md"})


def _separer_frontmatter(texte: str):
    """Sépare (lignes_fm, corps, ouverture, fermeture) d'une page à frontmatter YAML, ou None."""
    if not texte:
        return None
    lignes = texte.splitlines(keepends=True)
    if not lignes or lignes[0].strip() != "---":
        return None
    fin = next((i for i in range(1, len(lignes)) if lignes[i].strip() == "---"), None)
    if fin is None:
        return None
    return lignes[1:fin], "".join(lignes[fin + 1:]), lignes[0], lignes[fin]


def empreinte_contenu_wiki(texte: str) -> str:
    """A7 : empreinte SHA-256 (16 hex) du CORPS d'une page wiki (frontmatter exclu), idempotente."""
    sep = _separer_frontmatter(texte or "")
    corps = sep[1] if sep is not None else (texte or "")
    normalise = corps.replace("\r\n", "\n").lstrip("\n")
    return hashlib.sha256(normalise.encode("utf-8")).hexdigest()[:16]


def statut_wiki_depuis_revu_le(
    texte: str,
    *,
    aujourd_hui: _dt.date | None = None,
    seuil_jours: int = SEUIL_REVUE_JOURS,
) -> str:
    """A7 : déduit le `status` OKF (`stable` | `deprecated` | `draft`) depuis `<!-- revu-le: AAAA-MM-JJ -->`."""
    m = _RE_REVU_LE.search(texte or "")
    if not m:
        return "draft"
    try:
        date_revue = _dt.date.fromisoformat(m.group(1))
    except ValueError:
        return "draft"
    ref = aujourd_hui if aujourd_hui is not None else _dt.date.today()
    age = (ref - date_revue).days
    return "stable" if age <= seuil_jours else "deprecated"


def actualiser_frontmatter_page_wiki(
    texte: str,
    *,
    aujourd_hui: _dt.date | None = None,
    seuil_jours: int = SEUIL_REVUE_JOURS,
    sha: str | None = None,
) -> tuple[str, dict]:
    """A7 : recalcule `empreinte` (SHA du corps) et `status` (depuis `revu-le`) d'une page wiki."""
    sep = _separer_frontmatter(texte)
    if sep is None:
        return texte, {"modifie": False, "raison": "sans_frontmatter"}
    lignes_fm, corps, ouverture, fermeture = sep
    emp = empreinte_contenu_wiki(texte)
    st = statut_wiki_depuis_revu_le(texte, aujourd_hui=aujourd_hui, seuil_jours=seuil_jours)
    vu_status = False
    vu_empreinte = False
    nouvelles: list[str] = []
    for ligne in lignes_fm:
        eol = "\r\n" if ligne.endswith("\r\n") else "\n"
        corps_l = ligne.rstrip("\r\n")
        if corps_l.lstrip() == corps_l and ":" in corps_l:
            cle, _, _val = corps_l.partition(":")
            cle_n = cle.strip()
            if cle_n == "status":
                nouvelles.append(f"status: {st}{eol}")
                vu_status = True
                continue
            if cle_n == "empreinte":
                nouvelles.append(f"empreinte: {emp}{eol}")
                vu_empreinte = True
                continue
            if cle_n == "generated" and sha and "forge_wiki_modules@INCONNU" in corps_l:
                nouvelles.append(
                    corps_l.replace("forge_wiki_modules@INCONNU", f"forge_wiki_modules@{sha}") + eol
                )
                continue
        nouvelles.append(ligne)
    if not vu_status:
        nouvelles.append(f"status: {st}\n")
    if not vu_empreinte:
        nouvelles.append(f"empreinte: {emp}\n")
    neuf = ouverture + "".join(nouvelles) + fermeture + corps
    return neuf, {"modifie": neuf != texte, "status": st, "empreinte": emp}


def actualiser_frontmatter_wiki(
    dossier: Path,
    *,
    apply: bool = True,
    aujourd_hui: _dt.date | None = None,
    seuil_jours: int = SEUIL_REVUE_JOURS,
    sha: str | None = None,
) -> dict:
    """A7 : met à jour `empreinte` et `status` (depuis `revu-le`) sur toutes les pages du wiki."""
    cible = Path(dossier)
    res = {
        "total": 0,
        "modifiees": 0,
        "inchangees": 0,
        "sans_frontmatter": 0,
        "par_statut": {"stable": 0, "draft": 0, "deprecated": 0},
    }
    if not cible.is_dir():
        return res
    for page in sorted(cible.glob("*.md")):
        if page.name in _WIKI_PAGES_GENEREES:
            continue
        res["total"] += 1
        texte = page.read_text(encoding="utf-8", errors="replace")
        neuf, info = actualiser_frontmatter_page_wiki(
            texte, aujourd_hui=aujourd_hui, seuil_jours=seuil_jours, sha=sha
        )
        if info.get("raison") == "sans_frontmatter":
            res["sans_frontmatter"] += 1
            continue
        st = info.get("status", "draft")
        res["par_statut"][st] = res["par_statut"].get(st, 0) + 1
        if info.get("modifie"):
            res["modifiees"] += 1
            if apply:
                page.write_text(neuf, encoding="utf-8")
        else:
            res["inchangees"] += 1
    return res


def _actualiser_frontmatter_wiki_dist(dist: Path, source_sha: str | None = None) -> dict:
    """A7 : recalcule les empreintes réelles et le statut (`revu-le`) du frontmatter wiki
    dans le snapshot dist sans modifier `tools/forge_wiki_modules.py`."""
    wiki_dir = Path(dist) / "docs" / "wiki"
    if not wiki_dir.is_dir():
        return {"total": 0, "modifiees": 0, "inchangees": 0, "sans_frontmatter": 0}
    res = actualiser_frontmatter_wiki(wiki_dir, apply=True, sha=source_sha)
    print(f"[wiki-frontmatter] dist : {res['modifiees']}/{res['total']} page(s) actualisée(s) "
          f"(statuts={res.get('par_statut')})")
    return res


def commit_version(dist: Path, version: str, source_sha: str | None = None,
                   *, interim: bool = False, journal: list | None = None) -> bool:
    """Stage all + commit vX.Y.Z. Idempotent : skip if no changes."""
    # `--force` : la source suit certains fichiers MALGRE son .gitignore (census
    # organ_map_full.json, 10 outils tools/_*). `add -A` seul les ecartait EN
    # SILENCE a chaque promotion (13 fichiers, mesure 2026-09-30). Le snapshot
    # est deja cure (politique publique, generisation, gardes) : tout part.
    run([*_GIT_DIST, "add", "-A", "--force"], cwd=dist)
    if run([*_GIT_DIST, "diff", "--cached", "--quiet"], cwd=dist,
           check=False).returncode == 0:
        print(f"[commit] no changes vs current dist tip -> skip (idempotent)")
        return False
    env = os.environ.copy()
    env.update({
        "GIT_AUTHOR_NAME": AUTHOR_NAME, "GIT_AUTHOR_EMAIL": AUTHOR_EMAIL,
        "GIT_COMMITTER_NAME": AUTHOR_NAME, "GIT_COMMITTER_EMAIL": AUTHOR_EMAIL,
    })
    # Le message NOMME la source. Il disait « the beta development tip » — une
    # cible mouvante, donc un commit dist qui ne disait pas de quoi il etait la
    # photographie.
    if interim:
        msg = (f"{source_sha or 'INCONNU'} interim\n\n"
               f"Interim snapshot of source {source_sha or 'INCONNU'} "
               f"(no release, no tag).")
        if journal:
            # PUB-INTERIM-004 (spec 19/12) : qui, quoi, quand -- journal deja passe par les gardes (journal_interim).
            msg += "\n\nCommits couverts (date | auteur | sujet) :\n" + "\n".join(journal)
    else:
        msg = _message_snapshot(version, source_sha)
    # Message par FICHIER (`-F`), jamais en argument : le journal interim (651 lignes a la 1re promotion) depassait la
    # longueur maximale d'une ligne de commande Windows (WinError 206, essai a blanc 19/12, job_2e0493325a27).
    import tempfile
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False, dir=str(TMP)) as fmsg:
        fmsg.write(msg)
    try:
        run([*_GIT_DIST, "commit", "-F", fmsg.name], cwd=dist, env=env)
    finally:
        os.unlink(fmsg.name)
    return True


_REF_INTERIM = "refs/heads/next"


def _ref_existe(dist: Path, ref: str) -> bool:
    """La ref designe-t-elle un commit dans le depot dist ?"""
    return run([*_GIT_DIST, "rev-parse", "--verify", "--quiet", ref + "^{commit}"],
               cwd=dist, check=False, capture=True).returncode == 0


def _preparer_branche_next(dist: Path, remotes: dict) -> str:
    """Se place sur la branche locale `next` du dist. Idempotent : une `next`
    locale existante n'est JAMAIS reinitialisee. Sinon : depuis `next` distant
    s'il existe, sinon depuis la pointe de `main` (premier diff = depuis la
    derniere release). Rend l'origine retenue."""
    if _ref_existe(dist, _REF_INTERIM):
        run([*_GIT_DIST, "checkout", "-f", "next"], cwd=dist)
        return "next (locale existante)"
    for name in remotes:
        if _ref_existe(dist, f"refs/remotes/{name}/next"):
            run([*_GIT_DIST, "checkout", "-f", "-B", "next", f"{name}/next"], cwd=dist)
            return f"{name}/next"
    if not _ref_existe(dist, "refs/heads/main"):
        raise SystemExit("[interim] REFUS : ni `next` ni `main` dans le dist, rien d'ou partir.")
    run([*_GIT_DIST, "checkout", "-f", "-B", "next", "main"], cwd=dist)
    return "main"


def _push_next(dist: Path, remotes: dict) -> None:
    """Pousse `refs/heads/next` et RIEN d'autre (jamais main, tag, asset, Codeberg)."""
    from forge_publication_gate import porte_publique
    _ok, _motif = porte_publique()
    if not _ok:
        raise SystemExit(_motif)
    url = remotes.get("github")
    if not url:
        raise SystemExit("[interim] REFUS : pas de remote github pour pousser next.")
    refspec = f"{_REF_INTERIM}:{_REF_INTERIM}"
    if refspec.split(":")[0] != "refs/heads/next" or refspec.split(":")[1] != "refs/heads/next":
        raise SystemExit("[interim] REFUS : seul refs/heads/next peut partir.")
    r = run([*_GIT_DIST, *_GIT_AUTH, "push", "github", refspec], cwd=dist,
            check=False, capture=True, env=_env_git())
    if r.returncode != 0:
        raise SystemExit("[interim] push next ECHEC rc=%d : %s" % (
            r.returncode, _sans_secret((r.stderr or r.stdout or "").strip())[:300]))
    print("[interim] next poussee sur github")


def _placer_sur_main(dist: Path) -> None:
    """Voie release : se place explicitement sur `main` avant le snapshot (apres
    `--interim` le dist reste sur `next`). Premier `git init` (aucun commit) :
    rien a faire. Historique sans `main` : refus."""
    if _ref_existe(dist, "refs/heads/main"):
        run([*_GIT_DIST, "checkout", "-f", "main"], cwd=dist)
    elif _ref_existe(dist, "HEAD"):
        raise SystemExit("[release] REFUS : branche `main` absente du dist alors qu'il a "
                         "un historique ; impossible de placer le release.")


_RE_CLIENT_OAUTH = re.compile(r"OAUTH_[A-Za-z0-9]+_[A-Za-z0-9_-]+")


def journal_interim(source_sha: str, dist: Path, plafond: int = 200) -> list[str]:
    """PUB-INTERIM-004 (spec 19/12) : une ligne « date | auteur | sujet » par commit de la source couvert depuis la
    promotion precedente (SHA lu dans le dernier commit du dist). Precedente illisible ou hors historique : les
    `plafond` derniers commits, et le journal le DIT. Le journal passe par les MEMES gardes que le contenu publie
    (identite civile, sujets prives, secrets) dans un dossier temporaire, hors de l'arbre publie : une ligne refusee
    fait refuser la promotion (fail-closed)."""
    import tempfile

    dernier = subprocess.run([*_GIT_DIST, "log", "-1", "--format=%B"], cwd=dist, capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
    prec = extraire_sha_message(dernier.stdout) if dernier.returncode == 0 else None
    plages = ([[f"{prec}..{source_sha}"]] if prec else []) + [["-n", str(plafond), source_sha]]
    for plage in plages:
        r = subprocess.run([*_GIT_DIST, "log", "--no-merges", "--date=short", "--format=%ad%x1f%an%x1f%s", *plage],
                           cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode == 0:
            break
    else:
        raise RuntimeError("[interim] journal illisible (git log rc=%d) : promotion refusee" % r.returncode)
    lignes = ["- (promotion precedente illisible : %d derniers commits au plus)" % plafond] if plage[0] == "-n" else []
    for ligne in r.stdout.splitlines():
        if ligne.count("\x1f") == 2:
            date, auteur, sujet = ligne.split("\x1f")
            # Identifiant de client OAuth (sujets `integre(OAUTH_nkc_...)`) : pas un secret, mais un identifiant
            # interne qui n'a rien a faire dans l'historique public (essai a blanc 19/12, job_9e82a54cb5a2).
            sujet = _RE_CLIENT_OAUTH.sub("OAUTH_<client>", sujet)
            lignes.append("- %s | %s | %s" % (date, generiser_texte(auteur)[0], generiser_texte(sujet)[0]))
    with tempfile.TemporaryDirectory(dir=str(TMP)) as d:
        (Path(d) / "JOURNAL_INTERIM.md").write_text("\n".join(lignes) + "\n", encoding="utf-8")
        _verifier_identite_civile(Path(d))
        _verifier_sujets_prives(Path(d))
        _scanner_secrets(Path(d))
    return lignes


def promouvoir_interim(source_sha: str, dist: Path, remotes: dict, do_push: bool) -> bool:
    """Voie publique intermediaire : snapshot garde -> commit sur `next`. Ni tag,
    ni asset, ni release, ni Codeberg. Sans push : n'ecrit que le dist local."""
    remotes = {k: v for k, v in remotes.items() if k == "github"}
    ensure_dist_repo(dist, remotes)
    origine = _preparer_branche_next(dist, remotes)
    print(f"[interim] branche next depuis {origine}")
    sync_snapshot(source_sha, dist)
    _actualiser_frontmatter_wiki_dist(dist, source_sha)
    _adapter_cartouches(dist)
    journal = journal_interim(source_sha, dist)
    committed = commit_version(dist, "interim", source_sha, interim=True, journal=journal)
    if do_push:
        _push_next(dist, remotes)
    print(f"  done (interim) : committed={committed} pushed={do_push}")
    return committed


def tag_version(dist: Path, version: str) -> bool:
    """Create tag vX.Y.Z. Idempotent : skip if it already exists."""
    tag = f"v{version}"
    exists = run([*_GIT_DIST, "tag", "-l", tag], cwd=dist,
                 capture=True).stdout.strip()
    if exists:
        print(f"[tag] {tag} already exists -> skip (idempotent)")
        return False
    env = os.environ.copy()
    env.update({"GIT_AUTHOR_NAME": AUTHOR_NAME, "GIT_AUTHOR_EMAIL": AUTHOR_EMAIL,
                "GIT_COMMITTER_NAME": AUTHOR_NAME, "GIT_COMMITTER_EMAIL": AUTHOR_EMAIL})
    run([*_GIT_DIST, "tag", "-a", tag, "-m", f"{tag} public release"],
        cwd=dist, env=env)
    return True


def _depot_github_depuis_url(url: str) -> str:
    """Extrait `owner/repo` d'une URL GitHub (repli sur `DIST_REPO_GITHUB`)."""
    m = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", (url or "").strip())
    return m.group(1) if m else DIST_REPO_GITHUB


def _push_remotes_sans_bot(dist: Path, remotes: dict, tag: str) -> None:
    """Ancien chemin explicite (`--sans-bot`) : push git direct sous identite owner."""
    local = run([*_GIT_DIST, "rev-parse", "HEAD"], cwd=dist,
                capture=True).stdout.strip()
    verdicts = []
    for name, url in remotes.items():
        print(f"[push] -> {name} (--sans-bot)")
        _env = _env_git()
        for _ref in ("HEAD:main", tag):
            _r = run([*_GIT_DIST, *_GIT_AUTH, "push", name, _ref], cwd=dist,
                     check=False, capture=True, env=_env)
            if _r.returncode != 0:
                print("  [push] %s %s ECHEC rc=%d : %s"
                      % (name, _ref, _r.returncode,
                         _sans_secret((_r.stderr or _r.stdout or "").strip())[:300]))
        sha = _sha_distant(url, "refs/heads/main")
        if sha is None:
            verdicts.append((name, "ILLISIBLE", "ls-remote refuse : publication NON PROUVEE"))
        elif sha == local:
            verdicts.append((name, "PUBLIE", sha[:12]))
        else:
            verdicts.append((name, "NON PUBLIE",
                             "distant=%s local=%s" % ((sha or "(vide)")[:12], local[:12])))
    print("\n[push] verdict lu sur le DISTANT :")
    for n, e, d in verdicts:
        print("    %-10s %-11s %s" % (n, e, d))
    if not any(e == "PUBLIE" for _n, e, _d in verdicts):
        raise SystemExit("[push] ECHEC : aucun remote ne porte le commit local. "
                         "Un push sans verdict distant se lit comme un succes ; "
                         "il ne l'est pas.")


def push_remotes(
    dist: Path,
    remotes: dict,
    version: str,
    do_push: bool,
    *,
    sans_bot: bool = False,
) -> None:
    tag = f"v{version}"
    if do_push:
        # PORTE FAIL-CLOSED (owner 2026-09-15) : pas de push public sans decision BREVET/IP
        # enregistree ET double confirmation owner (forge_publication_gate).
        from forge_publication_gate import porte_publique
        _ok_gate, _motif_gate = porte_publique()
        if not _ok_gate:
            raise SystemExit(_motif_gate)

    depot_github = _depot_github_depuis_url(remotes.get("github", ""))
    if not do_push:
        if sans_bot:
            print("\n[push] DRY (no --push, --sans-bot). Would push to :")
            for name in remotes:
                print(f"  git -C {dist} push {name} HEAD:main && "
                      f"git -C {dist} push {name} {tag}")
            return
        fichiers = run([*_GIT_DIST, "ls-tree", "-r", "--name-only", "HEAD"],
                       cwd=dist, capture=True).stdout.splitlines()
        print("\n[push] DRY (no --push). Plan bot publieur (github -> codeberg) :")
        print(f"  1. github ({depot_github}) : publier_arbre_signe(branche='main', role='publieur', "
              f"fichiers={len(fichiers)}, lots>=1)")
        print(f"  2. github ({depot_github}) : creer_ref('refs/tags/{tag}', role='publieur')")
        print(f"  3. local  ({dist}) : update-ref refs/heads/main -> oid_final (arbre identique prouve)")
        if "codeberg" in remotes:
            print(f"  4. codeberg : git push codeberg <oid_final>:refs/heads/main && refs/tags/{tag}")
        return

    if sans_bot:
        _push_remotes_sans_bot(dist, remotes, tag)
        return

    if str(ROOT / "app") not in sys.path:
        sys.path.insert(0, str(ROOT / "app"))
    from forge_github_app import GitHubAppError, bot_ref_via_hub, publier_release_main

    sha_local = run([*_GIT_DIST, "rev-parse", "HEAD"], cwd=dist,
                    capture=True).stdout.strip()
    message = run([*_GIT_DIST, "log", "-1", "--pretty=%B", sha_local],
                  cwd=dist, capture=True).stdout.strip()

    print(f"[push] -> github ({depot_github}) via nokido-agent[bot] (role=publieur, action hub)")
    try:
        # REL-PR-001 : point UNIQUE ; politique inactive = publication directe d'avant, active = PR vers main.
        res_gh = publier_release_main(
            depot_github,
            dist,
            sha_local,
            message,
            role="publieur",
            github_url=remotes.get("github"),
        )
        if res_gh.get("etat") == "PENDANTE":
            # REL-PR-004 : PR ouverte, contrôles en attente -- ni tag, ni alignement, ni « PUBLIE ».
            print(f"[push] PENDANTE : PR #{res_gh.get('pr_number')} ({res_gh.get('pr_url')}) en attente des "
                  f"controles ; relancer la meme commande une fois la CI verte (reprise idempotente)")
            return
        # REL-PR-003 : en mode PR, oid_tag = commit de FUSION sur main.
        oid_final = res_gh.get("oid_tag") or res_gh["oid"]
        if res_gh.get("verified") is False:
            raise SystemExit(
                f"[push] REFUS REL-SIGN-001 : commit distant {oid_final[:12]} non verifie "
                f"(reason={res_gh.get('verification_reason')!r})"
            )
        bot_ref_via_hub(depot_github, f"refs/tags/{tag}", oid_final, role="publieur")
    except GitHubAppError as exc:
        raise SystemExit(
            f"[push] ECHEC bot publieur (aucun repli owner ; --sans-bot requis pour l'ancien chemin) : {exc}"
        ) from exc

    # Aligner le depot dist local sur oid_final apres preuve d'arbre identique
    cat_res = run([*_GIT_DIST, "cat-file", "-e", f"{oid_final}^{{commit}}"],
                  cwd=dist, check=False, capture=True)
    if cat_res.returncode != 0 and "github" in remotes:
        run([*_GIT_DIST, "fetch", remotes["github"], "refs/heads/main"], cwd=dist)
    tree_local = run([*_GIT_DIST, "rev-parse", f"{sha_local}^{{tree}}"],
                     cwd=dist, capture=True).stdout.strip()
    tree_final = run([*_GIT_DIST, "rev-parse", f"{oid_final}^{{tree}}"],
                     cwd=dist, capture=True).stdout.strip()
    if tree_final != tree_local:
        raise SystemExit(
            f"[push] ECHEC : arbre oid_final ({tree_final[:12]}) != arbre local ({tree_local[:12]})"
        )
    run([*_GIT_DIST, "update-ref", "refs/heads/main", oid_final], cwd=dist)
    # update-ref : etiquette LEGERE deterministe (un `tag -f` peut devenir
    # annote/signe selon la config git et pointer un objet tag != oid_final).
    run([*_GIT_DIST, "update-ref", f"refs/tags/{tag}", oid_final], cwd=dist)

    verdicts = []
    if res_gh.get("verdict"):
        verdicts.append(("github", "PUBLIE", f"{oid_final[:12]} (lots={res_gh.get('lots')})"))
    else:
        verdicts.append(("github", "NON PUBLIE", f"arbre != local ({oid_final[:12]})"))

    if "codeberg" in remotes:
        print(f"[push] -> codeberg ({oid_final[:12]})")
        _env = _env_git()
        for _ref in (f"{oid_final}:refs/heads/main", f"refs/tags/{tag}"):
            _r = run([*_GIT_DIST, *_GIT_AUTH, "push", "codeberg", _ref], cwd=dist,
                     check=False, capture=True, env=_env)
            if _r.returncode != 0:
                print("  [push] codeberg %s ECHEC rc=%d : %s"
                      % (_ref, _r.returncode,
                         _sans_secret((_r.stderr or _r.stdout or "").strip())[:300]))
        sha_cb = _sha_distant(remotes["codeberg"], "refs/heads/main")
        if sha_cb is None:
            verdicts.append(("codeberg", "ILLISIBLE", "ls-remote refuse : publication NON PROUVEE"))
        elif sha_cb == oid_final:
            verdicts.append(("codeberg", "PUBLIE", sha_cb[:12]))
        else:
            verdicts.append(("codeberg", "NON PUBLIE",
                             "distant=%s oid_final=%s" % ((sha_cb or "(vide)")[:12], oid_final[:12])))

    print("\n[push] verdict lu sur le DISTANT :")
    for n, e, d in verdicts:
        print("    %-10s %-11s %s" % (n, e, d))
    if not any(e == "PUBLIE" for _n, e, _d in verdicts):
        raise SystemExit("[push] ECHEC : aucun remote ne porte le commit publie. "
                         "Un push sans verdict distant se lit comme un succes ; "
                         "il ne l'est pas.")


def _resoudre_sha(rev: str) -> str:
    """Resout une revision en sha CONCRET, UNE seule fois, fail-closed.

    H' (owner 2026-09-20) : la source d'une promotion est un SHA, jamais une
    branche. `git archive beta` photographie « la pointe au moment ou on
    regarde » — deux promotions du meme nom peuvent livrer deux contenus, et le
    manifeste ne pourrait rattacher l'artefact a rien de stable. On resout donc
    la revision une fois, puis TOUT le reste (archive, identite, build) parle de
    ce sha-la.
    """
    r = run(["git", "-c", "safe.directory=*", "-C", str(ROOT),
             "rev-parse", "--verify", "%s^{commit}" % rev],
            capture=True, check=False)
    sha = (r.stdout or "").strip()
    if r.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise SystemExit(
            "[source] revision INTROUVABLE ou ambigue : %r. Une promotion part "
            "d'un sha RESOLU, jamais d'un nom qui peut bouger sous elle." % rev)
    return sha


def _version_declaree(chemin, motif: str, source_sha: str | None = None) -> str | None:
    """Version lue dans un fichier declaratif, par TEXTE.

    Avec `source_sha`, la lecture se fait dans l'ARBRE DE CE COMMIT (`git show`)
    et non dans le depot de travail : l'identite du paquet doit venir de la
    SOURCE QU'ON PUBLIE, pas de ce qui traine a cote. Sans ce point, on pouvait
    tagger la version du worktree sur une archive faite depuis un autre commit.

    Rend None si le fichier est illisible ou si le motif ne trouve rien --
    absent et illisible ne se confondent pas avec « incoherent ».
    """
    if source_sha:
        r = run(["git", "-c", "safe.directory=*", "-C", str(ROOT), "show",
                 "%s:%s" % (source_sha, str(chemin).replace("\\", "/"))],
                capture=True, check=False)
        if r.returncode != 0:
            return None
        texte = r.stdout or ""
    else:
        try:
            texte = (ROOT / chemin).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
    trouve = re.search(motif, texte, re.M)
    return trouve.group(1) if trouve else None


def _version_du_paquet(source_sha: str | None = None) -> str | None:
    """Version declaree dans le `pyproject.toml` de la SOURCE promue."""
    return _version_declaree("pyproject.toml", r'^version\s*=\s*"([^"]+)"',
                             source_sha)


def _version_du_module(source_sha: str | None = None) -> str | None:
    """`__version__` du paquet -- TROISIEME source, et celle que la preuve IMPRIME.

    `verify-testpypi` affiche `nokido_agent.__version__` comme preuve de ce qui a
    ete reellement installe. Si elle diverge du pyproject, la preuve montre une
    version que l'artefact ne porte pas.
    """
    return _version_declaree(
        Path("nokido_agent") / "__init__.py", r'^__version__\s*=\s*"([^"]+)"',
        source_sha)


def _verifier_version_du_paquet(demandee: str, source_sha: str | None = None) -> None:
    """Le tag pose doit == la version EMPAQUETEE, sinon on publie un mensonge.

    Mesure 2026-09-19 : cet outil taguait `v0.20.2` pendant que `pyproject.toml`
    restait a `0.20.1`. Le paquet publie aurait donc porte 0.20.1 sous un tag
    0.20.2 -- et comme PyPI REFUSE de republier une version existante, la chaine
    aurait servi l'ANCIEN artefact en le presentant comme le nouveau. Seul le
    controle du sha256 servi rattrapait ce faux vert, tout en bout de chaine.

    Le workflow `release.yml` porte deja ce garde (« le tag v* doit ==
    pyproject.version ») : il manquait ICI, du cote qui FABRIQUE le snapshot.
    Un contrat tenu d'un seul cote n'est pas un contrat.
    """
    # TROIS portes, pas une : le tag, le pyproject, et le `__version__` que la
    # preuve d'installation IMPRIME. Mesure 2026-09-19 : apres avoir ferme la
    # divergence tag<->pyproject, j'en avais ouvert une pyproject<->__version__,
    # attrapee par `test_version_unique_nr`. Un garde ne vaut que par le nombre
    # de portes qu'il tient.
    sources = {
        "pyproject.toml": _version_du_paquet(source_sha),
        "nokido_agent/__init__.py": _version_du_module(source_sha),
    }
    illisibles = [nom for nom, v in sources.items() if v is None]
    if illisibles:
        print("[version] NON VERIFIABLE pour %s : coherence non prouvee "
              "(ce n'est pas une preuve de coherence)" % ", ".join(illisibles))
    divergentes = {nom: v for nom, v in sources.items() if v is not None and v != demandee}
    if divergentes:
        detail = " ; ".join(f"{nom} declare {v}" for nom, v in divergentes.items())
        raise SystemExit(
            f"[version] INCOHERENT : --version {demandee} mais {detail}.\n"
            f"  Publier ainsi taguerait v{demandee} sur un paquet qui porte autre chose.\n"
            f"  Aligner CHAQUE source ci-dessus, puis relancer."
        )
    lues = [nom for nom, v in sources.items() if v is not None]
    print("[version] tag v%s == %s" % (demandee, " == ".join(lues) or "(aucune source lisible)"))


def _codeberg_token():
    """Jeton Codeberg, lu par le coffre.

    Mesure 2026-09-19 : la version precedente appelait `get_secret` AVANT de
    l'importer, et cet appel etait HORS du `try` qui suit -- donc `NameError`
    systematique, jamais attrape. La fonction n'a jamais pu rendre un jeton.
    Invisible a la relecture (le code se lit comme un repli), invisible a l'AST :
    seul un appel reel leve. Meme famille que le piege `os`/`_os` du 18/09.
    L'import vient donc AVANT l'usage, et le repli reste explicite.
    """
    try:
        sys.path.insert(0, str(ROOT))
        from nokido_agent.app.forge_secrets import get_secret
    except Exception as e:
        print(f"[codeberg-release] token lookup failed: {e}")
        return None
    return get_secret("CODEBERG_TOKEN") or get_secret("FORGE_TOKEN_CODEBERG")


def codeberg_release(version, assets_dir, codeberg_url):
    """Create (or reuse) the Gitea release for the tag + upload every asset.
    Idempotent : skips assets already attached. Parity with the GitHub release."""
    try:
        import requests
    except ImportError:
        print("[codeberg-release] 'requests' absent -> skip (pip install requests)")
        return
    tok = _codeberg_token()
    if not tok:
        print("[codeberg-release] no token (vault/env) -> skip")
        return
    m = re.search(r"codeberg\.org/([^/]+)/([^/.]+)", codeberg_url)
    if not m:
        print(f"[codeberg-release] cannot parse owner/repo from {codeberg_url}")
        return
    owner, repo = m.group(1), m.group(2)
    base = "https://codeberg.org/api/v1"
    h = {"Authorization": "token " + tok}
    tag = f"v{version}"
    try:  # API-created repos may have the Releases unit OFF -> /releases 404
        requests.patch(f"{base}/repos/{owner}/{repo}", headers=h,
                       json={"has_releases": True}, timeout=30)
    except Exception as e:  # noqa: BLE001
        print(f"[codeberg-release] has_releases non force ({type(e).__name__}) : on continue")
    r = requests.get(f"{base}/repos/{owner}/{repo}/releases/tags/{tag}", headers=h, timeout=30)
    if r.status_code == 200:
        rel = r.json()
        print(f"[codeberg-release] {tag} exists (id {rel['id']})")
    else:
        body = f"Nokido {tag} - code tarball + int8 RAG Knowledge Pack + SHA256SUMS"
        r = requests.post(f"{base}/repos/{owner}/{repo}/releases", headers=h, timeout=30,
                          json={"tag_name": tag, "name": tag, "body": body})
        if r.status_code not in (200, 201):
            print(f"[codeberg-release] create failed {r.status_code}: {r.text[:200]}")
            return
        rel = r.json()
        print(f"[codeberg-release] created {tag} (id {rel['id']})")
    rel_id = rel["id"]
    existing = {a.get("name") for a in (rel.get("assets") or [])}
    adir = Path(assets_dir)
    if not adir.exists():
        print(f"[codeberg-release] no assets dir {adir}")
        return
    for f in sorted(adir.iterdir()):
        if not f.is_file():
            continue
        if f.name in existing:
            print(f"[codeberg-release] {f.name} already attached -> skip")
            continue
        with open(f, "rb") as fh:
            up = requests.post(
                f"{base}/repos/{owner}/{repo}/releases/{rel_id}/assets",
                headers=h, params={"name": f.name},
                files={"attachment": (f.name, fh)}, timeout=120,
            )
        print(f"[codeberg-release] upload {f.name} -> {up.status_code}")


def _pack_precedent(out_dir, version: str):
    """Pack natif le plus RECENT d'une AUTRE version, voisin du lot (`<releases>/v*/`), ou None.

    11/11 (recidive du 1/11) : la reprise des vecteurs existait (`forge_knowledge_pack_export.cache_depuis_pack`,
    `--cache-pack` de forge_release_assets) mais cette voie -- celle de la promotion -- ne lui passait jamais de
    pack : 45 090 fragments revectorises, « 0 repris du cache », 90 minutes. Le pack de la version EN COURS est
    exclu : c'est le candidat lui-meme, traite par `pack_reutilisable`. Un pack d'un autre espace de vecteurs est
    ecarte par `cache_depuis_pack` ; ici on ne fait que le DESIGNER."""
    propre = "v%s" % version
    candidats = [p for p in Path(out_dir).parent.glob("v*/nokido_knowledge_pack_v*.npz")
                 if p.is_file() and p.parent.name != propre]
    return max(candidats, key=lambda p: p.stat().st_mtime, default=None)


def _retirer_manifeste_perime(lot) -> None:
    """Le dist-manifest.json d'une construction PRECEDENTE n'est pas celui de ce run : il est retire avant la
    construction (mesure 15/12 : le manifeste perime du 1er essai v0.23.0 faisait refuser la reconstruction)."""
    f = Path(lot) / "dist-manifest.json"
    if f.is_file():
        f.unlink()
        print("[manifest] manifeste d'une construction precedente retire du lot")


def _controler_lot_final(lot, racine=None) -> None:
    """Rejoue `forge_release_assets.chemins_du_checkout` sur le lot FINAL, manifeste compris, avant tout push.

    Trou 15/12 : verifier_lot tourne dans build_assets, AVANT write_dist_manifest ; le 1er lot v0.23.0 est sorti
    avec un manifeste portant le chemin absolu local (nom d'utilisateur compris). Fail-closed : SystemExit.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location("release_assets_lot_final",
                                                  Path(__file__).with_name("forge_release_assets.py"))
    fra = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fra)
    erreurs = fra.chemins_du_checkout(lot, racine)
    if erreurs:
        raise SystemExit("[lot] REFUSE apres le manifeste :\n  " + "\n  ".join(erreurs))
    lock_root = Path(racine) if racine is not None else ROOT
    vendored = _charger_vendored_lock(lock_root)
    if vendored:
        if not isinstance(lot, (str, Path)) or not Path(lot).is_dir():
            raise SystemExit(f"[lot] REFUSE : forme de lot non verifiable pour vendor.lock : {lot!r}")
        import zipfile
        lot_dir = Path(lot)
        ecarts = []
        for rel, expected_sha in vendored.items():
            candidat = lot_dir / rel
            if candidat.is_file():
                actual_sha = hashlib.sha256(candidat.read_bytes()).hexdigest()
                if actual_sha != expected_sha:
                    ecarts.append(f"{rel} (attendu {expected_sha}, obtenu {actual_sha})")
        for f in sorted(lot_dir.iterdir()):
            if not f.is_file():
                continue
            if f.name.endswith((".tar.gz", ".tgz")):
                with tarfile.open(f) as t:
                    for m in t.getmembers():
                        if not m.isfile():
                            continue
                        for rel, expected_sha in vendored.items():
                            if m.name == rel or m.name.endswith("/" + rel):
                                contenu = t.extractfile(m).read()
                                actual_sha = hashlib.sha256(contenu).hexdigest()
                                if actual_sha != expected_sha:
                                    ecarts.append(f"{f.name}:{m.name} (attendu {expected_sha}, obtenu {actual_sha})")
            elif f.suffix == ".zip":
                with zipfile.ZipFile(f) as z:
                    for info in z.infolist():
                        if info.is_dir():
                            continue
                        for rel, expected_sha in vendored.items():
                            if info.filename == rel or info.filename.endswith("/" + rel):
                                actual_sha = hashlib.sha256(z.read(info.filename)).hexdigest()
                                if actual_sha != expected_sha:
                                    ecarts.append(f"{f.name}:{info.filename} (attendu {expected_sha}, obtenu {actual_sha})")
        if ecarts:
            raise SystemExit("[lot] REFUSE vendor.lock sha256 mismatch :\n  " + "\n  ".join(ecarts))
    print("[lot] aucun chemin du checkout dans le lot final (manifeste compris)")


def build_assets(version: str, rev: str, out_dir, skip_pack=False, depot=None) -> None:
    """Construit les artefacts DANS le lot que le manifeste va lire.

    Defaut mesure le 2026-09-20 : `forge_release_assets` ecrit par defaut dans
    `C:/tmp/laforge-release/v<version>` tandis que le promoteur lit
    `C:/tmp/nokido-release/v<version>`. Les artefacts partaient donc AILLEURS
    que la ou on les cherche, et le manifeste aurait declare « ABSENT
    (--with-assets non demande) » — ce qui est FAUX : ils existaient, hors de
    portee. Un chemin par defaut divergent ne casse rien bruyamment : il produit
    un mensonge poli. On passe donc `--out` explicitement.

    `rev` + `depot` : l'asset source se tire de D dans le clone dist, jamais de S
    dans la source (mesure 2026-09-30 : le tarball de S contournait la politique
    publique et la generisation -- docs/ip/** et 421 fichiers a marqueurs).
    """
    print("[assets] building via forge_release_assets -> %s" % out_dir)
    cmd = [sys.executable, str(ROOT / "tools" / "forge_release_assets.py"),
           "--version", version, "--branch", rev, "--out", str(out_dir)]
    if depot is not None:
        cmd += ["--repo", str(depot)]
    if skip_pack:
        cmd.append("--skip-pack")
    else:
        precedent = _pack_precedent(out_dir, version)
        if precedent is not None:
            cmd += ["--cache-pack", str(precedent)]
            print("[assets] reprise des vecteurs depuis %s" % precedent)
        else:
            print("[assets] aucun pack precedent sous %s : tous les fragments seront vectorises"
                  % Path(out_dir).parent)
    run(cmd)


def _construire_wiki(dist: Path) -> None:
    """Le wiki GitHub lit un AUTRE depot (`<depot>.wiki.git`) : il se reconstruit ici, depuis le COMMIT
    du dist, dans un clone local du wiki. Rien n'est pousse (canal git de la session). Un echec se DIT
    et n'annule pas la promotion : le dist est deja commite, le wiki n'en est qu'une vue."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "forge_wiki_github", Path(__file__).with_name("forge_wiki_github.py"))
    mod = importlib.util.module_from_spec(spec)
    sortie = TMP / "nokido-wiki-build"
    try:
        spec.loader.exec_module(mod)
        rc = mod.main(["--dist", str(dist), "--sortie", str(sortie)])
    except (SystemExit, OSError, subprocess.SubprocessError) as e:
        print("[wiki] NON construit : %s -- le wiki public garde sa version precedente" % e)
        return
    if rc:
        print("[wiki] construit AVEC des defauts (voir ci-dessus) : relire avant de publier")


def _module_readme_pip():
    """tools/forge_readme_pip.py, charge a cote du promoteur (stdlib seule)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "forge_readme_pip", Path(__file__).with_name("forge_readme_pip.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _version_pypi_servie(paquet: str, hors_ligne: bool) -> str | None:
    """Ce que PyPI SERT, lu AVANT toute mutation du clone dist.

    Decision owner 2026-10-01 : le README du dist annonce `pip install` des que
    PyPI sert une version, et le fait correspondre a chaque distribution. PyPI
    illisible = promotion REFUSEE : ecrire « pas encore publie » sur un index
    qu'on n'a pas pu lire transformerait « non mesure » en « rien ». `hors_ligne`
    garde le bloc de la source tel quel, et le DIT (rend None).
    """
    mod = _module_readme_pip()
    if hors_ligne:
        print("[pip] --pip-hors-ligne : bloc pip de la source garde tel quel, "
              "NON aligne sur PyPI")
        return None
    servie = mod.version_servie(paquet)
    if servie == mod.ILLISIBLE:
        raise SystemExit("[pip] PyPI illisible : le bloc pip du README ne peut pas "
                         "etre aligne. Relancer, ou --pip-hors-ligne pour promouvoir "
                         "en le DISANT.")
    print("[pip] PyPI sert %s pour %s" % (servie, paquet))
    return servie


def _verifier_negations_pip(source_sha: str, paquet: str, servie: str | None) -> None:
    """Refuse la promotion si un README de la source NIE `pip install` alors que PyPI sert une version.

    Owner 2026-10-06 : le README publie de 0.20.8 annoncait « From PyPI » en tete et « `pip install`
    is not supported yet » plus bas. Le bloc de la source reste a `version=none` (c'est le promoteur
    qui l'aligne sur PyPI) : le gate de la CI ne pouvait donc PAS voir la contradiction, qui n'existe
    qu'apres alignement. On la juge ici, AVANT toute mutation, sur les README lus au sha promu avec
    le bloc simule a la version servie. Illisible = refus dit, jamais un vert."""
    if servie is None:
        return
    mod = _module_readme_pip()
    r = run(["git", "-c", "safe.directory=*", "-C", str(ROOT), "ls-tree", "-r", "--name-only",
             source_sha, "--", "README.md", "docs/i18n"], capture=True, check=False)
    if r.returncode != 0:
        raise SystemExit("[pip] arbre de %s illisible : README non verifies, promotion refusee"
                         % source_sha[:12])
    fautes = []
    for chemin in (r.stdout or "").split():
        if not re.search(r"(^|/)README[^/]*\.md$", chemin):
            continue
        s = run(["git", "-c", "safe.directory=*", "-C", str(ROOT), "show", "%s:%s" % (source_sha, chemin), "--"],
                capture=True, check=False)
        if s.returncode != 0:
            fautes.append("%s : illisible" % chemin)
            continue
        texte = s.stdout or ""
        if mod.lire(texte) is None:
            continue
        simule = mod._RE_BLOC.sub(lambda _m: mod.bloc(paquet, servie), texte, count=1)
        statut, note = mod.coherence(simule, paquet)
        if statut == mod.DIVERGE:
            fautes.append("%s : %s" % (chemin, note))
    if fautes:
        raise SystemExit("[pip] PyPI sert %s %s, mais des README de la source le contredisent :\n  %s"
                         % (paquet, servie, "\n  ".join(fautes)))
    print("[pip] aucun README ne nie pip une fois aligne sur %s" % servie)


def _aligner_bloc_pip(dist: Path, paquet: str, servie: str | None) -> None:
    """Regenere le bloc pip de chaque README du dist sur la version servie."""
    if servie is None:
        return
    for p in _module_readme_pip().ecrire(dist, paquet, servie):
        print("[pip] bloc aligne sur %s : %s" % (servie, p.relative_to(dist)))
    # Owner 1/11 : conformite des README en tous points, jugee sur l'ARBRE PUBLIE (un lien vers un fichier exclu du
    # dist y devient un lien mort) avant tout commit. Un ecart = promotion refusee, dite.
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "forge_readme_conformite", Path(__file__).with_name("forge_readme_conformite.py"))
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)
    ecarts = conf.verifier(dist)
    if ecarts:
        raise SystemExit("[readme] README du dist NON conformes :\n  %s" % "\n  ".join(str(e) for e in ecarts))
    print("[readme] README du dist conformes (forge_readme_conformite)")


# Cartouches du dist (2026-10-02, owner : « le cartouche CI ne s'affiche plus »). Le README de la
# SOURCE pointe son cartouche CI vers le workflow self-hosted de la source (bloque hors du dist :
# une PR publique ferait tourner du code sur le poste owner) et annonce la branche alpha. Sur le
# dist, ce workflow n'existe pas et la branche est main : GitHub rendait « workflow introuvable ».
# Le dist montre donc SON workflow (release.yml) -- et jamais le nom du depot prive.
# Proprietaire quelconque : les traductions portaient encore l'ancien `user/Nokido` (redirige vers
# le depot prive) -- un motif lie a `Nokido-labs` les laissait passer telles quelles dans le dist.
_RE_CARTOUCHE_CI = re.compile(
    r"https://github\.com/[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+/actions/workflows/ci-selfhosted\.yml"
    r"(?P<badge>/badge\.svg(?:\?branch=[\w.-]+)?)?")


def _adapter_cartouches(dist: Path) -> int:
    """Cartouche CI -> release.yml du dist, badge de branche alpha -> main. Rend le nombre de README
    modifies ; un README illisible est SAUTE et dit, jamais reecrit a moitie."""
    def _rempl(m):
        cible = "https://github.com/%s/actions/workflows/release.yml" % DIST_REPO_GITHUB
        return cible + ("/badge.svg" if m.group("badge") else "")

    n = 0
    # Traductions : docs/i18n/README.<langue>.md (le format reel) et docs/i18n/<langue>/README*.md.
    for p in (sorted(dist.glob("README*.md")) + sorted(dist.glob("docs/i18n/README*.md"))
              + sorted(dist.glob("docs/i18n/*/README*.md"))):
        try:
            texte = p.read_text(encoding="utf-8")
        except OSError as e:
            print("[cartouches] %s illisible (%s) : saute" % (p.relative_to(dist), type(e).__name__))
            continue
        neuf = _RE_CARTOUCHE_CI.sub(_rempl, texte).replace("badge/branch-alpha-", "badge/branch-main-")
        if neuf != texte:
            p.write_text(neuf, encoding="utf-8")
            n += 1
            print("[cartouches] %s : CI -> release.yml du dist, branche -> main" % p.relative_to(dist))
    return n


def _regenerer_derives_dist(dist: Path) -> None:
    """Fichiers DERIVES de l'arbre publie, regeneres dans le dist apres sa derniere reecriture (23/12 : llms-full.txt
    recopiait le README de la source au lieu du README public). Un derive ecarte par la politique publique
    (docs/INDEX.md) n'est JAMAIS recree ici. Generateur en echec = promotion refusee."""
    dist = Path(dist)
    if (dist / ".git").exists():
        # forge_docs_index ne liste que les docs SUIVIS : l'index git doit deja etre celui du snapshot (meme `add`
        # que commit_version, idempotent).
        run([*_GIT_DIST, "add", "-A", "--force"], cwd=dist)
    sorties = {"llms_txt": "llms.txt", "docs_index": "docs/INDEX.md"}
    retenus = tuple((c, rel) for c, rel in VERIFICATIONS_AUXILIAIRES if (dist / sorties[c]).is_file())
    # l'index des docs d'abord : llms.txt ne cite que des fichiers presents
    for _cle, rel in sorted(retenus):
        script = dist / rel
        if not script.is_file():
            print("[derives] %s absent du dist, regeneration sautee" % script.name)
            continue
        r = subprocess.run([sys.executable, str(script)], cwd=str(dist), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        if r.returncode != 0:
            raise SystemExit("[derives] REFUS : %s a echoue dans le dist (rc=%s)\n%s"
                             % (script.name, r.returncode, (r.stderr or r.stdout or "").strip()[-500:]))
    verifier_fraicheur_auxiliaire(racine=dist, scripts=retenus)


_RE_LIEN_MD = re.compile(r"(?<!!)\[([^\[\]\n]+)\]\((?!https?:|mailto:|#)([^)\s#]+)(?:#[^)\s]*)?\)")


def _delier_documents_non_publies(dist: Path) -> int:
    """Documents d'entree (*.md a la racine) : un lien vers un fichier ecarte par la politique devient son texte
    suivi de « (non publie) » -- mesure 23/12 : 17 liens morts dans RULES_SHARED, SECURITY et CONTRIBUTING publics.
    README exclu : forge_readme_conformite le juge deja et REFUSE. Rend le nombre de liens delies."""
    total = 0
    for p in sorted(Path(dist).glob("*.md")):
        if p.name.startswith("README"):
            continue
        texte = p.read_text(encoding="utf-8")
        neuf, n = _RE_LIEN_MD.subn(
            lambda m: m.group(0) if (p.parent / m.group(2)).exists() else m.group(1) + " (non publié)", texte)
        n = sum(1 for m in _RE_LIEN_MD.finditer(texte) if not (p.parent / m.group(2)).exists())
        if n:
            p.write_text(neuf, encoding="utf-8")
            total += n
            print("[liens] %s : %d lien(s) vers un document non publie delie(s)" % (p.name, n))
    return total


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default=None,
                    help="SemVer e.g. 0.1.0 (obligatoire sauf avec --interim)")
    ap.add_argument("--interim", action="store_true",
                    help="voie intermediaire : commit sur la branche `next` du dist, "
                         "sans tag ni release ni asset ni Codeberg ; avec --push, "
                         "pousse refs/heads/next et rien d'autre")
    # Plus de defaut : une promotion NOMME sa source. `beta` en defaut faisait
    # partir la chaine de « la pointe d'une branche au moment ou on regarde »,
    # donc d'une cible mouvante — et rien, en aval, ne pouvait rattacher
    # l'artefact a un commit precis. Le nom reste `--branch` par compatibilite,
    # mais toute revision est acceptee et RESOLUE en sha.
    ap.add_argument("--branch", "--source", dest="branch", default=None,
                    help="revision source a promouvoir (sha, tag ou branche) — "
                         "resolue en sha concret, obligatoire")
    ap.add_argument("--dist-path", default=str(DEFAULT_DIST_PATH))
    ap.add_argument("--certification", default=None, metavar="DOSSIER",
                    help="dossier d'artefacts de la CI qui a certifie la source "
                         "(registres de generation + rapports JUnit). Son "
                         "absence est DITE dans le manifeste, jamais tue.")
    ap.add_argument("--certification-heritee-de", default=None, metavar="SHA",
                    help="sha CERTIFIE dont la source herite de la preuve (ecart limite a la version, au CHANGELOG et "
                         "aux workflows ; refuse sinon, et inscrit au manifeste)")
    ap.add_argument("--source-repo", default=SOURCE_PUBLIEE,
                    help="libelle de la source promue dans le manifeste PUBLIC "
                         "(jamais le nom d'un depot prive)")
    ap.add_argument("--codeberg-url", default=CODEBERG_URL)
    ap.add_argument("--with-codeberg", action="store_true",
                    help="ajouter Codeberg comme miroir. Hors de ce drapeau il "
                         "n'est NI clone NI pousse : son etat est INDETERMINE "
                         "(authentification requise), et un remote qu'on ne "
                         "sait pas lire ne fait pas autorite.")
    ap.add_argument("--github-url", default=DEFAULT_REMOTES["github"])
    ap.add_argument("--skip-rag-pack", action="store_true",
                    help="ne pas construire le Knowledge Pack RAG int8 (derive "
                         "d'une base de plusieurs dizaines de Go). Le lot "
                         "REELLEMENT demande est inscrit au manifeste : une "
                         "livraison partielle se DIT.")
    ap.add_argument("--with-assets", action="store_true",
                    help="also build the downloadable assets")
    ap.add_argument("--push", action="store_true",
                    help="actually push to both remotes (outward — explicit)")
    ap.add_argument("--sans-bot", action="store_true",
                    help="echappatoire explicite : ancien push git owner sans nokido-agent[bot]")
    ap.add_argument("--pip-hors-ligne", action="store_true",
                    help="ne pas interroger PyPI : le bloc pip du README garde "
                         "l'etat de la source, et la promotion le DIT")
    args = ap.parse_args()

    if args.interim:
        if args.version:
            raise SystemExit("[interim] --version n'a pas de sens avec --interim.")
    elif not args.version:
        raise SystemExit("--version est obligatoire sans --interim")
    elif not SEMVER.match(args.version):
        raise SystemExit(f"invalid SemVer: {args.version}")

    if not args.branch:
        raise SystemExit(
            "[source] --branch/--source est OBLIGATOIRE : une promotion part "
            "d'une revision NOMMEE, jamais d'un defaut implicite.")
    # UNE resolution, puis tout parle du meme sha : archive, identite, build.
    source_sha = _resoudre_sha(args.branch)
    print("[source] %s -> %s" % (args.branch, source_sha))
    if args.interim:
        promouvoir_interim(source_sha, Path(args.dist_path),
                           {"github": args.github_url}, args.push)
        return 0
    _verifier_version_du_paquet(args.version, source_sha)
    # TOUTES les entrees se valident AVANT la moindre mutation. Sans ce point,
    # un `--certification` errone n'echouait qu'APRES `commit_version`, donc
    # apres avoir efface l'arbre du clone dist et pose un commit : on decouvrait
    # l'erreur d'entree une fois le mal fait.
    herite_de = _resoudre_sha(args.certification_heritee_de) if args.certification_heritee_de else None
    certification = _lire_certification(args.certification, source_sha, herite_de=herite_de)
    print("[certification] %s" % certification.get("etat"))
    # PROOF-PROMO-001 (owner 15/12) : le verdict part dans le manifeste, que `pousser_dist` (ordre tray) relit.
    certification["verdict_preuve"] = verdict_preuve_promotion(args.certification, source_sha, herite_de=herite_de)
    exiger_preuve_promotion(certification["verdict_preuve"], push=bool(args.push))
    paquet = _nom_du_paquet(source_sha) or "nokido-agent"
    pypi_servie = _version_pypi_servie(paquet, args.pip_hors_ligne)
    _verifier_negations_pip(source_sha, paquet, pypi_servie)
    # D4 & fraîcheur auxiliaire AVANT toute mutation du dépôt dist.
    changelog_genere = regenerer_et_verifier_changelog(args.version, source_sha, racine=ROOT)
    verifier_fraicheur_auxiliaire(racine=ROOT)

    dist = Path(args.dist_path)
    remotes = {"github": args.github_url}
    if args.with_codeberg:
        remotes["codeberg"] = args.codeberg_url
    else:
        print("[dist] Codeberg NON inclus : etat INDETERMINE (ls-remote y "
              "demande une authentification). --with-codeberg pour l'ajouter.")

    print(f"=== publish v{args.version} (from {args.branch} = {source_sha[:12]}) -> {dist} ===")
    ensure_dist_repo(dist, remotes)
    _placer_sur_main(dist)
    sync_snapshot(source_sha, dist, changelog_source=changelog_genere)
    _actualiser_frontmatter_wiki_dist(dist, source_sha)
    _aligner_bloc_pip(dist, paquet, pypi_servie)
    _adapter_cartouches(dist)
    _delier_documents_non_publies(dist)
    _regenerer_derives_dist(dist)
    mettre_a_jour_sources(dist, args.version, source_sha)
    committed = commit_version(dist, args.version, source_sha)
    tagged = tag_version(dist, args.version)
    # D n'existe qu'APRES le commit : le manifeste est ecrit ENSUITE, avec des
    # valeurs observees (D reel, empreintes reelles), jamais avec des valeurs
    # preparees. Il est un ASSET de release et non un fichier du commit — sinon
    # il devrait contenir le sha du commit qui le contient.
    dist_commit = _sha_du_depot(dist)
    _lot = TMP / "nokido-release" / f"v{args.version}"
    _lot.mkdir(parents=True, exist_ok=True)
    _retirer_manifeste_perime(_lot)
    # Les ARTEFACTS d'abord, le manifeste ENSUITE. Ma premiere version ecrivait
    # le manifeste avant `build_assets` : `artifacts` y aurait toujours ete
    # ABSENT, et le champ aurait impute cette absence a « --with-assets non
    # demande » alors que le lot allait etre construit trois lignes plus bas.
    # Un manifeste se compose de valeurs OBSERVEES : il vient donc APRES D ET
    # APRES les empreintes, jamais avant l'un des deux.
    _lot_demande = "aucun (--with-assets non demande)"
    if args.with_assets:
        _lot_demande = "code" if args.skip_rag_pack else "code + rag_pack"
        build_assets(args.version, dist_commit, _lot, args.skip_rag_pack, depot=dist)
    write_dist_manifest(
        _lot / "dist-manifest.json",
        depot_source=args.source_repo,
        source_sha=source_sha,
        version=args.version,
        dist_commit=dist_commit,
        certification=certification,
        assets_manifest=_lot / "RELEASE_MANIFEST.json",
        lot_demande=_lot_demande,
        # Le profil est LU dans les regles de publication, pas declare par un
        # drapeau : un champ qu'on affirme sans le mesurer ne vaut rien.
        profil=_version_declaree(".git-publish-rules.json",
                                 r'"default_profile"\s*:\s*"([^"]+)"'))
    _controler_lot_final(_lot)
    push_remotes(dist, remotes, args.version, args.push, sans_bot=args.sans_bot)
    _construire_wiki(dist)
    if args.push and args.with_assets:
        if "codeberg" in remotes:
            codeberg_release(args.version, TMP / "nokido-release" / f"v{args.version}",
                             remotes["codeberg"])
        else:
            print("[codeberg-release] IGNORE : Codeberg absent des remotes "
                  "(--with-codeberg non demande)")

    print("\n" + "=" * 64)
    print(f"  done : committed={committed} tagged={tagged} pushed={args.push}")
    print(f"  dist repo : {dist}")
    if not args.push:
        print("  re-run with --push to publish to Codeberg + GitHub")
    # 1/11 : une Release PUBLIEE a la main apres le tag casse le workflow « Release to PyPI » (son job Release trouve
    # le tag pris ; README pip et tests 3 OS sautes). En BROUILLON, le workflow la publie avec wheel + sdist.
    print("  then attach assets to a DRAFT Release (the tag workflow publishes it after PyPI) :")
    print(f"    gh release create v{args.version} {TMP}/nokido-release/"
          f"v{args.version}/* --repo {DIST_REPO_GITHUB} --title v{args.version} --draft")
    print("=" * 64)
    from tools.forge_release_chaine import purger_dossiers_release
    purger_dossiers_release(TMP / "nokido-release", "v", succes=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
