"""forge_coffre_obsidian.py — Nokido GENERE un coffre Obsidian lisible par l'owner (owner 2026-11-17).

Choix owner 17/11 (apres avis Gemini web) : coffre de fiches .md reliees par [[liens]], GENERE par Nokido,
SANS serveur MCP Obsidian (l'appli n'a pas a tourner), dans E:/nokido_coffre. Projection UNIDIRECTIONNELLE :
l'owner lit dans Obsidian, les agents passent par read/rag/index E: ; rien ici ne relit le coffre vers la base.

v2 (owner 17/11, schema Gemini AMENDE) :
  00_mocs/      moc_accueil + une carte par organe (moc_<organe>)
  10_organes/   org_<module> : un module du census, relie a sa carte
  20_veille/    vle_<depot> : un depot de l'index E: (lien GitHub, taille, mode d'emploi de --cherche)
  30_memoire/   fiches memoire COPIEES SOUS LEUR NOM (leurs [[liens]] resolvent par nom ; les renommer les casserait)
  90_owner/     a l'owner : jamais ecrit
Frontmatter : id (= nom du fichier), type, source, source_hash, provenance, updated, tags ; aretes dans un bloc
« Relations » en `cle:: [[cible]]`. PROTECTION : un fichier existant sans `provenance: generated` n'est JAMAIS
ecrase ; en 30_memoire, une copie modifiee depuis la derniere passe (manifeste) non plus. source_hash inchange =
aucune ecriture (mtime stables). Rien n'est supprime, sauf --purger-v1 (notes v1 MARQUEES du generateur).

POURQUOI UN MODULE NEUF : aucun exporteur de coffre (forge_retrieval_sweep « obsidian » + forge_deep_explore 17/11) ;
forge_memory_compactor ne fait que RESOUDRE les [[liens]] a la maniere d'Obsidian. REUTILISE : census
sandbox/workspace/organ_map_full.json, table `depots` de H:/nokido_veille_index.db (forge_veille_index_e ; E: archive le 06/12).

Usage : --generer | --compter  [--coffre E:/nokido_coffre] [--purger-v1] [--junit f.xml [--junit-sha SHA]]...
Preuve : VERIFIED/STALE/FAILED/DECLARED viennent des junit passes en argument (SHA jamais devine : --junit-sha ou
manifest.json voisin « commit_sha »). Aucun junit -> aucune fiche VERIFIED.
"""
from __future__ import annotations

__FORGE_COLOR__ = "memoire/coffre-obsidian"

import ast
import calendar
import hashlib
import json
import logging
import os
import re
import sqlite3
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
def _racine_donnees():
    """DONNEES par forge_db_path.racine_donnees() (cliquet racine_donnees) ; repli : racine du code, comme avant."""
    try:
        from nokido_agent.app.forge_db_path import racine_donnees
    except ImportError:
        try:
            from forge_db_path import racine_donnees
        except ImportError:
            return ROOT
    return racine_donnees()


CENSUS = _racine_donnees() / "sandbox" / "workspace" / "organ_map_full.json"
COFFRE = Path(os.environ.get("NOKIDO_COFFRE") or "E:/nokido_coffre")
MEMOIRE = Path(os.environ.get("NOKIDO_MEMOIRE_DIR") or ROOT / "memory")
# 04/12 (NR test_obsidian_lit_l_index_vivant_nr) : les veilles vivent sur H depuis le 25/11 ; E: n'en garde qu'une
# sauvegarde froide (index du 17/11). Meme defaut que l'organe proprietaire (forge_veille_index_e.INDEX).
INDEX_E = Path(os.environ.get("NOKIDO_VEILLE_INDEX") or "H:/nokido_veille_index.db")
GENERE = "provenance: generated"
MARQUEUR_V1 = "genere_par: forge_coffre_obsidian"
_RE_HASH = re.compile(r"^(?:# )?source_hash: (\w+)$", re.M)
_RE_GENERATED_AT = re.compile(r"^generated_at:\s*(\S+)\s*$", re.M)
SEUIL_FRAICHEUR_JOURS = 7
FICHIER_FRAICHEUR = ".fraicheur.json"


def slug(texte: str) -> str:
    """ASCII snake_case : nom de note unique, sur pour un [[lien]]. Pure (NR)."""
    t = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_") or "sans_nom"


STATUTS_PREUVE = ("VERIFIED", "STALE", "FAILED", "DECLARED", "UNKNOWN")
# Etats de source_sha qui ne sont PAS un SHA : jamais confondus (UNKNOWN = git illisible).
ETATS_SANS_SHA = ("UNKNOWN", "NON_SUIVI", "SOURCE_ABSENTE")


def etat_source(ch: str, shas: dict[str, str]) -> str:
    """SHA si suivi ; SOURCE_ABSENTE si le fichier n'est pas sur disque ; NON_SUIVI si present mais sans commit ;
    UNKNOWN seulement si git est illisible (shas vide). Pure hors disque (NR)."""
    if not ch or not (ROOT / ch).exists():
        return "SOURCE_ABSENTE"
    if not shas:
        return "UNKNOWN"
    return shas.get(ch) or "NON_SUIVI"


def note(id_: str, type_: str, source: str, tags: list[str], corps: str, relations: list[tuple[str, str]],
         source_sha: str = "UNKNOWN", evidence_status: str = "UNKNOWN", preuve: dict | None = None) -> str:
    """Rend une note generee ; source_hash couvre tout sauf `updated`, `generated_at` et `verified_at`
    (horodatages poses a l'ecriture). verified_at seulement si VERIFIED. Pure (NR)."""
    if evidence_status not in STATUTS_PREUVE:
        evidence_status = "UNKNOWN"
    if evidence_status == "VERIFIED" and (not source_sha or source_sha in ETATS_SANS_SHA):
        evidence_status = "UNKNOWN"  # preuve verifiee sans le commit qui la porte = contradictoire
    rel = "\n".join(f"- {k}:: [[{v}]]" for k, v in relations)
    tete = (f"id: {id_}\ntype: {type_}\nsource: \"{source}\"\n{GENERE}\ntags: [{', '.join(tags)}]\n"
            f"source_sha: {source_sha}\nevidence_status: {evidence_status}")
    fond = f"{corps.rstrip()}\n\n**Relations**\n{rel}\n" if rel else f"{corps.rstrip()}\n"
    if preuve:
        tete += f"\ncurrent_blob_sha: {preuve.get('current_blob_sha') or 'UNKNOWN'}"
        if preuve.get("verified_blob_sha"):
            tete += (f"\nverified_blob_sha: {preuve['verified_blob_sha']}"
                     f"\nverified_commit_sha: {preuve.get('verified_commit_sha', 'UNKNOWN')}"
                     f"\nverified_by: [{', '.join(preuve.get('verified_by', []))}]")
    h = hashlib.sha256((tete + fond).encode("utf-8")).hexdigest()[:8]
    if preuve and preuve.get("verified_at") and evidence_status in ("VERIFIED", "STALE"):
        ver = f"\nverified_at: {preuve['verified_at']}"  # horodatage du junit, jamais celui de la generation
    else:
        ver = "\nverified_at: @UPDATED@" if evidence_status == "VERIFIED" and not preuve else ""
    return f"---\n{tete}\nsource_hash: {h}\nupdated: @UPDATED@\ngenerated_at: @UPDATED@{ver}\n---\n{fond}"


def base_yaml(dossier: str, colonnes: list[str], nom: str, filtre: str | None = None, tri: str | None = None) -> str:
    """Vue native Obsidian Bases (YAML) ; en-tete commentaire = marque generateur + source_hash. Pure (NR)."""
    f = [f'file.inFolder("{dossier}")'] + ([filtre] if filtre else [])
    corps = "filters:\n  and:\n" + "".join(f"    - {json.dumps(x, ensure_ascii=False)}\n" for x in f)
    corps += f"views:\n  - type: table\n    name: {json.dumps(nom)}\n    order: [{', '.join(colonnes)}]\n"
    if tri:
        corps += f"    sort:\n      - property: {tri}\n        direction: DESC\n"
    h = hashlib.sha256(corps.encode("utf-8")).hexdigest()[:8]
    return f"# {GENERE}\n# source_hash: {h}\n{corps}"


_SHA_GIT: dict[str, str] | None = None


def _shas_git() -> dict[str, str]:
    """Dernier commit ayant touche chaque fichier (un seul `git log`) ; vide si git indisponible."""
    global _SHA_GIT
    if _SHA_GIT is None:
        _SHA_GIT = {}
        try:
            import subprocess
            # safe.directory : le generateur tourne aussi sous un compte qui ne possede pas le depot (bac) ;
            # sans lui git rend rc 128 et stdout vide -> source_sha UNKNOWN sur tout le coffre (mesure 09/12).
            res = subprocess.run(["git", "-c", f"safe.directory={ROOT.as_posix()}", "log", "--name-only",
                                  "--format=@@%H"], cwd=ROOT, capture_output=True,
                                 text=True, encoding="utf-8", errors="replace", timeout=120)
            if res.returncode != 0:
                __import__("logging").getLogger(__name__).warning(
                    "source_sha ILLISIBLE : git log rc=%s (%s)", res.returncode, (res.stderr or "").strip()[:200])
                return _SHA_GIT
            out = res.stdout
            cur = ""
            for ligne in out.splitlines():
                if ligne.startswith("@@"):
                    cur = ligne[2:]
                elif ligne.strip() and cur:
                    _SHA_GIT.setdefault(ligne.strip(), cur)
        except (OSError, ValueError, Exception):  # muet-ok : pas de git = source_sha UNKNOWN, dit
            _SHA_GIT = {}
    return _SHA_GIT


def lire_junit(chemin: Path, sha: str) -> dict:
    """Parse un junit pytest en flux. -> {sha, ts, cas: [(classname, name, 'ok'|'failed'|'skipped')]}.
    skipped n'est jamais un succes ; failure/error = failed. Pure hors disque (NR)."""
    import xml.etree.ElementTree as ET
    cas, ts = [], ""
    for ev, el in ET.iterparse(str(chemin), events=("start", "end")):
        if ev == "start" and el.tag == "testsuite" and not ts:
            ts = el.get("timestamp") or ""
        elif ev == "end" and el.tag == "testcase":
            tags = {c.tag for c in el}
            etat = "failed" if tags & {"failure", "error"} else "skipped" if "skipped" in tags else "ok"
            cas.append((el.get("classname") or "", el.get("name") or "", etat))
            el.clear()
    if not ts:
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(Path(chemin).stat().st_mtime))
    return {"sha": sha, "ts": ts, "cas": cas, "fichier": Path(chemin).name}


def charger_junits(chemins: list[str], shas: list[str]) -> tuple[list[dict], list[str]]:
    """Associe chaque junit a son SHA : --junit-sha (meme nombre, par ordre) sinon manifest.json voisin
    (commit_sha). Jamais devine : sans SHA le junit est ecarte et dit."""
    out, rejets = [], []
    for i, c in enumerate(chemins):
        p = Path(c)
        sha = shas[i] if len(shas) == len(chemins) else ""
        if not sha:
            try:
                sha = str(json.loads((p.parent / "manifest.json").read_text(encoding="utf-8")).get("commit_sha") or "")
            except (OSError, ValueError, AttributeError):
                sha = ""
        if not sha:
            rejets.append(f"{p.name}: SHA absent")
            continue
        try:
            out.append(lire_junit(p, sha))
        except (OSError, ValueError, Exception) as e:  # muet-ok : junit illisible = ecarte, dit
            rejets.append(f"{p.name}: illisible ({type(e).__name__})")
    return out, rejets


def _git(args: list[str]) -> str:
    import subprocess
    try:
        r = subprocess.run(["git", "-c", f"safe.directory={ROOT.as_posix()}", *args], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, ValueError):
        return ""


def etat_preuve(ch: str, lies: list[str], junits: list[dict], source_sha: str) -> dict:
    """Etat de preuve d'un module. lies = stems de NR lies. Un cas junit est rattache a un NR si le stem figure
    dans son classname. VERIFIED = test reussi ET blob au SHA du junit == blob courant. Pure hors git (NR)."""
    res = {"etat": "UNKNOWN"}
    if not lies:
        return res
    res["etat"] = "DECLARED"
    courant = _git(["hash-object", ch]) or _git(["rev-parse", f"HEAD:{ch}"])
    res["current_blob_sha"] = courant or "UNKNOWN"
    if source_sha in ETATS_SANS_SHA:
        return res  # module non suivi / absent : jamais VERIFIED
    ordre = sorted(junits, key=lambda j: j["ts"], reverse=True)
    reussis = []  # (junit, nr)
    for nr in lies:
        vus = [(j, [c for c in j["cas"] if nr in c[0].split(".")]) for j in ordre]
        vus = [(j, cs) for j, cs in vus if cs]
        if vus and any(c[2] == "failed" for c in vus[0][1]):
            res["etat"] = "FAILED"
            return res
        for j, cs in vus:
            if any(c[2] == "ok" for c in cs):
                reussis.append((j, nr, next(c[1] for c in cs if c[2] == "ok")))
    if not reussis:
        return res
    choix = None
    for j, nr, t in reussis:
        if _git(["rev-parse", f"{j['sha']}:{ch}"]) == courant and courant:
            choix = (j, nr, t)
            break
    j, nr, t = choix or reussis[0]
    blob = _git(["rev-parse", f"{j['sha']}:{ch}"])
    res.update(etat="VERIFIED" if choix else "STALE", verified_blob_sha=blob or "UNKNOWN",
               verified_commit_sha=j["sha"], verified_at=j["ts"],
               verified_by=sorted({f"{n}::{tt}" for jj, n, tt in reussis if jj is j}))
    return res


def _jetons(p: Path) -> set[str]:
    try:
        return set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", p.read_text(encoding="utf-8", errors="replace")))
    except OSError:
        return set()


def _tests_nr() -> dict[str, set[str]]:
    d = ROOT / "tests" / "nr"
    return {p.stem: _jetons(p) for p in sorted(d.glob("*.py"))} if d.is_dir() else {}


def _api_publique(chemin: Path) -> tuple[list[str], set[str]]:
    """(signatures publiques de premier niveau, noms importes) via ast ; vides si illisible."""
    try:
        arbre = ast.parse(chemin.read_text(encoding="utf-8", errors="replace"))
    except (SyntaxError, ValueError, OSError):
        return [], set()
    sigs, imp = [], set()
    for n in arbre.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("_"):
            sigs.append(f"def {n.name}({ast.unparse(n.args)})")
        elif isinstance(n, ast.ClassDef) and not n.name.startswith("_"):
            sigs.append(f"class {n.name}")
    for n in ast.walk(arbre):
        if isinstance(n, ast.Import):
            imp.update(a.name.split(".")[-1] for a in n.names)
        elif isinstance(n, ast.ImportFrom):
            if n.module:
                imp.add(n.module.split(".")[-1])
            imp.update(a.name for a in n.names)
    return sigs[:40], imp


def _doc_complet(chemin: Path) -> str:
    try:
        d = ast.get_docstring(ast.parse(chemin.read_text(encoding="utf-8", errors="replace")))
    except (SyntaxError, ValueError, OSError):
        return ""
    return (d or "").strip()[:1200]


def ids_modules(modules: list[str]) -> dict[str, str]:
    """org_<slug> unique par module ; collision (Nokido.py/nokido.py, x.py/_x.py) -> suffixe stable tire du nom
    d'origine, sinon une note en ecrasait une autre en silence (mesure 17/11 : 2 notes perdues). Pure (NR)."""
    vus: dict[str, int] = {}
    for m in modules:
        b = f"org_{slug(Path(m).stem)}"
        vus[b] = vus.get(b, 0) + 1
    return {m: (f"org_{slug(Path(m).stem)}" if vus[f"org_{slug(Path(m).stem)}"] == 1
                else f"org_{slug(Path(m).stem)}_{hashlib.sha256(m.encode()).hexdigest()[:4]}") for m in modules}


def decider_ecriture(existant: str | None, neuf: str) -> str:
    """'ecrire' | 'inchange' | 'protege'. Un fichier sans provenance generated appartient a l'owner. Pure (NR)."""
    if existant is None:
        return "ecrire"
    if GENERE not in existant.split("\n---", 1)[0]:
        return "protege"
    a, n = _RE_HASH.search(existant), _RE_HASH.search(neuf)
    return "inchange" if a and n and a.group(1) == n.group(1) else "ecrire"


def _doc(chemin: Path) -> str:
    try:
        d = ast.get_docstring(ast.parse(chemin.read_text(encoding="utf-8", errors="replace")))
    except (SyntaxError, ValueError, OSError):
        return ""
    return d.strip().splitlines()[0][:240] if d and d.strip() else ""


def _chemins_modules() -> dict[str, str]:
    vus: dict[str, str] = {}
    for sous in ("app", "tools", ""):
        for p in (ROOT / sous if sous else ROOT).glob("*.py"):
            vus.setdefault(p.name, str(p.relative_to(ROOT)).replace("\\", "/"))
    return vus


def _veille() -> tuple[list[tuple], str]:
    if not INDEX_E.exists():
        return [], "ILLISIBLE"
    c = sqlite3.connect(f"file:{INDEX_E.as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        return c.execute("SELECT nom, url, taille, fichiers, indexe_le FROM depots ORDER BY nom").fetchall(), "ok"
    finally:
        c.close()


def plan(junits: list[dict] | None = None) -> tuple[dict[str, str], dict]:
    census = json.loads(CENSUS.read_text(encoding="utf-8"))
    par_organe: dict[str, list[str]] = {}
    for mod, org in census.get("module_organ", {}).items():
        par_organe.setdefault(org, []).append(mod)
    chemins, notes = _chemins_modules(), {}
    ids = ids_modules(list(census.get("module_organ", {})))
    stems = [Path(m).stem for m in ids]
    par_stem = {Path(m).stem: i for m, i in ids.items() if stems.count(Path(m).stem) == 1}
    tests, shas = _tests_nr(), _shas_git()
    preuves_utiles: set[str] = set()
    for org, mods in par_organe.items():
        moc = f"moc_{slug(org)}"
        notes[f"00_mocs/{moc}.md"] = note(moc, "moc", "sandbox/workspace/organ_map_full.json", ["moc", "organe"],
                                         f"# {org}\n\n{len(mods)} modules.",
                                         [("retour", "moc_accueil")] + [("contient", ids[m]) for m in sorted(mods)])
        for m in mods:
            ch, oid = chemins.get(m, ""), ids[m]
            stem = Path(m).stem
            if not ch:
                corps_absent = (
                    f"# {stem}\n\n`ILLISIBLE`\n\n"
                    f"## Mission\n\nunknown\n\n"
                    f"## Responsabilités\n\n{f'Organe : {org}' if org else 'unknown'}\n\n"
                    f"## Fonctionnement\n\nunknown\n\n"
                    f"## Relations\n\nunknown\n\n"
                    f"## Modules\n\nunknown (fichier introuvable dans app/, tools/ ou la racine)\n\n"
                    f"## Contrats\n\nunknown\n\n"
                    f"## Défaillances connues\n\nunknown\n\n"
                    f"## Preuves\n\nunknown"
                )
                notes[f"10_organes/{oid}.md"] = note(
                    oid, "organe", "ILLISIBLE", ["module", slug(org)],
                    corps_absent, [("organe", moc)],
                    source_sha="SOURCE_ABSENTE")
                continue
            # un [[x]] d'une docstring n'est pas un lien du coffre : neutralise
            mission = (_doc_complet(ROOT / ch) or _doc(ROOT / ch)).replace("[[", "[ [")
            sigs, imp = _api_publique(ROOT / ch)
            teste = [t for t, jet in tests.items() if stem in jet]
            preuves_utiles.update(teste)
            rels = [("organe", moc)] + [("importe", par_stem[i]) for i in sorted(imp)
                                        if i in par_stem and par_stem[i] != oid]
            rels += [("teste_par", f"nr_{slug(t)}") for t in teste]
            ssha = etat_source(ch, shas)
            pr = etat_preuve(ch, teste, junits or [], ssha)
            imports_verifies = [par_stem[i] for i in sorted(imp) if i in par_stem and par_stem[i] != oid]
            resume_rels = []
            if org:
                resume_rels.append(f"- organe : `{org}`")
            if imports_verifies:
                resume_rels.append(f"- imports : {len(imports_verifies)} module(s) suivi(s)")
            if teste:
                resume_rels.append(f"- preuves liees : {len(teste)} NR")
            if pr["etat"] == "VERIFIED":
                sec_preuves = (
                    f"- statut : `VERIFIED`\n"
                    f"- commit : `{pr.get('verified_commit_sha', 'UNKNOWN')}`\n"
                    f"- verified_at : `{pr.get('verified_at', 'UNKNOWN')}`\n"
                    f"- verified_by : {', '.join(pr.get('verified_by', [])) or 'unknown'}"
                )
            elif pr["etat"] != "UNKNOWN":
                sec_preuves = f"- statut : `{pr['etat']}`"
            else:
                sec_preuves = "unknown"
            corps = (
                f"# {stem}\n\n`{ch}`\n\n"
                f"## Mission\n\n{mission or 'unknown'}\n\n"
                f"## Responsabilités\n\n{f'Organe : {org}' if org else 'unknown'}\n\n"
                f"## Fonctionnement\n\n"
                + ("\n".join(f"- `{s}`" for s in sigs) or "unknown")
                + "\n\n## Relations\n\n"
                + ("\n".join(resume_rels) or "unknown")
                + f"\n\n## Modules\n\n- `{ch}`"
                + "\n\n## Contrats\n\n"
                + ("\n".join(f"- `tests/nr/{t}.py`" for t in teste) or "unknown")
                + "\n\n## Défaillances connues\n\nunknown"
                + f"\n\n## Preuves\n\n{sec_preuves}"
            )
            notes[f"10_organes/{oid}.md"] = note(
                oid, "organe", ch, ["module", slug(org)], corps, rels, source_sha=ssha,
                evidence_status=pr["etat"], preuve=pr)
    for t in sorted(preuves_utiles):
        nid = f"nr_{slug(t)}"
        notes[f"40_preuves/{nid}.md"] = note(nid, "preuve", f"tests/nr/{t}.py", ["preuve", "nr"],
                                             f"# {t}\n\n`tests/nr/{t}.py`", [("retour", "moc_accueil")],
                                             source_sha=shas.get(f"tests/nr/{t}.py", "UNKNOWN"))
    depots, etat_veille = _veille()
    for nom, url, taille, fichiers, _ix in depots:
        vid = f"vle_{slug(nom)}"
        notes[f"20_veille/{vid}.md"] = note(
            vid, "fiche_veille", f"{INDEX_E.as_posix()}#depots/{nom}", ["veille", "depot"],
            f"# {nom}\n\n{url or '(url inconnue)'}\n\nfichiers:: {fichiers or 0}\ntaille_mo:: {round((taille or 0) / 1e6, 1)}\n\n"
            f"Chercher dedans : `tools/forge_veille_index_e.py --cherche \"<requete>\"`", [("index", "moc_index_veille_e")])
    notes["00_mocs/moc_index_veille_e.md"] = note(
        "moc_index_veille_e", "moc", INDEX_E.as_posix(), ["moc", "veille"],
        f"# Index de veille E:\n\n{len(depots)} depots ({etat_veille}).", [("retour", "moc_accueil")]
        + [("contient", f"vle_{slug(d[0])}") for d in depots])
    notes["00_mocs/moc_accueil.md"] = note(
        "moc_accueil", "moc", "tools/forge_coffre_obsidian.py", ["moc", "accueil"],
        f"# Nokido — coffre genere\n\nCensus du {census.get('generated_at', '?')}. Dossiers 00 a 30 reecrits par Nokido ; "
        f"tes notes : 90_owner/ (jamais touche). Fiches memoire : 30_memoire/, index "
        + ("[[MEMORY]]." if (MEMOIRE / "MEMORY.md").exists() else "MEMORY (absent)."),
        [("index", "moc_index")] + [("organe", f"moc_{slug(o)}") for o in sorted(par_organe)]
        + [("veille", "moc_index_veille_e")])
    fiches = sorted(p.stem for p in MEMOIRE.glob("*.md")) if MEMOIRE.is_dir() else []
    notes["00_mocs/moc_index.md"] = note_index(notes, fiches)
    notes["00_mocs/organes.base"] = base_yaml("10_organes", ["file.name", "organe", "evidence_status", "generated_at"],
                                              "Organes")
    # pas de filtre sur source_sha : la vue montre tous les etats (SHA, NON_SUIVI, SOURCE_ABSENTE, UNKNOWN)
    notes["00_mocs/fraicheur.base"] = base_yaml("10_organes", ["file.name", "generated_at", "source_sha"],
                                                "Fraicheur", tri="generated_at")
    notes["00_mocs/fraicheur.base"] = base_yaml(
        "10_organes", ["file.name", "evidence_status", "verified_blob_sha", "current_blob_sha", "verified_at",
                       "source_sha"], "Fraicheur", filtre='evidence_status != "UNKNOWN"', tri="generated_at")
    notes["00_mocs/preuves_manquantes.base"] = base_yaml(
        "10_organes", ["file.name", "organe", "evidence_status"], "Preuves manquantes",
        filtre='evidence_status != "VERIFIED"')
    cibles = {rel.rpartition("/")[2][:-3] for rel in notes if rel.endswith(".md")} | set(fiches) \
        | {rel.rpartition("/")[2] for rel in notes if rel.endswith(".base")}
    textes_fiches = {f: (_lire(MEMOIRE / f"{f}.md") or "") for f in fiches}
    cl = classer_liens({r: t for r, t in notes.items() if r.endswith(".md")}, textes_fiches, cibles)
    morts = cl["liens_morts"]
    return notes, {"veille": etat_veille, "depots": len(depots), "liens_morts": len(morts),
                   "liens_morts_exemples": morts[:10], "liens_a_ecrire": len(cl["liens_a_ecrire"]),
                   "liens_a_ecrire_exemples": cl["liens_a_ecrire"][:10],
                   "liens_renommes": len(cl["liens_renommes"]), "table_cibles": cl["table_cibles"],
                   "notes_generees": len(notes), "notes_memoire_copiees": len(fiches),
                   "notes_total_coffre": len(notes) + len(fiches)}


_RE_LIEN = re.compile(r"\[\[([^\]\|#]+)")
_RE_CODE = re.compile(r"```.*?(?:```|\Z)|~~~.*?(?:~~~|\Z)|`[^`\n]*`", re.S)


def _liens(texte: str) -> list[str]:
    """Cibles [[x]] hors blocs et code en ligne (un [[x]] de code n'est pas un lien)."""
    return [m.strip() for m in _RE_LIEN.findall(_RE_CODE.sub("", texte))]


def _renomme(c: str, cibles: set[str]) -> str | None:
    s = slug(c)
    for cand in (s, f"org_{s}", f"nr_{s}", f"moc_{s}"):
        if cand in cibles:
            return cand
    return None


def classer_liens(notes: dict[str, str], fiches: dict[str, str], cibles: set[str]) -> dict:
    """(a) fiche memoire a ecrire : cible absente citee par une fiche memoire (gardee, comptee a part) ;
    (c) renommee : resolue vers une note existante sous un autre id ; reste = morts (generateur fautif). Pure (NR)."""
    morts, a_ecrire, renommes = set(), set(), {}
    for source, banque in ((notes, "g"), (fiches, "m")):
        for t in source.values():
            for c in _liens(t):
                if c in cibles:
                    continue
                r = _renomme(c, cibles)
                if r:
                    renommes[c] = r
                elif banque == "m":
                    a_ecrire.add(c)
                else:
                    morts.add(c)
    a_ecrire -= morts
    table = ([{"cible": c, "categorie": "morte_generateur"} for c in sorted(morts)]
             + [{"cible": c, "categorie": "a_ecrire_fiche_memoire"} for c in sorted(a_ecrire)]
             + [{"cible": c, "categorie": f"renommee->{r}"} for c, r in sorted(renommes.items())])
    return {"liens_morts": sorted(morts), "liens_a_ecrire": sorted(a_ecrire), "liens_renommes": renommes,
            "table_cibles": table}


_BASES = """## Vues (Obsidian Bases)

![[organes.base]]

![[fraicheur.base]]

![[preuves_manquantes.base]]
"""
_DATAVIEW = _BASES  # alias : l'ancien nom pointe sur les vues natives


def note_index(notes: dict[str, str], fiches: list[str]) -> str:
    """Note-index du coffre (owner 17/11) : compteurs, liste A-Z par dossier, tableaux Dataview. Pure (NR)."""
    par_dossier: dict[str, list[str]] = {}
    for rel in notes:
        d, _, f = rel.rpartition("/")
        if d:
            par_dossier.setdefault(d, []).append(f[:-3])
    par_dossier["30_memoire"] = list(fiches)
    tete = "\n".join(f"- {d} : {len(v)} notes" for d, v in sorted(par_dossier.items()))
    listes = "\n\n".join(f"## {d}\n" + "\n".join(f"- [[{n}]]" for n in sorted(v, key=str.lower))
                         for d, v in sorted(par_dossier.items()))
    return note("moc_index", "moc", "tools/forge_coffre_obsidian.py", ["moc", "index"],
                f"# Index du coffre\n\n{tete}\n\n{_DATAVIEW}\n{listes}", [("retour", "moc_accueil")])


def _lire(p: Path) -> str | None:
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return None


def _purger_v1(coffre: Path, ecrire: bool) -> int:
    n = 0
    for d in ("Organes", "Modules"):
        for p in (coffre / d).glob("*.md") if (coffre / d).is_dir() else []:
            if MARQUEUR_V1 in (_lire(p) or "")[:200]:
                n += 1
                if ecrire:
                    p.unlink()
    acc = coffre / "Accueil.md"
    if MARQUEUR_V1 in (_lire(acc) or "")[:200]:
        n += 1
        if ecrire:
            acc.unlink()
    for p in (coffre / "Memoire").glob("*.md") if (coffre / "Memoire").is_dir() else []:
        src = MEMOIRE / p.name
        if src.exists() and _lire(src) == _lire(p):
            n += 1
            if ecrire:
                p.unlink()
    if ecrire:
        for d in ("Organes", "Modules", "Memoire"):
            try:
                (coffre / d).rmdir()  # seulement si vide : une note owner l'y garde
            except OSError:  # muet-ok : dossier non vide = une note owner l'y garde, c'est le but
                pass
    return n


def _parse_iso_utc(ts: str) -> float | None:
    """Parse un horodatage UTC ISO (%Y-%m-%dT%H:%MZ ou %Y-%m-%dT%H:%M:%SZ) en epoch secondes."""
    for fmt in ("%Y-%m-%dT%H:%MZ", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return float(calendar.timegm(time.strptime(ts.strip(), fmt)))
        except (ValueError, TypeError):  # muet-ok : format suivant essaye ; aucun format -> None, dit par l'appelant
            continue
    return None


def verifier_fraicheur(coffre: Path, *, seuil_jours: float = SEUIL_FRAICHEUR_JOURS,
                       maintenant: float | None = None) -> dict:
    """Controle l'age de la derniere generation du coffre ; signale PERIME au-dela de seuil_jours."""
    if not coffre.anchor or not Path(coffre.anchor).exists() or not coffre.is_dir():
        return {"ok": False, "etat": "ILLISIBLE", "perime": True, "age_jours": None,
                "seuil_jours": seuil_jours, "alerte": f"coffre illisible : {coffre}"}
    candidats: list[tuple[float, str]] = []
    temoin = coffre / FICHIER_FRAICHEUR
    if temoin.is_file():
        try:
            data = json.loads(temoin.read_text(encoding="utf-8"))
            ts_str = str(data.get("generated_at") or "")
            ts_val = _parse_iso_utc(ts_str)
            if ts_val is not None:
                candidats.append((ts_val, ts_str))
        except (OSError, ValueError, TypeError) as exc:
            # temoin illisible : repli sur les generated_at des notes, mais l'ecart est DIT (jamais muet)
            logging.getLogger(__name__).warning("temoin de fraicheur illisible %s : %s", temoin, type(exc).__name__)
    for sous in ("00_mocs", "10_organes", "20_veille", "40_preuves"):
        d = coffre / sous
        if not d.is_dir():
            continue
        for p in d.glob("*.md"):
            txt = _lire(p) or ""
            if GENERE not in txt.split("\n---", 1)[0]:
                continue
            m = _RE_GENERATED_AT.search(txt)
            if m:
                ts_val = _parse_iso_utc(m.group(1))
                if ts_val is not None:
                    candidats.append((ts_val, m.group(1)))
    if not candidats:
        return {"ok": False, "etat": "ABSENT", "perime": True, "age_jours": None,
                "seuil_jours": seuil_jours, "alerte": "aucun horodatage generated_at trouve dans le coffre"}
    last_ts, last_iso = max(candidats, key=lambda x: x[0])
    ref = float(maintenant) if maintenant is not None else time.time()
    age_jours = round(max(0.0, (ref - last_ts) / 86400.0), 3)
    if age_jours > seuil_jours:
        alerte = f"coffre Obsidian PERIME : {age_jours} j > seuil {seuil_jours} j ({last_iso})"
        logging.getLogger(__name__).warning("%s", alerte)
        return {"ok": False, "etat": "PERIME", "perime": True, "age_jours": age_jours,
                "seuil_jours": seuil_jours, "derniere_generation": last_iso, "alerte": alerte}
    return {"ok": True, "etat": "FRAIS", "perime": False, "age_jours": age_jours,
            "seuil_jours": seuil_jours, "derniere_generation": last_iso, "alerte": ""}


def verifier_liens_post_generation(coffre: Path) -> dict:
    """Controle post-generation sur disque : verifie 0 lien mort dans les notes generees."""
    notes_disk: dict[str, str] = {}
    fiches_disk: dict[str, str] = {}
    cibles_disk: set[str] = set()
    for sous in ("00_mocs", "10_organes", "20_veille", "40_preuves"):
        d = coffre / sous
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.md")):
            cibles_disk.add(p.stem)
            notes_disk[f"{sous}/{p.name}"] = _lire(p) or ""
        for p in sorted(d.glob("*.base")):
            cibles_disk.add(p.name)
    mem_dir = coffre / "30_memoire"
    if mem_dir.is_dir():
        for p in sorted(mem_dir.glob("*.md")):
            cibles_disk.add(p.stem)
            fiches_disk[p.stem] = _lire(p) or ""
    return classer_liens(notes_disk, fiches_disk, cibles_disk)


def generer(coffre: Path, ecrire: bool, purger_v1: bool = False, junits: list[dict] | None = None) -> dict:
    if not coffre.anchor or not Path(coffre.anchor).exists():
        return {"ok": False, "etat": "ILLISIBLE", "raison": f"volume absent : {coffre.anchor}"}
    notes, info = plan(junits)
    obs = coffre / ".obsidian"
    if ecrire and not obs.exists():  # existant = configuration de l'owner, intouchee
        obs.mkdir(parents=True, exist_ok=True)
        (obs / "core-plugins.json").write_text(
            json.dumps(["file-explorer", "global-search", "bases", "properties", "graph", "backlink", "canvas",
                        "outgoing-link", "tag-pane"], indent=2), encoding="utf-8")
    cpt = {"ecrire": 0, "inchange": 0, "protege": 0}
    maintenant = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())
    for rel, txt in notes.items():
        cible = coffre / rel
        verdict = decider_ecriture(_lire(cible) if cible.exists() else None, txt)
        cpt[verdict] += 1
        if ecrire and verdict == "ecrire":
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_text(txt.replace("@UPDATED@", maintenant), encoding="utf-8")
    mem = {"copie": 0, "inchange": 0, "protege": 0}
    manif_p = coffre / "30_memoire" / ".manifeste.json"
    manif = json.loads(_lire(manif_p) or "{}")
    for f in sorted(MEMOIRE.glob("*.md")) if MEMOIRE.is_dir() else []:
        src, dst = f.read_bytes(), coffre / "30_memoire" / f.name
        h = hashlib.sha256(src).hexdigest()[:16]
        if dst.exists():
            cur = hashlib.sha256(dst.read_bytes()).hexdigest()[:16]
            if cur == h:
                mem["inchange"] += 1
                continue
            if manif.get(f.name) != cur:  # modifiee hors du generateur -> a l'owner
                mem["protege"] += 1
                continue
        mem["copie"] += 1
        if ecrire:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(src)
            manif[f.name] = h
    if ecrire:
        manif_p.parent.mkdir(parents=True, exist_ok=True)
        manif_p.write_text(json.dumps(manif, indent=0), encoding="utf-8")
        (coffre / "90_owner").mkdir(parents=True, exist_ok=True)
        (coffre / FICHIER_FRAICHEUR).write_text(
            json.dumps({"generated_at": maintenant, "head_sha": _git(["rev-parse", "HEAD"]) or "UNKNOWN"},
                       ensure_ascii=False),
            encoding="utf-8")
    purges = _purger_v1(coffre, ecrire) if purger_v1 else 0
    post_liens = verifier_liens_post_generation(coffre) if ecrire else {"liens_morts": []}
    morts_post = len(post_liens["liens_morts"])
    ok_liens = info["liens_morts"] == 0 and morts_post == 0
    fraicheur = verifier_fraicheur(coffre) if coffre.is_dir() else {"ok": False, "etat": "ABSENT", "perime": True}
    res = {"ok": ok_liens, "coffre": str(coffre), "ecrit": ecrire, "notes": cpt, "memoire": mem,
           "memoire_source": str(MEMOIRE) if MEMOIRE.is_dir() else "ILLISIBLE", "v1_purgees": purges,
           "liens_morts_post": morts_post, "liens_morts_post_exemples": post_liens["liens_morts"][:10],
           "fraicheur": fraicheur, **info}
    if not ok_liens:
        res["etat"] = "LIENS_MORTS"
    return res


def main(argv: list[str]) -> int:
    coffre = Path(argv[argv.index("--coffre") + 1]) if "--coffre" in argv else COFFRE
    if "--verifier-fraicheur" in argv:
        seuil = float(argv[argv.index("--seuil-jours") + 1]) if "--seuil-jours" in argv else SEUIL_FRAICHEUR_JOURS
        res = verifier_fraicheur(coffre, seuil_jours=seuil)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res.get("ok") else 1
    if "--generer" not in argv and "--compter" not in argv:
        print(__doc__)
        return 2
    def _multi(opt: str) -> list[str]:
        return [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == opt]
    junits, rejets = charger_junits(_multi("--junit"), _multi("--junit-sha"))
    res = generer(coffre, ecrire="--generer" in argv, purger_v1="--purger-v1" in argv, junits=junits)
    res["junits_lus"], res["junits_rejetes"] = len(junits), rejets
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
