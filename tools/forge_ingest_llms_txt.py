#!/usr/bin/env python3
"""forge_ingest_llms_txt.py — ingere un SITE de documentation via son `llms.txt`.

POURQUOI CE SCRIPT EXISTE (verifie avant d'ecrire, 2026-08-20) : Nokido savait
ingerer un depot GitHub (`forge_ingest_github_repo`), un docset Dash local
(`forge_docset_ingest`), un fichier .md (`forge_doc_ingest`) et UNE url
(`crawl` / veille rapide) — mais AUCUN outil ne prenait un site de doc
multi-pages. Le format `llms.txt` (publie a la racine par les docs modernes,
dont platform.claude.com) donne exactement l'index qui manquait : la liste des
pages, sans crawl exploratoire ni devinette de sitemap.

CABLE, NE DUPLIQUE PAS :
  - fetch + markdown  : `forge_crawl_tool.crawl_url` (trafilatura > markdownify)
  - decoupage         : `forge_gitingest_sdk_ingest._chunks` (borne le 02-08
                        apres la boucle infinie qui avait gele le poste)
  - ecriture          : `forge_db_path.open_writer` (autocommit + WAL)
  - id EXPLICITE      : sha256(source+chunk)[:16] — regle d'or #3, et surtout
                        mesure du 2026-08-20 : 307 lignes a `id IS NULL`
                        faisaient reboucler le drain embed a l'infini, car
                        `WHERE id = NULL` ne matche rien et ne leve rien.

DEPORTE : lancer via `run_job` (online=true). Un crawl multi-pages sur
l'event-loop du hub = hub mort (incident 2026-08-15).

Usage :
    run_job script=tools/forge_ingest_llms_txt.py online=true \
      script_args="--url https://platform.claude.com/llms.txt --domain claude_docs"
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT))

from nokido_agent.app.forge_crawl_tool import crawl_url  # noqa: E402
from nokido_agent.app.forge_db_path import open_writer  # noqa: E402
from nokido_agent.tools.forge_gitingest_sdk_ingest import _chunks  # noqa: E402
from nokido_agent.app.forge_rag_truth import retirer_versions_anterieures  # noqa: E402

# `llms.txt` est du markdown : les pages sont des liens [titre](url).
_LIEN = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")

# AGREGATS (2026-10-01) : un index `llms.txt` peut lister, a cote des pages, la
# CONCATENATION de tout le site (`llms-full.txt`, variantes `-ctx`, `-small`). Ingeree
# comme une page, elle double tout le contenu deja ingere page par page. Mesure du
# 2026-10-01 sur `platform.claude.com/llms-full.txt` : 40 261 + 45 965 + 44 691 chunks
# actifs, un lot par rafraichissement (20/08, 24/09, 01/10).
_AGREGAT = re.compile(r"/llms-(full|ctx|ctx-full|small)\.txt$", re.I)


def ecarter_agregats(pages: list[tuple[str, str]]) -> tuple[list, list]:
    """(pages gardees, agregats ecartes). L'appelant DIT ce qu'il ecarte."""
    gardees = [(t, u) for t, u in pages if not _AGREGAT.search(u)]
    ecartes = [u for _t, u in pages if _AGREGAT.search(u)]
    return gardees, ecartes


# SOUS-INDEX (2026-11-17, owner « TOUTE la doc openai ») : developers.openai.com/llms.txt ne liste que 41 liens,
# dont 12 SOUS-INDEX (api/docs 247 pages, codex 212...). Ingeres comme des pages, ils laissaient la veille sur
# la SURFACE de la doc. Ils sont desormais DEPLIES (profondeur bornee, cycles, agregats et autres sites exclus).
_SOUS_INDEX = re.compile(r"/llms\.txt$", re.I)
PROFONDEUR_SOUS_INDEX = 2


def deplier_sous_index(pages: list[tuple[str, str]], index_url: str, recuperer=None, prefixe: str | None = None,
                       profondeur_max: int = PROFONDEUR_SOUS_INDEX, tout_hote: bool = False
                       ) -> tuple[list[tuple[str, str]], list[str]]:
    """(pages, sous-index deplies) : chaque lien `.../llms.txt` est remplace par les pages qu'il liste."""
    recuperer = recuperer or recuperer_index
    site = _site(index_url)
    vus = {index_url.rstrip("/")}
    sortie: list[tuple[str, str]] = []
    deplies: list[str] = []
    file_ = [(t, u, 1) for t, u in pages]
    while file_:
        t, u, prof = file_.pop(0)
        if not (_SOUS_INDEX.search(u) and not _AGREGAT.search(u)):
            sortie.append((t, u))
            continue
        cle = u.rstrip("/")
        if cle in vus:
            continue
        vus.add(cle)
        if not tout_hote and _site(u) != site:
            continue
        if prof > profondeur_max:
            print("sous-index au-dela de la profondeur %d ECARTE : %s" % (profondeur_max, u), flush=True)
            continue
        try:
            enfants = extraire_pages(recuperer(u), prefixe)
        except Exception as exc:  # noqa: BLE001
            print("sous-index ILLISIBLE %s (%s)" % (u, type(exc).__name__), flush=True)
            continue
        deplies.append(u)
        file_.extend((te, ue, prof + 1) for te, ue in enfants)
    uniques, deja = [], set()
    for t, u in sortie:
        if u not in deja:
            deja.add(u)
            uniques.append((t, u))
    return uniques, deplies


def recuperer_index(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Nokido-docs-ingest/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _site(url: str) -> str:
    """Domaine enregistrable approché (deux derniers labels de l'hôte) : docs.lmstudio.ai -> lmstudio.ai."""
    from urllib.parse import urlparse

    hote = (urlparse(url).hostname or "").lower()
    return ".".join(hote.split(".")[-2:])


def garder_meme_site(pages: list[tuple[str, str]], index_url: str) -> tuple[list[tuple[str, str]], list[str]]:
    """(pages du site de l'index, URLs écartées). NR test_llms_txt_meme_site_nr (16/11) : le llms.txt de
    LM Studio citait GitHub, OpenAI, Wikipedia… tout ingéré sous lmstudio_docs. Hors site = pas la doc."""
    site = _site(index_url)
    gardees, ecartees = [], []
    for t, u in pages:
        (gardees if _site(u) == site else ecartees).append((t, u))
    return gardees, [u for _t, u in ecartees]


def extraire_pages(index_txt: str, prefixe: str | None) -> list[tuple[str, str]]:
    """[(titre, url)] dedupliquees, dans l'ordre, filtrees sur `prefixe`."""
    vues: set[str] = set()
    out: list[tuple[str, str]] = []
    for titre, url in _LIEN.findall(index_txt):
        # Sans fragment : `#:~:text=...` ou `#section` designent la MEME page (NR test_fragment_ne_duplique_pas_la_page).
        u = url.rstrip(").,").split("#", 1)[0]
        if prefixe and not u.startswith(prefixe):
            continue
        if u in vues:
            continue
        vues.add(u)
        out.append((titre.strip() or u, u))
    return out


# TELECHARGER A PLUSIEURS, ECRIRE SEUL (2026-10-01). Mesure des 4 ingestions du jour : 1,0 a
# 1,46 page/s (0,36 pour deno, rendu HTML) et 14 chunks/s pour tailscale -- l'ecriture n'etait
# pas le goulot, la boucle attendait le reseau page apres page, pause comprise. Les GET partent
# a N en parallele ; l'ecrivain reste UNIQUE et valide page par page DANS L'ORDRE de l'index.
# Une relance reprend sans doublon : l'existence est testee par cle primaire avant d'ecrire.
# Le rendu HTML (Crawl4AI = un navigateur) reste a UN a la fois : c'est la RAM qui le borne.
PARALLELES_DEFAUT = 4
_RENDU_HTML = threading.Semaphore(1)


def _rendre(url: str, timeout: int) -> str:
    with _RENDU_HTML:
        return crawl_url(url, timeout=timeout) or ""


def _variante_markdown(url: str, timeout: int) -> str | None:
    """`<url>.md` si le site le sert en text/markdown, sinon None (repli sur le rendu HTML).

    MESURE 2026-11-16 (owner : « il y a aussi du markdown sur chaque page ») : antigravity.google
    liste des pages HTML dans son llms.txt mais sert `<page>.md` en text/markdown (changelog 587 Ko,
    cli/headless 28 Ko) ; le rendu crawl4ai, serialise par _RENDU_HTML, prenait ~2,5 s/page et
    perdait de la structure. Racine de site exclue : `https://hote.google` + `.md` = un AUTRE hote.
    Le Content-Type decide : une page HTML servie sous `.md` n'est pas du markdown.
    Primitive UNIQUE : forge_crawl_tool.variante_markdown (la meme regle sert la veille et l'outil crawl)."""
    from nokido_agent.app.forge_crawl_tool import variante_markdown
    return variante_markdown(url, timeout)


def _telecharger(url: str, timeout: int, pause: float) -> str:
    """Contenu d'une page ; la pause de politesse est tenue PAR fil de telechargement."""
    try:
        # MESURE 2026-08-20 : `llms.txt` de platform.claude.com liste des
        # URLs en `.md` — le markdown SOURCE est servi tel quel. Passer
        # par Crawl4AI/trafilatura reviendrait a rendre du HTML pour le
        # re-convertir en markdown : plus lent, et plus lossy que
        # l'original. GET direct quand la cible est deja du markdown ;
        # crawl (Crawl4AI d'abord, trafilatura en repli) sinon.
        if url.lower().endswith((".md", ".txt", ".markdown")):
            try:
                _rq = urllib.request.Request(
                    url, headers={"User-Agent": "Nokido-docs-ingest/1.0"})
                with urllib.request.urlopen(_rq, timeout=timeout) as _r:
                    return _r.read().decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                # MESURE 2026-08-20 : docs.mistral.ai publie un `llms.txt`
                # dont TOUTES les entrees `.md` rendent 404 (75/75) — l'index
                # existe, les fichiers markdown non. L'index annonce donc une
                # forme que le serveur ne sert pas. Repli sur la page HTML
                # (URL sans l'extension), rendue par Crawl4AI puis trafilatura.
                return _rendre(re.sub(r"\.(md|txt|markdown)$", "", url, flags=re.I), timeout)
        md = _variante_markdown(url, timeout)
        if md is not None:
            return md
        return _rendre(url, timeout)
    finally:
        if pause:
            time.sleep(pause)


def fiche_lien(url: str, texte: str, resume_max: int = 400) -> str:
    """UNE fiche par page : URL, titre, resume court -- le contenu reste a sa source et se lit a la demande.

    Owner 17/11 : « tu peux pas simplement les linker dans la base sans les rapatrier ? ca fait gonfler V
    inutilement ! ». Une page decoupee en entier coutait des dizaines de fragments (19 533 pour Qdrant) ; la fiche
    reste trouvable en plein texte (titre + resume) et dit ou lire la suite.
    """
    lignes = [l.strip() for l in texte.splitlines() if l.strip()]
    titre = next((l.lstrip("#").strip() for l in lignes if l.startswith("#")), lignes[0][:160] if lignes else url)
    corps = re.sub(r"\s+", " ", " ".join(l for l in lignes if not l.startswith("#")))[:resume_max]
    return ("lien: %s\n%s\n%s\n[contenu complet NON rapatrie dans le RAG : le lire a la demande a cette URL]"
            % (url, titre[:160], corps))


def mode_fiche(domain: str, integral: bool = False) -> bool:
    """Fiche-lien par defaut ; integral seulement pour la liste blanche owner (vectorisee) ou sur demande."""
    if integral:
        return False
    try:
        from nokido_agent.tools.forge_tier_policy import DOCS_VECTORISES
    except ImportError:  # lancement direct : tools/ est le dossier du script
        from forge_tier_policy import DOCS_VECTORISES
    return domain not in DOCS_VECTORISES


def ingerer(pages: list[tuple[str, str]], domain: str, pause: float,
            timeout: int, paralleles: int = PARALLELES_DEFAUT, fiche: bool = False) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    conn = open_writer(timeout=60.0)
    total_chunks = inserted = pages_ok = pages_ko = 0
    retires = 0
    retrait_ko: list[str] = []
    erreurs: list[str] = []
    paralleles = max(1, int(paralleles))
    t_debut = time.monotonic()
    attente_reseau = 0.0
    pool = ThreadPoolExecutor(max_workers=paralleles, thread_name_prefix="ingest-get")
    a_venir = iter(enumerate(pages, 1))
    en_vol: collections.deque = collections.deque()

    def _alimenter() -> None:
        # Fenetre BORNEE : au plus 2 x N pages en memoire, jamais tout le site d'avance.
        while len(en_vol) < 2 * paralleles:
            try:
                n_, (_titre, url_) = next(a_venir)
            except StopIteration:
                return
            en_vol.append((n_, url_, pool.submit(_telecharger, url_, timeout, pause)))

    try:
        _alimenter()
        while en_vol:
            n, url, fut = en_vol.popleft()
            _alimenter()
            t_att = time.monotonic()
            try:
                texte = fut.result()
            except Exception as e:  # noqa: BLE001
                attente_reseau += time.monotonic() - t_att
                pages_ko += 1
                erreurs.append("%s :: %s" % (url[:80], str(e)[:70]))
                print("[%d/%d] KO %s (%s)" % (n, len(pages), url[:70], type(e).__name__),
                      flush=True)
                continue
            attente_reseau += time.monotonic() - t_att
            if len(texte.strip()) < 200:
                pages_ko += 1
                erreurs.append("%s :: contenu trop court (%d car.)" % (url[:80], len(texte)))
                print("[%d/%d] VIDE %s" % (n, len(pages), url[:70]), flush=True)
                continue
            source = "%s:%s" % (domain, url.split("://", 1)[-1])
            n_ins = 0
            ids_page: set[str] = set()
            for chunk in ([fiche_lien(url, texte)] if fiche else _chunks(texte)):
                if not chunk.strip():
                    continue
                cid = hashlib.sha256((source + chunk).encode("utf-8")).hexdigest()[:16]
                ids_page.add(cid)
                total_chunks += 1
                # DEJA PRESENT -> on n'ecrit RIEN (2026-10-01). Le trigger
                # `rag_chunks_fts_bi` (BEFORE INSERT, ajoute le 01/09 contre les
                # fantomes d'INSERT OR REPLACE) retire l'entree lexicale de l'id
                # existant AVANT que l'insertion soit ignoree : un chunk INCHANGE
                # perdait son entree `rag_chunks_fts` a chaque rafraichissement (mesure
                # sur base jetable aux triggers de prod). Tester l'existence par la cle
                # primaire evite d'armer le trigger. (Marqueur golden : contre la verification, plus bas.)
                from nokido_agent.app.forge_prompt_guard import (
                    admis_a_l_ingestion,
                    enregistrer_chunk_quarantaine,
                    verdict_ingestion,
                )
                if not admis_a_l_ingestion(source, chunk):
                    if verdict_ingestion(source, chunk) == "QUARANTAINE":
                        enregistrer_chunk_quarantaine(conn, cid, source, chunk, domain, "doc_officielle", now)
                    continue
                # Marqueur du cliquet golden rules (17/11 : le bloc prompt_guard l'avait eloigne de son site,
                # la regle ne le voyait plus) : existence-verifiee
                if conn.execute("SELECT 1 FROM rag_chunks WHERE id = ?", (cid,)).fetchone():
                    continue
                cur = conn.execute(
                    "INSERT OR IGNORE INTO rag_chunks (id, source, text, domain, created_at) "
                    "VALUES (?, ?, ?, ?, ?)", (cid, source, chunk, domain, now))
                # ROWCOUNT, pas le compteur d'intention : un INSERT OR IGNORE qui
                # ignore un doublon rend 0. Sans ca on rapporte des insertions
                # qui n'ont pas eu lieu (faux-vert mesure le 2026-08-20).
                if cur.rowcount == 1:
                    inserted += 1
                    n_ins += 1
                    # rag_fts : indexe par les triggers (docs/PLAN_MIGRATION_RAG_FTS_CONTENU_EXTERNE.md)
            pages_ok += 1
            # Validation PAR PAGE (2026-09-24). Avant : une seule transaction pour tout
            # le site, validee a la fin -- le verrou d'ecriture de embeddings.db restait
            # pris des la premiere insertion jusqu'a la derniere page (208 a 638 pages,
            # plusieurs minutes), et tout autre ecrivain attendait ou expirait. C'est le
            # P0 « on retire des ecrivains du verrou RAG » ; ici, on raccourcit la prise.
            conn.commit()
            # VERSION COURANTE SEULE (2026-10-01) : une page MODIFIEE produit de
            # nouveaux chunks ; sans retrait, les anciens restaient actifs a cote et
            # chaque rafraichissement empilait une version de plus. On retire ce qui
            # n'appartient plus a la page -- jamais sur une page en echec ou vide (on
            # est apres le `continue` de ces cas) : un fetch rate ne retire rien.
            n_ret = 0
            if ids_page:
                try:
                    n_ret = retirer_versions_anterieures(source, ids_page, conn=conn)
                    conn.commit()
                except Exception as e:  # noqa: BLE001 — dit, jamais avale
                    retrait_ko.append("%s :: %s" % (url[:80], type(e).__name__))
                    n_ret = 0
            retires += max(n_ret, 0)
            print("[%d/%d] OK %-64s +%d chunks%s" % (
                n, len(pages), url[-64:], n_ins,
                (" -%d anciens" % n_ret) if n_ret > 0 else ""), flush=True)
        conn.commit()
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        conn.close()
    duree = time.monotonic() - t_debut
    return {"pages_total": len(pages), "pages_ok": pages_ok, "pages_ko": pages_ko,
            "chunks_vus": total_chunks, "chunks_inseres": inserted,
            "anciens_retires": retires,
            # OU PASSE LE TEMPS : attente_reseau = l'ecrivain attend une page ;
            # traitement_local = decoupage + ecriture en base. Mesure, pas estimation.
            "paralleles": paralleles, "duree_s": round(duree, 1),
            "attente_reseau_s": round(attente_reseau, 1),
            "traitement_local_s": round(duree - attente_reseau, 1),
            "retrait_impossible": {"n": len(retrait_ko), "exemples": retrait_ko[:10]},
            "erreurs": erreurs[:20]}


def _crawl4ai_joignable(timeout: float = 3.0) -> bool:
    """crawl4ai repond-il (/health 200) ? Illisible = NON : on ne lance pas une veille sur un doute."""
    url = os.environ.get("CRAWL4AI_URL", "http://127.0.0.1:11235").rstrip("/") + "/health"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001 -- muet-ok : le refus qui suit le DIT, avec son remede
        return False


def _refus_sans_navigateur(sans_navigateur: bool):
    """Poka-Yoke (16/10) : sans crawl4ai, le repli urllib reduit toute page rendue en JavaScript a son chrome --
    rattrapage mesure : 123/129 pages ENRICHIES par crawl4ai (Three Amigos 4 -> 86 fragments). Un avertissement
    ignorable ne protegeait rien ; on refuse, remede dans le message. Repli urllib : --sans-navigateur, en le sachant."""
    if sans_navigateur or _crawl4ai_joignable():
        return None
    # 16/11 (NR test_llms_txt_reveille_crawl4ai_nr, consigne owner n°5 « Docker se reveille a la demande ») :
    # injoignable -> UNE reclamation (crawl4ai.wanted, keeper) puis attente bornee, primitives EXISTANTES de la
    # chaine de veille ; on ne refuse que si crawl4ai n'est jamais venu, et on le dit.
    try:
        try:
            from nokido_agent.app.forge_chain_executor import attendre_crawl4ai
            from nokido_agent.app import forge_docker_agent as _da
        except ImportError:
            from forge_chain_executor import attendre_crawl4ai
            import forge_docker_agent as _da
        present, motif = attendre_crawl4ai(
            _crawl4ai_joignable, lambda: _da.demander_crawl4ai(par="forge_ingest_llms_txt"),
            time.sleep, time.monotonic,
            budget_s=float(os.environ.get("LAFORGE_CRAWL4AI_REVEIL_S", "180")))
    except Exception as e:  # noqa: BLE001 - reveil impossible : le refus le DIT, jamais un vide silencieux
        present, motif = False, "reveil impossible (%s)" % type(e).__name__
    if present:
        print("crawl4ai : %s" % motif, flush=True)
        return None
    return ("REFUS : crawl4ai injoignable (%s), %s -- la veille serait appauvrie sans le dire. Remede : "
            "nokido_ensure_service{service:'docker', desired_state:'running'} puis /health 200 ; ou relancer avec "
            "--sans-navigateur pour accepter le repli urllib EN LE SACHANT." % (os.environ.get(
                "CRAWL4AI_URL", "http://127.0.0.1:11235"), motif))


def main() -> int:
    ap = argparse.ArgumentParser(description="Ingere un site de doc via son llms.txt")
    ap.add_argument("--url", default="https://platform.claude.com/llms.txt")
    ap.add_argument("--domain", default="claude_docs")
    ap.add_argument("--prefixe", default=None,
                    help="ne garder que les URLs commencant par ceci (ex: https://platform.claude.com/docs/fr)")
    ap.add_argument("--limit", type=int, default=0, help="0 = toutes les pages")
    ap.add_argument("--pause", type=float, default=0.4, help="secondes entre deux pages (politesse)")
    ap.add_argument("--timeout", type=int, default=25)
    ap.add_argument("--paralleles", type=int, default=PARALLELES_DEFAUT,
                    help="telechargements simultanes (l'ecriture reste unique et ordonnee)")
    ap.add_argument("--urls", default=None,
                    help="URLs isolees separees par des virgules (arXiv, PDF, page unique) "
                         "— pour les sources SANS index llms.txt")
    ap.add_argument("--dry-run", action="store_true", help="liste les pages, n'ecrit rien")
    ap.add_argument("--integral", action="store_true",
                    help="rapatrie le contenu entier (defaut : fiche-lien hors liste blanche, owner 17/11)")
    ap.add_argument("--tout-hote", action="store_true",
                    help="garder aussi les liens HORS du site de l'index (par defaut ecartes : "
                         "un llms.txt peut citer GitHub, OpenAI, Wikipedia qui ne sont pas sa doc)")
    ap.add_argument("--sans-navigateur", action="store_true",
                    help="accepter le repli urllib quand crawl4ai est injoignable (pages JS appauvries)")
    ap.add_argument("--sonder", default=None,
                    help="liste d'URLs llms.txt separees par des virgules : dit "
                         "lesquelles existent et combien de pages, sans rien ecrire. "
                         "Sert a inventorier la doc des CONSTITUANTS (owner 2026-08-20 : "
                         "« pour chaque constituant tu dois avoir la doc a jour »).")
    a = ap.parse_args()

    if a.urls:
        # URLS ISOLEES (2026-08-20) : tout n'a pas d'index `llms.txt` — un article
        # arXiv, un PDF, une page unique. Mesure du jour : le tool `crawl` du hub
        # AFFICHE le contenu sans TOUJOURS l'indexer (l'article TESSERA est revenu
        # en entier, `MATCH TESSERA` ne le trouvait pas). Lire n'est pas ingerer.
        pages = [(u.strip(), u.strip()) for u in a.urls.split(",") if u.strip()]
        print(json.dumps({"mode": "urls", "pages": len(pages),
                          "domain": a.domain}, ensure_ascii=False), flush=True)
        if a.dry_run:
            for _t, u in pages:
                print("   ", u, flush=True)
            return 0
        refus = _refus_sans_navigateur(a.sans_navigateur)
        if refus:
            print(refus, flush=True)
            return 4
        fiche = mode_fiche(a.domain, a.integral)
        print("mode : %s" % ("fiche-lien" if fiche else "integral"), flush=True)
        print(json.dumps(ingerer(pages, a.domain, a.pause, a.timeout, a.paralleles, fiche=fiche),
                         ensure_ascii=False, indent=2), flush=True)
        return 0

    if a.sonder:
        trouves = []
        for u in [x.strip() for x in a.sonder.split(",") if x.strip()]:
            try:
                txt = recuperer_index(u, timeout=15)
                pages = extraire_pages(txt, None)
                trouves.append({"url": u, "ok": True, "octets": len(txt),
                                "pages": len(pages)})
                print("  OK   %-52s %5d pages" % (u[:52], len(pages)), flush=True)
            except Exception as e:  # noqa: BLE001
                trouves.append({"url": u, "ok": False,
                                "motif": "%s: %s" % (type(e).__name__, str(e)[:60])})
                print("  ---  %-52s %s" % (u[:52], str(e)[:50]), flush=True)
        print(json.dumps({"sondes": len(trouves),
                          "avec_llms_txt": sum(1 for t in trouves if t["ok"]),
                          "detail": trouves}, ensure_ascii=False, indent=2), flush=True)
        return 0

    idx = recuperer_index(a.url)
    pages, agregats = ecarter_agregats(extraire_pages(idx, a.prefixe))
    pages, deplies = deplier_sous_index(pages, a.url, recuperer=recuperer_index, prefixe=a.prefixe,
                                        tout_hote=a.tout_hote)
    if deplies:
        print("sous-index DEPLIES : %d (%s)" % (len(deplies), ", ".join(deplies[:6])), flush=True)
        pages, agregats_bis = ecarter_agregats(pages)
        agregats = list(agregats) + list(agregats_bis)
    if not a.tout_hote:
        pages, hors_site = garder_meme_site(pages, a.url)
        if hors_site:
            print("hors site ECARTES : %d lien(s) (--tout-hote pour les garder)" % len(hors_site), flush=True)
    if agregats:
        print("agregats ECARTES (concatenation du site, doublon des pages) : %s"
              % ", ".join(agregats), flush=True)
    if a.limit:
        pages = pages[: a.limit]
    print(json.dumps({"index": a.url, "index_chars": len(idx),
                      "pages_retenues": len(pages), "prefixe": a.prefixe,
                      "domain": a.domain}, ensure_ascii=False), flush=True)
    if a.dry_run:
        for t, u in pages[:40]:
            print("   %-52s %s" % (t[:52], u), flush=True)
        return 0
    # Mode llms.txt : des pages MARKDOWN, rafraichies automatiquement (forge_cli_version_watch) -- urllib suffit,
    # le Poka-Yoke du navigateur ne vise que les pages web arbitraires (--urls).
    fiche = mode_fiche(a.domain, a.integral)
    print("mode : %s" % ("fiche-lien" if fiche else "integral"), flush=True)
    rapport = ingerer(pages, a.domain, a.pause, a.timeout, a.paralleles, fiche=fiche)
    print(json.dumps(rapport, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
