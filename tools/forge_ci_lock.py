"""forge_ci_lock.py — le lock des outils de CI, et la RECONCILIATION avec l'installe.

Deux affirmations distinctes, et c'est tout l'objet de ce module :

    dependency_lock_hash   quel environnement logiciel est REQUIS
    reconciliation         l'environnement REEL y correspond-il ?

Un hash de fichier seul ne prouve rien sur ce qui est installe. Avec un
`laforge_py314` PERMANENT — partage avec le hub vivant, ou `pip install` ajoute
des outils de run en run sans jamais les epingler — l'ecart entre les deux est
precisement la faille (owner 2026-09-19).

DEUX ENSEMBLES A NE PAS CONFONDRE, mesures le 2026-09-19 :
  - `ci-selfhosted.yml` installe SEPT paquets ;
  - la CI DEPEND de HUIT : `pytest` est suppose deja present, donc sa version
    n'est controlee par aucun workflow — et c'est l'outil le plus determinant.
  - fermeture transitive de ces huit : QUARANTE-CINQ paquets. Verrouiller les
    racines seules laisserait une transitive changer sans rien signaler.

CE QUE CE LOCK NE FAIT PAS, et qui doit rester dit : il DECRIT l'environnement
observe, il ne le CONSTRUIT pas. Il ne porte pas de hash de distribution
(`--hash`), donc il ne permet pas encore une installation VERIFIEE. Un lock
construisant l'environnement suppose un env de CI separe du hub (chantier
distinct : le hub tient les `.pyd` ouverts, `WinError 5`). L'affirmation est donc
plus faible que « installation reproductible », et elle est etiquetee comme telle.
"""
from __future__ import annotations

__FORGE_COLOR__ = "immunitaire/lock-outils-ci"

import hashlib
import json
import re
from pathlib import Path

# Les HUIT dont la CI depend. `pytest` en fait partie meme si aucun workflow ne
# l'installe : un outil non installe par le contrat reste un outil du contrat.
RACINES = ("bandit", "flake8", "pip-audit", "pytest", "pytest-asyncio",
           "pytest-mock", "pytest-timeout", "ruff")

# Roles des locks (CI-LOCK-ROLE-001, contrat 10/12) : un lock dit ce qu'il certifie.
ROLE_SUITE = "certification-suite"
ROLE_OUTILLAGE = "outillage-qualite"
# Index des etiquettes locales `+cpu` de torch (meme URL que tools/forge_install_acceptance.py:329).
INDEX_TORCH_CPU = "https://download.pytorch.org/whl/cpu"

ENTETE = (
    "# requirements-ci.lock — GENERE par tools/forge_ci_lock.py, ne pas editer a la main.\n"
    "# role: outillage-qualite\n"
    "#\n"
    "# Fermeture TRANSITIVE des outils de CI, relevee dans l'environnement de\n"
    "# certification. Ce fichier DECRIT l'environnement observe ; il ne le\n"
    "# CONSTRUIT pas : il ne porte pas de hash de distribution, donc il ne permet\n"
    "# pas encore une installation verifiee (`--require-hashes`). Le dire est le\n"
    "# minimum : un lock muet sur cette limite se lit comme reproductible.\n"
    "#\n"
    "# Verifier : LAFORGE_PYTHON tools/forge_ci_lock.py --verifier\n"
    "# Regenerer : LAFORGE_PYTHON tools/forge_ci_lock.py --ecrire\n"
)

_NOM = re.compile(r"[\[\s;<>=!~()]")


def normaliser(nom: str) -> str:
    return _NOM.split(nom.strip(), maxsplit=1)[0].lower().replace("_", "-")


def fermeture(racines=RACINES, version=None, requires=None) -> dict:
    """Fermeture transitive, en TROIS etats par paquet.

    `version` / `requires` sont injectables : un module qui ne sait etre teste
    que dans l'environnement qu'il mesure n'est pas testable.

    Un paquet DECLARE mais non installe (dependance conditionnelle : marqueur de
    version, extra) n'est pas une erreur et pas non plus un paquet du lock — il
    est nomme a part. Mesure : `exceptiongroup` et `backports-asyncio-runner`
    sont declares par pytest pour Python < 3.11 et absents en 3.14.
    """
    if version is None or requires is None:
        import importlib.metadata as _md
        version = version or _md.version
        requires = requires or _md.requires

    paquets, non_installes, illisibles = {}, [], []
    vus, pile = set(), [normaliser(r) for r in racines]
    while pile:
        nom = normaliser(pile.pop())
        if nom in vus:
            continue
        vus.add(nom)
        try:
            paquets[nom] = version(nom)
        except Exception as e:  # noqa: BLE001
            # PackageNotFoundError = declare mais pas installe. Autre chose =
            # illisible. Les confondre ferait passer un defaut de lecture pour
            # une absence legitime.
            (non_installes if type(e).__name__ == "PackageNotFoundError"
             else illisibles).append("%s (%s)" % (nom, type(e).__name__))
            continue
        try:
            for r in (requires(nom) or ()):
                if "extra ==" in r:   # extras non installes par defaut
                    continue
                pile.append(r)
        except Exception as e:  # noqa: BLE001
            illisibles.append("%s:requires (%s)" % (nom, type(e).__name__))
    return {
        "racines": sorted(normaliser(r) for r in racines),
        "paquets": dict(sorted(paquets.items())),
        "declares_non_installes": sorted(non_installes),
        "illisibles": sorted(illisibles),
    }


def hash_lock(rapport) -> str:
    """Empreinte du CONTENU verrouille, pas du texte du fichier.

    Hacher le fichier ferait changer l'empreinte a chaque retouche d'en-tete —
    l'empreinte cesserait de mesurer les dependances pour mesurer un commentaire.

    v1 GELEE (lot C2, 17/12) : paquets + racines seulement. Les deux locks du depot portent deja des --hash= ; y
    ajouter les hashes changerait leur empreinte, rendrait DIVERGENTES toutes les preuves existantes et invaliderait
    toutes les cles d'env (`cle_env`). L'integrite vit dans `hash_lock_v2`. NR : test_ci_proof_manifeste_nr (LOCKH).
    """
    brut = json.dumps({"paquets": rapport.get("paquets") or {},
                       "racines": sorted(rapport.get("racines") or ())},
                      sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(brut.encode("utf-8")).hexdigest()


def hash_lock_v2(rapport) -> str:
    """PROV-LOCKH-001 : empreinte VERSIONNEE du lock, qui couvre aussi les `--hash=` et les index (`extra_index`) --
    ce qui change la distribution installee, pas seulement sa version. Marquee `v: 2` : jamais egale a la v1."""
    brut = json.dumps({"v": 2, "paquets": rapport.get("paquets") or {},
                       "racines": sorted(rapport.get("racines") or ()),
                       "hashes": {n: sorted(v) for n, v in (rapport.get("hashes") or {}).items() if v},
                       "extra_index": sorted(rapport.get("extra_index") or ())},
                      sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(brut.encode("utf-8")).hexdigest()


def rendu(rapport) -> str:
    lignes = [ENTETE, "# racines : %s\n" % ", ".join(rapport["racines"]),
              "# fermeture : %d paquet(s)\n" % len(rapport["paquets"])]
    for n in rapport["declares_non_installes"]:
        lignes.append("# declare NON INSTALLE (dependance conditionnelle) : %s\n" % n)
    for n in rapport["illisibles"]:
        lignes.append("# ILLISIBLE (ni present ni prouve absent) : %s\n" % n)
    lignes.append("\n")
    lignes += ["%s==%s\n" % (n, v) for n, v in rapport["paquets"].items()]
    return "".join(lignes)


def lire_lock(chemin):
    """(rapport|None, motif). ABSENT et ILLISIBLE ne se confondent pas."""
    p = Path(chemin)
    try:
        texte = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, "ABSENT(%s)" % p
    except OSError as e:
        return None, "ILLISIBLE(%s)" % type(e).__name__
    paquets, racines, role, extra, hashes = {}, [], None, [], {}
    logiques, tampon = [], ""
    for brut in texte.splitlines():          # format pip : `nom==v \` + lignes `--hash=` en continuation
        if brut.rstrip().endswith("\\"):
            tampon += brut.rstrip()[:-1] + " "
            continue
        logiques.append(tampon + brut)
        tampon = ""
    if tampon:
        logiques.append(tampon)
    for ligne in logiques:
        s = ligne.strip()
        if not s.startswith("#") and "--hash=" in s:
            tete, *_ = s.split("--hash=", 1)
            hs = re.findall(r"--hash=sha256:([0-9a-fA-F]{64})", s)
            m_h = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s#]+)\s*$", tete.strip())
            if m_h:
                paquets[normaliser(m_h.group(1))] = m_h.group(2)
                hashes[normaliser(m_h.group(1))] = hs
            continue
        if s.startswith("# racines :"):
            racines = [x.strip() for x in s.split(":", 1)[1].split(",") if x.strip()]
        m_role = re.match(r"^#\s*role\s*:\s*(\S+)", s)
        if m_role and role is None:
            role = m_role.group(1)
        if s.startswith("--extra-index-url"):
            morceaux = s.split(None, 1)
            if len(morceaux) == 2:
                extra.append(morceaux[1].strip())
        if not s or s.startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s#]+)$", s)
        if m:
            paquets[normaliser(m.group(1))] = m.group(2)
    return {"paquets": paquets, "racines": sorted(racines), "role": role, "extra_index": extra,
            "hashes": hashes, "declares_non_installes": [], "illisibles": []}, ""


# ---- empreintes (CI-LOCK-HASH-001) -----------------------------------------------------------
URL_PYPI = "https://pypi.org/pypi/%s/%s/json"


def _artefact_retenu(fichier: str) -> bool:
    """sdist, ou wheel cp314 / abi3 / py3-none-any pour win_amd64 et manylinux/musllinux x86_64 (cp314t exclu)."""
    f = fichier.lower()
    if f.endswith((".tar.gz", ".zip")):
        return True
    if not f.endswith(".whl"):
        return False
    p = f[:-4].split("-")
    if len(p) < 5:
        return False
    py, abi, plats = p[-3], p[-2], p[-1].split(".")
    if "t" in abi and abi.startswith("cp314"):
        return False
    if not (py.startswith("py") or py == "cp314" or (abi == "abi3" and py.startswith("cp3"))):
        return False
    if abi not in ("none", "abi3", "cp314") and not abi.startswith("cp314"):
        return False
    return any(x == "any" or x == "win_amd64" or
               (x.endswith("x86_64") and (x.startswith("manylinux") or x.startswith("musllinux")))
               for x in plats)


def _hashes_pypi(nom, version, fetch):
    brut = json.loads(fetch(URL_PYPI % (nom, version)))
    return [(u["filename"], u["digests"]["sha256"]) for u in brut.get("urls", [])]


def _hashes_index(nom, version, index, fetch):
    from urllib.parse import unquote
    html = fetch("%s/%s/" % (index.rstrip("/"), nom))
    sortie = []
    for href, h in re.findall(r'href="([^"#]+)#sha256=([0-9a-fA-F]{64})"', html):
        fichier = unquote(href.rsplit("/", 1)[-1])
        if fichier.lower().startswith("%s-%s-" % (nom.replace("-", "_").lower(), version.lower())):
            sortie.append((fichier, h))
    return sortie


def _fetch_reseau(url):
    import urllib.request
    with urllib.request.urlopen(url, timeout=30) as r:   # noqa: S310 (https fixe)
        return r.read().decode("utf-8", "replace")


def ajouter_hashes(texte: str, fetch=None, ancien: str = None):
    """(texte_avec_hashes, echecs[(nom, motif)]). Un paquet sans empreinte est un ECHEC nomme, jamais une ligne nue.

    `ancien` : lock precedent ; ses empreintes sont reprises pour les versions inchangees (re-figeage)."""
    fetch = fetch or _fetch_reseau
    lock, _ = lire_lock_texte(texte)
    prec, _ = lire_lock_texte(ancien) if ancien else ({"paquets": {}, "hashes": {}}, "")
    echecs, sortie = [], []
    for ligne in _lignes_logiques(texte):
        s = ligne.strip()
        m = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s#\\]+)", s) if s and not s.startswith(("#", "-")) else None
        if not m:
            sortie.append(re.sub(r"\s*--hash=\S+", "", ligne).rstrip())
            continue
        nom, ver = normaliser(m.group(1)), m.group(2)
        if prec["paquets"].get(nom) == ver and prec["hashes"].get(nom):
            hs = list(prec["hashes"][nom])
        else:
            try:
                if "+" in ver:
                    arts = []
                    for idx in lock["extra_index"]:
                        arts = _hashes_index(nom, ver, idx, fetch)
                        if arts:
                            break
                else:
                    arts = _hashes_pypi(nom, ver, fetch)
            except (OSError, ValueError, KeyError) as e:
                echecs.append((nom, "source illisible (%s)" % type(e).__name__))
                continue
            hs = sorted({h for f, h in arts if _artefact_retenu(f)})
            if not hs:
                echecs.append((nom, "aucune empreinte pour les plateformes declarees"))
                continue
        sortie.append("%s==%s \\\n%s" % (nom, ver, " \\\n".join("    --hash=sha256:%s" % h for h in hs)))
    return "\n".join(sortie) + "\n", echecs


def _lignes_logiques(texte):
    tampon, res = "", []
    for brut in texte.splitlines():
        if brut.rstrip().endswith("\\"):
            tampon += brut.rstrip()[:-1] + " "
            continue
        res.append(tampon + brut)
        tampon = ""
    if tampon:
        res.append(tampon)
    return res


def lire_lock_texte(texte):
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "l.lock"
        p.write_text(texte, encoding="utf-8")
        return lire_lock(p)


def paquets_sans_hash(lock) -> list:
    h = lock.get("hashes") or {}
    return sorted(n for n in lock.get("paquets", {}) if not h.get(n))


def reconcilier(lock, installe) -> tuple:
    """(etat, details) — CONFORME | DIVERGENT | ILLISIBLE.

    ILLISIBLE l'emporte sur DIVERGENT : ne pas avoir pu lire n'est pas avoir
    constate un ecart, et repondre DIVERGENT sur une lecture ratee enverrait
    corriger un probleme qui n'existe peut-etre pas.
    """
    if not lock or not lock.get("paquets"):
        return "ILLISIBLE", {"motif": "lock vide ou absent"}
    attendu = lock["paquets"]
    manquants = sorted(n for n in attendu if n not in installe)
    illisibles = sorted(n for n, v in installe.items() if v is None)
    ecarts = {n: {"lock": attendu[n], "installe": installe[n]}
              for n in attendu
              if n in installe and installe[n] is not None and installe[n] != attendu[n]}
    en_trop = sorted(n for n in installe if n not in attendu)
    details = {"attendus": len(attendu), "manquants": manquants,
               "illisibles": illisibles, "ecarts": ecarts, "hors_lock": en_trop}
    if illisibles:
        return "ILLISIBLE", details
    if manquants or ecarts:
        return "DIVERGENT", details
    return "CONFORME", details


def runtime(dists=None) -> dict:
    """TOUT l'environnement de l'interpreteur courant -- le runtime certifiant, pas la seule fermeture des outils.

    2026-10-13 : `requirements.nokido_py314.lock`, ecrit a la main le 22/05, ne decrivait plus le runtime (18
    versions differentes, 104 paquets absents, ResolutionImpossible dans un env neuf) ; la CI le disait deja
    (« NON CERTIFIANT : environnement DIVERGENT »). Une installation EDITABLE (PEP 610, `dir_info.editable`)
    pointe un dossier de CETTE machine : exclue du lock et DITE. Un paquet pose par conda garde `nom==version`."""
    import importlib.metadata as md
    paquets, exclus, groupes = {}, [], {}
    for d in (md.distributions() if dists is None else dists):
        nom = d.metadata.get("Name") if d.metadata else None
        if not nom:
            continue
        try:
            direct = json.loads(d.read_text("direct_url.json") or "{}")
        except (OSError, ValueError):
            direct = {}
        if (direct.get("dir_info") or {}).get("editable"):
            # Le chemin source n'est PAS ecrit : ce lock part au depot public.
            exclus.append((normaliser(nom), "installation editable locale (dossier de cette machine)"))
            continue
        # 31/10 : forge-bm25 est passe d'editable a une WHEEL LOCALE (`file:///C:/tmp/.../*.whl`, build maturin
        # owner du 30/10) et s'est retrouve EPINGLE : `pip install --no-deps -r` le chercherait sur l'index et
        # casserait le rollback. Meme raison que l'editable -- un fichier de CETTE machine --, meme traitement.
        if "archive_info" in direct and str(direct.get("url", "")).lower().startswith("file:"):
            exclus.append((normaliser(nom), "archive locale (fichier de cette machine, absent de l'index)"))
            continue
        groupes.setdefault(normaliser(nom), []).append(d)
    # DOUBLONS (mesure 2026-10-13 : 14 paires dans laforge_py314, restes de montees) : pip freeze lit l'ANCIEN
    # dist-info, le code charge est le RECENT. On garde la copie dont le RECORD correspond au disque ; sans
    # copie unique en tete, la version est DOUTEUSE et aucun lock ne doit s'ecrire.
    doublons, douteux = [], []
    for nom, ds in sorted(groupes.items()):
        if len(ds) == 1:
            paquets[nom] = ds[0].version
            continue
        notes = sorted(((_conformite(d), d.version) for d in ds), key=lambda x: -1 if x[0] is None else x[0],
                       reverse=True)
        if all(s is not None for s, _v in notes) and notes[0][0] > notes[1][0]:
            paquets[nom] = notes[0][1]
            doublons.append((nom, notes[0][1], [v for _s, v in notes[1:]]))
        else:
            douteux.append((nom, [(v, s) for s, v in notes]))
    return {"paquets": paquets, "exclus": sorted(exclus), "doublons": doublons, "douteux": douteux}


def _conformite(d):
    """Part des fichiers du RECORD d'une distribution dont le sha256 correspond au disque ; None si illisible."""
    import base64
    import csv
    import hashlib
    try:
        lignes = list(csv.reader((d.read_text("RECORD") or "").splitlines()))
    except (OSError, csv.Error):
        return None
    base = Path(d.locate_file(""))
    ok = tot = 0
    for ligne in lignes:
        if len(ligne) < 2 or not ligne[1].startswith("sha256=") or ".dist-info/" in ligne[0]:
            continue
        tot += 1
        try:
            dig = base64.urlsafe_b64encode(hashlib.sha256((base / ligne[0]).read_bytes()).digest())
        except OSError:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/forge_ci_lock.py', 237, exc_info=True)
            continue
        ok += dig.rstrip(b"=").decode() == ligne[1][7:]
    return ok / tot if tot else None


def rendu_runtime(r: dict, interpreteur: str) -> str:
    import datetime as _dt
    tete = [
        "# requirements.nokido_py314.lock -- GENERE par `tools/forge_ci_lock.py --runtime --ecrire`, ne pas editer.",
        "# role: %s" % ROLE_SUITE,
        "# Etat de l'env du hub (runtime certifiant), releve dans l'env : %s" % Path(interpreteur).parent.name,
        "# Releve le %s : %d paquet(s) epingle(s)." % (_dt.date.today().isoformat(), len(r["paquets"])),
        "# Installer tel quel (versions exactes, sans resolution) : python -m pip install --no-deps -r <ce fichier>",
        "# ROLLBACK d'un env casse : laforge_py314/python.exe -m pip install --no-deps -r requirements.nokido_py314.lock",
        "# Discipline : apres tout changement de deps, re-figer ce fichier (et resceller les manifestes s'ils le citent).",
    ]
    for nom, raison in r["exclus"]:
        tete.append("# EXCLU %s : %s" % (nom, raison))
    for nom, garde, restes in r.get("doublons", []):
        tete.append("# DOUBLON %s : %s garde (RECORD conforme au disque) ; dist-info orphelin(s) %s"
                    % (nom, garde, ", ".join(restes)))
    corps = ["%s==%s" % (n, v) for n, v in sorted(r["paquets"].items())]
    locaux = [n for n, v in sorted(r["paquets"].items()) if "+" in str(v)]
    if locaux:
        tete.append("# etiquette locale (index PyTorch CPU) : %s" % ", ".join(locaux))
        corps.insert(0, "--extra-index-url %s" % INDEX_TORCH_CPU)
    return "\n".join(tete + [""] + corps) + "\n"


_SONDE = ("import importlib.metadata as m,json;print(json.dumps({(d.metadata['Name'] or ''):d.version "
          "for d in m.distributions() if d.metadata}))")


def releve_env(python, lanceur=None) -> dict:
    """Versions installees dans l'interpreteur `python` ({nom normalise: version}); {} si illisible."""
    import subprocess
    lanceur = lanceur or subprocess.run
    try:
        r = lanceur([str(python), "-c", _SONDE], capture_output=True, text=True, timeout=120)
        brut = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    return {normaliser(n): v for n, v in brut.items() if n}


def empreinte_env(installe: dict) -> str:
    """Empreinte de l'environnement REEL (toutes les versions installees), pas du lock."""
    brut = json.dumps(sorted(installe.items()), separators=(",", ":"))
    return hashlib.sha256(brut.encode("utf-8")).hexdigest()


def cle_env(lock, version_python: str) -> str:
    h = lock.get("hashes") or {}
    suffixe = ""
    if any(h.values()):   # un env construit sans hash ne se reutilise jamais pour un lock hashe (et inversement)
        suffixe = "-h" + hashlib.sha256(json.dumps(sorted((n, sorted(v)) for n, v in h.items()))
                                        .encode()).hexdigest()[:8]
    return "env-%s%s-py%s" % (hash_lock(lock)[:12], suffixe, version_python)


TAILLE_SORTIE = 2000


def _extrait_sortie(r) -> str:
    """Texte utile d'une commande en echec : stderr, a defaut stdout, borne a TAILLE_SORTIE.

    Les lignes ERROR sont reprises en tete (pip les ecrit souvent AVANT une longue liste, qu'une simple queue
    perdrait). Le dossier utilisateur est masque : ces details peuvent finir dans une preuve publiee."""
    texte = (getattr(r, "stderr", None) or "").strip() or (getattr(r, "stdout", None) or "").strip()
    maison = str(Path.home())
    for forme in (maison, maison.replace("\\", "/"), maison.replace("\\", "\\\\")):
        texte = re.sub(re.escape(forme), "~", texte, flags=re.IGNORECASE)
    # un job de bac n'a pas le home du compte dont les chemins sont cites : tout profil Windows est masque
    texte = re.sub(r"(?i)\b[a-z]:[\\/]+users[\\/]+[^\\/\s'\"]+", "~", texte)
    # git (dubious ownership) cite « MACHINE/compte (SID) »
    texte = re.sub(r"[\w.-]+[\\/][\w.$-]+ \(S-1-5-[\d-]+\)", "<compte>", texte)
    texte = re.sub(r"S-1-5-\d+(?:-\d+)+", "<sid>", texte)
    if len(texte) <= TAILLE_SORTIE:
        return texte
    erreurs = "\n".join(l for l in texte.splitlines() if l.startswith(("ERROR", "Error")))[:TAILLE_SORTIE // 2]
    tete = erreurs + "\n[...]\n" if erreurs else "[...]\n"
    return tete + texte[-(TAILLE_SORTIE - len(tete)):]


def _env_pip() -> dict:
    """Environnement de pip : git, appele par le build d'un sdist, ne remonte pas au-dessus du dossier temporaire.

    Le TMP d'un compte de bac est SOUS le depot, propriete d'un autre compte : git trouvait ce depot, refusait
    (dubious ownership) et le build de scalene echouait. Un sdist n'a pas a lire le depot qui l'heberge."""
    import os
    import tempfile
    env = dict(os.environ)
    deja = env.get("GIT_CEILING_DIRECTORIES")
    env["GIT_CEILING_DIRECTORIES"] = os.pathsep.join(([deja] if deja else []) + [tempfile.gettempdir()])
    return env


def assurer_env(lock, fichier_lock, racine, python=None, lanceur=None, horloge=None,
                certifiant=False) -> dict:
    """Environnement ISOLE construit depuis le lock : une fois par cle (hash du lock + Python), puis reutilise.

    L'environnement vivant n'est jamais modifie : on cree `racine/<cle>` par `venv` et on y installe
    `--no-deps -r fichier_lock`. Un env existant n'est reutilise que s'il RECONCILIE ; sinon il est reconstruit
    (jamais corrige en place). Retour : python, cle, etat (CONSTRUIT|REUTILISE|ECHEC), match, details, empreinte, duree."""
    import subprocess
    import sys
    import time
    import shutil
    lanceur = lanceur or subprocess.run
    horloge = horloge or time.monotonic
    python = python or sys.executable
    racine = Path(racine)
    t0 = horloge()
    vp = "%d.%d.%d" % sys.version_info[:3] if python == sys.executable else "x"
    cle = cle_env(lock, vp)
    dossier = racine / cle
    exe = dossier / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")

    def rendre(etat, match, det, inst):
        return {"python": str(exe), "cle": cle, "etat": etat, "match": match, "details": det,
                "empreinte": empreinte_env(inst) if inst else None, "duree": round(horloge() - t0, 2),
                "lock_hash": hash_lock(lock)}

    sans = paquets_sans_hash(lock)
    a_hashes = bool(lock.get("hashes")) and any(lock["hashes"].values())
    if certifiant and sans:
        return rendre("ECHEC", "ILLISIBLE",
                      {"motif": "lock sans hash (etat non certifiant) : %s" % ", ".join(sans[:20])}, None)
    if exe.exists():
        inst = releve_env(exe, lanceur)
        match, det = reconcilier(lock, inst)
        if match == "CONFORME":
            return rendre("REUTILISE", match, det, inst)
        shutil.rmtree(dossier, ignore_errors=True)   # reconstruit : un env derive n'est pas repare en place
    etape = "venv"
    try:
        racine.mkdir(parents=True, exist_ok=True)
        r1 = lanceur([str(python), "-m", "venv", str(dossier)], capture_output=True, text=True, timeout=600)
        index = []
        for u in (lock.get("extra_index") or []):
            index += ["--extra-index-url", u]
        exigence = ["--require-hashes"] if a_hashes else []
        r2 = r1
        if r1.returncode == 0:
            etape = "pip"
            r2 = lanceur([str(exe), "-m", "pip", "install", "--no-deps", "--disable-pip-version-check",
                          # aucun cache de profil : illisible sous un compte de bac, et hors de la preuve
                          "--no-cache-dir", *exigence, *index, "-r", str(fichier_lock)],
                         capture_output=True, text=True, timeout=1800, env=_env_pip())
    except (OSError, subprocess.SubprocessError) as e:
        return rendre("ECHEC", "ILLISIBLE", {"motif": type(e).__name__, "etape": etape}, None)
    if r2.returncode != 0:
        return rendre("ECHEC", "ILLISIBLE", {"motif": "construction rc=%s" % r2.returncode, "etape": etape,
                                             "sortie": _extrait_sortie(r2)}, None)
    inst = releve_env(exe, lanceur)
    match, det = reconcilier(lock, inst)
    return rendre("CONSTRUIT", match, det, inst)


def _refiger(fichier, texte_neuf, fetch=None):
    """Re-figeage : si le lock existant portait des hashes, les conserve (versions inchangees) ou les
    regenere ; un paquet sans empreinte = echec nomme, aucun fichier ecrit (None)."""
    try:
        ancien = Path(fichier).read_text(encoding="utf-8")
    except OSError:
        return texte_neuf
    lock_ancien, _ = lire_lock_texte(ancien)
    if not any((lock_ancien.get("hashes") or {}).values()):
        return texte_neuf
    texte, echecs = ajouter_hashes(texte_neuf, fetch, ancien=ancien)
    for nom, motif in echecs:
        print("   SANS EMPREINTE %s : %s" % (nom, motif))
    if echecs:
        print("[lock] ECHEC re-figeage : %d paquet(s) sans empreinte, rien ecrit" % len(echecs))
        return None
    return texte


def _main(argv=None, fetch=None) -> int:
    import argparse
    import sys
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ecrire", action="store_true", help="(re)generer le lock")
    ap.add_argument("--verifier", action="store_true", help="reconcilier avec l'installe")
    ap.add_argument("--runtime", action="store_true",
                    help="TOUT l'env de cet interpreteur (requirements.nokido_py314.lock), pas la fermeture CI")
    ap.add_argument("--fichier", default=None)
    ap.add_argument("--hashes", action="store_true",
                    help="ajoute les --hash=sha256 (PyPI / index declare) ; ecrit vers --sortie, jamais le lock")
    ap.add_argument("--sortie", default=None, help="fichier de sortie de --hashes (obligatoire)")
    a = ap.parse_args(argv)
    if a.fichier is None:
        a.fichier = str(Path(__file__).resolve().parents[1]
                        / ("requirements.nokido_py314.lock" if a.runtime else "requirements-ci.lock"))
    if a.hashes:
        if not a.sortie:
            print("[lock] --hashes exige --sortie (le lock du depot n'est pas ecrit ici)")
            return 2
        try:
            src = Path(a.fichier).read_text(encoding="utf-8")
        except OSError as e:
            print("[lock] illisible : %s" % type(e).__name__)
            return 2
        texte, echecs = ajouter_hashes(src, fetch, ancien=src)
        if echecs:
            for nom, motif in echecs:
                print("   SANS EMPREINTE %s : %s" % (nom, motif))
            print("[lock] ECHEC : %d paquet(s) sans empreinte, rien ecrit" % len(echecs))
            return 1
        Path(a.sortie).write_text(texte, encoding="utf-8")
        print("[lock] hashes -> %s" % a.sortie)
        return 0
    if a.runtime:
        rapport = runtime()
        if a.ecrire and rapport["douteux"]:
            for nom, notes in rapport["douteux"]:
                print("   DOUTEUX %s : %s" % (nom, notes))
            print("[lock] AUCUN lock ecrit : %d paquet(s) sans copie prouvee (doublons dist-info)"
                  % len(rapport["douteux"]))
            return 2
        if a.ecrire:
            nouveau = _refiger(a.fichier, rendu_runtime(rapport, sys.executable), fetch)
            if nouveau is None:
                return 1
            Path(a.fichier).write_text(nouveau, encoding="utf-8")
            print("[lock] runtime : %d paquet(s), %d exclu(s) -> %s"
                  % (len(rapport["paquets"]), len(rapport["exclus"]), a.fichier))
            for nom, raison in rapport["exclus"]:
                print("   EXCLU %s : %s" % (nom, raison))
            return 0
    else:
        rapport = fermeture()
    if a.ecrire:
        nouveau = _refiger(a.fichier, rendu(rapport), fetch)
        if nouveau is None:
            return 1
        Path(a.fichier).write_text(nouveau, encoding="utf-8")
        print("[lock] %d paquet(s) -> %s" % (len(rapport["paquets"]), a.fichier))
        print("[lock] hash %s" % hash_lock(rapport))
        return 0
    lock, motif = lire_lock(a.fichier)
    if lock is None:
        print("[lock] %s — pas de reconciliation possible" % motif)
        return 2
    etat, det = reconcilier(lock, rapport["paquets"])
    print("[lock] %s : %d attendu(s), %d manquant(s), %d ecart(s), %d illisible(s)"
          % (etat, det["attendus"], len(det["manquants"]), len(det["ecarts"]),
             len(det["illisibles"])))
    for n, d in sorted(det["ecarts"].items()):
        print("   ECART %-28s lock=%-12s installe=%s" % (n, d["lock"], d["installe"]))
    for n in det["manquants"]:
        print("   MANQUANT %s" % n)
    if not a.verifier:
        return 0
    return 0 if etat == "CONFORME" else 1


if __name__ == "__main__":
    raise SystemExit(_main())
