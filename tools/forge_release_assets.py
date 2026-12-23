"""tools/forge_release_assets.py — build the DOWNLOADABLE release assets for v0.1.

Division of labour (anti-dup) :
  - tools/launch_public_mirror.py  -> clean-slate public REPO + signed commit
    + tag v0.1.0 + GitHub repo creation + push (+ INPI eSoleau IP filing).
  - THIS script                    -> the immutable ASSETS attached to that
    release : the source tarball, the int8 RAG Knowledge Pack, a vendor.lock
    provenance manifest, and a combined SHA256SUMS for reproducibility.

It REUSES existing primitives — `git archive` (honors .gitattributes
export-ignore) for the code, and `forge_knowledge_pack.export_pack` for the
DB. No upload here : uploading needs auth / user's session, so the script
PRINTS the exact `gh release` / Codeberg commands instead (no network).

MANIFESTE DE DISTRIBUTION (chantier « installation complete en une commande », P0,
2026-10-02). Ce compositeur lit `distribution/manifest.toml` (+ `platforms/*.toml`,
`packs/*.toml`) : schema VERSIONNE de ce que la distribution contient, par plateforme et
par pack -- composant, source, somme sha256, licence, taille, obligatoire ou non. Le
manifeste vit dans la SOURCE et part avec le snapshot ; le dist, lui, est reconstruit a
chaque promotion. Le validateur est FAIL-CLOSED : un champ manquant, une somme absente,
une version de schema inconnue ou un chemin absolu refusent tout le manifeste, et la
construction ne demarre pas.

Usage :
  LAFORGE_PYTHON tools/forge_release_assets.py --version 0.1.0 --branch beta
  LAFORGE_PYTHON tools/forge_release_assets.py --vendor-lock-only
  LAFORGE_PYTHON tools/forge_release_assets.py --skip-pack   # code + sums only
  LAFORGE_PYTHON tools/forge_release_assets.py --verifier-manifeste
  LAFORGE_PYTHON tools/forge_release_assets.py --sceller-manifeste   # resomme les sources `depot`
"""

from __future__ import annotations

__FORGE_COLOR__ = "infra/deploy : construit les assets telechargeables de la release"  # organe declare le 2026-09-06 (audit de raccordement)

import argparse
import base64
import datetime
import email
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_RE_SHA256 = re.compile(r"[0-9a-f]{64}")  # VEX-SUJET-001 : empreinte d'artefact, 64 hex minuscules
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    sp = str(_p)
    if sp not in sys.path:
        sys.path.insert(0, sp)

# Vendored frontend bundles KEPT in the release (offline/sovereign).
# The SHA computed at build time IS the real pin ; URL/version are provenance.
#
# LICENCES (owner 2026-09-29 : « pourquoi un projet comme odysseus cite les licences
# des produits le constituant ? »). Ce tableau ne couvrait que 2 des 22 fichiers tiers
# servis par le portail, sans licence ni version. Il porte desormais, pour CHAQUE
# fichier tiers : le composant, la version, la licence (identifiant SPDX) et ses textes
# sous `licenses/`. `forge_license_guard.py --embarques` juge `vendor.lock` qui en sort.
#
# Rien n'y est devine. Mesure du 2026-09-29 : chaque version a ete LUE dans le fichier
# lui-meme (bandeau ou litteral `version`), puis PROUVEE par egalite de sha256 avec le
# fichier amont a cette version (22/22 identiques, octet pour octet). Les polices sont
# des polices VARIABLES : Google Fonts sert le meme fichier pour toutes les graisses,
# d'ou un seul blob pour inter-400..700 -- ce n'est pas une copie fautive.
_J = "https://cdn.jsdelivr.net/npm/"
_INTER = "https://fonts.gstatic.com/s/inter/v20/UcC73FwrK3iLTeHuS_nVMrMxCp50SjIa1ZL7.woff2"
_JBM = ("https://fonts.gstatic.com/s/jetbrainsmono/v24/"
        "tDbv2o-flEEny0FZhsfKu5WU4zr3E_BX0PnT8RD8yKwBNntkaToggR7BYRbKPxDcwg.woff2")
_S = "app/web_hub/static/"


def _v(composant, version, licence, source, *textes):
    return {"composant": composant, "version": version, "licence": licence,
            "source": source, "licence_texte": list(textes)}


VENDORED = {
    # N9 (2026-11-23) : build CSP OFFICIELLE (sans eval), tarball du registre npm verifie contre
    # son `integrity` ; le fichier porte un bandeau de provenance + sha256 de la charge amont.
    _S + "alpine.min.js": _v("@alpinejs/csp", "3.14.8", "MIT",
                             "https://registry.npmjs.org/@alpinejs/csp/-/csp-3.14.8.tgz#package/dist/cdn.min.js",
                             "licenses/alpinejs/LICENSE.md"),
    _S + "babel.min.js": _v("@babel/standalone", "7.29.0", "MIT",
                            _J + "@babel/standalone@7.29.0/babel.min.js",
                            "licenses/babel-standalone/LICENSE"),
    _S + "cytoscape.min.js": _v("Cytoscape.js", "3.28.1", "MIT",
                                _J + "cytoscape@3.28.1/dist/cytoscape.min.js",
                                "licenses/cytoscape/LICENSE"),
    _S + "htmx.min.js": _v("htmx", "2.0.4", "0BSD", _J + "htmx.org@2.0.4/dist/htmx.min.js",
                           "licenses/htmx/LICENSE"),
    _S + "lucide.min.js": _v("Lucide", "0.544.0", "ISC", _J + "lucide@0.544.0/dist/umd/lucide.min.js",
                             "licenses/lucide/LICENSE"),
    _S + "react.min.js": _v("React", "18.3.1", "MIT", _J + "react@18.3.1/umd/react.production.min.js",
                            "licenses/react/LICENSE"),
    _S + "react-dom.min.js": _v("ReactDOM", "18.3.1", "MIT",
                                _J + "react-dom@18.3.1/umd/react-dom.production.min.js",
                                "licenses/react-dom/LICENSE"),
    # Le bundle renvoie a `redoc.standalone.js.LICENSE.txt` : les licences des modules
    # qu'il embarque (dont DOMPurify, Apache-2.0 OU MPL-2.0). Livre sous licenses/.
    _S + "redoc.standalone.js": _v("Redoc", "2.5.3", "MIT", _J + "redoc@2.5.3/bundles/redoc.standalone.js",
                                   "licenses/redoc/LICENSE",
                                   "licenses/redoc/redoc.standalone.js.LICENSE.txt"),
    # Apache-2.0 : le NOTICE amont se redistribue avec le texte de la licence (§4 d).
    _S + "swagger-ui-bundle.js": _v("Swagger UI", "5.32.14", "Apache-2.0",
                                    _J + "swagger-ui-dist@5.32.14/swagger-ui-bundle.js",
                                    "licenses/swagger-ui/LICENSE", "licenses/swagger-ui/NOTICE",
                                    "licenses/swagger-ui/swagger-ui-bundle.js.LICENSE.txt"),
    # La feuille de style embarque normalize.css 7.0.0 (bandeau MIT en tete du fichier).
    _S + "swagger-ui.css": _v("Swagger UI (CSS, inclut normalize.css 7.0.0)", "5.32.14",
                              "Apache-2.0 AND MIT", _J + "swagger-ui-dist@5.32.14/swagger-ui.css",
                              "licenses/swagger-ui/LICENSE", "licenses/swagger-ui/NOTICE",
                              "licenses/normalize.css/LICENSE.md"),
    _S + "tailwind.min.js": _v("Tailwind CSS (Play CDN)", "3.4.17", "MIT",
                               "https://cdn.tailwindcss.com/3.4.17", "licenses/tailwindcss/LICENSE"),
    _S + "vega.min.js": _v("Vega", "5.33.1", "BSD-3-Clause", _J + "vega@5.33.1/build/vega.min.js",
                           "licenses/vega/LICENSE"),
    _S + "vega-lite.min.js": _v("Vega-Lite", "5.23.0", "BSD-3-Clause",
                                _J + "vega-lite@5.23.0/build/vega-lite.min.js",
                                "licenses/vega-lite/LICENSE"),
    _S + "vega-embed.min.js": _v("Vega-Embed", "6.29.0", "BSD-3-Clause",
                                 _J + "vega-embed@6.29.0/build/vega-embed.min.js",
                                 "licenses/vega-embed/LICENSE"),
    # Double licence au choix du distributeur : les deux textes sont livres.
    _S + "vis-network.min.js": _v("vis-network", "9.1.9", "Apache-2.0 OR MIT",
                                  _J + "vis-network@9.1.9/standalone/umd/vis-network.min.js",
                                  "licenses/vis-network/LICENSE-MIT",
                                  "licenses/vis-network/LICENSE-APACHE-2.0"),
    **{_S + "fonts/inter-%d.woff2" % w: _v(
        "Inter", "Google Fonts v20 (latin, police variable)", "OFL-1.1", _INTER, "licenses/inter/OFL.txt")
       for w in (400, 500, 600, 700)},
    **{_S + "fonts/jetbrains-mono-%d.woff2" % w: _v(
        "JetBrains Mono", "Google Fonts v24 (latin, police variable)", "OFL-1.1", _JBM,
        "licenses/jetbrains-mono/OFL.txt")
       for w in (400, 500, 700)},
}

# Fichiers statiques ECRITS PAR NOKIDO (motifs fnmatch, relatifs a la racine). Le garde
# classe par LISTE BLANCHE : un fichier de `static/` qui n'est ni ici ni dans VENDORED
# est NON DECLARE -- jamais presume maison.
PROPRES_STATIC = (
    _S + "hub-compiled.js", _S + "providers.js", _S + "nokido*.js", _S + "nokido*.css",
    _S + "laforge-*.css", _S + "laforge-ds/*",
    _S + "hub_services_live.js", _S + "service_demand.js", _S + "ui_playground.js",
    _S + "clients_oauth.js",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ══ MANIFESTE DE DISTRIBUTION (schema v1) ════════════════════════════════════════════
# Trois sources, et une regle par source pour la SOMME -- une somme absente refuse toujours :
#   depot      fichier du depot, chemin RELATIF ; sha256 + taille epingles et VERIFIES contre
#              l'arbre (texte normalise LF, comme les examens geles : un checkout CRLF reste
#              le meme fichier) ; `--sceller-manifeste` les recalcule (maintenance).
#   url        telechargement https ; sha256 + taille EPINGLES, verifies au telechargement.
#   construit  produit par CE compositeur (liste blanche BUILDERS) ; la somme n'existe qu'au
#              build : le manifeste porte le marqueur EXPLICITE "au_build", et `verifier_lot`
#              exige ensuite la somme dans SHA256SUMS du lot.
# Un pack dont un composant ne peut pas encore etre prouve est `A_EPINGLER` : il liste ce
# qui manque (`[[a_epingler]]`), n'a aucun `[[composant]]` sans somme, et ne se compose pas.
DISTRIBUTION = ROOT / "distribution"
SCHEMA = "nokido-distribution"
VERSION_SCHEMA = 1
AU_BUILD = "au_build"
SOURCES = ("depot", "url", "construit")
# rag_pack_source (owner 20/10) : un pack par SOURCE documentaire = par licence, tar non compresse lisible en mmap.
BUILDERS = {"code": "nokido-{version}-src.tar.gz", "vendor_lock": "vendor.lock",
            "rag_pack": "nokido_knowledge_pack_v{version}.npz",
            "rag_pack_source": "nokido_pack_{famille}_v{version}.tar"}
STATUTS_PACK = ("PRET", "A_EPINGLER")
_CLES_COMPOSANT = {"id", "description", "source", "chemin", "url", "construit", "sha256",
                   "taille", "licence", "obligatoire", "famille", "domaine", "conditions", "preuve"}
_LICENCES_NON_AFFIRMEES = ("NOASSERTION", "INCONNU", "UNKNOWN")
_CLES_REQUISES = ("id", "source", "sha256", "taille", "licence", "obligatoire")
_HEX64 = frozenset("0123456789abcdef")


def _absolu(v: str) -> bool:
    """Chemin absolu de poste (Windows, UNC, POSIX de compte) : interdit dans un livrable."""
    import re
    return bool(re.search(r"(?i)(^|[\s\"'=(])([a-z]:[\\/]|\\\\|/home/|/users/|/root/|/tmp/)", v)) \
        or v.startswith("/")


def sha256_lf(path: Path) -> tuple[str, int]:
    """(sha256, taille) du texte normalise LF ; binaire (NUL ou non-UTF-8) : octets bruts."""
    brut = Path(path).read_bytes()
    try:
        if b"\0" in brut:
            raise UnicodeDecodeError("utf-8", brut, 0, 1, "NUL")
        brut = brut.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    except UnicodeDecodeError:
        pass  # muet-ok : binaire, la somme porte sur les octets tels quels
    return hashlib.sha256(brut).hexdigest(), len(brut)


def _chaines(obj, chemin=""):
    """Toutes les chaines d'une structure TOML lue, avec leur chemin (pour les nommer)."""
    if isinstance(obj, str):
        yield chemin, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _chaines(v, "%s.%s" % (chemin, k) if chemin else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _chaines(v, "%s[%d]" % (chemin, i))


def _lire_toml(chemin: Path, erreurs: list):
    import tomllib
    try:
        with open(chemin, "rb") as fh:
            return tomllib.load(fh)
    except FileNotFoundError:
        erreurs.append("%s : fichier absent" % chemin.name)
    except (tomllib.TOMLDecodeError, OSError) as exc:
        erreurs.append("%s : illisible (%s)" % (chemin.name, exc))
    return None


def _valider_composant(c: dict, ou: str, racine: Path, erreurs: list, avert: list) -> None:
    inconnues = set(c) - _CLES_COMPOSANT
    if inconnues:
        erreurs.append("%s : cle(s) hors schema %s" % (ou, sorted(inconnues)))
    for k in _CLES_REQUISES:
        if k not in c or c[k] in ("", None):
            erreurs.append("%s : champ requis absent : %s" % (ou, k))
    if not isinstance(c.get("obligatoire"), bool):
        erreurs.append("%s : `obligatoire` doit etre vrai ou faux" % ou)
    lic = c.get("licence")
    if isinstance(lic, str) and lic.strip() == "NOASSERTION":
        avert.append("%s : licence NOASSERTION (aucune affirmation de licence)" % ou)
    src, sha, taille = c.get("source"), c.get("sha256"), c.get("taille")
    if src not in SOURCES:
        erreurs.append("%s : source %r hors liste blanche %s" % (ou, src, SOURCES))
        return
    if src == "construit":
        if c.get("construit") not in BUILDERS:
            erreurs.append("%s : constructeur %r inconnu (connus : %s)"
                           % (ou, c.get("construit"), sorted(BUILDERS)))
        if sha != AU_BUILD or taille != AU_BUILD:
            erreurs.append("%s : un composant construit porte sha256 = taille = %r"
                           % (ou, AU_BUILD))
        if c.get("construit") == "rag_pack_source":
            # Source TIERCE redistribuee : sa licence est AFFIRMEE et PROUVEE, sinon elle ne part pas (owner 20/10).
            for k in ("famille", "conditions"):
                if not str(c.get(k) or "").strip():
                    erreurs.append("%s : un pack par source porte `%s`" % (ou, k))
            if not str(c.get("preuve") or "").startswith("https://"):
                erreurs.append("%s : `preuve` de licence en https requise (%r)" % (ou, c.get("preuve")))
            if str(c.get("licence") or "").strip().upper() in _LICENCES_NON_AFFIRMEES:
                erreurs.append("%s : licence d'une source tierce non affirmee (%r)" % (ou, c.get("licence")))
        return
    if not (isinstance(sha, str) and len(sha) == 64 and set(sha) <= _HEX64):
        erreurs.append("%s : sha256 manquante ou mal formee (%r)" % (ou, sha))
    if not (isinstance(taille, int) and not isinstance(taille, bool) and taille > 0):
        erreurs.append("%s : taille manquante ou invalide (%r)" % (ou, taille))
    if src == "url":
        if not str(c.get("url", "")).startswith("https://"):
            erreurs.append("%s : une source url est en https (%r)" % (ou, c.get("url")))
        return
    rel = str(c.get("chemin", ""))
    if not rel or ".." in Path(rel).parts or Path(rel).is_absolute() or _absolu(rel):
        erreurs.append("%s : chemin de depot relatif requis (%r)" % (ou, rel))
        return
    fichier = racine / rel
    if not fichier.is_file():
        erreurs.append("%s : %s absent du depot" % (ou, rel))
        return
    reel, n = sha256_lf(fichier)
    if sha != reel or taille != n:
        erreurs.append("%s : %s a change (sha %s.. / %s octets attendus, %s.. / %s lus) -- "
                       "resceller par --sceller-manifeste" % (ou, rel, str(sha)[:12], taille,
                                                             reel[:12], n))


def valider_manifeste(dossier=None, racine=None) -> dict:
    """Lit et valide TOUT le manifeste. FAIL-CLOSED : la moindre erreur rend ok=False.

    Rend {"ok", "erreurs", "avertissements", "plateformes": {id: [composants]},
          "packs": {id: {"statut", "composants", "a_epingler", "composable"}}}.
    """
    dossier = Path(dossier) if dossier is not None else DISTRIBUTION
    racine = Path(racine) if racine is not None else ROOT
    erreurs: list = []
    avert: list = []
    out = {"ok": False, "erreurs": erreurs, "avertissements": avert, "plateformes": {},
           "packs": {}}
    m = _lire_toml(dossier / "manifest.toml", erreurs)
    if m is None:
        return out
    if m.get("schema") != SCHEMA or m.get("version_schema") != VERSION_SCHEMA:
        erreurs.append("manifest.toml : schema %r v%r inconnu (attendu %s v%d)"
                       % (m.get("schema"), m.get("version_schema"), SCHEMA, VERSION_SCHEMA))
        return out
    docs = {"manifest.toml": m}
    for genre, cle, sous in (("plateforme", "plateformes", "platforms"), ("pack", "packs", "packs")):
        ids = m.get(cle)
        if not isinstance(ids, list) or not ids:
            erreurs.append("manifest.toml : `%s` doit lister au moins un id" % cle)
            continue
        presents = {f.stem for f in (dossier / sous).glob("*.toml")} if (dossier / sous).is_dir() else set()
        for orphelin in sorted(presents - set(ids)):
            erreurs.append("%s/%s.toml : non declare dans manifest.toml (liste blanche)"
                           % (sous, orphelin))
        for i in ids:
            d = _lire_toml(dossier / sous / ("%s.toml" % i), erreurs)
            if d is None:
                continue
            nom = "%s/%s.toml" % (sous, i)
            docs[nom] = d
            if d.get("schema") != "%s/%s" % (SCHEMA, genre) or d.get("version_schema") != VERSION_SCHEMA:
                erreurs.append("%s : schema %r v%r inconnu" % (nom, d.get("schema"),
                                                               d.get("version_schema")))
                continue
            if d.get("id") != i:
                erreurs.append("%s : id %r different du nom de fichier" % (nom, d.get("id")))
            comps = d.get("composant") or []
            vus = set()
            for k, c in enumerate(comps):
                ou = "%s#%s" % (nom, c.get("id", k) if isinstance(c, dict) else k)
                if not isinstance(c, dict):
                    erreurs.append("%s : composant non conforme" % ou)
                    continue
                if c.get("id") in vus:
                    erreurs.append("%s : id de composant en double" % ou)
                vus.add(c.get("id"))
                _valider_composant(c, ou, racine, erreurs, avert)
            if genre == "plateforme":
                if not comps:
                    erreurs.append("%s : une plateforme sans composant ne livre rien" % nom)
                _valider_prerequis(d.get("prerequis"), nom, erreurs)
                out["plateformes"][i] = comps
                continue
            statut, attente = d.get("statut"), d.get("a_epingler") or []
            if statut not in STATUTS_PACK:
                erreurs.append("%s : statut %r hors liste blanche %s" % (nom, statut, STATUTS_PACK))
            elif statut == "PRET" and (not comps or attente):
                erreurs.append("%s : un pack PRET a des composants et rien a epingler" % nom)
            elif statut == "A_EPINGLER" and not attente:
                erreurs.append("%s : un pack A_EPINGLER dit ce qui manque ([[a_epingler]])" % nom)
            for a in attente:
                if not (isinstance(a, dict) and a.get("id") and a.get("raison")):
                    erreurs.append("%s : une entree a_epingler porte un id et une raison" % nom)
            for p in d.get("plateformes") or []:
                if p not in (m.get("plateformes") or []):
                    erreurs.append("%s : plateforme %r non declaree" % (nom, p))
            out["packs"][i] = {"statut": statut, "composants": comps, "a_epingler": attente,
                               "composable": statut == "PRET"}
    for nom, d in docs.items():
        for ou, v in _chaines(d):
            if _absolu(v) and not v.startswith("https://"):
                erreurs.append("%s : chemin absolu interdit dans un livrable (%s = %r)"
                               % (nom, ou, v[:80]))
    out["ok"] = not erreurs
    return out


def _valider_prerequis(prerequis, nom: str, erreurs: list) -> None:
    """Les prerequis cites existent dans le registre `forge_install_prerequis` (une seule source)."""
    if prerequis is None:
        return
    try:
        from nokido_agent.app.forge_install_prerequis import PREREQUIS
        connus = {e["cle"] for e in PREREQUIS}
    except Exception as exc:  # noqa: BLE001 - registre illisible : on refuse, on ne devine pas
        erreurs.append("%s : registre des prerequis illisible (%s)" % (nom, type(exc).__name__))
        return
    for p in prerequis:
        if p not in connus:
            erreurs.append("%s : prerequis %r absent de forge_install_prerequis.PREREQUIS" % (nom, p))


def sceller_manifeste(dossier=None, racine=None) -> dict:
    """MAINTENANCE : recalcule sha256 + taille des composants `depot`, en place, sans rien d'autre.

    Reecrit uniquement les lignes `sha256 =` / `taille =` des blocs `[[composant]]` dont la
    source est `depot` : commentaires et ordre sont conserves. Ne touche JAMAIS une source
    `url` (une somme epinglee se verifie, elle ne se recalcule pas)."""
    import re
    dossier = Path(dossier) if dossier is not None else DISTRIBUTION
    racine = Path(racine) if racine is not None else ROOT
    changes = []
    for f in sorted(list(dossier.glob("platforms/*.toml")) + list(dossier.glob("packs/*.toml"))):
        lignes = f.read_text(encoding="utf-8").splitlines(keepends=True)
        blocs, courant = [], None
        for i, l in enumerate(lignes):
            if l.strip().startswith("["):
                courant = {"debut": i, "entete": l.strip(), "cles": {}}
                blocs.append(courant)
            elif courant is not None:
                m = re.match(r'\s*(\w+)\s*=\s*(.+?)\s*$', l)
                if m:
                    courant["cles"][m.group(1)] = (i, m.group(2))
        for b in blocs:
            cles = b["cles"]
            if b["entete"] != "[[composant]]" or cles.get("source", (0, ""))[1] != '"depot"':
                continue
            rel = cles.get("chemin", (0, '""'))[1].strip('"')
            if not rel or not (racine / rel).is_file():
                continue
            sha, n = sha256_lf(racine / rel)
            for cle, val in (("sha256", '"%s"' % sha), ("taille", str(n))):
                if cle in cles:
                    i = cles[cle][0]
                    nouveau = re.sub(r"=\s*.+?(\s*)$", "= %s\\1" % val, lignes[i], count=1)
                    if nouveau != lignes[i]:
                        lignes[i] = nouveau
                        changes.append("%s : %s %s" % (f.name, rel, cle))
        f.write_text("".join(lignes), encoding="utf-8")
    return {"changes": changes}


def verifier_lot(
    out_dir: Path,
    version: str,
    manifeste: dict | None = None,
    racine=None,
    packs_sources: bool = True,
    *,
    exiger_vex: bool = False,
    expected_vex_sha256: str | None = None,
    lock_paths: list[Path] | None = None,
    provenance: dict | Path | None = None,
    sast_alerts: dict | list | Path | None = None,
    sast_tri_path: Path | None = None,
    public_jwks: dict | None = None,
) -> dict:
    """Le LOT construit tient-il le manifeste ? Fail-closed.

    * chaque composant `construit` obligatoire est present ET liste dans SHA256SUMS avec sa
      somme reelle (la somme « au_build » doit exister au build) ;
    * si un document OpenVEX est present (ou `exiger_vex=True`), il est valide par
      `verifier_document_openvex`, frais par rapport aux locks (VEX-FRAIS-001), lie au sujet de
      provenance (VEX-SUJET-001), et sa signature DSSE est verifiee (VEX-SIGN-001) ;
    * si `sast_alerts` est fourni, le tri SAST est verifie (SAST-FLUX-002) ;
    * aucun fichier texte du lot, ni aucun nom de membre d'archive, ne porte le chemin du
      CHECKOUT (le poste qui construit ne fuit pas dans ce qu'il livre).
    """
    out_dir = Path(out_dir)
    racine = Path(racine) if racine is not None else ROOT
    man = manifeste if manifeste is not None else valider_manifeste()
    erreurs: list = []
    sommes = {}
    try:
        for l in (out_dir / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
            if l.strip():
                h, _, nom = l.partition("  ")
                sommes[nom.strip()] = h.strip()
    except OSError as exc:
        erreurs.append("SHA256SUMS illisible (%s)" % exc)
    for comps in list(man.get("plateformes", {}).values()):
        for c in comps:
            if c.get("source") != "construit" or not c.get("obligatoire"):
                continue
            nom = BUILDERS.get(c.get("construit"), "").format(version=version)
            f = out_dir / nom
            if not f.is_file():
                erreurs.append("%s : %s absent du lot" % (c.get("id"), nom))
            elif sommes.get(nom) != sha256_file(f):
                erreurs.append("%s : somme de %s absente ou fausse dans SHA256SUMS"
                               % (c.get("id"), nom))
    # 20/10 (GREEN OPENCODE_GPTOSS 53f28d7f2, corrige) : chaque `rag_pack_source` OBLIGATOIRE du pack knowledge tient
    # dans le lot avec sa somme. Sans ce controle une release sortait sans AUCUN de ces packs, sans erreur. Il ne
    # s'eteint que DIT (`packs_sources=False`, repetition --skip-packs-sources), jamais selon la forme de l'appel.
    if packs_sources:
        for c in (man.get("packs", {}).get("knowledge", {}).get("composants") or []):
            if c.get("construit") != "rag_pack_source" or not c.get("obligatoire"):
                continue
            nom = nom_pack_source(c.get("famille"), version)
            f = out_dir / nom
            if not f.is_file():
                erreurs.append("%s : %s absent du lot" % (c.get("id"), nom))
            elif sommes.get(nom) != sha256_file(f):
                erreurs.append("%s : somme de %s absente ou fausse dans SHA256SUMS" % (c.get("id"), nom))

    vex_path = out_dir / f"nokido-{version}.vex.json"
    if exiger_vex and not vex_path.is_file():
        erreurs.append("VEX-GEN-001 : %s absent du lot" % vex_path.name)
    elif vex_path.is_file():
        try:
            vex_doc = json.loads(vex_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            erreurs.append("VEX illisible (%s)" % type(exc).__name__)
            vex_doc = None
        if isinstance(vex_doc, dict):
            attendu_sha = expected_vex_sha256
            if attendu_sha is None:
                code_nom = BUILDERS["code"].format(version=version)
                if code_nom in sommes:
                    attendu_sha = sommes[code_nom]
            erreurs.extend(
                verifier_document_openvex(
                    vex_doc,
                    expected_sha256=attendu_sha,
                    require_scanner=exiger_vex,
                )
            )
            if provenance is not None:
                erreurs.extend(verifier_egalite_sujet_vex_provenance(vex_doc, provenance))
            if lock_paths is not None or exiger_vex or isinstance(vex_doc.get("scanner"), dict):
                erreurs.extend(
                    verifier_fraicheur_vex(
                        vex_doc,
                        racine,
                        lock_paths=lock_paths,
                        vex_path=vex_path,
                    )
                )
            dsse_path = out_dir / f"nokido-{version}.vex.dsse.json"
            if dsse_path.is_file() or public_jwks is not None:
                if not dsse_path.is_file():
                    erreurs.append("VEX-SIGN-001 : enveloppe DSSE absente (%s)" % dsse_path.name)
                else:
                    try:
                        dsse_doc = json.loads(dsse_path.read_text(encoding="utf-8"))
                    except (OSError, ValueError) as exc:
                        erreurs.append("VEX-SIGN-001 : enveloppe DSSE illisible (%s)" % type(exc).__name__)
                        dsse_doc = None
                    if dsse_doc is not None:
                        jwks_effectifs = public_jwks
                        if jwks_effectifs is None:
                            pub_jwk_path = out_dir / f"nokido-{version}.vex.pub.jwk.json"
                            if pub_jwk_path.is_file():
                                try:
                                    jwks_effectifs = json.loads(pub_jwk_path.read_text(encoding="utf-8"))
                                except (OSError, ValueError):
                                    jwks_effectifs = None
                        if jwks_effectifs is None:
                            erreurs.append("VEX-SIGN-001 : cle publique absente pour verifier la signature VEX")
                        else:
                            signed_doc, motif_sig = verifier_signature_vex(dsse_doc, jwks_effectifs)
                            if motif_sig:
                                erreurs.append("VEX-SIGN-001 : %s" % motif_sig)
                            elif signed_doc != vex_doc:
                                erreurs.append("VEX-SIGN-001 : document VEX incoherent avec l'enveloppe DSSE signee")

    if sast_alerts is not None:
        try:
            erreurs.extend(verifier_tri_sast(sast_alerts, tri_path=sast_tri_path))
        except ValueError as exc:
            erreurs.append(str(exc))

    erreurs.extend(chemins_du_checkout(out_dir, racine))
    return {"ok": not erreurs, "erreurs": erreurs}


def chemins_du_checkout(out_dir, racine=None) -> list:
    """Fichiers du lot (texte, ou noms de membres d'archive) portant le chemin du CHECKOUT.

    Extrait de `verifier_lot` le 15/12 : `forge_dist_publish` le rejoue sur le lot FINAL, apres
    `write_dist_manifest` -- verifier_lot tourne avant le manifeste et ne pouvait pas le voir.
    """
    import tarfile
    out_dir = Path(out_dir)
    racine = Path(racine) if racine is not None else ROOT
    erreurs: list = []
    # Le chemin tel quel, en / et en \\, et SANS sa racine de volume : un membre d'archive
    # ne porte jamais de « / » initial ni de lecteur (tar les retire) -- « home/u/nokido/x ».
    posix = racine.as_posix()
    # + la forme ECHAPPEE JSON (2026-10-02, report sous Windows) : json.dumps double les « \ »
    # -- « C:\\Users\\... » -- et un manifeste JSON portant le chemin Windows passait inapercu.
    marques = {str(racine), posix, str(racine).replace("/", "\\"),
               posix.split(":", 1)[-1].lstrip("/"),
               json.dumps(str(racine))[1:-1]}
    marques = {m for m in marques if len(m) > 3 and ("/" in m or "\\" in m)}
    for f in sorted(out_dir.iterdir()):
        if not f.is_file():
            continue
        if f.name.endswith((".tar.gz", ".tgz")):
            try:
                with tarfile.open(f) as t:
                    noms = t.getnames()
            except (tarfile.TarError, OSError) as exc:
                erreurs.append("%s : archive illisible (%s)" % (f.name, exc))
                continue
            texte = "\n".join(noms)
        elif f.suffix == ".zip":
            with zipfile.ZipFile(f) as z:
                texte = "\n".join(z.namelist())
        else:
            texte = f.read_bytes().decode("utf-8", errors="replace")
        for m in marques:
            if m in texte:
                erreurs.append("%s : porte le chemin du checkout (%s)" % (f.name, m))
                break
    return erreurs


def build_code_tarball(out_dir: Path, version: str, branch: str, repo: Path | None = None) -> Path:
    """git archive de <branch> dans <repo> (defaut : ce depot) -> tar.gz.

    `repo` : pour une release du DIST, c'est le clone dist et `branch` son
    commit D. Mesure du 2026-09-30 : archiver la SOURCE contournait la politique
    publique et la generisation que porte le depot dist -- le tarball v0.20.2
    joint a la release contenait 186 chemins bloques (dont docs/ip/**) et 421
    fichiers a marqueurs machine, a cote d'un depot propre.

    `-c safe.directory=*` : SANS lui, cette commande meurt en « detected dubious
    ownership » des qu'elle tourne sous un compte qui n'est pas le proprietaire
    du depot -- c'est-a-dire dans TOUT job detache. Mesure du 2026-09-20 : exit
    128 au milieu d'une promotion, APRES que le commit dist et le tag avaient
    deja ete poses. `forge_dist_publish.sync_snapshot` porte ce drapeau depuis
    la veille ; il manquait ICI, et un contrat tenu d'un seul cote n'est pas un
    contrat. La portee reste locale a cet appel (`-c`), jamais `--global`.
    """
    dest = out_dir / f"nokido-{version}-src.tar.gz"
    depot = Path(repo) if repo else ROOT
    print(f"[code] git archive {branch} ({depot}) -> {dest.name}")
    r = subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(depot), "archive",
         "--format=tar.gz", f"--prefix=nokido-{version}/", branch,
         "-o", str(dest)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        # `check=True` seul rendait « exit status 128 » et RIEN d'autre : le
        # message de git etait perdu, et il a fallu DEDUIRE la cause au lieu de
        # la lire. Un echec doit dire pourquoi, sinon il coute une enquete.
        raise SystemExit(
            "[code] git archive ECHEC (rc=%d) sur %s :\n  %s"
            % (r.returncode, branch, (r.stderr or r.stdout or "").strip()[:400]))
    return dest


def _relire_par_l_importeur_du_dist(pack: Path, depot: Path) -> int:
    """Le pack construit est RELU par l'importeur que l'utilisateur executera : celui du dist publie (pas celui de
    l'atelier, qui peut avoir avance). Mesure 0.20.12 (16/10) : le pack natif declarait `.../3-natif`, l'importeur
    livre dans la meme version ne lisait que `.../2` -- « format inconnu », RAG vide chez l'utilisateur, vu
    seulement APRES publication. Illisible ou importeur absent -> refus, et le pack est mis de cote (`.refuse`) :
    un upload du dossier d'assets ne peut plus l'emporter."""
    import importlib.util

    src = depot / "tools" / "forge_knowledge_pack_import.py"

    def _refus(raison: str):
        refuse = pack.with_name(pack.name + ".refuse")
        pack.replace(refuse)
        raise SystemExit("[rag] pack REFUSE : %s -- l'importeur que l'utilisateur executera ne le lit pas. "
                         "Pack mis de cote : %s" % (raison, refuse.name))

    if not src.is_file():
        _refus("importeur absent du dist (tools/forge_knowledge_pack_import.py)")
    spec = importlib.util.spec_from_file_location("kp_import_du_dist", src)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
        lu = mod.lire_pack(pack)
    except Exception as e:  # toute raison de ne pas lire est un refus, DIT avec sa cause
        _refus("%s: %s" % (type(e).__name__, e))
    n = len((lu or {}).get("texts") or [])
    print(f"[rag] relu par l'importeur du dist : {n} fragments")
    return n


# Snapshot de REPETITION ou le pack candidat a ete construit (dist_promotion.ESSAI) : le commit du candidat s'y resout.
DEPOTS_CANDIDATS = (Path(r"C:/tmp/nokido-dist-essai"),)
# Ou --pack-seul pose le candidat (out_dir par defaut de main) ; la promotion ecrit AILLEURS (--out de forge_dist_publish).
DOSSIERS_PACK_CANDIDAT = (("C:/tmp" if sys.platform == "win32" else "/tmp") + "/laforge-release/v{version}",)


def _arbre(depot, ref: str) -> str:
    r = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(depot), "rev-parse", "--verify", "-q",
                        "%s^{tree}" % ref], capture_output=True, text=True, errors="replace")
    return r.stdout.strip() if r.returncode == 0 else ""


def pack_reutilisable(pack, depot, version: str, depots_connus=()) -> tuple:
    """(True, "") si le pack existe, porte `version`, et que son `dist_commit` -- resolu dans `depot` ou un des
    `depots_connus` -- a le MEME ARBRE git que HEAD de `depot` ; sinon (False, raison DITE). La cle est l'arbre : la
    promotion cree un commit de snapshot neuf au contenu identique (21/10, 7042a7e4 des deux cotes).
    NR test_release_pack_candidat_repris_nr."""
    import numpy as np

    pack = Path(pack)
    if not pack.is_file():
        return False, "pack absent : %s" % pack
    try:
        with np.load(pack) as z:
            manifest = json.loads(z["meta"].tobytes().decode("utf-8")).get("manifest") or {}
    except Exception as e:  # noqa: BLE001 -- un manifeste illisible n'est jamais repris
        return False, "manifeste illisible (%s)" % type(e).__name__
    if manifest.get("version") != version:
        return False, "version du pack %r != %r" % (manifest.get("version"), version)
    cible, commit = _arbre(depot, "HEAD"), str(manifest.get("dist_commit") or "")
    for d in [depot, *depots_connus]:
        arbre = _arbre(d, commit) if commit else ""
        if arbre:
            return (True, "") if arbre == cible else (
                False, "arbre du pack %s != arbre publie %s" % (arbre[:12], cible[:12]))
    return False, "dist_commit %r introuvable dans %d depot(s)" % (commit[:12], 1 + len(depots_connus))


def build_rag_pack(out_dir: Path, version: str, depot=None, depots_connus=DEPOTS_CANDIDATS, cache_pack=None) -> Path:
    """Knowledge Pack ESSENTIEL : fragments PROUVES publics, prouves contre le clone du dist.

    Historique (2026-10-07) : ce constructeur appelait `forge_knowledge_pack.export_pack`, qui exporte TOUS les
    fragments vectorises de la base (8,6 M dans 423 domaines) : sessions, memoire de l'owner, veilles sous droits
    d'auteur. Refuse le jour meme (ff0f31bd6), jamais publie. Il n'appelle plus que
    `forge_knowledge_pack_export.export_pack`, dont le critere exige que chaque texte se retrouve mot pour mot dans
    un fichier publie du DEPOT PUBLIC -- d'ou `depot` obligatoire : sans clone du dist, rien a prouver, refus.

    2026-10-15 (decision owner, apres mesure) : la release construit le pack NATIF (`export_pack_natif`). Le pack
    selection v0.20.11 etait troue (509 des 604 .md publies sans fragment, README/CHANGELOG/wiki absents) : il ne
    rendait que ce que le RAG prive avait deja ingere. Le natif decoupe l'arbre publie lui-meme, vectorise par
    bge-m3 local (:8099) SEUL, et REFUSE de sortir si un essentiel n'a aucun fragment.
    """
    if depot is None:
        raise SystemExit("[rag] pack refuse : il se prouve contre le clone du dist (--repo), absent ici. "
                         "Relancer avec --repo <clone du dist>, ou --skip-pack.")
    from nokido_agent.tools import forge_knowledge_pack_export as kpe

    dest = out_dir / BUILDERS["rag_pack"].format(version=version)
    for gabarit in ([] if dest.is_file() else DOSSIERS_PACK_CANDIDAT):  # 21/10 : le candidat vit dans le dossier --pack-seul
        cand = Path(gabarit.format(version=version)) / dest.name
        if cand.is_file() and cand.resolve() != dest.resolve() and pack_reutilisable(cand, depot, version, depots_connus)[0]:
            import shutil
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cand, dest)
            print(f"[rag] pack candidat copie depuis {cand.parent}")
            break
    ok, raison = pack_reutilisable(dest, depot, version, depots_connus)
    if ok:  # 21/10 : ne pas revectoriser 42 k fragments d'un contenu identique, deja relu et essaye
        print(f"[rag] pack candidat REPRIS : {dest.name} (arbre identique au dist publie, aucune revectorisation)")
        _relire_par_l_importeur_du_dist(dest, Path(depot))
        return dest
    print(f"[rag] pack reconstruit ({raison})")
    print(f"[rag] pack natif -> {dest.name} (arbre publie de {Path(depot).name}, bge-m3 local)")
    stats = kpe.export_pack_natif(dist=Path(depot), output=dest, version=version, cache_pack=cache_pack)
    print(f"[rag] {stats['retenus']} fragments ({stats.get('depuis_cache', 0)} repris du cache), "
          f"{dest.stat().st_size / 1e6:.1f} MB, sha256 {stats['sha256'][:12]}")
    _relire_par_l_importeur_du_dist(dest, Path(depot))
    return dest


def nom_pack_source(famille, version: str) -> str:
    """Nom de l'asset d'un pack par source -- UN seul calcul pour la construction, le lot et les NR (20/10)."""
    from nokido_agent.tools import forge_knowledge_pack_export as kpe
    return BUILDERS["rag_pack_source"].format(famille=kpe.slug_famille(str(famille or "")), version=version)


def build_rag_packs_sources(out_dir: Path, version: str, man: dict | None = None, base=None) -> list:
    """Construit en UN passage les packs par source (rag_pack_source) OBLIGATOIRES du pack knowledge ; une source
    declaree a 0 fragment REFUSE la release (GREEN OPENCODE_GPTOSS 53f28d7f2, decisions owner 20/10)."""
    from nokido_agent.tools import forge_knowledge_pack_export as kpe

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    man = valider_manifeste() if man is None else man
    composants = man.get("packs", {}).get("knowledge", {}).get("composants") or []
    sources = [c for c in composants if c.get("construit") == "rag_pack_source" and c.get("obligatoire")]
    if not sources:
        return []
    stats = kpe.exporter_sources(Path(base) if base is not None else kpe.base_rag(), sources, out_dir, version)
    tars = []
    for c in sources:
        s = stats.get(str(c.get("famille") or ""))
        if not s or not s.get("retenus"):
            raise SystemExit("[packs] REFUS : aucun fragment pour la source declaree %s (%s)"
                             % (c.get("famille"), c.get("id")))
        tars.append(Path(s["out_path"]))
    return tars


def write_vendor_lock(dest=None) -> Path:
    """vendor.lock = provenance (path/source/version/sha) des bundles vendorises.

    `dest` separe DEUX roles qui etaient confondus :

    - sans `dest`, on ecrit a la racine du depot. C'est le chemin de MAINTENANCE
      (`--vendor-lock-only`), lance deliberement par quelqu'un qui a le droit
      d'ecrire la, pour rafraichir un fichier TRACKE.
    - avec `dest`, on ecrit dans le LOT de release. C'est le chemin de
      CONSTRUCTION, et il ne doit RIEN muter de la source.

    Mesure du 2026-09-20 : appelee sans destination au milieu d'une promotion,
    cette fonction ecrivait a la racine du depot source. PermissionError sous le
    compte d'un job detache -- mais le probleme de fond n'est pas le droit :
    c'est qu'un build qui REECRIT SON ENTREE n'est pas reproductible, et que
    `build = snapshot(S)` perd son sens des qu'on touche a l'arbre de travail.
    """
    entries = []
    for rel, meta in VENDORED.items():
        fp = ROOT / rel
        if not fp.exists():
            print(f"[vendor] WARN missing {rel}")
            continue
        entree = {"path": rel}
        # composant / licence / textes : absents des anciennes entrees, on n'invente rien.
        for cle in ("composant", "version", "licence", "source", "licence_texte"):
            if cle in meta:
                entree[cle] = meta[cle]
        entree["sha256"] = sha256_file(fp)
        entree["bytes"] = fp.stat().st_size
        entries.append(entree)
    lock = {
        "_comment": "Provenance of vendored frontend bundles kept in-repo "
                    "(offline/sovereign). SHA256 is the pin. Regenerate via "
                    "tools/forge_release_assets.py --vendor-lock-only.",
        "vendored": entries,
        "propres": list(PROPRES_STATIC),
    }
    dest = Path(dest) if dest else (ROOT / "vendor.lock")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    print(f"[vendor] wrote {dest} ({len(entries)} bundles)")
    return dest


def write_sha256sums(out_dir: Path, assets: list) -> Path:
    dest = out_dir / "SHA256SUMS"
    lines = [f"{sha256_file(a)}  {a.name}" for a in assets if a and a.exists()]
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[sums] wrote {dest} ({len(lines)} assets)")
    return dest


CHAINE_LOCALE = "LOCAL_SHA256SUMS_SANS_PROVENANCE_SLSA"


def revendications_l3_illegitimes(manifeste: dict) -> list:
    """Noms des artefacts sans chaine de preuve nommee, ou locaux revendiquant un niveau SLSA."""
    return [a.get("name", "?") for a in manifeste.get("assets", [])
            if not a.get("chaine_de_preuve")
            or (a.get("chaine_de_preuve") == CHAINE_LOCALE and a.get("slsa_level"))]


LICENCE_PROJET = {"licence": "AGPL-3.0-or-later", "preuve": "LICENSE"}
LICENCE_NON_AFFIRMEE = "NOASSERTION"


def licences_des_artefacts(version: str, man: dict | None, projet=()) -> dict:
    """OSPS-LE-02.02 : nom d'artefact -> {licence, preuve}. Liste BLANCHE : les packs d'apres le manifeste
    knowledge (distribution/packs/knowledge.toml), les artefacts du projet nommes par l'appelant ; tout autre
    artefact sort NOASSERTION au manifeste, jamais une licence supposee. NR test_release_manifeste_licence_par_artefact_nr."""
    table = {Path(p).name: dict(LICENCE_PROJET) for p in projet if p}
    for c in (man or {}).get("packs", {}).get("knowledge", {}).get("composants") or []:
        licence = str(c.get("licence") or "").strip()
        if not licence or licence.upper() == LICENCE_NON_AFFIRMEE:
            continue
        if c.get("construit") == "rag_pack":
            nom = BUILDERS["rag_pack"].format(version=version)
        elif c.get("construit") == "rag_pack_source" and str(c.get("famille") or "").strip():
            nom = nom_pack_source(c["famille"], version)
        else:
            continue
        table[nom] = {"licence": licence, "preuve": str(c.get("preuve") or LICENCE_PROJET["preuve"])}
    return table


def write_manifest(out_dir: Path, version: str, branch: str, assets: list, licences: dict | None = None) -> Path:
    dest = out_dir / "RELEASE_MANIFEST.json"
    licences = licences or {}
    inconnue = {"licence": LICENCE_NON_AFFIRMEE, "preuve": ""}
    manifest = {
        "version": version,
        "branch": branch,
        "built_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "assets": [
            {"name": a.name, "bytes": a.stat().st_size, "sha256": sha256_file(a),
             "chaine_de_preuve": CHAINE_LOCALE,
             "licence": licences.get(a.name, inconnue)["licence"],
             "preuve_licence": licences.get(a.name, inconnue)["preuve"]}
            for a in assets if a and a.exists()
        ],
    }
    dest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"[manifest] wrote {dest}")
    return dest


def print_upload_help(out_dir: Path, version: str) -> None:
    tag = f"v{version}"
    print("\n" + "=" * 68)
    print("  ASSETS READY — upload manually (needs auth / your session)")
    print("=" * 68)
    print(f"  Dir : {out_dir}")
    print("\n  GitHub Release (secondary access point) :")
    print(f"    gh release create {tag} {out_dir}/* "
          f"--repo user/laforge-dist --title '{tag}' --notes-file -")
    print("\n  Codeberg (sovereign source of truth) :")
    print("    # create repos laforge-dist (code) + laforge-rag (pack) once, then :")
    print(f"    # attach assets to the Codeberg release for tag {tag}")
    print("=" * 68)


OPENVEX_CONTEXT = "https://openvex.dev/ns/v0.2.0"
RELEASE_AUTHOR_VEX = "nokido-agent[bot]"
VEX_DSSE_PAYLOAD_TYPE = "application/vnd.openvex+json"
LOCK_FILES_VEX = (
    "requirements.txt",
    "requirements-organisme.txt",
    "requirements-ci.lock",
    "requirements.nokido_py314.lock",
)
OPENVEX_STATUSES = frozenset({
    "not_affected",
    "affected",
    "fixed",
    "under_investigation",
})
OPENVEX_JUSTIFICATIONS = frozenset({
    "component_not_present",
    "vulnerable_code_not_present",
    "vulnerable_code_not_in_execute_path",
    "vulnerable_code_cannot_be_controlled_by_adversary",
    "inline_mitigations_already_exist",
})
SAST_TRI_STATUSES = frozenset({
    "fixed",
    "false_positive",
    "won't_fix",
    "used_in_tests",
    "mitigated",
    "dismissed",
})
SAST_SEVERITES_BLOQUANTES = frozenset({"critical", "high", "error"})


def _cle_vex_pem() -> str:
    """VEX-SIGN-001 : cle PEM de signature VEX, lue par le COFFRE (forge_secrets.get_secret).

    Jamais os.environ directement (cliquet « secrets hors coffre » + golden laforge-cloud-secret-from-env,
    CI b2c7efa81 du 20/12) : get_secret sert l'environnement en DERNIER recours, ce qui couvre le
    runner GitHub (secret injecte en env) sans contourner une rotation faite au coffre."""
    try:
        from nokido_agent.app.forge_secrets import get_secret
    except ImportError:
        from forge_secrets import get_secret
    return (get_secret("NOKIDO_VEX_SIGNING_KEY") or "").strip()


def _signature_hub():
    """Importe forge_signature_hub depuis app/ quel que soit le point d'entree."""
    try:
        from nokido_agent.app import forge_signature_hub as mod
        return mod
    except ImportError:
        import forge_signature_hub as mod
        return mod


def _parse_iso_utc(texte: str) -> datetime.datetime:
    """Parse un horodatage ISO-8601 avec fuseau horaire et le normalise en UTC."""
    if not isinstance(texte, str) or not texte.strip():
        raise ValueError("horodatage vide ou non texte")
    dt = datetime.datetime.fromisoformat(texte.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("horodatage sans fuseau horaire UTC (%r)" % texte)
    return dt.astimezone(datetime.timezone.utc)


def charger_justifications_vex(chemin: Path | None = None) -> dict[str, dict]:
    """Charge et valide les justifications humaines OpenVEX depuis TOML."""
    cible = chemin or (Path(__file__).resolve().parent.parent / "config" / "vex_justifications.toml")
    if not cible.exists():
        return {}
    data = tomllib.loads(cible.read_text(encoding="utf-8"))
    vulns = data.get("vulnerabilities", {})
    if not isinstance(vulns, dict):
        raise ValueError("Section [vulnerabilities] invalide dans vex_justifications.toml")
    for vid, entry in vulns.items():
        if not isinstance(entry, dict):
            raise ValueError(f"Entree VEX invalide pour {vid}")
        status = entry.get("status")
        if status not in OPENVEX_STATUSES:
            raise ValueError(f"Statut VEX invalide pour {vid}: {status!r}")
        if status == "not_affected":
            justif = entry.get("justification")
            if justif not in OPENVEX_JUSTIFICATIONS:
                raise ValueError(
                    f"Justification OpenVEX obligatoire et normalisee pour {vid} (not_affected), recu: {justif!r}"
                )
            if not str(entry.get("proof") or "").strip():
                raise ValueError(f"Pointeur de preuve (proof) obligatoire pour {vid} (not_affected, VEX-JUSTIF-001)")
    return vulns


def extraire_vulnerabilites_pip_audit(rapports: dict[str, dict | None]) -> list[dict]:
    """Extrait et dedoublonne par identifiant les vulnerabilites depuis des rapports JSON pip-audit.

    Fail-closed (VEX-GEN-001, UNKNOWN != NO) : un rapport absent, illisible, ou contenant un paquet
    saute (`skip_reason` sans resolution `audite_comme`) leve ValueError.
    """
    if not isinstance(rapports, dict) or not rapports:
        raise ValueError("VEX-GEN-001 : aucun rapport pip-audit fourni")

    par_id: dict[str, dict] = {}
    for nom_lock, rapport in sorted(rapports.items()):
        if not isinstance(rapport, dict) or not isinstance(rapport.get("dependencies"), list):
            raise ValueError(f"VEX-GEN-001 : rapport pip-audit illisible ou invalide pour {nom_lock}")
        for dep in rapport["dependencies"]:
            if not isinstance(dep, dict):
                raise ValueError(f"VEX-GEN-001 : entree dependance invalide dans {nom_lock}")
            pkg = str(dep.get("name") or "").strip()
            if not pkg:
                raise ValueError(f"VEX-GEN-001 : nom de dependance absent dans {nom_lock}")
            if "skip_reason" in dep and not dep.get("audite_comme"):
                raise ValueError(
                    f"VEX-GEN-001 : paquet {pkg} non audite ({dep.get('skip_reason')}) dans {nom_lock}"
                )
            ver = str(dep.get("version") or "").strip()
            for v in (dep.get("vulns") or []):
                if not isinstance(v, dict):
                    raise ValueError(f"VEX-GEN-001 : entree vuln invalide pour {pkg} dans {nom_lock}")
                vid = str(v.get("id") or "").strip()
                if not vid:
                    raise ValueError(f"VEX-GEN-001 : identifiant de vulnerabilite absent pour {pkg} dans {nom_lock}")
                cible = par_id.get(vid)
                paire = (pkg.lower(), ver)
                if cible is None:
                    par_id[vid] = {
                        "id": vid,
                        "package": pkg,
                        "version": ver,
                        "packages": [paire],
                        "fix_versions": list(v.get("fix_versions") or []),
                        "aliases": list(v.get("aliases") or []),
                    }
                else:
                    if paire not in cible["packages"]:
                        cible["packages"].append(paire)
                    for fv in (v.get("fix_versions") or []):
                        if fv not in cible["fix_versions"]:
                            cible["fix_versions"].append(fv)
                    for al in (v.get("aliases") or []):
                        if al not in cible["aliases"]:
                            cible["aliases"].append(al)
    return [par_id[k] for k in sorted(par_id)]


def executer_scan_pip_audit(
    racine: Path,
    locks: tuple[str, ...] | list[str] = LOCK_FILES_VEX,
    *,
    executer=subprocess.run,
    rapports_dir: Path | None = None,
    timestamp: str | None = None,
) -> tuple[list[dict], dict]:
    """Execute pip-audit (ou lit des rapports JSON pre-calcules) sur les locks de la release.

    Retourne `(vulnerabilites, scanner_meta)` ou `scanner_meta` date et cite le scanner et les
    empreintes sha256 des locks scannes (chemins relatifs, jamais de chemin de poste).
    """
    racine = Path(racine)
    ts = timestamp or datetime.datetime.now(datetime.timezone.utc).isoformat()
    _parse_iso_utc(ts)

    presents: list[tuple[str, Path]] = []
    for rel in locks:
        p = Path(rel)
        cible = p if p.is_absolute() else (racine / p)
        if cible.is_file():
            cle = p.as_posix() if not p.is_absolute() else cible.name
            presents.append((cle, cible))
    if not presents:
        raise ValueError("VEX-GEN-001 : aucun fichier lock trouve sous la racine pour le scan VEX")

    rapports: dict[str, dict | None] = {}
    lock_hashes: dict[str, str] = {}

    with tempfile.TemporaryDirectory() as td:
        for cle, lock_path in presents:
            lock_hashes[cle] = sha256_file(lock_path)
            if rapports_dir is not None:
                rapport_path = Path(rapports_dir) / f"{cle}.json"
                if not rapport_path.is_file():
                    rapport_path = Path(rapports_dir) / f"{lock_path.name}.json"
                try:
                    rapports[cle] = json.loads(rapport_path.read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    raise ValueError(f"VEX-GEN-001 : rapport pip-audit illisible pour {cle} ({type(exc).__name__})") from exc
                continue

            sortie_json = Path(td) / f"{lock_path.name}.json"
            cmd = [
                sys.executable,
                "-m",
                "pip_audit",
                "--no-deps",
                "--disable-pip",
                "--cache-dir",
                str(Path(td) / "cache"),
                "--progress-spinner",
                "off",
                "-r",
                str(lock_path),
                "-f",
                "json",
                "-o",
                str(sortie_json),
            ]
            try:
                res = executer(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=600,
                )
            except Exception as exc:
                raise ValueError(f"VEX-GEN-001 : echec lancement pip-audit sur {cle} ({type(exc).__name__})") from exc
            if not sortie_json.is_file():
                rc = getattr(res, "returncode", "?")
                raise ValueError(f"VEX-GEN-001 : pip-audit n'a produit aucun rapport pour {cle} (rc={rc})")
            try:
                rapports[cle] = json.loads(sortie_json.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise ValueError(f"VEX-GEN-001 : JSON pip-audit invalide pour {cle} ({type(exc).__name__})") from exc

    vulns = extraire_vulnerabilites_pip_audit(rapports)
    scanner_meta = {
        "tool": "pip-audit",
        "executed_at": ts,
        "locks": lock_hashes,
    }
    return vulns, scanner_meta


def generer_document_openvex(
    version: str,
    vulnerabilites: list[dict],
    justifications: dict[str, dict] | None = None,
    *,
    product_sha256: str | None = None,
    author: str = RELEASE_AUTHOR_VEX,
    timestamp: str | None = None,
    scanner: dict | None = None,
) -> dict:
    """Genere un document OpenVEX 0.2 pour les vulnerabilites connues du dist."""
    # VEX-SUJET-001 (17/12) : le produit est identifie par purl ET empreinte sha-256 de l'artefact (64 hex minuscules) ;
    # sans elle, le document ne dit pas DE QUEL artefact il parle. Refus, jamais de sujet flou.
    if not isinstance(product_sha256, str) or not _RE_SHA256.fullmatch(product_sha256):
        raise ValueError(f"VEX-SUJET-001 : empreinte sha-256 du produit absente ou mal formee ({product_sha256!r})")
    ts = timestamp or datetime.datetime.now(datetime.timezone.utc).isoformat()
    justifs = justifications or {}
    product_purl = f"pkg:pypi/nokido@{version}"
    product_obj: dict = {
        "@id": product_purl,
        "identifiers": {"purl": product_purl},
        "hashes": {"sha-256": product_sha256},
    }

    statements: list[dict] = []
    for vuln in vulnerabilites:
        vid = vuln.get("id") or vuln.get("vuln_id") or ""
        paires = vuln.get("packages")
        if paires:
            subcomponents = []
            for p_nom, p_ver in paires:
                p_low = str(p_nom or "").lower()
                if not p_low:
                    raise ValueError(f"Vulnerabilite incomplete (package requis): {vuln!r}")
                dep_purl = f"pkg:pypi/{p_low}@{p_ver}" if p_ver else f"pkg:pypi/{p_low}"
                subcomponents.append({"@id": dep_purl, "identifiers": {"purl": dep_purl}})
        else:
            pkg = (vuln.get("package") or vuln.get("name") or "").lower()
            dep_ver = vuln.get("version") or vuln.get("dep_version") or ""
            if not vid or not pkg:
                raise ValueError(f"Vulnerabilite incomplete (id/package requis): {vuln!r}")
            dep_purl = f"pkg:pypi/{pkg}@{dep_ver}" if dep_ver else f"pkg:pypi/{pkg}"
            subcomponents = [{"@id": dep_purl, "identifiers": {"purl": dep_purl}}]
        if not vid:
            raise ValueError(f"Vulnerabilite incomplete (id requis): {vuln!r}")

        entry = justifs.get(vid)

        if entry is not None:
            status = entry.get("status", "under_investigation")
        elif vuln.get("status") == "fixed" or vuln.get("fixed_in"):
            status = "fixed"
        else:
            # Jamais not_affected par defaut.
            status = "under_investigation"

        if status not in OPENVEX_STATUSES:
            raise ValueError(f"Statut VEX invalide pour {vid}: {status!r}")

        stmt: dict = {
            "vulnerability": {"name": vid},
            "products": [dict(product_obj)],
            "subcomponents": subcomponents,
            "status": status,
        }

        if status == "not_affected":
            justif = entry.get("justification") if entry else None
            if justif not in OPENVEX_JUSTIFICATIONS:
                raise ValueError(
                    f"Justification OpenVEX obligatoire pour {vid} (not_affected), recu: {justif!r}"
                )
            if not str((entry or {}).get("proof") or "").strip():
                raise ValueError(f"Pointeur de preuve obligatoire pour {vid} (not_affected, VEX-JUSTIF-001)")
            stmt["justification"] = justif

        if entry:
            if entry.get("impact_statement"):
                stmt["impact_statement"] = entry["impact_statement"]
            if entry.get("action_statement"):
                stmt["action_statement"] = entry["action_statement"]
            if entry.get("proof"):
                stmt["impact_statement"] = (
                    f"{stmt['impact_statement']} (preuve: {entry['proof']})"
                    if "impact_statement" in stmt
                    else f"preuve: {entry['proof']}"
                )

        statements.append(stmt)

    doc: dict = {
        "@context": OPENVEX_CONTEXT,
        # IRI sans domaine revendique : aucun domaine du projet n'est etabli (revue 17/12).
        "@id": f"urn:nokido:vex:nokido-{version}",
        "author": author,
        "timestamp": ts,
        "version": 1,
        "subject": dict(product_obj),
        "statements": statements,
    }
    if scanner is not None:
        doc["scanner"] = dict(scanner)
    return doc


def _extraire_sha256_produit_vex(doc: dict) -> list[str]:
    """Retourne les empreintes sha-256 trouvees sur les sujets/produits d'un document OpenVEX."""
    shas: list[str] = []
    subj = doc.get("subject")
    if isinstance(subj, dict):
        h = (subj.get("hashes") or {}).get("sha-256")
        if isinstance(h, str) and _RE_SHA256.fullmatch(h):
            shas.append(h)
    for stmt in (doc.get("statements") or []):
        if not isinstance(stmt, dict):
            continue
        for prod in (stmt.get("products") or []):
            if isinstance(prod, dict):
                h = (prod.get("hashes") or {}).get("sha-256")
                if isinstance(h, str) and _RE_SHA256.fullmatch(h) and h not in shas:
                    shas.append(h)
    return shas


def verifier_document_openvex(
    doc: dict,
    *,
    expected_sha256: str | None = None,
    require_scanner: bool = False,
) -> list[str]:
    """Verifie la conformite d'un document OpenVEX 0.2 (retourne la liste des erreurs)."""
    erreurs: list[str] = []
    if doc.get("@context") != OPENVEX_CONTEXT:
        erreurs.append(f"@context attendu {OPENVEX_CONTEXT!r}, recu {doc.get('@context')!r}")
    if not isinstance(doc.get("statements"), list):
        erreurs.append("statements doit etre une liste")
        return erreurs
    if require_scanner:
        sc = doc.get("scanner")
        if not isinstance(sc, dict) or not str(sc.get("tool") or "").strip():
            erreurs.append("VEX-GEN-001 : champ scanner.tool absent ou invalide")
        else:
            try:
                _parse_iso_utc(sc.get("executed_at"))
            except ValueError as exc:
                erreurs.append(f"VEX-GEN-001 : scanner.executed_at invalide ({exc})")
            if not isinstance(sc.get("locks"), dict) or not sc["locks"]:
                erreurs.append("VEX-GEN-001 : scanner.locks vide ou absent")
    if expected_sha256 and not doc["statements"]:
        subj = doc.get("subject") if isinstance(doc.get("subject"), dict) else {}
        subj_sha = (subj.get("hashes") or {}).get("sha-256")
        if subj_sha != expected_sha256:
            erreurs.append(f"subject sha-256 produit absent ou different de {expected_sha256}")
    for idx, stmt in enumerate(doc["statements"]):
        status = stmt.get("status")
        if status not in OPENVEX_STATUSES:
            erreurs.append(f"statement[{idx}] statut invalide: {status!r}")
        if status == "not_affected":
            if stmt.get("justification") not in OPENVEX_JUSTIFICATIONS:
                erreurs.append(f"statement[{idx}] not_affected sans justification OpenVEX valide")
            if "preuve:" not in str(stmt.get("impact_statement") or ""):
                erreurs.append(f"statement[{idx}] not_affected sans pointeur de preuve (VEX-JUSTIF-001)")
        if status == "affected" and not stmt.get("action_statement"):
            erreurs.append(f"statement[{idx}] affected sans action_statement")
        prods = stmt.get("products") or []
        if not prods or not all(_RE_SHA256.fullmatch(str((p.get("hashes") or {}).get("sha-256") or "")) for p in prods):
            erreurs.append(f"statement[{idx}] produit sans empreinte sha-256 valide (VEX-SUJET-001)")
        if expected_sha256:
            if not any((p.get("hashes") or {}).get("sha-256") == expected_sha256 for p in prods):
                erreurs.append(f"statement[{idx}] sha-256 produit absent ou different de {expected_sha256}")
    return erreurs


def verifier_egalite_sujet_vex_provenance(
    doc: dict,
    provenance: dict | Path,
    *,
    artefact_name: str | None = None,
) -> list[str]:
    """VEX-SUJET-001 : verifie l'egalite entre le sha-256 du VEX et celui de la provenance / manifeste."""
    if isinstance(provenance, (str, Path)):
        try:
            prov = json.loads(Path(provenance).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return [f"VEX-SUJET-001 : provenance illisible ({type(exc).__name__})"]
    elif isinstance(provenance, dict):
        prov = provenance
    else:
        return ["VEX-SUJET-001 : format de provenance invalide"]

    prov_shas: list[str] = []
    if isinstance(prov.get("subject"), list):
        for s in prov["subject"]:
            if not isinstance(s, dict):
                continue
            if artefact_name and s.get("name") and s.get("name") != artefact_name:
                continue
            dig = (s.get("digest") or {}).get("sha256")
            if isinstance(dig, str) and _RE_SHA256.fullmatch(dig):
                prov_shas.append(dig)
    elif isinstance(prov.get("assets"), list):
        for a in prov["assets"]:
            if not isinstance(a, dict):
                continue
            if artefact_name and a.get("name") and a.get("name") != artefact_name:
                continue
            dig = a.get("sha256")
            if isinstance(dig, str) and _RE_SHA256.fullmatch(dig):
                prov_shas.append(dig)

    if not prov_shas:
        return ["VEX-SUJET-001 : aucun digest sha256 exploitable dans la provenance"]
    vex_shas = _extraire_sha256_produit_vex(doc)
    if not vex_shas:
        return ["VEX-SUJET-001 : aucune empreinte sha-256 produit dans le VEX"]
    mismatch = [vs for vs in vex_shas if vs not in prov_shas]
    if mismatch:
        return [
            f"VEX-SUJET-001 : sujet VEX ({mismatch[0]}) different du sujet de provenance ({prov_shas[0]})"
        ]
    return []


def verifier_fraicheur_vex(
    doc: dict,
    racine: Path | None = None,
    *,
    lock_paths: list[Path] | None = None,
    vex_path: Path | None = None,
) -> list[str]:
    """VEX-FRAIS-001 : VEX plus ancien qu'un lock ou desynchronise = NON CERTIFIANT."""
    erreurs: list[str] = []
    sc = doc.get("scanner")
    if not isinstance(sc, dict):
        return ["NON CERTIFIANT : VEX sans section scanner (VEX-FRAIS-001)"]
    sc_locks = sc.get("locks")
    if not isinstance(sc_locks, dict) or not sc_locks:
        return ["NON CERTIFIANT : VEX sans empreintes de locks (VEX-FRAIS-001)"]
    try:
        vex_dt = _parse_iso_utc(sc.get("executed_at") or doc.get("timestamp") or "")
    except ValueError as exc:
        return [f"NON CERTIFIANT : horodatage VEX invalide ({exc}) (VEX-FRAIS-001)"]

    cibles: list[tuple[str, Path]] = []
    base = Path(racine) if racine is not None else ROOT
    if lock_paths is not None:
        for lp in lock_paths:
            p = Path(lp)
            if not p.is_file():
                erreurs.append(f"NON CERTIFIANT : lock introuvable ({p.name}) (VEX-FRAIS-001)")
                continue
            try:
                cle = p.relative_to(base).as_posix()
            except ValueError:
                cle = p.name
            cibles.append((cle, p))
    else:
        for rel in LOCK_FILES_VEX:
            p = base / rel
            if p.is_file():
                cibles.append((rel, p))

    if not cibles and not erreurs:
        return ["NON CERTIFIANT : aucun lock trouve pour verifier la fraicheur du VEX (VEX-FRAIS-001)"]

    vex_file_mtime = None
    if vex_path is not None and Path(vex_path).is_file():
        vex_file_mtime = datetime.datetime.fromtimestamp(
            Path(vex_path).stat().st_mtime, tz=datetime.timezone.utc
        )

    for cle, p in cibles:
        attendu = sc_locks.get(cle)
        if attendu is None:
            attendu = sc_locks.get(p.name)
        if not attendu:
            erreurs.append(f"NON CERTIFIANT : lock {cle} absent du scan VEX (VEX-FRAIS-001)")
            continue
        actuel = sha256_file(p)
        if actuel != attendu:
            erreurs.append(f"NON CERTIFIANT : lock {cle} modifie apres generation du VEX (VEX-FRAIS-001)")
            continue
        lock_mtime = datetime.datetime.fromtimestamp(p.stat().st_mtime, tz=datetime.timezone.utc)
        if lock_mtime > vex_dt or (vex_file_mtime is not None and lock_mtime > vex_file_mtime):
            erreurs.append(f"NON CERTIFIANT : VEX plus ancien que le lock {cle} (VEX-FRAIS-001)")
    return erreurs


def _dsse_pae(payload_type: str, payload: bytes) -> bytes:
    """Encodage DSSEv1 PAE : delegue a forge_signature_hub.dsse_pae (source unique, cliquet clones 20/12)."""
    return _signature_hub().dsse_pae(payload_type, payload)


def signataire_vex_depuis_pem(pem_bytes: bytes | str, origine: str = "logiciel"):
    """Construit un SignataireHub ECDSA P-256 depuis une cle privee PEM (pour CI/tests)."""
    from cryptography.hazmat.primitives import serialization

    sh = _signature_hub()
    raw = pem_bytes.encode("ascii") if isinstance(pem_bytes, str) else pem_bytes
    cle = serialization.load_pem_private_key(raw, password=None)
    return sh.signataire_depuis_cle_ec(cle, origine)


def signer_document_vex(
    doc: dict,
    signataire=None,
    *,
    identite: str = RELEASE_AUTHOR_VEX,
) -> dict:
    """VEX-SIGN-001 : signe un document OpenVEX en enveloppe DSSE ES256 sous l'identite de release."""
    if doc.get("author") != identite:
        raise ValueError(f"VEX-SIGN-001 : author VEX attendu {identite!r}, recu {doc.get('author')!r}")
    if signataire is None:
        pem_env = _cle_vex_pem()
        if pem_env:
            signataire = signataire_vex_depuis_pem(pem_env, origine="env")
        else:
            sh = _signature_hub()
            signataire = sh.obtenir_signataire(identite="RELEASE")

    payload = json.dumps(doc, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    pae = _dsse_pae(VEX_DSSE_PAYLOAD_TYPE, payload)
    sig = signataire.signer(pae)
    return {
        "payloadType": VEX_DSSE_PAYLOAD_TYPE,
        "payload": base64.b64encode(payload).decode("ascii"),
        "signatures": [
            {
                "keyid": signataire.kid,
                "sig": base64.b64encode(sig).decode("ascii"),
                "alg": "ES256",
                "identity": identite,
            }
        ],
    }


def verifier_signature_vex(
    enveloppe: dict,
    public_jwks: dict,
    *,
    identite_attendue: str = RELEASE_AUTHOR_VEX,
) -> tuple[dict | None, str | None]:
    """VEX-SIGN-001 : verifie une enveloppe DSSE VEX avec la SEULE cle publique."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

    sh = _signature_hub()
    if not isinstance(enveloppe, dict):
        return None, "enveloppe DSSE invalide"
    if enveloppe.get("payloadType") != VEX_DSSE_PAYLOAD_TYPE:
        return None, f"payloadType inattendu ({enveloppe.get('payloadType')!r})"
    b64_payload = enveloppe.get("payload")
    if not isinstance(b64_payload, str) or not b64_payload:
        return None, "payload DSSE absent"
    try:
        payload = base64.b64decode(b64_payload, validate=True)
    except Exception:  # noqa: BLE001
        return None, "payload base64 illisible"

    if isinstance(public_jwks, dict) and {"kty", "crv", "x", "y"} <= set(public_jwks):
        jwks_map = {sh.empreinte_jwk(public_jwks): public_jwks}
    elif isinstance(public_jwks, dict):
        jwks_map = public_jwks
    else:
        return None, "jwks publics invalides"

    sigs = enveloppe.get("signatures")
    if not isinstance(sigs, list) or not sigs:
        return None, "aucune signature DSSE"

    pae = _dsse_pae(VEX_DSSE_PAYLOAD_TYPE, payload)
    derniere_raison = "aucune signature valide"
    verifiee = False
    for entry in sigs:
        if not isinstance(entry, dict):
            continue
        if entry.get("alg") != "ES256":
            derniere_raison = f"alg refuse ({entry.get('alg')!r}) : ES256 exige"
            continue
        if entry.get("identity") not in (None, identite_attendue):
            derniere_raison = f"identite signataire inattendue ({entry.get('identity')!r})"
            continue
        kid = entry.get("keyid")
        jwk = jwks_map.get(kid)
        if not isinstance(jwk, dict):
            derniere_raison = "keyid inconnu"
            continue
        try:
            sig_bytes = base64.b64decode(str(entry.get("sig") or ""), validate=True)
        except Exception:  # noqa: BLE001
            derniere_raison = "signature base64 illisible"
            continue
        if len(sig_bytes) != 64:
            derniere_raison = f"signature ES256 de {len(sig_bytes)} octets (64 attendus)"
            continue
        try:
            pub = ec.EllipticCurvePublicNumbers(
                int.from_bytes(sh._b64u_dec(jwk["x"]), "big"),
                int.from_bytes(sh._b64u_dec(jwk["y"]), "big"),
                ec.SECP256R1(),
            ).public_key()
            pub.verify(
                encode_dss_signature(
                    int.from_bytes(sig_bytes[:32], "big"),
                    int.from_bytes(sig_bytes[32:], "big"),
                ),
                pae,
                ec.ECDSA(hashes.SHA256()),
            )
            verifiee = True
            break
        except InvalidSignature:
            derniere_raison = "signature invalide"
        except Exception as exc:  # noqa: BLE001
            derniere_raison = f"verification impossible ({type(exc).__name__})"

    if not verifiee:
        return None, derniere_raison

    try:
        doc = json.loads(payload.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None, "document OpenVEX JSON illisible"
    if not isinstance(doc, dict):
        return None, "document OpenVEX inattendu"
    if doc.get("author") != identite_attendue:
        return None, f"auteur VEX inattendu ({doc.get('author')!r}, attendu {identite_attendue!r})"
    return doc, None


def charger_tri_sast(chemin: Path | None = None) -> dict[str, dict]:
    """SAST-FLUX-002 : charge et valide le tri des alertes SAST (aucune exclusion en bloc)."""
    cible = Path(chemin) if chemin is not None else (ROOT / "config" / "sast_tri.toml")
    if not cible.exists():
        return {}
    data = tomllib.loads(cible.read_text(encoding="utf-8"))
    alerts = data.get("alerts", {})
    if not isinstance(alerts, dict):
        raise ValueError("SAST-FLUX-002 : section [alerts] invalide dans sast_tri.toml")
    for cle, entry in alerts.items():
        if not isinstance(cle, str) or not cle.strip() or "*" in cle or cle.strip().lower() in ("all", "toutes"):
            raise ValueError(f"SAST-FLUX-002 : exclusion en bloc interdite ({cle!r})")
        if not isinstance(entry, dict):
            raise ValueError(f"SAST-FLUX-002 : entree invalide pour {cle!r}")
        status = entry.get("status")
        if status not in SAST_TRI_STATUSES:
            raise ValueError(f"SAST-FLUX-002 : statut SAST invalide pour {cle!r}: {status!r}")
        if status != "fixed":
            if not str(entry.get("justification") or "").strip():
                raise ValueError(f"SAST-FLUX-002 : justification obligatoire pour {cle!r}")
            if not str(entry.get("proof") or "").strip():
                raise ValueError(f"SAST-FLUX-002 : pointeur de preuve (proof) obligatoire pour {cle!r}")
    return alerts


def _normaliser_severite_sarif(level: str, sec_sev) -> str:
    if sec_sev is not None:
        try:
            score = float(sec_sev)
            if score >= 9.0:
                return "critical"
            if score >= 7.0:
                return "high"
            if score >= 4.0:
                return "medium"
            return "low"
        except (TypeError, ValueError):  # muet-ok : score illisible -> repli sur `level` SARIF juste en dessous
            pass
    lvl = str(level or "").lower()
    if lvl == "error":
        return "high"
    if lvl == "warning":
        return "medium"
    return "low"


def extraire_alertes_sast(donnees: dict | list) -> list[dict]:
    """Normalise un rapport SARIF 2.1.0 ou une liste d'alertes GitHub Code Scanning."""
    if isinstance(donnees, dict) and isinstance(donnees.get("runs"), list):
        out: list[dict] = []
        for run in donnees["runs"]:
            if not isinstance(run, dict):
                raise ValueError("SAST-FLUX-002 : entree SARIF run invalide")
            rules_meta: dict[str, dict] = {}
            driver = (run.get("tool") or {}).get("driver") or {}
            for r in (driver.get("rules") or []):
                if isinstance(r, dict) and r.get("id"):
                    rules_meta[str(r["id"])] = r
            for idx, res in enumerate(run.get("results") or []):
                if not isinstance(res, dict):
                    raise ValueError("SAST-FLUX-002 : result SARIF invalide")
                rule_id = str(res.get("ruleId") or "").strip()
                if not rule_id:
                    raise ValueError("SAST-FLUX-002 : result SARIF sans ruleId")
                rm = rules_meta.get(rule_id) or {}
                props = res.get("properties") or {}
                rprops = rm.get("properties") or {}
                sec_sev = props.get("security-severity", rprops.get("security-severity"))
                level = res.get("level") or (rm.get("defaultConfiguration") or {}).get("level") or "warning"
                sev = _normaliser_severite_sarif(level, sec_sev)
                locs = res.get("locations") or []
                phys = (locs[0].get("physicalLocation") or {}) if locs and isinstance(locs[0], dict) else {}
                uri = str((phys.get("artifactLocation") or {}).get("uri") or "")
                line = (phys.get("region") or {}).get("startLine")
                loc_str = f"{uri}:{line}" if uri and line else uri
                cle = f"{rule_id}@{loc_str}" if loc_str else rule_id
                suppressions = res.get("suppressions") or []
                state = "dismissed" if suppressions else "open"
                out.append({
                    "id": str((res.get("fingerprints") or {}).get("primaryLocationLineHash") or f"{cle}#{idx}"),
                    "key": cle,
                    "rule_id": rule_id,
                    "severity": sev,
                    "state": state,
                    "location": loc_str,
                })
        return out

    if isinstance(donnees, list):
        out = []
        for item in donnees:
            if not isinstance(item, dict):
                raise ValueError("SAST-FLUX-002 : entree d'alerte SAST invalide")
            rule = item.get("rule") if isinstance(item.get("rule"), dict) else {}
            rule_id = str(item.get("rule_id") or rule.get("id") or "").strip()
            if not rule_id:
                raise ValueError("SAST-FLUX-002 : alerte SAST sans rule_id")
            sev = str(
                item.get("severity")
                or rule.get("security_severity_level")
                or rule.get("severity")
                or "high"
            ).lower()
            inst = item.get("most_recent_instance") if isinstance(item.get("most_recent_instance"), dict) else {}
            loc = inst.get("location") if isinstance(inst.get("location"), dict) else {}
            fpath = str(item.get("file") or loc.get("path") or "")
            fline = item.get("line") or loc.get("start_line")
            loc_str = f"{fpath}:{fline}" if fpath and fline else fpath
            cle = f"{rule_id}@{loc_str}" if loc_str else rule_id
            aid = str(item.get("id") or item.get("number") or cle)
            state = str(item.get("state") or "open").lower()
            out.append({
                "id": aid,
                "key": cle,
                "rule_id": rule_id,
                "severity": sev,
                "state": state,
                "location": loc_str,
            })
        return out

    raise ValueError("SAST-FLUX-002 : format de rapport SAST inconnu")


def verifier_tri_sast(
    alertes_source: dict | list | Path,
    tri_path: Path | None = None,
    *,
    bloquer_des: frozenset[str] = SAST_SEVERITES_BLOQUANTES,
) -> list[str]:
    """SAST-FLUX-002 : refuse toute alerte SAST haute/critique non corrigee ni triee avec preuve."""
    tri = charger_tri_sast(tri_path)
    if isinstance(alertes_source, (str, Path)):
        try:
            donnees = json.loads(Path(alertes_source).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return [f"SAST-FLUX-002 : rapport SAST illisible ({type(exc).__name__})"]
    else:
        donnees = alertes_source

    try:
        alertes = extraire_alertes_sast(donnees)
    except ValueError as exc:
        return [str(exc)]

    erreurs: list[str] = []
    for a in alertes:
        if a["state"] in ("fixed", "closed"):
            continue
        candidats = [a["id"], a["key"]]
        if a["location"]:
            candidats.append(f"{a['rule_id']}@{a['location'].split(':', 1)[0]}")
        candidats.append(a["rule_id"])
        entree = next((tri[c] for c in candidats if c in tri), None)
        if entree is not None:
            continue
        if a["severity"] in bloquer_des:
            erreurs.append(
                f"SAST-FLUX-002 : alerte {a['severity']} non triee ({a['rule_id']} {a['location'] or a['id']})"
            )
    return erreurs


def ecrire_vex_lot(
    out_dir: Path,
    version: str,
    vulnerabilites: list[dict],
    justifications_path: Path | None = None,
    *,
    artefact: Path,
    scanner: dict | None = None,
    signataire=None,
    timestamp: str | None = None,
) -> Path:
    """Genere et ecrit le document OpenVEX 0.2 dans le lot de release. VEX-SUJET-001 : l'empreinte du produit est
    CALCULEE sur les octets de l'artefact publie, jamais saisie ; artefact absent -> FileNotFoundError."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    empreinte = hashlib.sha256(Path(artefact).read_bytes()).hexdigest()
    justifs = charger_justifications_vex(justifications_path)
    doc = generer_document_openvex(
        version,
        vulnerabilites,
        justifs,
        product_sha256=empreinte,
        timestamp=timestamp,
        scanner=scanner,
    )
    dest = out_dir / f"nokido-{version}.vex.json"
    dest.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if signataire is not None:
        dsse = signer_document_vex(doc, signataire)
        dsse_dest = out_dir / f"nokido-{version}.vex.dsse.json"
        dsse_dest.write_text(json.dumps(dsse, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        pub_dest = out_dir / f"nokido-{version}.vex.pub.jwk.json"
        pub_dest.write_text(json.dumps(signataire.jwk_publique(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return dest


def generer_vex_release(
    out_dir: Path,
    version: str,
    racine: Path,
    *,
    artefact: Path,
    locks: tuple[str, ...] | list[str] = LOCK_FILES_VEX,
    rapports_dir: Path | None = None,
    justifications_path: Path | None = None,
    executer=subprocess.run,
    provenance: dict | Path | None = None,
    signataire=None,
    timestamp: str | None = None,
) -> dict:
    """Chaine complete VEX de release : scan reel -> generation -> signature -> verification."""
    out_dir = Path(out_dir)
    racine = Path(racine)
    art_path = Path(artefact)
    vulns, scanner_meta = executer_scan_pip_audit(
        racine,
        locks=locks,
        executer=executer,
        rapports_dir=rapports_dir,
        timestamp=timestamp,
    )
    dest = ecrire_vex_lot(
        out_dir,
        version,
        vulns,
        justifications_path,
        artefact=art_path,
        scanner=scanner_meta,
        signataire=signataire,
        timestamp=scanner_meta["executed_at"],
    )
    doc = json.loads(dest.read_text(encoding="utf-8"))
    art_sha = hashlib.sha256(art_path.read_bytes()).hexdigest()
    erreurs = verifier_document_openvex(doc, expected_sha256=art_sha, require_scanner=True)
    lock_cibles = [racine / rel for rel in scanner_meta["locks"] if (racine / rel).is_file()]
    erreurs.extend(verifier_fraicheur_vex(doc, racine, lock_paths=lock_cibles, vex_path=dest))
    if provenance is not None:
        erreurs.extend(verifier_egalite_sujet_vex_provenance(doc, provenance, artefact_name=art_path.name))
    if erreurs:
        raise ValueError("VEX release refusee : " + " ; ".join(erreurs))
    res: dict = {"vex_path": dest, "doc": doc}
    if signataire is not None:
        res["dsse_path"] = out_dir / f"nokido-{version}.vex.dsse.json"
        res["pub_jwk_path"] = out_dir / f"nokido-{version}.vex.pub.jwk.json"
    return res


# ── SIGN-MATRICE-001 & PROV-VERIF-001 ──────────────────────────────────────────

POLITIQUE_SIGNATURE_OBJETS = {
    "artefact_build": "sigstore_provenance",
    "metadonnee_tuf": "tuf_role",
    "intoto_layout_link": "intoto_dsse",
    "sha256sums": "tuf_targets_empreintes",
    "commit_miroir": "github_app_bot",
}


def verifier_mecanisme_signature_objet(
    type_objet: str,
    mecanisme: str,
    *,
    tuf_targets: dict | None = None,
    sha256sums_bytes: bytes | None = None,
    sha256sums_nom: str = "SHA256SUMS",
) -> tuple[bool, str]:
    """SIGN-MATRICE-001 : applique la matrice « quel mecanisme signe quoi ».
    - metadonnee_tuf : JAMAIS Sigstore (roles TUF seuls).
    - sha256sums : sans signature directe admis SI et seulement SI `tuf_targets` authentifie son empreinte.
    """
    attendu = POLITIQUE_SIGNATURE_OBJETS.get(type_objet)
    if not attendu:
        return False, f"type d'objet inconnu dans la matrice : {type_objet!r}"
    if type_objet == "metadonnee_tuf" and "sigstore" in str(mecanisme or "").lower():
        return False, "SIGN-MATRICE-001 : une metadonnee TUF ne doit jamais etre signee par Sigstore"
    if mecanisme != attendu:
        return False, f"SIGN-MATRICE-001 : {type_objet} exige {attendu!r}, recu {mecanisme!r}"
    if type_objet == "sha256sums":
        if sha256sums_bytes is None or not isinstance(tuf_targets, dict):
            return False, "SIGN-MATRICE-001 : SHA256SUMS exige targets TUF + octets pour verification"
        cibles = ((tuf_targets.get("signed") or tuf_targets).get("targets")) or {}
        entree = cibles.get(sha256sums_nom)
        if not isinstance(entree, dict):
            return False, f"SIGN-MATRICE-001 : {sha256sums_nom} absent des targets TUF"
        hashes = entree.get("hashes") or {}
        attendu_sha = hashes.get("sha256")
        reel_sha = hashlib.sha256(sha256sums_bytes).hexdigest()
        if not attendu_sha or reel_sha != attendu_sha:
            return False, (f"SIGN-MATRICE-001 : empreinte {sha256sums_nom} divergente "
                           f"(TUF={str(attendu_sha)[:12]}, reel={reel_sha[:12]})")
    return True, "conforme"


_ETATS_REFUSES_CONSOMMATION = frozenset({
    "UNKNOWN", "STALE", "BLOCKED", "INDETERMINE", "ILLISIBLE",
    "ABSENTE", "NON_CERTIFIANT", "FAIL", "DRAFT", "HMAC",
})


def verifier_consommation_artefact(
    artefact_path: Path,
    attestations: list[dict] | dict,
    politique: dict,
    *,
    maintenant: float | None = None,
) -> dict:
    """PROV-VERIF-001 (Pas 7) : verificateur a la consommation par politique en liste blanche.
    Retourne {"ok": True, "verdict": "VERIFIED", "vsa": ...} ou {"ok": False, "verdict": "REFUSE", "motifs": [...]}.
    """
    import time as _time
    p = Path(artefact_path)
    if not p.is_file():
        return {"ok": False, "verdict": "REFUSE", "motifs": [f"artefact absent : {p.name}"]}
    reel_sha256 = sha256_file(p)
    reel_sha512 = hashlib.sha512(p.read_bytes()).hexdigest()

    pol = politique or {}
    jwks = pol.get("jwks") or {}
    types_requis = tuple(pol.get("types_requis") or ("https://slsa.dev/provenance/v1",))
    algs = tuple(pol.get("algorithmes_autorises") or ("ES256",))
    identites = set(pol["identites_attendues"]) if pol.get("identites_attendues") else None
    max_age_s = pol.get("max_age_s")
    now_ts = float(_time.time() if maintenant is None else maintenant)

    liste = [attestations] if isinstance(attestations, dict) else list(attestations or ())
    if not liste:
        return {"ok": False, "verdict": "REFUSE", "motifs": ["aucune attestation fournie"]}

    sh = _signature_hub()
    verifies_par_type: dict[str, dict] = {}
    motifs: list[str] = []

    for env in liste:
        stmt, motif = sh.verifier_dsse(
            env,
            jwks,
            payload_type_attendu=sh.DSSE_PAYLOAD_TYPE_INTOTO,
            algorithmes_autorises=algs,
            seuil=int(pol.get("seuil", 1)),
            verificateurs=pol.get("verificateurs"),
            identites_attendues=identites,
        )
        if motif or not isinstance(stmt, dict):
            motifs.append(f"signature refusee : {motif}")
            continue
        sujets = stmt.get("subject") or []
        sujet_ok = False
        for s in sujets:
            if not isinstance(s, dict):
                continue
            dig = s.get("digest") or {}
            if dig.get("sha256") == reel_sha256:
                if dig.get("sha512") and dig.get("sha512") != reel_sha512:
                    motifs.append("sha512 divergent pour le sujet")
                    continue
                sujet_ok = True
                break
        if not sujet_ok:
            motifs.append(f"aucun sujet correspondant a sha256={reel_sha256[:12]}")
            continue
        pred = stmt.get("predicate") or {}
        for champ_etat in ("etat", "verdict", "certification_state"):
            val = pred.get(champ_etat)
            if isinstance(val, str) and val.upper() in _ETATS_REFUSES_CONSOMMATION:
                motifs.append(f"etat non sain dans l'attestation ({champ_etat}={val})")
                break
        else:
            if max_age_s is not None:
                iat = pred.get("iat")
                if iat is None:
                    ts_txt = pred.get("horodatage_utc") or pred.get("timestamp")
                    if ts_txt:
                        try:
                            iat = _parse_iso_utc(str(ts_txt)).timestamp()
                        except Exception:  # noqa: BLE001
                            iat = None
                if iat is None:
                    motifs.append("attestation sans horodatage (fraicheur non prouvee)")
                    continue
                if now_ts - float(iat) > float(max_age_s):
                    motifs.append(f"attestation STALE ({int(now_ts - float(iat))}s > {max_age_s}s)")
                    continue
            ptype = str(stmt.get("predicateType") or "")
            verifies_par_type[ptype] = stmt

    manquants = [t for t in types_requis if t not in verifies_par_type]
    if manquants:
        motifs.append("type(s) d'attestation requis manquant(s) ou invalide(s) : " + ", ".join(manquants))

    if motifs or not verifies_par_type:
        return {"ok": False, "verdict": "REFUSE", "sha256": reel_sha256, "motifs": motifs}

    vsa = {
        "_type": "https://in-toto.io/Statement/v1",
        "subject": [{"name": p.name, "digest": {"sha256": reel_sha256, "sha512": reel_sha512}}],
        "predicateType": "https://slsa.dev/verification_summary/v1",
        "predicate": {
            "verifier": {"id": str(pol.get("verifier_id") or "nokido-consumer-verifier")},
            "timeVerified": datetime.datetime.fromtimestamp(now_ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "verificationResult": "PASSED",
            "verifiedLevels": list(verifies_par_type.keys()),
        },
    }
    return {
        "ok": True,
        "verdict": "VERIFIED",
        "sha256": reel_sha256,
        "types_verifies": sorted(verifies_par_type.keys()),
        "vsa": vsa,
    }


# --- SBOM-INV-001 : inventaire SPDX 2.3 de la wheel ET de la sdist, joint a la Release -------------------------------
# Lu dans les OCTETS des artefacts, pas dans l'arbre source : l'inventaire decrit ce qui est livre.

def _id_spdx(*morceaux: str) -> str:
    return "SPDXRef-" + "-".join(re.sub(r"[^A-Za-z0-9.]+", "-", m).strip("-") for m in morceaux)


def _contenu_artefact(artefact: Path) -> dict[str, bytes]:
    """{chemin: octets} d'une wheel ou d'une sdist. Doublon ou lien = refus : l'inventaire serait ambigu."""
    contenu: dict[str, bytes] = {}

    def ajouter(nom: str, octets: bytes) -> None:
        if nom in contenu:
            raise ValueError(f"{artefact.name} : chemin en double {nom}")
        contenu[nom] = octets

    if artefact.suffix == ".whl":
        with zipfile.ZipFile(artefact) as z:
            for info in z.infolist():
                if not info.is_dir():
                    ajouter(info.filename, z.read(info))
    else:
        with tarfile.open(artefact, "r:gz") as t:
            for membre in t.getmembers():
                if membre.isdir():
                    continue
                flux = t.extractfile(membre) if membre.isreg() else None
                if flux is None:
                    raise ValueError(f"{artefact.name} : entree non reguliere {membre.name}")
                ajouter(membre.name, flux.read())
    if not contenu:
        raise ValueError(f"{artefact.name} : artefact vide")
    return contenu


def _metadonnees_artefact(artefact: Path, contenu: dict[str, bytes]):
    motif = r"[^/]+\.dist-info/METADATA" if artefact.suffix == ".whl" else r"[^/]+/PKG-INFO"
    noms = [n for n in contenu if re.fullmatch(motif, n)]
    if len(noms) != 1:
        raise ValueError(f"{artefact.name} : {len(noms)} fichier(s) de metadonnees, 1 attendu")
    return email.message_from_bytes(contenu[noms[0]])


def _document_sbom(dist: Path, version: str, cree: str) -> dict:
    """Document SPDX deduit des artefacts de `dist`. Fonction pure : memes octets, meme document."""
    paquets: list[dict] = []
    fichiers: list[dict] = []
    relations: list[dict] = []
    exigences: dict[str, dict] = {}
    empreintes: list[str] = []

    def relier(source: str, type_: str, cible: str) -> None:
        relations.append({"spdxElementId": source, "relationshipType": type_, "relatedSpdxElement": cible})

    for genre, motif in (("wheel", "*.whl"), ("sdist", "*.tar.gz")):
        trouves = sorted(dist.glob(motif))
        if len(trouves) != 1:
            raise ValueError(f"{genre} : {len(trouves)} artefact(s) dans {dist}, 1 attendu")
        artefact = trouves[0]
        contenu = _contenu_artefact(artefact)
        meta = _metadonnees_artefact(artefact, contenu)
        if meta["Version"] != version:
            raise ValueError(f"{artefact.name} : version {meta['Version']}, {version} attendue")
        empreinte = sha256_file(artefact)
        empreintes.append(empreinte)
        id_paquet = _id_spdx("Package", genre)
        sha1s = []
        relier("SPDXRef-DOCUMENT", "DESCRIBES", id_paquet)
        for nom in sorted(contenu):
            # SHA1 : exige par SPDX 2.3 pour chaque fichier ; la garantie d'integrite est portee par le SHA256.
            sha1 = hashlib.sha1(contenu[nom], usedforsecurity=False).hexdigest()
            sha1s.append(sha1)
            id_fichier = _id_spdx("File", genre, hashlib.sha256(nom.encode("utf-8")).hexdigest()[:24])
            fichiers.append({
                "SPDXID": id_fichier,
                "fileName": f"./{nom}",
                "checksums": [
                    {"algorithm": "SHA1", "checksumValue": sha1},
                    {"algorithm": "SHA256", "checksumValue": hashlib.sha256(contenu[nom]).hexdigest()},
                ],
                "licenseConcluded": "NOASSERTION",
                "licenseInfoInFiles": ["NOASSERTION"],
                "copyrightText": "NOASSERTION",
            })
            relier(id_paquet, "CONTAINS", id_fichier)
        code = hashlib.sha1("".join(sorted(sha1s)).encode("ascii"), usedforsecurity=False).hexdigest()
        paquets.append({
            "SPDXID": id_paquet,
            "name": meta["Name"],
            "versionInfo": version,
            "packageFileName": artefact.name,
            "downloadLocation": f"https://pypi.org/project/{meta['Name']}/{version}/",
            "filesAnalyzed": True,
            "packageVerificationCode": {"packageVerificationCodeValue": code},
            "checksums": [{"algorithm": "SHA256", "checksumValue": empreinte}],
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": "NOASSERTION",
            "licenseInfoFromFiles": ["NOASSERTION"],
            "copyrightText": "NOASSERTION",
            "externalRefs": [{
                "referenceCategory": "PACKAGE-MANAGER",
                "referenceType": "purl",
                "referenceLocator": f"pkg:pypi/{meta['Name']}@{version}",
            }],
        })
        par_nom: dict[str, list[str]] = {}
        for ligne in meta.get_all("Requires-Dist") or []:
            trouve = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", ligne.strip())
            if not trouve:
                raise ValueError(f"{artefact.name} : Requires-Dist illisible : {ligne!r}")
            nom_dep = re.sub(r"[-_.]+", "-", trouve.group(0)).lower()
            par_nom.setdefault(nom_dep, []).append(" ".join(ligne.split()))
        for nom_dep, lignes in par_nom.items():
            exigences.setdefault(nom_dep, {})[id_paquet] = lignes

    for nom_dep in sorted(exigences):
        id_dep = _id_spdx("Dep", nom_dep)
        lignes = sorted({ligne for ls in exigences[nom_dep].values() for ligne in ls})
        paquets.append({
            "SPDXID": id_dep,
            "name": nom_dep,
            "downloadLocation": "NOASSERTION",
            "filesAnalyzed": False,
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": "NOASSERTION",
            "copyrightText": "NOASSERTION",
            # Pas de versionInfo : l'artefact declare une contrainte, la version est resolue a l'installation.
            "comment": "Requires-Dist : " + " | ".join(lignes),
            "externalRefs": [{
                "referenceCategory": "PACKAGE-MANAGER",
                "referenceType": "purl",
                "referenceLocator": f"pkg:pypi/{nom_dep}",
            }],
        })
        for id_paquet, declarees in exigences[nom_dep].items():
            optionnelle = all(re.search(r"\bextra\s*==", ligne) for ligne in declarees)
            relier(id_dep, "OPTIONAL_DEPENDENCY_OF" if optionnelle else "DEPENDENCY_OF", id_paquet)

    jeton = hashlib.sha256("".join(empreintes).encode("ascii")).hexdigest()
    return {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": f"nokido-{version}",
        "documentNamespace": f"https://spdx.org/spdxdocs/nokido-{version}-{jeton}",
        "creationInfo": {"created": cree, "creators": ["Tool: forge_release_assets"]},
        "packages": paquets,
        "files": fichiers,
        "relationships": relations,
    }


def verifier_sbom_release(sbom: Path, dist: Path) -> list[str]:
    """Relit les artefacts et compare : [] si l'inventaire decrit EXACTEMENT ces octets."""
    try:
        doc = json.loads(Path(sbom).read_text(encoding="utf-8"))
        version = doc["name"].removeprefix("nokido-")
        attendu = _document_sbom(Path(dist), version, doc["creationInfo"]["created"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, tarfile.TarError, zipfile.BadZipFile) as exc:
        return [f"SBOM ou artefacts illisibles : {exc}"]
    return [f"SBOM : `{cle}` ne decrit pas les artefacts" for cle in sorted({*attendu, *doc})
            if attendu.get(cle) != doc.get(cle)]


def generer_sbom_release(dist: Path, version: str) -> Path:
    """Ecrit `nokido-<version>.spdx.json` dans `dist`, puis le relit contre les artefacts. ValueError = refus."""
    dist = Path(dist)
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    quand = (datetime.datetime.fromtimestamp(int(epoch), datetime.timezone.utc) if epoch
             else datetime.datetime.now(datetime.timezone.utc))
    doc = _document_sbom(dist, version, quand.strftime("%Y-%m-%dT%H:%M:%SZ"))
    dest = dist / f"nokido-{version}.spdx.json"
    dest.write_bytes((json.dumps(doc, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    erreurs = verifier_sbom_release(dest, dist)
    if erreurs:
        dest.unlink()
        raise ValueError(" ; ".join(erreurs))
    return dest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="0.1.0")
    ap.add_argument("--branch", default="beta")
    ap.add_argument("--repo", default=None,
                    help="depot a archiver (defaut : ce depot). Pour une release "
                         "du dist : le clone dist, avec --branch = son commit D.")
    ap.add_argument("--out", default=None)
    ap.add_argument("--skip-pack", action="store_true")
    ap.add_argument("--skip-packs-sources", action="store_true",
                    help="REPETITION : sauter les packs par source (le lot ne les exige alors pas)")
    ap.add_argument("--vex", action="store_true",
                    help="joindre au LOT le scan pip-audit + OpenVEX (opt-in : le VEX de reference est produit par "
                         "--vex-release dans create-release ; par defaut une promotion locale, hors ligne, ne scanne pas)")
    ap.add_argument("--skip-vex", action="store_true",
                    help="compatibilite : force l'absence de VEX dans le lot (prime sur --vex)")
    ap.add_argument("--vendor-lock-only", action="store_true")
    ap.add_argument("--verifier-manifeste", action="store_true",
                    help="valider distribution/ (fail-closed) et sortir : 0 valide, 1 refuse")
    ap.add_argument("--sceller-manifeste", action="store_true",
                    help="MAINTENANCE : recalculer sha256/taille des composants `depot`")
    ap.add_argument("--pack-seul", action="store_true",
                    help="REPETITION : construire le SEUL Knowledge Pack du snapshot (--repo = son clone) pour la "
                         "release BROUILLON que l'essai importera sur les 3 OS (decision owner 16/10)")
    ap.add_argument("--cache-pack", default=None,
                    help="pack PRECEDENT du meme espace (bge-m3, meme decoupage) : ses vecteurs sont repris, seuls "
                         "les fragments neufs passent par l'embedder (21/10)")
    ap.add_argument("--vex-release", action="store_true",
                    help="generer, verifier et eventuellement signer le VEX de release pour --artefact")
    ap.add_argument("--sbom-release", action="store_true",
                    help="inventorier en SPDX 2.3 la wheel et la sdist du dossier --out (SBOM-INV-001, fail-closed)")
    ap.add_argument("--verifier-justifications", action="store_true",
                    help="valider config/vex_justifications.toml et config/sast_tri.toml (fail-closed)")
    ap.add_argument("--verifier-sast", action="store_true",
                    help="verifier le tri SAST (SAST-FLUX-002) contre --sast-alerts")
    ap.add_argument("--audit-dir", default=None,
                    help="dossier contenant les rapports JSON pip-audit par lock")
    ap.add_argument("--artefact", default=None,
                    help="artefact publie dont l'empreinte sha256 lie le document VEX")
    ap.add_argument("--vex-justifications", default=None,
                    help="chemin vers vex_justifications.toml")
    ap.add_argument("--sast-alerts", default=None,
                    help="rapport SARIF ou JSON d'alertes SAST a controler")
    ap.add_argument("--sast-tri", default=None,
                    help="chemin vers sast_tri.toml")
    ap.add_argument("--provenance", default=None,
                    help="attestation de provenance ou manifeste dont verifier l'egalite de sujet VEX")
    args = ap.parse_args()

    if args.verifier_justifications:
        try:
            charger_justifications_vex(Path(args.vex_justifications) if args.vex_justifications else None)
            charger_tri_sast(Path(args.sast_tri) if args.sast_tri else None)
        except (OSError, ValueError) as exc:
            print(f"[justifications] REFUSE : {exc}", file=sys.stderr)
            return 1
        return 0

    if args.verifier_sast:
        tri_p = Path(args.sast_tri) if args.sast_tri else None
        try:
            charger_tri_sast(tri_p)
        except (OSError, ValueError) as exc:
            print(f"[sast] REFUSE : {exc}", file=sys.stderr)
            return 1
        if args.sast_alerts:
            errs = verifier_tri_sast(Path(args.sast_alerts), tri_path=tri_p)
            if errs:
                print("[sast] REFUSE :\n  " + "\n  ".join(errs), file=sys.stderr)
                return 1
        return 0

    if args.vendor_lock_only:
        write_vendor_lock()
        return 0
    if args.sceller_manifeste:
        print(json.dumps(sceller_manifeste(), ensure_ascii=False, indent=2))
        return 0

    if args.sbom_release:
        if not args.out:
            print("[sbom-release] --out requis (dossier des artefacts)", file=sys.stderr)
            return 1
        try:
            dest = generer_sbom_release(Path(args.out), args.version)
        except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as exc:
            print(f"[sbom-release] REFUSE : {exc}", file=sys.stderr)
            return 1
        print(json.dumps({"sbom": str(dest), "sha256": sha256_file(dest)}))
        return 0

    if args.vex_release:
        if not args.artefact:
            print("[vex-release] --artefact requis", file=sys.stderr)
            return 1
        out_dir = Path(args.out) if args.out else Path(args.artefact).parent
        racine_scan = Path(args.repo) if args.repo else ROOT
        pem_env = _cle_vex_pem()
        try:
            signataire = signataire_vex_depuis_pem(pem_env, origine="env") if pem_env else None
            res = generer_vex_release(
                out_dir,
                args.version,
                racine_scan,
                artefact=Path(args.artefact),
                rapports_dir=Path(args.audit_dir) if args.audit_dir else None,
                justifications_path=Path(args.vex_justifications) if args.vex_justifications else None,
                provenance=Path(args.provenance) if args.provenance else None,
                signataire=signataire,
            )
            if args.sast_alerts:
                sast_errs = verifier_tri_sast(
                    Path(args.sast_alerts),
                    tri_path=Path(args.sast_tri) if args.sast_tri else None,
                )
                if sast_errs:
                    raise ValueError(" ; ".join(sast_errs))
        except (OSError, ValueError) as exc:
            print(f"[vex-release] REFUSE : {exc}", file=sys.stderr)
            return 1
        print(json.dumps({"vex": str(res["vex_path"]), "statements": len(res["doc"]["statements"])}))
        return 0

    man = valider_manifeste()
    if args.verifier_manifeste or not man["ok"]:
        print(json.dumps({k: man[k] for k in ("ok", "erreurs", "avertissements")},
                         ensure_ascii=False, indent=2))
        if not man["ok"]:
            # FAIL-CLOSED : pas de construction sur un manifeste refuse.
            print("[manifeste] REFUSE : aucune construction", file=sys.stderr)
            return 1
        return 0

    out_dir = Path(args.out) if args.out else (
        Path("C:/tmp") if sys.platform == "win32" else Path("/tmp")
    ) / "laforge-release" / f"v{args.version}"
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.pack_seul:
        # Pack CANDIDAT : construit AVANT l'essai, depuis le snapshot essaye, relu par l'importeur du dist
        # (build_rag_pack refuse sinon). 0.20.12 : le pack n'etait construit qu'a la promotion et jamais essaye.
        if not args.repo:
            print("[pack-seul] --repo (clone du snapshot de repetition) requis", file=sys.stderr)
            return 1
        import hashlib as _h
        pack = build_rag_pack(out_dir, args.version, args.repo,
                              **({"cache_pack": args.cache_pack} if args.cache_pack else {}))
        sha = _h.sha256(pack.read_bytes()).hexdigest()
        print(json.dumps({"pack": str(pack), "sha256": sha, "version": args.version}, ensure_ascii=False))
        print("[pack-seul] depot sur la release BROUILLON (session owner) :\n"
              "  gh release create v%s --draft --repo <depot public> --title \"v%s (brouillon de repetition)\" "
              "--notes \"Knowledge Pack candidat, sha256 %s\" %s\n"
              "  (brouillon deja cree : gh release upload v%s --clobber --repo <depot public> %s)"
              % (args.version, args.version, sha, pack, args.version, pack))
        return 0

    assets = []
    code_asset = build_code_tarball(out_dir, args.version, args.branch, args.repo)
    assets.append(code_asset)
    # Dans le LOT, jamais dans le depot : une construction ne mute pas sa
    # source. Et l'ajouter aux assets lui donne une empreinte au manifeste,
    # alors qu'un fichier ecrit a cote n'en aurait aucune.
    assets.append(write_vendor_lock(out_dir / "vendor.lock"))
    pem_env = _cle_vex_pem()
    signataire = None
    racine_scan = Path(args.repo) if args.repo else ROOT
    # Revue C4 (17/12) : VEX du lot en OPT-IN. Actif par defaut, il imposait pip-audit (egress PyPI/OSV) a toute
    # promotion locale et masquait le refus du pack par un `return 1` anterieur.
    vex_actif = bool(args.vex) and not args.skip_vex
    if vex_actif:
        try:
            signataire = signataire_vex_depuis_pem(pem_env, origine="env") if pem_env else None
            vex_res = generer_vex_release(
                out_dir,
                args.version,
                racine_scan,
                artefact=Path(args.artefact) if args.artefact else code_asset,
                rapports_dir=Path(args.audit_dir) if args.audit_dir else None,
                justifications_path=Path(args.vex_justifications) if args.vex_justifications else None,
                signataire=signataire,
            )
            assets.append(vex_res["vex_path"])
            if "dsse_path" in vex_res:
                assets.append(vex_res["dsse_path"])
                assets.append(vex_res["pub_jwk_path"])
        except (OSError, ValueError) as exc:
            print(f"[vex] REFUSE : {exc}", file=sys.stderr)
            return 1
    projet = list(assets)  # code, vendor.lock, VEX : produits par le projet, sous sa licence (OSPS-LE-02.02)
    if not args.skip_pack:
        # 1/11 (owner) : la voie de la promotion ne transmettait pas --cache-pack -> 44 797 fragments revectorises
        assets.append(build_rag_pack(out_dir, args.version, args.repo, cache_pack=args.cache_pack))
    avec_sources = not (args.skip_pack or args.skip_packs_sources)
    if avec_sources:
        assets.extend(build_rag_packs_sources(out_dir, args.version, man))
    write_sha256sums(out_dir, assets)
    manifest_path = write_manifest(out_dir, args.version, args.branch, assets,
                                   licences_des_artefacts(args.version, man, projet=projet))
    lot = verifier_lot(
        out_dir,
        args.version,
        man,
        racine=racine_scan,
        packs_sources=avec_sources,
        exiger_vex=vex_actif,
        expected_vex_sha256=sha256_file(Path(args.artefact) if args.artefact else code_asset),
        provenance=manifest_path if vex_actif else None,
        sast_alerts=Path(args.sast_alerts) if args.sast_alerts else None,
        sast_tri_path=Path(args.sast_tri) if args.sast_tri else None,
        public_jwks=signataire.jwk_publique() if signataire is not None else None,
    )
    if not lot["ok"]:
        print("[lot] REFUSE :\n  " + "\n  ".join(lot["erreurs"]), file=sys.stderr)
        return 1
    print_upload_help(out_dir, args.version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
