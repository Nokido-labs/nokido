"""Ingere un DEPOT GitHub entier dans le RAG Nokido, cible PARAMETRABLE.

Pourquoi pas `gitingest` : le SDK n'est installe QUE dans la base `miniforge3`.
Le hub, les jobs detaches et `trusted_script` tournent sous
`miniforge3/envs/laforge_py314`, ou `import gitingest` leve ModuleNotFoundError
(mesure 2026-08-04, rc=1 sur job_30862de01d6e et sur le trusted_script). Plutot
que d'installer une lib dans l'environnement de Nokido pour un besoin d'outil,
on prend le tarball public via la stdlib : ca marche dans TOUS les comptes.

Cable, ne duplique pas : le chunking vient de `forge_gitingest_sdk_ingest._chunks`
(borne le 02-08 apres la boucle infinie qui a fait geler le poste). On ne le
reecrit pas. Le parseur de format gitingest (`_blocs_fichiers`) devient inutile :
le tarball donne deja les fichiers un par un, sans passer par un dump texte —
donc zero fichier intermediaire a nettoyer.

Ce que ce module apporte, et qui n'existait nulle part :
  1. une cible passee en argument (`--url`), la ou `tmp_gitingest_deepmind.py`
     a ses depots EN DUR ;
  2. une SOURCE qui porte la provenance : `github:<owner>/<repo>/<chemin>`.
     `forge_gitingest_sdk_ingest.ingest_file` ecrit le seul chemin INTERNE du
     fichier (`backend/config.py`) sous `domain='sdk_gitingest'` : deux depots
     ayant un `config.py` y sont indistinguables. Ici `WHERE source LIKE
     'github:owner/repo/%'` rend un depot exact, et le retrait est propre.

Les chunks sont inseres SANS embedding : le lexical (rag_fts) est immediat, le
vectoriel est calcule par le backfill existant. Comportement de l'ingesteur
historique, inchange.

Usage :
    run action=run_job script=tools/forge_ingest_github_repo.py online=true
    run action=trusted_script path=tools/forge_ingest_github_repo.py \
        script_args="--url https://github.com/owner/repo --dry-run"
"""

from __future__ import annotations

__FORGE_COLOR__ = "digestif/ingestion-depot-externe"

import argparse
import hashlib
import io
import json
import re
import shutil
import sqlite3
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# ROOT EN TETE. Le paquet-pont `nokido_agent` vit a la RACINE du depot, pas sous
# `app/` ni `tools/`. Sans elle, ce module ne s'importait QUE si le cwd se trouvait
# etre la racine, et mourait partout ailleurs : mesure du 2026-09-16, job detache
# job_13ad3534707f, `ModuleNotFoundError: No module named 'nokido_agent'` a la
# ligne d'import -- alors que le meme fichier s'importe sans broncher depuis un
# shell lance a la racine. Le point d'entree REEL n'empruntait pas le chemin que
# la lecture du code laissait croire, et l'usage inscrit dans la docstring
# (`run action=run_job`) etait precisement celui qui echouait.
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app.forge_db_path import write_retry  # noqa: E402
from nokido_agent.tools.forge_gitingest_sdk_ingest import _chunks
from nokido_agent.app.forge_prompt_guard import (
    admis_a_l_ingestion,
    analyser_contenu_tiers,
    enregistrer_chunk_quarantaine,
    est_source_doc_officielle,
)  # noqa: E402

# Cible par defaut : run_job IGNORE les args (gotcha mesure le 25-07), donc un
# lancement detache retombe ici.
DEFAULT_URL = "https://github.com/karpathy/llm-council"
DEFAULT_DOMAIN = "ext_repo"

KEEP_SUFFIXES = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".md", ".txt", ".ipynb",
    ".toml", ".json", ".yaml", ".yml", ".sh", ".cfg", ".ini",
    # 23/11 (veille tmux/nod) : formats de DOC et sources compilees, sans lesquels le manuel tmux.1, le code C de tmux
    # et les pages .mdx de nod n'entraient pas.
    ".mdx", ".rst", ".adoc", ".c", ".h", ".go", ".rs",
}
SKIP_PARTS = {"node_modules", ".git", "dist", "build", "__pycache__", ".venv"}
SKIP_NAMES = {"package-lock.json", "uv.lock", "poetry.lock", "yarn.lock"}
# Fichiers ecrits pour COMMANDER un agent (owner 5/11, mesure : `forge_keeper_base.find`, source du rappel des hooks, rendait des
# fragments `.agents/skills` d'un tiers). Ecartes et comptes ; `--avec-instructions` les garde pour une etude voulue.
INSTRUCTIONS_PARTS = {".claude", ".agents", ".codex", ".cursor", ".gemini", ".windsurf", ".clinerules", ".roo"}
INSTRUCTIONS_NOMS = {"CLAUDE.md", "AGENTS.md", "GEMINI.md", "SKILL.md", "copilot-instructions.md", ".cursorrules", ".windsurfrules"}
MAX_DETAIL_ECARTES = 50
MAX_FILE_SIZE = 200_000
MAX_TOTAL = 20_000_000  # au-dela on refuse plutot que d'avaler le depot


def parse_slug(url: str) -> tuple[str, str]:
    """`https://github.com/karpathy/llm-council` -> ('karpathy', 'llm-council')."""
    m = re.search(r"github\.com[:/]+([^/]+)/([^/#?\s]+)", url)
    if not m:
        raise SystemExit(f"[ingest_repo] URL GitHub non reconnue : {url!r}")
    repo = m.group(2)
    if repo.endswith(".git"):
        repo = repo[: -len(".git")]
    return m.group(1), repo


def est_instruction_agent(nom: str) -> bool:
    """Ce fichier est-il ecrit pour commander un agent ? Le nom exact compte : `guide/core/claude.md` est de la documentation."""
    p = Path(nom.replace("\\", "/"))
    return bool(INSTRUCTIONS_PARTS & set(p.parts)) or p.name in INSTRUCTIONS_NOMS


def _garder(nom: str, prefixe: str | None = None, avec_instructions: bool = False) -> bool:
    p = Path(nom)
    # FILTRE DE SOUS-DOSSIER (2026-08-20) : sans lui, ingerer la doc d'un gros
    # depot (ex: ggml-org/llama.cpp -> `docs/`) obligeait a avaler TOUT le code
    # et butait sur le cap MAX_TOTAL. On veut la doc, pas le depot.
    if prefixe and not nom.replace("\\", "/").startswith(prefixe.strip("/") + "/"):
        return False
    if SKIP_PARTS & set(p.parts):
        return False
    if p.name in SKIP_NAMES:
        return False
    if not avec_instructions and est_instruction_agent(nom):
        return False
    if p.suffix.lower() in KEEP_SUFFIXES:
        return True
    # Page de manuel (tmux.1, git-commit.5) : un seul suffixe, section 1-9 ; `lib.so.1` (deux suffixes) reste ecarte.
    return _est_page_de_manuel(p)


# -- OpenStax (decision owner 20/10) : manuel de physiologie en CNXML, ingere en PRIVE, cite au chapitre ------------
_NS_COL = "{http://cnx.rice.edu/collxml}"
_NS_MD = "{http://cnx.rice.edu/mdml}"
_NS_CNX = "{http://cnx.rice.edu/cnxml}"
LIVRE_OPENSTAX = "OpenStax, Anatomy and Physiology 2e"


DOC_SUFFIXES = {".md", ".mdx", ".rst", ".adoc", ".txt"}


def _est_page_de_manuel(p: Path) -> bool:
    return len(p.suffixes) == 1 and len(p.suffix) == 2 and p.suffix[1] in "123456789"


def notebook_en_texte(brut: str) -> str:
    """09/12 (cookbook Claude) : un .ipynb devient du texte -- Markdown tel quel, code en bloc, SORTIES ecartees
    (images base64, journaux : du volume sans savoir). JSON illisible : le brut, sans lever."""
    try:
        nb = json.loads(brut)
        cellules = nb.get("cells") or []
    except (ValueError, AttributeError):
        return brut
    langue = (((nb.get("metadata") or {}).get("kernelspec") or {}).get("language") or "python")
    morceaux = []
    for c in cellules:
        src = c.get("source") or ""
        src = "".join(src) if isinstance(src, list) else str(src)
        if not src.strip():
            continue
        if c.get("cell_type") == "markdown":
            morceaux.append(src.strip())
        elif c.get("cell_type") == "code":
            morceaux.append("```%s\n%s\n```" % (langue, src.strip()))
    return "\n\n".join(morceaux)


def _max_fichier(nom: str, openstax: bool = False) -> int:
    """Borne de taille par fichier. Un manuel n'est pas un depot de code (23/11 : tmux.1 ~250 Ko ecarte) : une page de
    DOC a la borne des manuels (2 Mo, celle d'OpenStax) ; le code garde MAX_FILE_SIZE."""
    p = Path(nom)
    if openstax or p.suffix.lower() in DOC_SUFFIXES or p.suffix.lower() == ".ipynb" or _est_page_de_manuel(p):
        return 2_000_000
    return MAX_FILE_SIZE


def _garder_openstax(nom: str) -> bool:
    """Seulement les sections (modules/<id>/index.cnxml) et la collection : pas les 500 Mo de medias du depot."""
    n = nom.replace("\\", "/")
    return bool(re.fullmatch(r"modules/m\d+/index\.cnxml", n) or re.fullmatch(r"collections/[^/]+\.collection\.xml", n))


def url_tarball(owner: str, repo: str, ref: str) -> str:
    """Archive d'une BRANCHE, ou d'un COMMIT epingle (40 hex) -- 20/10 : OpenStax n'est CC BY qu'avant le 19/03/2026."""
    if (ref or "").startswith("refs/"):  # 09/12 : une BALISE (refs/tags/v1.2) ; nue, elle tombait sur refs/heads -> 404
        return f"https://codeload.github.com/{owner}/{repo}/tar.gz/{ref}"
    if re.fullmatch(r"[0-9a-f]{40}", ref or ""):
        return f"https://codeload.github.com/{owner}/{repo}/tar.gz/{ref}"
    return f"https://codeload.github.com/{owner}/{repo}/tar.gz/refs/heads/{ref}"


def citations_collection(xml: str) -> tuple[dict, str]:
    """({module: "Unite > Chapitre"}, licence declaree par la collection : libelle et URL)."""
    racine = ET.fromstring(xml)
    el_lic = racine.find(".//%slicense" % _NS_MD)
    licence = ("%s (%s)" % ((el_lic.text or "").strip(), el_lic.get("url") or "")) if el_lic is not None else ""
    cit: dict = {}

    def parcourir(contenu, chemin):
        for el in contenu:
            if el.tag == _NS_COL + "module":
                cit[el.get("document")] = " > ".join(chemin)
            elif el.tag == _NS_COL + "subcollection":
                sous = el.find(_NS_COL + "content")
                if sous is not None:
                    parcourir(sous, chemin + [(el.findtext(_NS_MD + "title") or "").strip()])
    contenu = racine.find(_NS_COL + "content")
    if contenu is not None:
        parcourir(contenu, [])
    return cit, licence


def cnxml_vers_texte(xml: str) -> tuple[str, str]:
    """(titre, texte) d'une section CNXML : titres, paragraphes, items et legendes ; ni balise ni media."""
    racine = ET.fromstring(xml)
    titre = (racine.findtext(_NS_CNX + "title") or racine.findtext(".//%stitle" % _NS_MD) or "").strip()
    blocs: list[str] = []

    def parcourir(el):
        for e in el:
            tag = e.tag.split("}")[-1]
            if tag in ("media", "image", "metadata"):
                continue
            if tag in ("title", "para", "caption", "item"):
                t = " ".join("".join(e.itertext()).split())
                if t:
                    blocs.append(t)
            else:
                parcourir(e)
    contenu = racine.find(_NS_CNX + "content")
    if contenu is not None:
        parcourir(contenu)
    return titre, "\n\n".join(blocs)


def preparer_openstax(fichiers) -> list[tuple[str, str, str]]:
    """[(interne, texte, entete)] : chaque section en texte, avec sa citation et la licence de la collection."""
    cit, licence = {}, ""
    for interne, contenu in fichiers:
        if interne.endswith(".collection.xml"):
            c, licence = citations_collection(contenu)
            cit.update(c)
    if "NonCommercial" in licence or "by-nc" in licence:
        lic = "CC BY-NC-SA 4.0 : usage prive, jamais redistribue"
    elif "/licenses/by/4.0" in licence:
        lic = "CC BY 4.0, Rice University / OpenStax, https://openstax.org"
    else:
        lic = "%s : usage prive, jamais redistribue" % (licence or "licence INCONNUE")
    out = []
    for interne, contenu in fichiers:
        if not interne.endswith(".cnxml"):
            continue
        try:
            titre, texte = cnxml_vers_texte(contenu)
        except ET.ParseError as e:
            print("[openstax] %s illisible (%s) : section ecartee" % (interne, e), file=sys.stderr)
            continue
        module = interne.replace("\\", "/").split("/")[1]
        entete = "[%s -- %s -- %s (%s)]" % (LIVRE_OPENSTAX, cit.get(module) or "hors chapitre", titre, lic)
        out.append((interne, texte, entete))
    return out


def lignes_a_indexer(fichiers, slug: str) -> list[tuple[str, str, str]]:
    """(id, source, fragment) de chaque fichier ; un 3e element (entete) est repete en tete de CHAQUE fragment."""
    lignes: list[tuple[str, str, str]] = []
    for f in fichiers:
        interne, texte = f[0], f[1]
        entete = f[2] if len(f) > 2 else ""
        for chunk in _chunks(texte):
            chunk = chunk.strip()
            if not chunk:
                continue
            if entete:
                chunk = entete + "\n" + chunk
            source = f"github:{slug}/{interne}"
            cid = hashlib.sha256((source + chunk).encode()).hexdigest()[:16]
            lignes.append((cid, source, chunk))
    return lignes


def filtrer_injections(lignes: list) -> tuple[list, list]:
    """(lignes gardees, ecartes cites par source et motif). Contenu de tiers : un fragment suspect n'entre pas dans le RAG, par le
    garde commun d'ingestion. Un document qui DECRIT une injection est ecarte aussi : perte assumee, et dite par le rapport."""
    gardees, ecartes = [], []
    for ligne in lignes:
        verdict = analyser_contenu_tiers(ligne[2])
        if verdict["ok"]:
            gardees.append(ligne)
        else:
            # Meme journal que les autres voies, par le meme point de passage ; le rapport cite en plus le motif.
            admis_a_l_ingestion(ligne[1], ligne[2])
            ecartes.append({
                "source": ligne[1],
                "motif": str(verdict["motif"])[:80],
                "cid": ligne[0],
                "text": ligne[2],
                "quarantaine": est_source_doc_officielle(ligne[1]),
            })
    return gardees, ecartes


def fetch(owner: str, repo: str, ref: str | None, prefixe: str | None = None, openstax: bool = False, noms_seuls: bool = False,
          tmpdir=None, avec_instructions: bool = False) -> tuple[list[tuple[str, str]], dict]:
    """Rend [(chemin_dans_le_depot, contenu), ...] + un rapport de collecte.

    Le rapport DIT ce qui a ete ecarte et pourquoi : un collecteur qui rend
    seulement ce qu'il a retenu fait passer un acces refuse pour un depot vide.
    """
    refs = [ref] if ref else ["main", "master"]
    blob = last_err = None
    for r in refs:
        url = url_tarball(owner, repo, r)
        try:
            with urllib.request.urlopen(url, timeout=120) as resp:
                if openstax:
                    # depot de 509 Mo : EN FLUX vers un fichier, jamais d'un bloc en memoire (RAM a 80 % le 20/10)
                    dossier = Path(tmpdir) if tmpdir else Path(tempfile.gettempdir())
                    dossier.mkdir(parents=True, exist_ok=True)
                    blob = dossier / f"{owner}_{repo}_{r}.tar.gz"
                    with open(blob, "wb") as sortie:
                        shutil.copyfileobj(resp, sortie, 1 << 20)
                else:
                    blob = resp.read()
            ref = r
            break
        except urllib.error.HTTPError as e:
            last_err = f"{r}: HTTP {e.code}"
        except Exception as e:  # reseau coupe, DNS, TLS
            last_err = f"{r}: {type(e).__name__}: {e}"
    if blob is None:
        raise SystemExit(f"[ingest_repo] telechargement impossible ({last_err})")

    fichiers: list[tuple[str, str]] = []
    ecartes: dict = {"extension_ou_dossier": 0, "instructions_agents": 0, "trop_gros": 0, "illisible": 0,
                     "trop_gros_noms": []}
    total = 0
    source_tar = {"name": str(blob)} if isinstance(blob, Path) else {"fileobj": io.BytesIO(blob)}
    # Un manuel n'est pas un depot de code : sections plus longues (MathML), volume plus grand -- bornes DITES.
    max_fichier = 2_000_000 if openstax else MAX_FILE_SIZE
    max_total = 80_000_000 if openstax else MAX_TOTAL
    try:
        with tarfile.open(mode="r:gz", **source_tar) as tar:
            for membre in tar.getmembers():
                if not membre.isfile():
                    continue
                # le tarball GitHub prefixe tout par "<repo>-<ref>/"
                interne = membre.name.split("/", 1)[1] if "/" in membre.name else membre.name
                if not (_garder_openstax(interne) if openstax else _garder(interne, prefixe, avec_instructions)):
                    instruction = not openstax and not avec_instructions and _garder(interne, prefixe, True)
                    ecartes["instructions_agents" if instruction else "extension_ou_dossier"] += 1
                    continue
                if membre.size > _max_fichier(interne, openstax):
                    ecartes["trop_gros"] += 1
                    ecartes["trop_gros_noms"].append("%s (%d o)" % (interne, membre.size))
                    continue
                # FICHE-DEPOT (17/11) : seuls le README et les NOMS servent ; lire tout le contenu faisait buter la
                # fiche de dify sur la borne de volume (20 M) alors qu'elle n'en garde que 600 caracteres.
                if noms_seuls and not interne.rsplit("/", 1)[-1].lower().startswith("readme"):
                    fichiers.append((interne, ""))
                    continue
                flux = tar.extractfile(membre)
                if flux is None:
                    ecartes["illisible"] += 1
                    continue
                texte = flux.read().decode("utf-8", errors="replace")
                if interne.lower().endswith(".ipynb"):
                    texte = notebook_en_texte(texte)
                total += len(texte)
                if total > max_total:
                    raise SystemExit(
                        f"[ingest_repo] {total} chars > cap {max_total} — depot trop gros"
                    )
                fichiers.append((interne, texte))
    finally:
        if isinstance(blob, Path):
            blob.unlink(missing_ok=True)

    if not fichiers:
        raise SystemExit(
            f"[ingest_repo] 0 fichier RETENU pour {owner}/{repo}@{ref} "
            f"(ecartes: {ecartes}) — rien a ingerer"
        )
    return fichiers, {"ref": ref, "retenus": len(fichiers), "prefixe": prefixe,
                      "ecartes": ecartes, "chars": total}


FICHE_NOM = "FICHE_DEPOT.md"


def fiche_depot(slug: str, fichiers: list) -> str:
    """UNE fiche par depot (owner 17/11 : « tu peux pas simplement les linker dans la base sans les rapatrier ? ») :
    lien, README resume, arborescence de tete. Le contenu reste au depot et se lit a la demande (gitmcp/deepwiki)."""
    import re as _re

    readme = next((t for n, t in fichiers if n.rsplit("/", 1)[-1].lower().startswith("readme")), "")
    resume = _re.sub(r"\s+", " ", readme)[:600]
    tete: dict = {}
    for nom, _t in fichiers:
        cle = nom.split("/", 1)[0] + ("/" if "/" in nom else "")
        tete[cle] = tete.get(cle, 0) + 1
    arbo = ", ".join(("%s(%d)" % (k, v)) if k.endswith("/") else k
                     for k, v in sorted(tete.items(), key=lambda kv: -kv[1])[:20])
    return ("lien: https://github.com/%s\n# %s\n%s\nArborescence (%d fichiers retenus) : %s\n"
            "[contenu complet NON rapatrie dans le RAG : le lire a la demande (depot, gitmcp/deepwiki)]"
            % (slug, slug, resume, len(fichiers), arbo))


def desactiver_fichiers_du_depot(slug: str, garder: set, conn=None) -> int:
    """Desactive les fichiers deja ingeres du depot, sauf `garder` : active=0 + superseded_by, sortis de
    rag_chunks_fts (meme geste que forge_rag_truth.retirer_versions_anterieures). Rien n'est supprime.
    Plage EXACTE `github:<slug>/` (index idx_rag_source) : nautobot/nautobot ne touche pas nautobot-app-*."""
    plage = "github:%s/" % slug
    remplacant = next(iter(garder), plage)

    def _op(c):
        anciens = [r for r in c.execute(
            "SELECT rowid, id, text, source, domain, active FROM rag_chunks WHERE source >= ? AND source < ?",
            (plage, plage + "￿")).fetchall() if r[3] not in garder and r[5] == 1]
        from nokido_agent.app.forge_rag_truth import entree_fts_presente
        for rowid, cid, texte, src, dom, _actif in anciens:
            if entree_fts_presente(c, rowid):  # jamais de 'delete' FTS sur une ligne non indexee (corruption)
                c.execute("INSERT INTO rag_chunks_fts(rag_chunks_fts, rowid, text, source, domain) "
                          "VALUES ('delete', ?, ?, ?, ?)", (rowid, texte, src, dom))
            c.execute("UPDATE rag_chunks SET active = 0, superseded_by = ? WHERE id = ?", (remplacant, cid))
        return len(anciens)

    return _op(conn) if conn is not None else write_retry(_op)


def contenu_actif_du_depot(slug: str, garder: set, conn=None) -> bool:
    """Le depot a-t-il deja du contenu ACTIF hors `garder` (ingestion integrale voulue) ? Owner 30/11 : une fiche
    n'efface jamais ce contenu (egglog 4 681, souper 225, openevolve 5 484, stoke 5 692 desactives par une simple
    fiche, puis reactives). Sonde INDEXEE : plage `github:<slug>/` sur idx_rag_source, `+active` hors index, LIMIT 1
    -- jamais un balayage de rag_chunks."""
    plage = "github:%s/" % slug
    exclus = sorted(garder)
    sql = ("SELECT 1 FROM rag_chunks WHERE source >= ? AND source < ? AND +active = 1"
           + "".join(" AND source != ?" for _ in exclus) + " LIMIT 1")

    def _op(c):
        return c.execute(sql, (plage, plage + "￿", *exclus)).fetchone() is not None

    return _op(conn) if conn is not None else write_retry(_op)


def index(fichiers: list, slug: str, domain: str) -> dict:
    now = int(time.time())
    lignes, ecartes = filtrer_injections(lignes_a_indexer(fichiers, slug))

    fiche = "github:%s/%s" % (slug, FICHE_NOM)

    def _op(conn):
        inserted = skipped = reactives = 0
        for cid, source, chunk in lignes:
            # DEJA PRESENT -> rien a ecrire (2026-10-01) : le trigger
            # `rag_chunks_fts_bi` (BEFORE INSERT) retirait l'entree lexicale de l'id
            # existant AVANT que l'insertion soit ignoree, si bien qu'une re-ingestion
            # sortait du lexical tous les chunks INCHANGES. existence-verifiee
            ex = conn.execute("SELECT rowid, active, superseded_by FROM rag_chunks WHERE id = ?", (cid,)).fetchone()
            if ex:
                # 30/11 (NR test_ingest_integral_reactive_apres_fiche_nr) : un chunk desactive PAR LA FICHE de ce depot
                # (mode par defaut) et rapatrie de nouveau (--integral) se REACTIVE ; il restait hors recherche
                # (job_3b52e653a658 : 89 sautes). Une autre cause de desactivation (retractation) n'est jamais levee.
                if ex[1] == 0 and ex[2] == fiche:
                    conn.execute("UPDATE rag_chunks SET active = 1, superseded_by = NULL WHERE id = ?", (cid,))
                    from nokido_agent.app.forge_rag_truth import entree_fts_presente
                    if not entree_fts_presente(conn, ex[0]):
                        conn.execute("INSERT INTO rag_chunks_fts(rowid, text, source, domain) VALUES (?, ?, ?, ?)",
                                     (ex[0], chunk, source, domain))
                    reactives += 1
                else:
                    skipped += 1
                continue
            # INSERT explicite (regle d'or laforge-insert-or-ignore-rag-chunks) : un conflit
            # d'id est COMPTE comme saute, jamais avale en silence par OR IGNORE.
            try:
                conn.execute(
                    "INSERT INTO rag_chunks "
                    "(id, source, text, domain, created_at) VALUES (?, ?, ?, ?, ?)",
                    (cid, source, chunk, domain, now),
                )
            except sqlite3.IntegrityError:
                skipped += 1
                continue
            # rag_fts : indexe par les triggers (docs/PLAN_MIGRATION_RAG_FTS_CONTENU_EXTERNE.md)
            inserted += 1
        quarantaine = 0
        for item in ecartes:
            if item.get("quarantaine"):
                if enregistrer_chunk_quarantaine(
                    conn, item["cid"], item["source"], item["text"], domain, item["motif"], now
                ):
                    quarantaine += 1
        return {"chunks": len(lignes), "inserted": inserted, "skipped_dedup": skipped, "reactives": reactives,
                "quarantaine": quarantaine}

    # `write_retry` OUVRE la connexion et la PASSE a l'operation (`op(conn)`) avant
    # de la fermer : en ouvrir une soi-meme fait recevoir la sienne en 1er argument
    # positionnel (mesure 2026-08-04 : « Error binding parameter 1: type
    # sqlite3.Connection is not supported »). Une seule reprise couvre TOUTE la
    # boucle, rejouable sans degat (id deterministe + INSERT OR IGNORE).
    rapport = write_retry(_op)
    rapport.update(ecartes_injection=len(ecartes), ecartes_detail=ecartes[:MAX_DETAIL_ECARTES])
    return rapport


def main() -> int:
    ap = argparse.ArgumentParser(description="Ingere un depot GitHub dans le RAG")
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--ref", default=None, help="branche (defaut: main puis master), commit (40 hex) ou balise "
                                                "sous la forme refs/tags/<nom>")
    ap.add_argument("--domain", default=DEFAULT_DOMAIN)
    ap.add_argument("--prefixe", default=None,
                    help="ne garder que ce sous-dossier du depot (ex: docs) — "
                         "indispensable sur un gros depot dont on ne veut que la doc")
    ap.add_argument("--dry-run", action="store_true",
                    help="telecharge et compte, n'ecrit RIEN en base")
    ap.add_argument("--openstax", action="store_true",
                    help="manuel OpenStax en CNXML : sections citees au chapitre, licence de la collection en tete "
                         "de chaque fragment, tarball recu en flux (owner 20/10)")
    ap.add_argument("--avec-instructions", action="store_true",
                    help="garde aussi les fichiers ecrits pour commander un agent (.claude, .agents, CLAUDE.md, SKILL.md...), "
                         "pour une etude voulue : ils atteignent alors le rappel des hooks")
    ap.add_argument("--integral", action="store_true",
                    help="rapatrie tous les fichiers (defaut : UNE fiche-depot, owner 17/11 lier sans rapatrier)")
    ap.add_argument("--remplacer", action="store_true",
                    help="mode fiche : desactive le contenu deja ingere du depot (defaut 30/11 : il est conserve)")
    args = ap.parse_args()

    owner, repo = parse_slug(args.url)
    try:
        from nokido_agent.tools.forge_veille_intake_filter import depot_refuse
    except ImportError:  # lancement direct : tools/ est le dossier du script
        from forge_veille_intake_filter import depot_refuse
    if depot_refuse("%s/%s" % (owner, repo)):
        print("[ingest_repo] REFUS : %s/%s exclu par decision owner (forge_veille_intake_filter.DEPOTS_REFUSES)"
              % (owner, repo), flush=True)
        return 3
    slug = f"{owner}/{repo}"
    fichiers, collecte = fetch(owner, repo, args.ref, args.prefixe, openstax=args.openstax,
                               avec_instructions=args.avec_instructions,
                               noms_seuls=not (args.integral or args.openstax))
    if args.openstax:
        fichiers = preparer_openstax(fichiers)
        collecte["sections"] = len(fichiers)
    fiche = not (args.integral or args.openstax)
    if fiche:
        fichiers = [(FICHE_NOM, fiche_depot(slug, fichiers))]
        collecte["mode"] = "fiche-depot"

    rapport: dict = {"repo": slug, "url": args.url, "domain": args.domain,
                     "collecte": collecte,
                     "fichiers": [f[0] for f in fichiers][:60]}
    rapport["index"] = ("DRY-RUN — aucune ecriture" if args.dry_run
                        else index(fichiers, slug, args.domain))
    if fiche and not args.dry_run:
        garder = {"github:%s/%s" % (slug, FICHE_NOM)}
        if not args.remplacer and contenu_actif_du_depot(slug, garder):
            rapport["fichiers_desactives"] = 0
            rapport["contenu_conserve"] = ("contenu deja ingere ACTIF conserve (owner 30/11) : --remplacer pour le "
                                           "desactiver, --integral pour le rafraichir")
        else:
            rapport["fichiers_desactives"] = desactiver_fichiers_du_depot(slug, garder)
    if args.dry_run:
        _gardees, ecartes = filtrer_injections(lignes_a_indexer(fichiers, slug))
        rapport.update(ecartes_injection=len(ecartes), ecartes_detail=ecartes[:MAX_DETAIL_ECARTES])
    print(json.dumps(rapport, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
