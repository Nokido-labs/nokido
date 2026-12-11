"""forge_release_chaine.py -- les ECRITURES de la chaine de release, executees APRES le Oui de l'owner au tray.

Decision owner 11/11 (choix multiple) : « chaine de release seule », chaque ecriture validee au tray. Avant :
`gh` en ecriture et tout push public etaient un geste de l'owner, donc cinq commandes a coller pour publier 0.21.0
(push du dist, release, pieces, wiki), et une release publiee a 3 pieces parce que le brouillon est arrive apres le
workflow du tag.

Pourquoi un module et pas une extension de l'existant : `forge_ci_check.decideur_ci` ne sait que declencher un
workflow ; `forge_dist_publish --push` reconstruit tout le dist (pack compris) avant de pousser ;
`forge_push_sovereign` garde le depot PRIVE (son garde des NR refuse le clone du dist). Aucun ne pousse un dist
DEJA construit et certifie.

Ce que ce module ne fait JAMAIS : supprimer (release, tag, branche), forcer un push, viser un autre depot que le
dist public, accepter un texte libre. SourceForge n'y est pas : sa cle SSH vit dans le profil de l'owner, illisible
pour le compte du hub -- il reste une commande deposee au tray.
"""
from __future__ import annotations

__FORGE_COLOR__ = "infra/deploy"

import base64
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

DEPOT_PUBLIC = "Nokido-labs/nokido"
DIST = Path("C:/tmp/nokido-dist")
LOT = Path("C:/tmp/nokido-release")
WIKI = Path("C:/tmp/nokido-wiki-build")
API = "https://api.github.com"
TELEVERSEMENT = "https://uploads.github.com"

_RE_CIBLE = re.compile(r"(dist-pousser|release-brouillon|release-pieces)@(v\d+\.\d+\.\d+)|(wiki-pousser)")
REFUS_OWNER = "ecriture de release refusee par l'owner"


def analyser_cible(cible) -> tuple | None:
    """(operation, version) si la cible est dans la liste FERMEE, sinon None. `fullmatch` : rien avant, rien apres."""
    m = _RE_CIBLE.fullmatch(str(cible or ""))
    if not m:
        return None
    return (m.group(1), m.group(2)) if m.group(1) else (m.group(3), "")


def _jeton() -> str:
    try:
        from nokido_agent.tools.forge_ci_check import _creds
    except Exception:  # noqa: BLE001 - hors paquet (script lance par chemin)
        from forge_ci_check import _creds  # type: ignore[no-redef]
    return str(_creds() or "")


def _lancer_git(argv, env=None) -> tuple:
    r = subprocess.run(["git", "-c", "safe.directory=*", *argv], capture_output=True, text=True, errors="replace",
                       env={**os.environ, **(env or {})}, timeout=600)
    return r.returncode, (r.stdout + r.stderr).strip()


def _env_jeton(jeton: str) -> dict:
    """Le jeton voyage par l'ENVIRONNEMENT du sous-processus (en-tete HTTP de git), jamais en argument : une ligne
    de commande se lit dans la liste des processus et dans les journaux."""
    b64 = base64.b64encode(("x-access-token:%s" % jeton).encode("utf-8")).decode("ascii")
    return {"GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "http.extraheader",
            "GIT_CONFIG_VALUE_0": "AUTHORIZATION: basic %s" % b64,
            "GIT_CONFIG_KEY_1": "credential.helper", "GIT_CONFIG_VALUE_1": "", "GIT_TERMINAL_PROMPT": "0"}


def pousser_dist(version: str, lancer=None, jeton: str | None = None, clone: Path = DIST) -> dict:
    """Pousse main + le tag du clone du dist DEJA construit. Refus dit si le tag manque ou n'est pas sur la tete."""
    lancer = lancer or _lancer_git
    jeton = _jeton() if jeton is None else jeton
    if not jeton:
        return {"ok": False, "error": "jeton GitHub introuvable (coffre) : rien pousse"}
    c = ["-C", str(clone)]
    rc_tag, _ = lancer(c + ["rev-parse", "-q", "--verify", "refs/tags/%s" % version])
    if rc_tag != 0:
        return {"ok": False, "error": "tag %s absent du clone du dist : rien pousse" % version}
    _, sha_tag = lancer(c + ["rev-parse", "%s^{commit}" % version])
    _, tete = lancer(c + ["rev-parse", "HEAD"])
    if not sha_tag or sha_tag != tete:
        return {"ok": False, "error": "le tag %s n'est pas sur la tete du clone (%s != %s) : rien pousse"
                                      % (version, sha_tag[:12], tete[:12])}
    rc, sortie = lancer(c + ["push", "https://github.com/%s.git" % DEPOT_PUBLIC, "HEAD:main",
                             "refs/tags/%s" % version], env=_env_jeton(jeton))
    return {"ok": rc == 0, "rc": rc, "sha": tete, "sortie": sortie[-400:],
            "note": "REQUESTED != ACHIEVED : verifier le distant par ls-remote"}


def pousser_wiki(version: str = "", lancer=None, jeton: str | None = None, clone: Path = WIKI) -> dict:
    """Pousse le wiki genere (HEAD -> master), sans force : un rejet « fetch first » se LIT, il ne s'ecrase pas."""
    lancer = lancer or _lancer_git
    jeton = _jeton() if jeton is None else jeton
    if not jeton:
        return {"ok": False, "error": "jeton GitHub introuvable (coffre) : rien pousse"}
    rc, sortie = lancer(["-C", str(clone), "push", "https://github.com/%s.wiki.git" % DEPOT_PUBLIC, "HEAD:master"],
                        env=_env_jeton(jeton))
    return {"ok": rc == 0, "rc": rc, "sortie": sortie[-400:]}


def _api(methode: str, url: str, jeton: str, corps=None, type_contenu: str = "application/json",
         taille: int | None = None, delai: float = 60.0):
    en_tetes = {"Authorization": "Bearer %s" % jeton, "Accept": "application/vnd.github+json",
                "User-Agent": "nokido-release", "Content-Type": type_contenu}
    if taille is not None:
        en_tetes["Content-Length"] = str(taille)
    donnees = json.dumps(corps).encode("utf-8") if isinstance(corps, dict) else corps
    req = urllib.request.Request(url, data=donnees, headers=en_tetes, method=methode)
    with urllib.request.urlopen(req, timeout=delai) as r:
        brut = r.read()
        return r.status, (json.loads(brut.decode("utf-8")) if brut else {})


def _pieces(version: str, lot: Path = LOT) -> list:
    dossier = lot / version
    return sorted(p for p in dossier.iterdir() if p.is_file()) if dossier.is_dir() else []


def _televerser(release: dict, pieces: list, jeton: str, api=None) -> dict:
    """Ajoute les pieces ABSENTES de la release (jamais d'ecrasement). Rend ce qui est parti, saute, en echec."""
    api = api or _api
    presents = {a.get("name") for a in release.get("assets") or []}
    partis, sautes, echecs = [], [], []
    for p in pieces:
        if p.name in presents:
            sautes.append(p.name)
            continue
        url = "%s/repos/%s/releases/%s/assets?name=%s" % (
            TELEVERSEMENT, DEPOT_PUBLIC, release["id"], urllib.request.quote(p.name))
        try:
            with open(p, "rb") as f:
                api("POST", url, jeton, corps=f, type_contenu="application/octet-stream",
                    taille=p.stat().st_size, delai=1800.0)
            partis.append(p.name)
        except Exception as exc:  # noqa: BLE001 - une piece en echec est NOMMEE, les autres continuent
            echecs.append("%s (%s)" % (p.name, type(exc).__name__))
    return {"ok": not echecs, "partis": len(partis), "sautes": len(sautes), "echecs": echecs}


def creer_brouillon(version: str, jeton: str | None = None, api=None, lot: Path = LOT) -> dict:
    """Release en BROUILLON avec les pieces, AVANT de pousser le tag : le workflow du tag la complete et la publie
    (11/11 : creee apres, elle est restee orpheline a cote d'une release publiee a 3 pieces)."""
    api = api or _api
    jeton = _jeton() if jeton is None else jeton
    pieces = _pieces(version, lot)
    if not jeton or not pieces:
        return {"ok": False, "error": "jeton introuvable" if not jeton else "aucune piece dans %s" % (lot / version)}
    try:
        _, release = api("POST", "%s/repos/%s/releases" % (API, DEPOT_PUBLIC), jeton,
                         corps={"tag_name": version, "name": version, "draft": True})
    except urllib.error.HTTPError as e:
        return {"ok": False, "http": e.code, "error": "creation du brouillon refusee"}
    return dict(_televerser(release, pieces, jeton, api), release=release.get("id"), brouillon=True)


def ajouter_pieces(version: str, jeton: str | None = None, api=None, lot: Path = LOT) -> dict:
    """Ajoute a la release PUBLIEE du tag les pieces qui lui manquent."""
    api = api or _api
    jeton = _jeton() if jeton is None else jeton
    pieces = _pieces(version, lot)
    if not jeton or not pieces:
        return {"ok": False, "error": "jeton introuvable" if not jeton else "aucune piece dans %s" % (lot / version)}
    try:
        _, release = api("GET", "%s/repos/%s/releases/tags/%s" % (API, DEPOT_PUBLIC, version), jeton)
    except urllib.error.HTTPError as e:
        return {"ok": False, "http": e.code, "error": "release du tag %s introuvable" % version}
    return dict(_televerser(release, pieces, jeton, api), release=release.get("id"))


EXECUTEURS = {"dist-pousser": pousser_dist, "release-brouillon": creer_brouillon, "release-pieces": ajouter_pieces,
              "wiki-pousser": pousser_wiki}


def decideur_release(cible: str, oui: bool, executeurs: dict | None = None) -> dict | str:
    """Decision owner au tray (action `release-chaine-execution`). La cible est RE-VALIDEE ici : le decideur ne
    fait pas confiance au depot."""
    if not oui:
        return REFUS_OWNER
    analyse = analyser_cible(cible)
    if analyse is None:
        return {"ok": False, "error": "cible hors liste fermee : rien execute"}
    operation, version = analyse
    try:
        resultat = (executeurs or EXECUTEURS)[operation](version)
    except Exception as exc:  # noqa: BLE001 - l'echec est DIT a l'owner, jamais avale
        return {"ok": False, "operation": operation, "error": "%s: %s" % (type(exc).__name__, str(exc)[:200])}
    return dict(resultat if isinstance(resultat, dict) else {"resultat": resultat}, operation=operation,
                version=version)
