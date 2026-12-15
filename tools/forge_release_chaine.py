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

_RE_CIBLE = re.compile(r"(dist-pousser|release-brouillon|release-pieces|release-notes)@(v\d+\.\d+\.\d+)|(wiki-pousser)")
NOTES_MAX = 20000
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


def _certifications_promotion(sha: str, racine: Path) -> list:
    """Le juge UNIQUE de la promotion (`dist_promotion.certifications` : signature PRV-001 puis `certifie()`), charge
    par chemin de fichier comme dans forge_dist_publish. Point d'injection des NR."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("dist_promotion_push", Path(__file__).with_name("dist_promotion.py"))
    dp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dp)
    return dp.certifications(sha, racine)


def _refus_preuve_du_lot(version: str, tete: str, lot: Path = LOT) -> str:
    """'' si le manifeste du lot certifie CE dist ; sinon le motif du refus (PROOF-PROMO-001, owner 15/12).

    Le verdict est celui que `forge_dist_publish` a rendu a la construction (`certification.verdict_preuve`, juge
    `forge_ci_proof.certifie()`) : il n'est pas recalcule ici, il est RELIE au dist pousse par le commit. Liste
    blanche : manifeste illisible, autre dist ou verdict absent = refus. NR test_publication_sans_preuve_valide_refusee_nr.
    """
    f = Path(lot) / version / "dist-manifest.json"
    try:
        m = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return "manifeste du lot %s ILLISIBLE (%s) : aucune preuve reliee a ce dist" % (version, type(e).__name__)
    commit = str((m.get("dist") or {}).get("commit") or "")
    if not commit or not (commit == tete or (len(commit) >= 7 and tete.startswith(commit))):
        return ("le manifeste porte le dist %s, la tete du clone est %s : preuve d'un autre dist"
                % (commit[:12] or "ABSENT", tete[:12]))
    verdict = (m.get("certification") or {}).get("verdict_preuve") or {}
    if verdict.get("ok") is not True:
        return "preuve non certifiee : %s" % (verdict.get("motif")
                                              or "verdict absent du manifeste (construit avant PROOF-PROMO-001)")
    # FERMETURE_167 lot 1 (15/12) : le booleen transporte ne suffit pas, la preuve est RE-JUGEE ici par le meme juge
    # (signature + certifie) et ses octets doivent etre ceux que la construction a juges (empreintes du manifeste).
    import hashlib
    chemin, sha_preuve = verdict.get("chemin"), str(verdict.get("sha_preuve") or "")
    empreintes = verdict.get("empreintes") or {}
    if not chemin or not sha_preuve or not all(empreintes.get(f) for f in ("ci_proof.json", "ci_proof.jws")):
        return "manifeste sans chemin, sha ou empreintes de la preuve signee : rien a re-verifier (lot a reconstruire)"
    art = Path(chemin)
    for f in ("ci_proof.json", "ci_proof.jws"):
        try:
            if hashlib.sha256((art / f).read_bytes()).hexdigest() != empreintes[f]:
                return "%s modifie depuis la construction du lot : preuve jugee != preuve presente" % f
        except OSError as e:
            return "%s ILLISIBLE (%s) : preuve non re-verifiable" % (f, type(e).__name__)
    try:
        certs = {Path(c).resolve() for c in _certifications_promotion(sha_preuve, art.resolve().parent.parent)}
    except Exception as e:  # noqa: BLE001 -- juge illisible = refus dit, jamais un passage
        return "juge de promotion ILLISIBLE (%s) : refus" % type(e).__name__
    if art.resolve() not in certs:
        return "preuve %s RE-JUGEE au push : non signee ou non certifiee pour %s" % (verdict.get("preuve"),
                                                                                    sha_preuve[:12])
    return ""


def pousser_dist(version: str, lancer=None, jeton: str | None = None, clone: Path = DIST, lot: Path = LOT) -> dict:
    """Pousse main + le tag du clone du dist DEJA construit. Refus dit si le tag manque ou n'est pas sur la tete,
    ou si le manifeste du lot ne certifie pas ce dist (PROOF-PROMO-001)."""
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
    refus = _refus_preuve_du_lot(version, tete, lot)
    if refus:
        return {"ok": False, "error": "PROOF-PROMO-001 : %s : rien pousse" % refus}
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


# Le jeton nokido-agent[bot] ne se fabrique que dans le hub (cle de l'App) : voir _publier_notes_via_hub.


def _publier_notes_via_hub(depot: str, version: str, notes: str) -> dict:
    """Le decideur tourne DANS le hub (forge_ordres_bureau.decider) : l'ecriture bot est appelee en processus, comme
    le handler `github action=bot_*` -- un appel HTTP du hub vers lui-meme depuis un decideur synchrone risquerait
    de bloquer. `bot_release_notes_via_hub` reste la voie des appelants HORS hub."""
    try:
        from nokido_agent.app.forge_github_app import prefixer_notes_release
    except Exception:  # noqa: BLE001 - hors paquet
        from forge_github_app import prefixer_notes_release  # type: ignore[no-redef]
    return prefixer_notes_release(depot, version, notes, role="publieur")


def prefixer_notes(version: str, publier=None, lot: Path = LOT) -> dict:
    """Met la synthese de version EN TETE du corps de la release du tag, corps existant conserve dessous.
    Texte lu a un chemin FIXE (`<lot>/notes/<version>.md`, prepare et scanne avant la demande), jamais un texte
    libre. L'ECRITURE est faite par nokido-agent[bot] (jeton d'installation, `forge_github_app`), jamais par le
    jeton owner ; un echec rend son `motif` (12/12 : ordre-b4bb369ee3bd rendu « illisible » sans cause)."""
    chemin = lot / "notes" / ("%s.md" % version)
    try:
        notes = chemin.read_text(encoding="utf-8").strip()
    except OSError:
        return {"ok": False, "error": "notes absentes : %s" % chemin}
    if not notes or len(notes) > NOTES_MAX:
        return {"ok": False, "error": "notes vides ou > %d caracteres : rien ecrit" % NOTES_MAX}
    try:
        res = (publier or _publier_notes_via_hub)(DEPOT_PUBLIC, version, notes)
    except Exception as exc:  # noqa: BLE001 - l'echec est DIT, jamais remplace par le jeton owner
        return {"ok": False, "error": "notes non ecrites par le bot", "motif": "%s: %s" % (
            type(exc).__name__, str(exc)[:200])}
    res = dict(res if isinstance(res, dict) else {"resultat": res})
    res.setdefault("ok", True)
    res["note"] = "REQUESTED != ACHIEVED : relire le corps de la release"
    return res


EXECUTEURS = {"dist-pousser": pousser_dist, "release-brouillon": creer_brouillon, "release-pieces": ajouter_pieces,
              "wiki-pousser": pousser_wiki, "release-notes": prefixer_notes}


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
