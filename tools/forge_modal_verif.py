#!/usr/bin/env python3
"""tools/forge_modal_verif.py — verifie RED/GREEN (pytest) sur Modal, HORS du PC.

POURQUOI L'EXISTANT NE SUFFIT PAS
---------------------------------
`tools/forge_swebench_modal.py` ne fournit que le CONTENEUR (image debian_slim + git, cpu=2,
conteneur ephemere) qui sert a resoudre des instances SWE-bench : il ne PREPARE rien (aucun
filtrage de sujets prives ni de secrets avant l'envoi) et ne JUGE rien (aucun verdict RED/GREEN).
`tools/forge_modal_auth_bootstrap.py` ne fait que l'authentification (coffre DPAPI -> CLI) et
`tools/forge_modal_diag.py` ne lit que l'etat. Les deux pieces manquantes sont ici :

  1. cote hub, `preparer(base_sha, livre_sha, tests)` construit un bundle git des SEULS commits
     base..livre et REFUSE (motif nomme, rien n'est envoye) si le diff touche un chemin ou un mot
     de `config/sujets_prives.txt` -- lu par le lecteur EXISTANT `forge_git_egress.sujets_prives` --
     ou un fichier de secrets (.env, *.key, coffre) ;
  2. cote Modal, `verifier(bundle, base_sha, livre_sha, tests)` rejoue pytest sur la base puis sur
     le livre et rend un verdict RED/GREEN, persiste dans un `modal.Dict` nomme (cle = livre_sha).

DECISION OWNER 16/11 : les verifications pytest qui font enfler la RAM du PC sont deportees sur
Modal. AUCUN appel Modal REEL n'est fait par ce chantier (plafond de depense non confirme) :
`--dry-run` prepare et affiche le manifeste, `--envoyer` est le SEUL chemin qui appelle Modal.

CE QUE LE BUNDLE PORTE, ET POURQUOI PAS LES SHA D'ORIGINE
---------------------------------------------------------
Un bundle git AUTO-PORTANT (aucun prerequis) qui contiendrait `base_sha` devrait porter tout son
passe : le bundle ferait la taille de l'historique complet. La chaine base..livre est donc rejouee
dans un depot temporaire, ancree sur une racine synthetique dont l'ARBRE est exactement celui de
`base_sha` : les arbres sont IDENTIQUES, les sha de commit different (les commits rejoues n'ont pas
les memes parents). Le resultat porte `arbre_base` / `arbre_livre` lus DANS le conteneur ; le hub les
compare a `git rev-parse <sha>^{tree}` pour prouver que le verdict porte sur le bon contenu.

GARDE-FOUS
----------
Chemins de tests seulement (`tests/nr/*.py`), jamais une commande libre ; un TIMEOUT ou une
interruption n'est JAMAIS PASS ; un echec de base par KeyError/ImportError/AttributeError n'est pas
un RED valide (RED_INVALIDE). Dependances du conteneur volontairement minimales (pytest,
pytest-timeout) : une dependance absente se voit en ERROR, jamais en PASS.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

__FORGE_COLOR__ = "digestif/verification-red-green : rejoue pytest sur Modal (RED base / GREEN livre)"

ROOT = Path(__file__).resolve().parent.parent
NOM_APP = "laforge-modal-verif"
NOM_DICT = "nokido-modal-verif-red-green"
PYTHON_IMAGE = "3.12"

DELAI_GIT_S = 120
DELAI_PYTEST_S = 600          # par etape (base, livre)
DELAI_TEST_S = 300            # par test, via pytest-timeout
DELAI_TOTAL_S = 1800

RE_SHA = re.compile(r"^[0-9a-f]{7,40}$")
RE_TEST = re.compile(r"^tests/nr/[A-Za-z0-9_./-]+\.py$")
RE_NOEUD = re.compile(r"^[A-Za-z0-9_\[\].-]+$")

# Fichiers de secrets : jamais dans un bundle qui part au cloud.
FICHIERS_SECRETS = (
    ".env", ".env.*", "*.env", "Nokido.env",
    "*.key", "*.pem", "*.p12", "*.pfx", "*.jks", "*.keystore",
    "id_rsa*", "id_ed25519*", "id_ecdsa*", "*.ppk",
    "*.secret", ".secrets.baseline", "secrets.*",
    "coffre/**", "**/coffre/**", "vault/**", "**/vault/**",
)

# Verdict : PASS | FAIL | ERROR | TIMEOUT | UNKNOWN. RED_INVALIDE est un MOTIF de FAIL, pas un
# verdict de plus (le trajet de l'executeur ne connait que ces cinq etats).
VERDICTS = ("PASS", "FAIL", "ERROR", "TIMEOUT", "UNKNOWN")


class RefusVerification(RuntimeError):
    """Refus AVANT envoi : le motif est nomme, rien n'a quitte la machine."""

    def __init__(self, motif: str):
        super().__init__(motif)
        self.motif = motif


# ────────────────────────────────────────────────────────── SDK Modal (facultatif au chargement)
try:
    import modal
except Exception:  # noqa: BLE001 - SDK absent : preparer et --dry-run restent utilisables
    modal = None                                                        # type: ignore[assignment]

_EGRESS = None


def _egress():
    """Le module EXISTANT qui porte la liste des sujets prives (une seule verite, pas de copie)."""
    global _EGRESS
    if _EGRESS is not None:
        return _EGRESS
    try:
        from nokido_agent.app import forge_git_egress as eg
    except Exception:  # noqa: BLE001 - checkout sans namespace installe
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        try:
            from nokido_agent.app import forge_git_egress as eg
        except Exception:  # noqa: BLE001 - dernier recours : le module plat d'app/
            sys.path.insert(0, str(ROOT / "app"))
            import forge_git_egress as eg                                # type: ignore[no-redef]
    _EGRESS = eg
    return eg


def _sujets(chemin=None) -> dict:
    """Liste privee lue par `forge_git_egress.sujets_prives` (jamais recopiee ici)."""
    return _egress().sujets_prives(chemin)


# ────────────────────────────────────────────────────────── validation des entrees


def valider_tests(tests) -> list[str]:
    """Chemins `tests/nr/*.py` NUS (ou node id). Ni option, ni metacaractere, ni sortie d'arbre."""
    if not tests:
        raise RefusVerification("aucun test fourni : une verification sans test ne prouve rien")
    vus: list[str] = []
    for brut in tests:
        s = str(brut).strip()
        if not s:
            continue
        if s.startswith("-"):
            raise RefusVerification("commande libre refusee (option) : %r" % s)
        if any(c in s for c in (";", "|", "&", "`", "$", ">", "<", "\n", "\r", "\0", '"', "'")):
            raise RefusVerification("commande libre refusee (metacaractere) : %r" % s)
        chemin, _, noeud = s.replace("\\", "/").partition("::")
        if noeud and not RE_NOEUD.match(noeud):
            raise RefusVerification("node id refuse : %r" % s)
        if chemin.startswith("/") or ":" in chemin or ".." in chemin.split("/"):
            raise RefusVerification("chemin hors arbre refuse : %r" % s)
        if not chemin.startswith("tests/nr/"):
            raise RefusVerification("test hors tests/nr refuse : %r" % s)
        if not RE_TEST.match(chemin):
            raise RefusVerification("test refuse (forme) : %r" % s)
        vus.append(s)
    if not vus:
        raise RefusVerification("aucun test valide apres filtrage")
    return vus


def _valider_sha(nom: str, sha) -> str:
    valeur = str(sha or "").strip().lower()
    if not RE_SHA.match(valeur):
        raise RefusVerification("%s n'est pas un sha git (7 a 40 hexa) : %r" % (nom, sha))
    return valeur


def _fichier_secret(chemin_posix: str) -> str | None:
    """Motif de `FICHIERS_SECRETS` qui designe ce chemin (nom de base ou chemin complet), ou None."""
    from fnmatch import fnmatch
    base = chemin_posix.rsplit("/", 1)[-1]
    for motif in FICHIERS_SECRETS:
        if fnmatch(chemin_posix, motif) or fnmatch(base, motif):
            return motif
    return None


def _chemin_prive(chemin_posix: str, motifs) -> str | None:
    """Motif de `sujets_prives["chemins"]` qui bloque ce chemin, ou None (meme semantique que l'egress)."""
    if not motifs:
        return None
    bloque = getattr(_egress(), "_path_blocked", None)
    if callable(bloque):
        return bloque(chemin_posix, list(motifs))
    from fnmatch import fnmatch
    return next((m for m in motifs if fnmatch(chemin_posix, m)), None)


# ────────────────────────────────────────────────────────── git (subprocess borne)


def _lancer(cmd, cwd, delai, env=None) -> dict:
    """{rc, sortie, timeout}. Un depassement est DIT, jamais silencieux."""
    try:
        r = subprocess.run([str(c) for c in cmd], cwd=str(cwd), env=env, shell=False,
                           capture_output=True, text=True, errors="replace", timeout=delai)
        sortie = (r.stdout or "") + (("\n" + r.stderr) if r.stderr else "")
        return {"rc": r.returncode, "sortie": sortie, "timeout": False}
    except subprocess.TimeoutExpired:
        return {"rc": 124, "sortie": "DELAI depasse (%ss) : %s" % (delai, " ".join(str(c) for c in cmd[:4])),
                "timeout": True}
    except FileNotFoundError as e:
        return {"rc": 127, "sortie": "introuvable : %s" % e, "timeout": False, "erreur": True}


def _git(depot, args, delai: int = DELAI_GIT_S) -> dict:
    """git borne, sans shell, avec `-c safe.directory=*` (arbre partage, comptes differents)."""
    return _lancer(["git", "-c", "safe.directory=*", "-c", "core.quotepath=false",
                    "-C", str(depot), *args], depot, delai)


def _txt(r: dict) -> str:
    return (r.get("sortie") or "").strip()


def _git_ou_refus(depot, args, delai: int = DELAI_GIT_S, quoi: str = "git") -> dict:
    r = _git(depot, args, delai)
    if r.get("timeout"):
        raise RefusVerification("%s a depasse %ss : rien n'est envoye" % (quoi, delai))
    if r.get("rc") != 0:
        raise RefusVerification("%s a echoue (rc=%s) : %s" % (quoi, r.get("rc"), _txt(r)[-300:]))
    return r


# ────────────────────────────────────────────────────────── cote hub : preparer


def _controler_sujets(depot, base_sha, livre_sha, fichiers, sp: dict) -> None:
    """Refuse si le diff touche un chemin/mot prive ou un fichier de secrets. Motif NOMME, sans recopier
    la valeur privee (meme convention que `_declencheur_sujet_prive` de l'executeur)."""
    chemins = list(sp.get("chemins") or [])
    for i, f in enumerate(fichiers, 1):
        if _chemin_prive(f, chemins):
            raise RefusVerification("sujet prive : chemin #%d de sujets_prives dans le diff "
                                    "(rien n'est envoye)" % i)
        motif = _fichier_secret(f)
        if motif:
            raise RefusVerification("fichier de secrets dans le diff : %s (motif %s) -- rien n'est envoye"
                                    % (f, motif))
    mots = [re.compile(m, re.IGNORECASE) for m in (sp.get("mots") or [])]
    if not mots:
        return
    diff = _txt(_git_ou_refus(depot, ["diff", "--unified=0", "--no-color", "--no-renames",
                                      base_sha, livre_sha], quoi="git diff"))
    for ligne in diff.splitlines():
        if not ligne.startswith("+") or ligne.startswith("+++"):
            continue
        contenu = ligne[1:]
        for i, m in enumerate(mots, 1):
            if m.search(contenu):
                raise RefusVerification("sujet prive : mot #%d de sujets_prives dans une ligne ajoutee "
                                        "(rien n'est envoye)" % i)


def _construire_bundle(depot, base_sha: str, revs: list[str], arbre_base: str, sortie: Path) -> str:
    """Rejoue base..livre dans un depot temporaire (alternates, rien n'est copie ni ecrit dans le
    depot de l'owner), puis ecrit un bundle AUTO-PORTANT a `sortie`. Rend l'arbre du livre."""
    tmp = Path(tempfile.mkdtemp(prefix="verif_git_"))
    try:
        t = tmp / "verif.git"
        _git_ou_refus(tmp, ["clone", "--bare", "--shared", "-q", str(depot), str(t)],
                      quoi="clone temporaire")
        _git_ou_refus(t, ["config", "user.name", "nokido-verif"], quoi="config")
        _git_ou_refus(t, ["config", "user.email", "verif@nokido.local"], quoi="config")
        c0 = _txt(_git_ou_refus(t, ["commit-tree", arbre_base, "-m",
                                    "nokido-verif base %s arbre %s" % (base_sha, arbre_base)],
                                quoi="racine synthetique"))
        if not c0:
            raise RefusVerification("racine synthetique impossible : rien n'est envoye")
        precedent, arbre_livre = c0, arbre_base
        for sha in revs:
            arbre = _txt(_git_ou_refus(t, ["rev-parse", "%s^{tree}" % sha], quoi="arbre"))
            if not arbre:
                raise RefusVerification("arbre illisible pour %s : rien n'est envoye" % sha[:12])
            message = _txt(_git_ou_refus(t, ["log", "-1", "--format=%s", sha], quoi="log")) or "(sans message)"
            c = _txt(_git_ou_refus(t, ["commit-tree", arbre, "-p", precedent, "-m",
                                       "nokido-verif %s : %s" % (sha, message[:200])], quoi="rejeu"))
            if not c:
                raise RefusVerification("rejeu impossible au commit %s : rien n'est envoye" % sha[:12])
            precedent, arbre_livre = c, arbre
        _git_ou_refus(t, ["update-ref", "refs/heads/nokido-base", c0], quoi="ref base")
        _git_ou_refus(t, ["update-ref", "refs/heads/nokido-livre", precedent], quoi="ref livre")
        _git_ou_refus(t, ["bundle", "create", str(sortie), "refs/heads/nokido-base",
                          "refs/heads/nokido-livre"], quoi="bundle")
        # Preuve d'auto-portance : `bundle verify` dans un depot VIDE refuserait tout prerequis manquant.
        vide = tmp / "vide"
        vide.mkdir()
        _git_ou_refus(vide, ["init", "-q", "--bare"], quoi="depot vide")
        verif = _git(vide, ["bundle", "verify", str(sortie)])
        if verif.get("rc") != 0:
            raise RefusVerification("bundle non auto-portant (prerequis manquant) : %s"
                                    % _txt(verif)[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return arbre_livre


def preparer_avec_manifeste(base_sha, livre_sha, tests, *, depot=None, sujets=None) -> tuple[bytes, dict]:
    """(bundle, manifeste). Toute condition non remplie REFUSE par `RefusVerification`, sans envoi."""
    tests = valider_tests(tests)
    base_sha = _valider_sha("base_sha", base_sha)
    livre_sha = _valider_sha("livre_sha", livre_sha)
    d = Path(depot).resolve() if depot else ROOT
    if not (d / ".git").exists():
        raise RefusVerification("pas un depot git lisible : %s" % d)

    ancetre = _git(d, ["merge-base", "--is-ancestor", base_sha, livre_sha])
    if ancetre.get("rc") != 0:
        raise RefusVerification("base %s n'est pas un ancetre de livre %s : rien n'est envoye"
                                % (base_sha, livre_sha))
    revs = _txt(_git_ou_refus(d, ["rev-list", "--reverse", "%s..%s" % (base_sha, livre_sha)],
                              quoi="rev-list")).split()
    if not revs:
        raise RefusVerification("aucun commit entre %s et %s : rien a verifier" % (base_sha, livre_sha))

    fichiers = [l for l in _txt(_git_ou_refus(
        d, ["diff", "--name-only", "--no-renames", base_sha, livre_sha], quoi="diff")).splitlines() if l.strip()]

    sp = dict(sujets) if sujets is not None else _sujets()
    if sp.get("erreurs") or not (sp.get("chemins") or sp.get("mots")):
        raise RefusVerification("liste privee absente, vide ou invalide (config/sujets_prives.txt) : "
                                "sans elle rien ne garantit que le sujet ne part pas -- rien n'est envoye")
    _controler_sujets(d, base_sha, livre_sha, fichiers, sp)

    arbre_base = _txt(_git_ou_refus(d, ["rev-parse", "%s^{tree}" % base_sha], quoi="arbre base"))
    if not arbre_base:
        raise RefusVerification("arbre de la base illisible : rien n'est envoye")

    tmp = Path(tempfile.mkdtemp(prefix="verif_bundle_"))
    try:
        fichier = tmp / "verif.bundle"
        arbre_livre = _construire_bundle(d, base_sha, revs, arbre_base, fichier)
        data = fichier.read_bytes()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if not data:
        raise RefusVerification("bundle vide : rien n'est envoye")

    manifeste = {
        "base_sha": base_sha,
        "livre_sha": livre_sha,
        "arbre_base": arbre_base,
        "arbre_livre": arbre_livre,
        "commits": len(revs),
        "commit_courts": [s[:12] for s in revs[:20]],
        "fichiers": len(fichiers),
        "fichiers_liste": fichiers[:40],
        "tests": tests,
        "taille_bundle_octets": len(data),
        "depot": str(d),
        "plateforme_execution": "linux (conteneur Modal)",
    }
    return data, manifeste


def preparer(base_sha, livre_sha, tests, *, depot=None, sujets=None) -> bytes:
    """Le bundle des SEULS commits base..livre, pret a partir ; REFUSE plutot que d'envoyer un secret."""
    return preparer_avec_manifeste(base_sha, livre_sha, tests, depot=depot, sujets=sujets)[0]


# ────────────────────────────────────────────────────────── verdict (pur, testable hors Modal)

RE_CLASSE_E = re.compile(r"^E\s{2,}([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Failed))\b", re.MULTILINE)
RE_CLASSE_FAILED = re.compile(r"^FAILED\s+\S+.*?\s-\s([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Failed))",
                              re.MULTILINE)
RE_ASSERT_NU = re.compile(r"^E\s{2,}assert\b|<AssertionError", re.MULTILINE)


def _classes_echec(sortie: str) -> list[str]:
    """Classes d'exception visibles dans une sortie pytest (-q --tb=short). Un `assert` nu compte
    comme AssertionError (c'est bien une assertion qui a echoue, pas un plantage)."""
    texte = sortie or ""
    classes = set(RE_CLASSE_E.findall(texte)) | set(RE_CLASSE_FAILED.findall(texte))
    if RE_ASSERT_NU.search(texte):
        classes.add("AssertionError")
    return sorted(classes)


def classer(base: dict, livre: dict) -> dict:
    """Verdict RED/GREEN. Principe : PASS exige une base ROUGE PAR ASSERTION et un livre VERT."""
    for nom, etape in (("base", base), ("livre", livre)):
        if etape.get("timeout"):
            return {"verdict": "TIMEOUT",
                    "motif": "delai depasse sur %s : un timeout n'est jamais PASS" % nom}
        if "Failed: Timeout" in (etape.get("sortie") or ""):
            return {"verdict": "TIMEOUT",
                    "motif": "pytest-timeout a tue l'etape %s : jamais PASS" % nom}
    for nom, etape in (("base", base), ("livre", livre)):
        if etape.get("erreur") or etape.get("rc") in (126, 127):
            return {"verdict": "ERROR", "motif": "etape %s non jouable (rc=%s) : %s"
                    % (nom, etape.get("rc"), (etape.get("sortie") or "")[-300:])}

    base_rc = base.get("rc")
    if base_rc == 0:
        return {"verdict": "FAIL",
                "motif": "base VERTE : le test ne distingue pas le correctif, il n'y a pas de RED"}
    classes = _classes_echec(base.get("sortie") or "")
    if not classes:
        return {"verdict": "UNKNOWN",
                "motif": "echec de base sans classe identifiable : RED non prouvable, jamais PASS "
                         "(erreur de collecte ou sortie tronquee ?)"}
    invalides = [c for c in classes if c != "AssertionError"]
    if invalides:
        return {"verdict": "FAIL",
                "motif": "RED_INVALIDE : la base echoue par %s, pas par AssertionError -- le test "
                         "mesure un symbole absent/import casse, pas le correctif" % ", ".join(invalides)}
    if livre.get("rc") != 0:
        return {"verdict": "FAIL",
                "motif": "livre ROUGE : la base est rouge par AssertionError mais le correctif ne passe pas"}
    return {"verdict": "PASS", "motif": "RED valide (AssertionError sur la base) et livre verte"}


def _resume(sortie: str, max_car: int = 600) -> str:
    lignes = [l.rstrip() for l in (sortie or "").splitlines() if l.strip()]
    if not lignes:
        return "(sortie vide)"
    return "\n".join(lignes[-12:])[-max_car:]


def _resume_assert(sortie: str) -> str:
    """Resume + les lignes d'assertion : de quoi juger le RED sans le journal entier."""
    lignes = [l.rstrip() for l in (sortie or "").splitlines()]
    garde: list[str] = []
    for l in lignes:
        nu = l.strip()
        if (nu.startswith("E ") or nu.startswith("FAILED") or "AssertionError" in nu
                or nu.startswith("assert ") or nu.startswith("> ")) and l not in garde:
            garde.append(l)
    return (_resume(sortie) + ("\n" + "\n".join(garde[:12]) if garde else ""))[:2000]


# ────────────────────────────────────────────────────────── cote Modal : verifier


def _commande_pytest(tests) -> list[str]:
    """Le SEUL argv permis dans le conteneur : des chemins deja valides, jamais une commande libre."""
    return [sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider",
            "--timeout=%d" % DELAI_TEST_S, *tests]


def _dict_resultats():
    """Le Dict NOMME qui rend le verdict lisible apres coup (cle = livre_sha)."""
    if modal is None:
        raise RuntimeError("SDK modal absent")
    return modal.Dict.from_name(NOM_DICT, create_if_missing=True)


def _persister(res: dict) -> dict:
    """Persiste ET rend. Une persistance en echec ne change PAS le verdict, elle le DIT."""
    res["persiste"] = True
    try:
        _dict_resultats()[str(res.get("livre_sha"))] = res
    except Exception as e:  # noqa: BLE001 - le verdict rendu vaut mieux qu'une exception muette
        res["persiste"] = "ECHEC : %s: %s" % (type(e).__name__, str(e)[:200])
    return res


def _terminer(res: dict, t0: float, persister: bool = True) -> dict:
    res["duree_s"] = round(time.time() - t0, 3)
    return _persister(res) if persister else res


def _corps_verification(bundle, base_sha, livre_sha, tests) -> dict:
    """Corps execute DANS le conteneur : clone le bundle, rejoue base puis livre, juge, persiste, rend.

    Aucune dependance hors stdlib (le conteneur n'a que l'image) ; `tests` revalides ici, car le
    conteneur ne fait pas confiance a l'appelant.
    """
    import os
    import sys as _sys
    import tempfile as _tmp
    from pathlib import Path as _P

    t0 = time.time()
    res = {"verdict": "UNKNOWN", "motif": "aucun verdict rendu", "red_base": "", "green_livre": "",
           "plateforme": "linux", "python": "%d.%d.%d" % _sys.version_info[:3],
           "base_sha": str(base_sha), "livre_sha": str(livre_sha), "arbre_base": "", "arbre_livre": "",
           "duree_s": 0.0, "persiste": False}
    try:
        tests = valider_tests(tests)
    except RefusVerification as e:
        res.update(verdict="ERROR", motif="refus : %s" % e.motif)
        return _terminer(res, t0)

    racine = _P(_tmp.mkdtemp(prefix="verif_modal_"))
    try:
        depot = racine / "depot"
        fichier = racine / "verif.bundle"
        fichier.write_bytes(bytes(bundle))
        env = dict(os.environ)
        env.update(PYTHONDONTWRITEBYTECODE="1", GIT_TERMINAL_PROMPT="0",
                   PYTHONPATH=os.pathsep.join([str(depot), str(depot / "app"), str(depot / "tools")]))

        etapes = [("init", ["git", "init", "-q", str(depot)]),
                  ("fetch", ["git", "-C", str(depot), "fetch", "-q", "--no-tags", str(fichier),
                             "refs/heads/*:refs/heads/*"])]
        for nom, cmd in etapes:
            r = _lancer(cmd, racine, DELAI_GIT_S)
            if r.get("timeout"):
                res.update(verdict="TIMEOUT", motif="delai depasse sur %s : jamais PASS" % nom)
                return _terminer(res, t0)
            if r.get("rc") != 0:
                res.update(verdict="ERROR", motif="%s : %s" % (nom, _resume(r.get("sortie", ""), 400)))
                return _terminer(res, t0)

        passes = {}
        for nom, ref in (("base", "nokido-base"), ("livre", "nokido-livre")):
            r = _lancer(["git", "-C", str(depot), "checkout", "-q", "-f", ref], racine, DELAI_GIT_S)
            if r.get("timeout"):
                res.update(verdict="TIMEOUT", motif="delai depasse sur checkout %s : jamais PASS" % nom)
                return _terminer(res, t0)
            if r.get("rc") != 0:
                res.update(verdict="ERROR", motif="checkout %s : %s" % (nom, _resume(r.get("sortie", ""), 400)))
                return _terminer(res, t0)
            res["arbre_%s" % nom] = _txt(_lancer(
                ["git", "-C", str(depot), "rev-parse", "HEAD^{tree}"], racine, DELAI_GIT_S))
            passes[nom] = _lancer(_commande_pytest(tests), depot, DELAI_PYTEST_S, env)

        res["red_base"] = _resume_assert(passes["base"].get("sortie", ""))
        res["green_livre"] = _resume(passes["livre"].get("sortie", ""), 800)
        verdict = classer(passes["base"], passes["livre"])
        res.update(verdict=verdict["verdict"], motif=verdict["motif"])
    except RefusVerification as e:
        res.update(verdict="ERROR", motif="refus : %s" % e.motif)
    except BaseException as e:  # noqa: BLE001 - interruption comprise : jamais PASS
        res.update(verdict="UNKNOWN", motif="interruption/erreur : %s: %s"
                   % (type(e).__name__, str(e)[:200]))
    finally:
        shutil.rmtree(racine, ignore_errors=True)
    return _terminer(res, t0)


# ────────────────────────────────────────────────────────── declaration Modal


def _image():
    """Image minimale : git pour le clone, pytest + pytest-timeout pour juger. Rien d'autre."""
    return (modal.Image.debian_slim(python_version=PYTHON_IMAGE)
            .apt_install("git")
            .pip_install("pytest", "pytest-timeout"))


if modal is not None:
    app = modal.App(NOM_APP)
    image = _image()

    @app.function(image=image, timeout=DELAI_TOTAL_S, cpu=2.0)
    def verifier(bundle: bytes, base_sha: str, livre_sha: str, tests: list[str]) -> dict:
        """Juge RED/GREEN dans un conteneur Linux NEUF, persiste au Dict nomme, rend le resultat."""
        return _corps_verification(bundle, base_sha, livre_sha, tests)
else:
    app = None
    image = None

    def verifier(bundle, base_sha, livre_sha, tests):
        """Sans SDK : on REFUSE plutot que de rejouer pytest sur le PC (c'est tout l'objet du chantier)."""
        raise RuntimeError("SDK modal absent : rien n'est envoye et rien n'est rejoue sur le PC "
                           "(preparer et --dry-run restent utilisables)")


# ────────────────────────────────────────────────────────── CLI


def main(argv: list | None = None) -> int:
    """`--dry-run` : prepare et affiche le manifeste, SANS appeler Modal (seul mode de ce chantier)."""
    ap = argparse.ArgumentParser(description="Prepare (et, sur --envoyer, juge sur Modal) un RED/GREEN")
    ap.add_argument("--base", required=True, help="sha de la base (avant correctif)")
    ap.add_argument("--livre", required=True, help="sha du livre (apres correctif)")
    ap.add_argument("--tests", action="append", required=True,
                    help="chemin tests/nr/*.py (repetable)")
    ap.add_argument("--depot", default=None, help="depot git (defaut : racine Nokido)")
    ap.add_argument("--dry-run", action="store_true", help="prepare et affiche le manifeste, sans Modal")
    ap.add_argument("--envoyer", action="store_true",
                    help="appelle Modal (COUTE : hors de ce chantier, plafond non confirme)")
    args = ap.parse_args(argv)
    try:
        data, manifeste = preparer_avec_manifeste(args.base, args.livre, args.tests, depot=args.depot)
    except RefusVerification as e:
        print("REFUS : %s" % e.motif, file=sys.stderr)
        return 2
    if args.dry_run or not args.envoyer:
        print(json.dumps(manifeste, indent=2, ensure_ascii=False))
        print("[dry-run] rien n'a ete envoye a Modal.")
        return 0
    try:
        resultat = verifier(data, manifeste["base_sha"], manifeste["livre_sha"], manifeste["tests"])
    except Exception as e:  # noqa: BLE001 - l'absence de SDK ou un echec d'envoi se dit
        print("ECHEC DE L'ENVOI : %s: %s" % (type(e).__name__, str(e)[:300]), file=sys.stderr)
        return 3
    print(json.dumps(resultat, indent=2, ensure_ascii=False))
    return 0 if resultat.get("verdict") == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
