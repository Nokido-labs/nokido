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
import logging
import os
import re
import shutil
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

_RE_CIBLE = re.compile(r"(dist-pousser|dist-taguer|release-brouillon|release-pieces|release-notes)@(v\d+\.\d+\.\d+)"
                       r"|(wiki-pousser)")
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


def _racine_preuves() -> str:
    """Racine des preuves LUE dans le workflow par `forge_ci_reference.racine_preuves_workflow` (jamais inventee, jamais
    lue dans le manifeste public). Point d'injection des NR. Leve ValueError si absente ou ambigue."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("ci_reference_push", Path(__file__).with_name("forge_ci_reference.py"))
    cr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cr)
    return cr.racine_preuves_workflow()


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
    # Fuite 15/12 : le manifeste (piece publique) ne porte plus de chemin local ; le chemin se RECONSTRUIT depuis la
    # racine des preuves du workflow et le nom RELATIF de la preuve. Un nom absolu ou qui remonte est refuse.
    preuve, sha_preuve = str(verdict.get("preuve") or ""), str(verdict.get("sha_preuve") or "")
    empreintes = verdict.get("empreintes") or {}
    if not preuve or not sha_preuve or not all(empreintes.get(f) for f in ("ci_proof.json", "ci_proof.jws")):
        return "manifeste sans preuve, sha ou empreintes de la preuve signee : rien a re-verifier (lot a reconstruire)"
    from pathlib import PurePosixPath, PureWindowsPath
    if (PureWindowsPath(preuve).is_absolute() or PurePosixPath(preuve).is_absolute() or PureWindowsPath(preuve).drive
            or ".." in PureWindowsPath(preuve).parts):
        return "nom de preuve non relatif (%r) : refus, le chemin se reconstruit depuis la racine du workflow" % preuve
    try:
        racine = _racine_preuves()
    except Exception as e:  # noqa: BLE001 -- racine illisible = refus dit, jamais un passage
        return "racine des preuves du workflow ILLISIBLE (%s) : preuve non re-verifiable" % type(e).__name__
    art = Path(racine) / preuve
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


def _release_du_tag(version: str, jeton: str, api) -> dict | None:
    """Release du tag, BROUILLON COMPRIS. Mesure du 15/12 : /releases/tags/<tag> rend 404 pour un brouillon -- la
    liste /releases les porte (le workflow du tag la lit deja ainsi, garde-pack de release.yml)."""
    for page in range(1, 11):
        _, liste = api("GET", "%s/repos/%s/releases?per_page=100&page=%d" % (API, DEPOT_PUBLIC, page), jeton)
        if not liste:
            return None
        for r in liste:
            if r.get("tag_name") == version:
                return r
    return None


def _refus_brouillon(version: str, jeton: str, lot: Path = LOT, api=None) -> str:
    """'' si un BROUILLON du tag porte deja toutes les pieces du lot ; sinon le motif.

    Mesure du 15/12 (v0.23.0) : le tag est parti avant le brouillon ; le push du tag declenche « Release to PyPI »,
    dont la garde exige le pack dans un brouillon -- refus sur GitHub, release inachevee. L'ordre se tient ICI."""
    api = api or _api
    try:
        rel = _release_du_tag(version, jeton, api)
    except Exception as e:  # noqa: BLE001 -- illisible = refus dit, jamais un passage
        return "releases du depot public ILLISIBLES (%s) : brouillon non verifie" % type(e).__name__
    if rel is None:
        return "aucun brouillon %s : release-brouillon@%s AVANT le tag (le tag declenche PyPI)" % (version, version)
    if not rel.get("draft"):
        return "la release %s est deja publiee : le tag se pousse avant sa publication" % version
    presents = {a.get("name") for a in rel.get("assets") or [] if a.get("state", "uploaded") == "uploaded"}
    manquantes = [p.name for p in _pieces(version, lot) if p.name not in presents]
    if manquantes:
        return "brouillon %s incomplet, pieces manquantes : %s" % (version, manquantes[:5])
    return ""


def _bot_publieur():
    """(publier_arbre_signe, creer_ref) de l'App nokido-agent, EN PROCESSUS : le decideur tourne dans le hub (meme
    raison que _publier_notes_via_hub), un `*_via_hub` y serait un appel HTTP du hub vers lui-meme."""
    try:
        from nokido_agent.app.forge_github_app import creer_ref, publier_arbre_signe
    except Exception:  # noqa: BLE001 - hors paquet
        from forge_github_app import creer_ref, publier_arbre_signe  # type: ignore[no-redef]
    return publier_arbre_signe, creer_ref


def _release_par_pr():
    """(politique_release_par_pr, publier_par_pr, _journaliser_release_pr, _refuser_si_release_pendante), EN PROCESSUS
    pour la meme raison que
    _bot_publieur (REL-PR-001..004, matrice CI/CD). Pourquoi pas dans _bot_publieur : ses appelants et ses NR
    attendent un couple (arbre, ref)."""
    try:
        from nokido_agent.app.forge_github_app import (  # noqa: PLC0415
            _journaliser_release_pr, _refuser_si_release_pendante, politique_release_par_pr, publier_par_pr)
    except Exception:  # noqa: BLE001 - hors paquet
        from forge_github_app import (  # type: ignore[no-redef]  # noqa: PLC0415
            _journaliser_release_pr, _refuser_si_release_pendante, politique_release_par_pr, publier_par_pr)
    return politique_release_par_pr, publier_par_pr, _journaliser_release_pr, _refuser_si_release_pendante


def pousser_dist(version: str, lancer=None, jeton: str | None = None, clone: Path = DIST, lot: Path = LOT,
                 api=None) -> dict:
    """Publie `main` du clone du dist DEJA construit, par nokido-agent[bot] (REL-SIGN-001, matrice CI/CD R5.4 bis,
    owner 15/12) : commit cree par l'API de l'App (signe par GitHub, badge Verified). JAMAIS de `git push` jeton
    owner : bot en echec = refus dit, aucun repli. Refus dit aussi si le tag local manque ou n'est pas sur la tete, ou
    si le manifeste du lot ne certifie pas ce dist (PROOF-PROMO-001).

    REL-ORDER-001 (owner 15/12) : le tag PUBLIC n'est plus pose ici. Il declenche la publication (TestPyPI -> PyPI) ;
    il attend que la Suite pure publique soit verte sur le commit publie : operation suivante `dist-taguer@<version>`."""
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
    refus = _refus_brouillon(version, jeton, lot, api)
    if refus:
        return {"ok": False, "error": "ORDRE : %s : rien pousse" % refus}
    _, message = lancer(c + ["log", "-1", "--pretty=%B", tete])
    arbre, ref = _bot_publieur()
    politique, par_pr, journaliser, refuser_si_pendante = _release_par_pr()
    url = "https://github.com/%s.git" % DEPOT_PUBLIC
    try:
        pol = politique()
        # REL-PR-004 : l'etat pendant est RELU (journal) ; une release PENDANTE bloque toute autre publication.
        refuser_si_pendante(DEPOT_PUBLIC, tete, "pr" if pol["actif"] else "direct", None)
        if pol["actif"]:
            # REL-PR-001 : politique active => JAMAIS de publication directe sur main.
            res = par_pr(DEPOT_PUBLIC, "main", clone, tete, message, role="publieur", via_pr=True,
                         controles_requis=pol["controles_requis"], merge_method=pol["merge_method"],
                         github_url=url) or {}
            verdict = res.get("verdict")
            if verdict == "EN_ATTENTE_CONTROLES" and res.get("merged") is False:
                journaliser(None, DEPOT_PUBLIC, tete, {**res, "etat": "PENDANTE", "oid": res.get("oid_final")})
                return {"ok": False, "etat": "PENDANTE", "sha": tete, "pr_number": res.get("pr_number"),
                        "pr_url": res.get("pr_url"),
                        "error": "REL-PR-004 : PR #%s en attente des controles requis : release PENDANTE, ni tag ni "
                                 "publication ; relancer pousser_dist (reprise idempotente)" % res.get("pr_number")}
            if not (verdict == "FUSIONNE" and res.get("merged") is True and res.get("sha_merge")):
                return {"ok": False, "sha": tete, "error": "REL-PR : reponse de publication non prouvee "
                        "(verdict=%r, merged=%r)" % (verdict, res.get("merged"))}
            oid = res["sha_merge"]  # REL-PR-003 : le commit de FUSION sur main
            journaliser(None, DEPOT_PUBLIC, tete, {**res, "etat": "PUBLIE", "oid": oid})
        else:
            res = arbre(DEPOT_PUBLIC, "main", clone, tete, message, role="publieur", github_url=url) or {}
            oid = res.get("oid_final") or res.get("oid")
            if not res.get("verdict") or not oid:
                return {"ok": False, "sha": tete, "error": "REL-SIGN-001 : arbre publie par le bot non identique au "
                        "dist local (%s) : aucun tag pose, aucun repli owner" % str(oid or "?")[:12]}
            # Liste BLANCHE : un verified ABSENT (etat inconnu) n'est pas une preuve -- `is False` le laissait passer.
            if res.get("verified") is not True:
                return {"ok": False, "sha": tete, "oid": oid,
                        "error": "REL-SIGN-001 : commit distant %s non verifie (verification.verified=%r)"
                                 % (str(oid)[:12], res.get("verified"))}
    except Exception as e:  # noqa: BLE001 - echec du bot = refus DIT, jamais un git push owner
        return {"ok": False, "sha": tete, "error": "REL-SIGN-001 : bot publieur nokido-agent en echec, aucun repli "
                "owner : %s: %s" % (type(e).__name__, e)}
    return {"ok": True, "etat": "PUBLIE", "sha": tete, "oid": oid, "lots": res.get("lots"), "signe_par": "nokido-agent[bot]",
            "suite": "attendre la Suite pure publique verte sur %s, puis ordre dist-taguer@%s" % (oid[:12], version),
            "note": "REQUESTED != ACHIEVED : verifier verification.verified du commit distant"}


WORKFLOW_SUITE_PURE = "suite-pure.yml"


def taguer_dist(version: str, jeton: str | None = None, api=None) -> dict:
    """REL-ORDER-001 : pose le tag `version` (qui DECLENCHE TestPyPI -> PyPI) sur la tete de `main` du depot public,
    SEULEMENT si (1) ce commit est bien celui de `version` (message du snapshot) et (2) le DERNIER run de
    `suite-pure.yml` sur ce SHA EXACT est `completed` + `success`. Tout est LU par l'API, rien n'est suppose ; absent,
    en cours, rouge ou annule = refus DIT, aucun tag. Tag LEGER pose par nokido-agent[bot] (REL-SIGN-001)."""
    api = api or _api
    jeton = _jeton() if jeton is None else jeton
    if not jeton:
        return {"ok": False, "error": "jeton GitHub introuvable (coffre) : aucun tag"}
    _, tete = api("GET", "%s/repos/%s/git/ref/heads/main" % (API, DEPOT_PUBLIC), jeton)
    oid = ((tete or {}).get("object") or {}).get("sha") or ""
    if not oid:
        return {"ok": False, "error": "REL-ORDER-001 : tete de main du depot public illisible : aucun tag"}
    _, commit = api("GET", "%s/repos/%s/commits/%s" % (API, DEPOT_PUBLIC, oid), jeton)
    message = str(((commit or {}).get("commit") or {}).get("message") or "")
    if not re.match(r"%s\b" % re.escape(version), message):
        return {"ok": False, "sha": oid, "error": "REL-ORDER-001 : main (%s) n'est pas le snapshot %s (%r) : aucun tag"
                % (oid[:12], version, message[:60])}
    _, runs = api("GET", "%s/repos/%s/actions/workflows/%s/runs?head_sha=%s&per_page=20"
                  % (API, DEPOT_PUBLIC, WORKFLOW_SUITE_PURE, oid), jeton)
    liste = [r for r in ((runs or {}).get("workflow_runs") or []) if r.get("head_sha") == oid]
    if not liste:
        return {"ok": False, "sha": oid, "error": "REL-ORDER-001 : aucun run Suite pure sur %s : aucun tag" % oid[:12]}
    dernier = liste[0]  # l'API rend les runs du plus recent au plus ancien : le DERNIER fait foi
    if dernier.get("status") != "completed" or dernier.get("conclusion") != "success":
        return {"ok": False, "sha": oid, "run": dernier.get("html_url"),
                "error": "REL-ORDER-001 : Suite pure %s/%s sur %s : aucun tag"
                % (dernier.get("status"), dernier.get("conclusion"), oid[:12])}
    _, ref = _bot_publieur()
    try:
        ref(DEPOT_PUBLIC, "refs/tags/%s" % version, oid, role="publieur")
    except Exception as e:  # noqa: BLE001 - echec du bot = refus DIT, aucun repli owner
        return {"ok": False, "sha": oid, "error": "REL-SIGN-001 : bot publieur en echec, aucun tag, aucun repli "
                "owner : %s: %s" % (type(e).__name__, e)}
    return {"ok": True, "sha": oid, "tag": version, "suite_pure": dernier.get("html_url"),
            "signe_par": "nokido-agent[bot]", "note": "REQUESTED != ACHIEVED : suivre release.yml du tag"}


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
            code = getattr(exc, "code", None)
            echecs.append("%s (%s%s)" % (p.name, type(exc).__name__, " %s" % code if code else ""))
    rendu = {"ok": not echecs, "partis": len(partis), "sautes": len(sautes), "echecs": echecs}
    if echecs:   # 22/12 (ordre-cd6311c2ab2d) : le journal des ordres garde `error`, pas `echecs` : « ok: false » muet
        rendu["error"] = "%d piece(s) non envoyee(s), relancer le meme ordre : %s" % (len(echecs), ", ".join(echecs)[:300])
    return rendu


def creer_brouillon(version: str, jeton: str | None = None, api=None, lot: Path = LOT) -> dict:
    """Release en BROUILLON avec les pieces, AVANT de pousser le tag : le workflow du tag la complete et la publie
    (11/11 : creee apres, elle est restee orpheline a cote d'une release publiee a 3 pieces)."""
    api = api or _api
    jeton = _jeton() if jeton is None else jeton
    pieces = _pieces(version, lot)
    if not jeton or not pieces:
        return {"ok": False, "error": "jeton introuvable" if not jeton else "aucune piece dans %s" % (lot / version)}
    # 15/12 : un brouillon du tag deja la (televersement precedent incomplet) est REPRIS, jamais double.
    try:
        existante = _release_du_tag(version, jeton, api)
    except urllib.error.HTTPError as e:
        return {"ok": False, "http": e.code, "error": "releases du depot public illisibles"}
    if existante is not None and not existante.get("draft"):
        return {"ok": False, "error": "la release %s est deja publiee : pas de brouillon" % version}
    if existante is not None:
        return dict(_televerser(existante, pieces, jeton, api), release=existante.get("id"), brouillon=True,
                    repris=True)
    try:
        _, release = api("POST", "%s/repos/%s/releases" % (API, DEPOT_PUBLIC), jeton,
                         corps={"tag_name": version, "name": version, "draft": True})
    except urllib.error.HTTPError as e:
        return {"ok": False, "http": e.code, "error": "creation du brouillon refusee"}
    return dict(_televerser(release, pieces, jeton, api), release=release.get("id"), brouillon=True)


def ajouter_pieces(version: str, jeton: str | None = None, api=None, lot: Path = LOT) -> dict:
    """Ajoute a la release du tag (publiee OU brouillon, 15/12) les pieces qui lui manquent."""
    api = api or _api
    jeton = _jeton() if jeton is None else jeton
    pieces = _pieces(version, lot)
    if not jeton or not pieces:
        return {"ok": False, "error": "jeton introuvable" if not jeton else "aucune piece dans %s" % (lot / version)}
    try:
        release = _release_du_tag(version, jeton, api)
    except urllib.error.HTTPError as e:
        return {"ok": False, "http": e.code, "error": "release du tag %s illisible" % version}
    if release is None:
        return {"ok": False, "error": "release du tag %s introuvable" % version}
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


EXECUTEURS = {"dist-pousser": pousser_dist, "dist-taguer": taguer_dist, "release-brouillon": creer_brouillon,
              "release-pieces": ajouter_pieces, "wiki-pousser": pousser_wiki, "release-notes": prefixer_notes}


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


def purger_dossiers_release(
    racine: Path,
    prefixe: str,
    succes: bool,
    garder: int = 2,
    logger: logging.Logger | None = None,
) -> list[Path]:
    """Purge les sous-dossiers de release au-dela des `garder` (N=2) plus recents.

    - Succes seulement : en cas d'echec (`succes=False`), ne supprime rien (conserve pour diagnostic).
    - Interrupteur `LAFORGE_RELEASE_PURGE=actif` lu a chaque appel.
    - OBSERVATION par defaut : journalise « serait supprime » sans rien supprimer.
    """
    if not succes:
        return []
    racine_path = Path(racine)
    if not racine_path.exists():
        return []
    dossiers = sorted(
        (d for d in racine_path.iterdir() if d.is_dir() and d.name.startswith(prefixe)),
        key=lambda d: d.stat().st_mtime,
        reverse=True,
    )
    candidats = dossiers[max(0, garder):]
    if not candidats:
        return []
    log = logger or logging.getLogger(__name__)
    actif = (os.environ.get("LAFORGE_RELEASE_PURGE") or "").strip().lower() == "actif"
    if not actif:
        for d in candidats:
            log.info("serait supprime: %s", d)
        return []
    supprimes: list[Path] = []
    for d in candidats:
        shutil.rmtree(d, ignore_errors=True)
        if not d.exists():
            supprimes.append(d)
    return supprimes


# Champs d'en-tete PAX porteurs de l'horloge ou de l'identite du runner : ils survivraient a m.mtime/m.uid.
_PAX_VOLATILS = ("mtime", "atime", "ctime", "uid", "gid", "uname", "gname")


def normaliser_sdist(chemin, sde: int) -> str:
    """Reecrit un sdist .tar.gz aux octets DETERMINISTES (L4R-REPRO-001) et rend son sha256.

    Mesure SLSA du 21/12 (runs 50817277997 / 50817318920, meme SHA) : contenu identique, octets differents. setuptools
    ne lit pas SOURCE_DATE_EPOCH pour le sdist : chaque entree tar garde le mtime du checkout, l'en-tete gzip l'heure
    du build. Ici : entrees triees par nom, mtime = `sde`, proprietaires effaces, en-tete gzip date de `sde` et sans
    nom de fichier. Le CONTENU n'est jamais touche (NR tests/nr/test_sdist_reproductible_nr.py).
    """
    import gzip
    import hashlib
    import io
    import tarfile

    p = Path(chemin)
    sde = int(sde)
    with tarfile.open(p, "r:gz") as src:
        membres = [(m, src.extractfile(m).read() if m.isfile() else None) for m in src.getmembers()]
    tampon = io.BytesIO()
    with tarfile.open(fileobj=tampon, mode="w", format=tarfile.PAX_FORMAT) as dst:
        for m, data in sorted(membres, key=lambda x: x[0].name):
            m.mtime = sde
            m.uid = m.gid = 0
            m.uname = m.gname = ""
            m.pax_headers = {k: v for k, v in m.pax_headers.items() if k not in _PAX_VOLATILS}
            dst.addfile(m, io.BytesIO(data) if data is not None else None)
    gz = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=gz, mtime=sde, compresslevel=9) as g:
        g.write(tampon.getvalue())
    p.write_bytes(gz.getvalue())
    return hashlib.sha256(gz.getvalue()).hexdigest()
