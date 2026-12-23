"""
FORGE INTELLIGENCE v3 [BLUE]
DATE:2026-03-25 | VER:v_batch_forge_rag_store
#FORGE:[score:75|agent:batch-hd-injector|temp:0.00|risk:0.30|ast:KO|test:KO|lint:KO|color:BLUE|attempt:1]
CONTRAINTE: header HD batch — statut initial
"""

__FORGE_COLOR__ = "BLUE"
__FORGE_TAGS__ = (
    "#FORGE:[score:75|agent:batch-hd-injector|temp:0.00|risk:0.30|ast:KO|test:KO|lint:KO|color:BLUE|attempt:1]"
)
"""
forge_rag_store.py — Pipeline PDF→Markdown (Marker) + connecteurs vectoriels.

Composants :
  1. MarkerConverter   : PDF → Markdown structuré (tableaux, headers, code)
  2. MarkdownChunker   : Split par headers markdown (## / ###)
  3. QdrantStore        : Connecteur Qdrant (local Docker ou cloud)
  4. migrate_to_qdrant : Migre le RAG mémoire vers Qdrant

Installation :
  pip install marker-pdf --break-system-packages    # PDF→Markdown
  pip install qdrant-client --break-system-packages  # Qdrant (optionnel, pour plus tard)

Le RAG en mémoire reste le défaut. Qdrant est préparé pour migration future.
"""

import re
import json
import logging
import hashlib
import os
import subprocess
import time
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)


# =============================================================================
# 1. MARKER — PDF → Markdown structuré
# =============================================================================


# Marqueur de page des convertisseurs PDF : format UNIQUE, ecrit par marquer_pages, lu par extraire_pages a la
# conversion comme a l'ingestion (forge_watch_agent._step_ingest). Revue owner n°4 (04/12), provenance remontable.
_RE_MARQUEUR_PAGE = re.compile(r"<!-- page (\d+) -->")


class MarkerConverter:
    """
    Convertit les PDFs en Markdown propre : docling (venv heritier, pages gardees), sinon Marker, sinon pdfplumber.
    """

    _marker_available: Optional[bool] = None

    @classmethod
    def is_available(cls) -> bool:
        """Is available.

        Args:
            cls: Description.
        """
        if cls._marker_available is None:
            try:
                from marker.converters.pdf import PdfConverter

                cls._marker_available = True
            except ImportError:
                cls._marker_available = False
        return cls._marker_available

    @classmethod
    def convert(cls, pdf_path: Path) -> Tuple[str, dict]:
        """
        Convertit un PDF en Markdown.
        Retourne (markdown_text, metadata).
        """
        pdf_path = Path(pdf_path)
        if not pdf_path.exists():
            return "", {"error": "fichier introuvable"}

        # Essai 0 : docling (venv heritier, choix owner 04/12) -- la PAGE de chaque passage reste connue (revue owner
        # n°4, provenance). Absent, coupe ou en echec : DIT dans meta["docling_ecarte"], et Marker puis pdfplumber.
        md, meta, ecarte = cls._convert_docling(pdf_path)
        if md:
            return md, meta

        # ── Essai 1 : Marker (meilleure qualité) ─────────────────────────
        if cls.is_available():
            try:
                md, meta = cls._convert_marker(pdf_path)
                meta["docling_ecarte"] = ecarte
                return md, meta
            except Exception as e:
                logger.warning(f"[Marker] Fallback pour {pdf_path.name}: {e}")

        # ── Essai 2 : pdfplumber (tableaux) ──────────────────────────────
        try:
            md, meta = cls._convert_pdfplumber(pdf_path)
            meta["docling_ecarte"] = ecarte
            return md, meta
        except Exception as e:
            logger.debug(f"[pdfplumber] {pdf_path.name}: {e}")

        return "", {"error": "aucun backend PDF disponible", "docling_ecarte": ecarte}

    @classmethod
    def _convert_marker(cls, path: Path) -> Tuple[str, dict]:
        """Conversion via Marker — meilleure qualité pour tableaux et structure."""
        from marker.converters.pdf import PdfConverter
        from marker.models import create_model_dict

        converter = PdfConverter(artifact_dict=create_model_dict())
        rendered = converter(str(path))
        md = rendered.markdown if hasattr(rendered, "markdown") else str(rendered)

        # Nettoyage post-Marker
        md = cls._clean_markdown(md, path.stem)
        meta = {
            "backend": "marker",
            "pages": md.count("\n---\n") + 1,
            "chars": len(md),
        }
        logger.info(f"[Marker] {path.name} → {len(md):,} chars markdown")
        return md, meta

    @classmethod
    def _convert_pdfplumber(cls, path: Path) -> Tuple[str, dict]:
        """Conversion via pdfplumber avec extraction tableaux."""
        import pdfplumber

        parts = []
        with pdfplumber.open(path) as pdf:
            for i, page in enumerate(pdf.pages):
                page_md = []
                # Texte. x_tolerance MESURE (owner 2026-07-25) et non laisse au defaut :
                # sur un PDF LaTeX d'arxiv, `extract_text()` sans tolerance (defaut 3)
                # fusionne les mots -- « Memoryistheprocessofencoding ». Mesure sur
                # arxiv 2504.15965, 4 pages :
                #     defaut(3) : 1447 mots, 120 colles (8,29 %)
                #     x_tol=2.0 : 2608 mots,   2 colles
                #     x_tol=1.5 : 2620 mots,   0 colle   <- retenu (haut du plateau)
                #     x_tol=1.0/0.5 : identiques a 1.5 (aucun gain, donc pas plus bas)
                # Le defaut perdait 45 % des mots pour le lexical : « large language
                # model » est introuvable en BM25 dans « Largelanguagemodel ». Le nombre
                # de miettes (mots d'une lettre = sur-segmentation) ne bouge pas entre
                # 2.0 et 0.5, donc 1.5 ne coute rien. Fallback si la version de
                # pdfplumber ignore le parametre.
                try:
                    text = page.extract_text(x_tolerance=1.5) or ""
                except TypeError:
                    text = page.extract_text() or ""
                if text.strip():
                    page_md.append(text.strip())
                # Tableaux → markdown
                try:
                    for tbl in page.extract_tables() or []:
                        if not tbl or not tbl[0]:
                            continue
                        # Header
                        header = "| " + " | ".join(str(c or "").strip() for c in tbl[0]) + " |"
                        sep = "| " + " | ".join("---" for _ in tbl[0]) + " |"
                        rows = ["| " + " | ".join(str(c or "").strip() for c in row) + " |" for row in tbl[1:] if row]
                        page_md.append(f"\n{header}\n{sep}\n" + "\n".join(rows))
                except Exception:
                    __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_rag_store.py', 151, exc_info=True)
                if page_md:
                    parts.append(f"<!-- page {i + 1} -->\n" + "\n".join(page_md))

        # 04/12 (revue owner n°4) : les marqueurs ecrits ci-dessus etaient EFFACES par _clean_markdown ; ils deviennent
        # des intervalles (page_spans). Seul le marqueur est retire, comme l'ancien nettoyage, pas le saut qui le suit.
        md, spans = cls.extraire_pages(cls._clean_markdown("\n\n".join(parts), path.stem, garder_pages=True))
        return md, {"backend": "pdfplumber", "pages": len(parts), "chars": len(md), "page_spans": spans}

    @staticmethod
    def _clean_markdown(md: str, doc_name: str = "", garder_pages: bool = False) -> str:
        """Nettoyage post-conversion : headers/footers répétitifs, artefacts.

        garder_pages (04/12, revue owner n°4) : les marqueurs « <!-- page N --> » survivent, tout autre commentaire
        HTML part toujours ; extraire_pages les convertit ensuite en intervalles (page_spans)."""
        # Supprimer les en-têtes/pieds de page répétitifs
        lines = md.split("\n")
        if len(lines) > 20:
            # Détecter les lignes qui apparaissent > 3 fois (probablement header/footer)
            from collections import Counter

            counts = Counter(l.strip() for l in lines if len(l.strip()) > 5)
            repeated = {l for l, c in counts.items() if c >= 4}
            if repeated:
                lines = [l for l in lines if l.strip() not in repeated]
                logger.debug(f"[clean] Supprimé {len(repeated)} lignes répétitives")

        md = "\n".join(lines)
        # Supprimer les artefacts OCR courants
        md = re.sub(r"\[p\.\d+\]\s*", "", md)
        md = re.sub(r"<!--(?! page \d+ -->).*?-->" if garder_pages else r"<!--.*?-->", "", md, flags=re.DOTALL)
        md = re.sub(r"\n{4,}", "\n\n", md)
        # Ajouter un titre si absent (un marqueur de page n'est pas du texte)
        if not _RE_MARQUEUR_PAGE.sub("", md).strip().startswith("#"):
            md = f"# {doc_name}\n\n{md}"
        return md.strip()

    @staticmethod
    def extraire_pages(md: str) -> Tuple[str, List[dict]]:
        """Retire les marqueurs « <!-- page N --> » (le marqueur seul, comme l'ancien nettoyage) et rend
        (texte, page_spans) : la page N couvre texte[debut:fin]. Ce qui precede le premier marqueur (titre ajoute)
        n'appartient a aucune page : jamais une page devinee."""
        md = md or ""
        morceaux, spans, pos, page, dernier = [], [], 0, None, 0
        for m in _RE_MARQUEUR_PAGE.finditer(md):
            seg = md[dernier:m.start()]
            morceaux.append(seg)
            if page is not None:
                spans.append({"page": page, "debut": pos, "fin": pos + len(seg)})
            pos += len(seg)
            page, dernier = int(m.group(1)), m.end()
        seg = md[dernier:]
        morceaux.append(seg)
        if page is not None:
            spans.append({"page": page, "debut": pos, "fin": pos + len(seg)})
        return "".join(morceaux), spans

    @staticmethod
    def marquer_pages(texte: str, spans: Optional[List[dict]]) -> str:
        """Inverse d'extraire_pages : le texte qui VOYAGE (crawl -> ingestion) porte ses pages en marqueurs."""
        if not spans:
            return texte
        out, pos = [], 0
        for s in sorted(spans, key=lambda s: int(s["debut"])):
            d = int(s["debut"])
            out.append(texte[pos:d])
            out.append("<!-- page %d -->" % int(s["page"]))
            pos = d
        out.append(texte[pos:])
        return "".join(out)

    @staticmethod
    def pages_des_fragments(texte: str, fragments: List[dict], spans: Optional[List[dict]]) -> None:
        """Pose sur chaque fragment {"text": ...} sa position [debut, fin) dans `texte` et les pages qu'il couvre.
        Un fragment introuvable tel quel (decoupeur qui retoucherait le texte) ne recoit RIEN : jamais une page
        devinee. Recherche depuis le fragment precedent : les recouvrements du decoupeur restent dans l'ordre."""
        if not spans:
            return
        curseur = 0
        for f in fragments:
            t = f.get("text") or ""
            d = texte.find(t, curseur) if t else -1
            if d < 0 and t:
                d = texte.find(t)
            if d < 0:
                continue
            fin = d + len(t)
            f["position"] = [d, fin]
            f["pages"] = [int(s["page"]) for s in spans if int(s["debut"]) < fin and int(s["fin"]) > d]
            curseur = d + 1

    @staticmethod
    def _python_docling() -> Path:
        """Interpreteur du venv heritier docling (choix owner 04/12 : --system-site-packages depuis laforge_py314,
        torch de la base reutilise). NOKIDO_DOCLING_PYTHON le remplace (tests, autre venv)."""
        env = os.environ.get("NOKIDO_DOCLING_PYTHON")
        if env:
            return Path(env)
        return Path(__file__).resolve().parents[1] / "sandbox" / "venvs" / "docling" / "Scripts" / "python.exe"

    @staticmethod
    def _docling_cap_mb() -> int:
        """Plafond RSS (Mo) de l'ARBRE docling, NOKIDO_DOCLING_RSS_CAP_MB lu a chaque appel. Defaut 6 000 Mo (meme
        borne que les jobs) : mesure 07/12, un seul PDF arXiv a porte docling a 12,8 Go (RAM hote 88 %)."""
        try:
            v = int(os.environ.get("NOKIDO_DOCLING_RSS_CAP_MB", "6000"))
        except ValueError:
            v = 6000
        return v if v > 0 else 6000

    @staticmethod
    def _ecarts_chemin() -> Path:
        """Registre des PDF ecartes par docling (plafond, delai) ; NOKIDO_DOCLING_ECARTS le deplace."""
        return Path(os.environ.get("NOKIDO_DOCLING_ECARTS")
                    or Path(__file__).resolve().parents[1] / "sandbox" / "workspace" / "docling_ecartes.json")

    @staticmethod
    def _empreinte(path) -> str:
        """sha256 du CONTENU (le chemin temporaire change a chaque crawl). Illisible -> '' : pas de cache."""
        import hashlib

        try:
            h = hashlib.sha256()
            with open(path, "rb") as fh:
                for bloc in iter(lambda: fh.read(1 << 20), b""):
                    h.update(bloc)
            return h.hexdigest()
        except OSError:
            return ""

    @classmethod
    def _lire_ecarts(cls) -> dict:
        try:
            d = json.loads(cls._ecarts_chemin().read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as e:
            logger.warning(f"[docling] registre des ecarts ILLISIBLE ({e}) : docling sera relance")
            return {}

    @classmethod
    def _ecart_memorise(cls, cle: str, cap_mb: int, delai: int) -> str:
        """Motif d'un ecart encore valable pour ce contenu, '' sinon. Une borne RELEVEE (plafond ou delai plus
        grand que lors de l'ecart) ou un ecart plus vieux que NOKIDO_DOCLING_ECART_TTL_J (30 j) rend sa chance."""
        e = cls._lire_ecarts().get(cle) if cle else None
        if not e:
            return ""
        ttl = float(os.environ.get("NOKIDO_DOCLING_ECART_TTL_J", "30")) * 86400
        if time.time() - float(e.get("ts", 0)) >= ttl:
            return ""
        if e.get("genre") == "plafond" and cap_mb > int(e.get("cap_mb", 0)):
            return ""
        if e.get("genre") == "delai" and delai > int(e.get("delai_s", 0)):
            return ""
        quand = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(e.get("ts", 0))))
        return "docling deja ecarte le %s (%s) : %s" % (quand, e.get("fichier"), e.get("motif"))

    @classmethod
    def _memoriser_ecart(cls, cle: str, fichier: str, motif: str, cap_mb: int, delai: int) -> None:
        """Seuls plafond et delai entrent : ils se reproduiraient a l'identique. Ecriture atomique."""
        genre = "plafond" if "plafond" in motif else ("delai" if "delai" in motif else "")
        if not (cle and genre):
            return
        d = cls._lire_ecarts()
        d[cle] = {"ts": time.time(), "fichier": fichier, "motif": motif, "genre": genre,
                  "cap_mb": int(cap_mb), "delai_s": int(delai)}
        if len(d) > 500:
            d = dict(sorted(d.items(), key=lambda kv: float(kv[1].get("ts", 0)))[-500:])
        chemin = cls._ecarts_chemin()
        tmp = chemin.with_name(chemin.name + ".%d.tmp" % os.getpid())
        try:
            chemin.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, chemin)
        except OSError as e:
            logger.warning(f"[docling] ecart NON memorise ({e}) : {fichier} sera reconverti")

    @staticmethod
    def _run_docling_borne(cmd: list, delai: int, cap_mb: int) -> Tuple[int, str, str, str]:
        """Lance `cmd`, BORNE en duree ET en memoire. Rend (rc, stdout, stderr, motif) ; motif vide = termine.
        Les pipes sont LUS pendant l'attente (communicate) : piege du 04/12, Popen stdout=PIPE jamais lu =
        interblocage des que docling ecrit ses pages. Un fil gardien mesure le RSS de l'ARBRE (docling lance
        des enfants) et le coupe au-dela de `cap_mb` -- le delai seul ne protege pas d'une allocation folle."""
        import threading

        try:
            import psutil as _ps
        except Exception:  # muet-ok : sans psutil, borne de duree seule
            _ps = None
        # ORPHELIN (07/12 23:15:55) : le sommeil du worker de veille (TerminateProcess du worker seul) laissait le
        # docling vivre -- c'est le petit-enfant (lanceur du venv -> vrai python). Job Object KILL_ON_JOB_CLOSE :
        # quand le worker meurt, quelle qu'en soit la cause, l'OS ferme le handle et emporte l'arbre. Cree SUSPENDU
        # pour que le petit-enfant naisse DANS le job (sinon course avec le lanceur). Le superviseur, lui, ne coupe
        # pas l'arbre de tout service : les run_job detaches du hub doivent survivre.
        job = None
        flags = 0x00000004 if os.name == "nt" else 0  # CREATE_SUSPENDED
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                encoding="utf-8", errors="replace", creationflags=flags)
        if flags:
            try:
                from forge_soif_juges import _attacher_job_win32_ctypes
                job = _attacher_job_win32_ctypes(proc.pid, None)
            except Exception:  # repli dit ci-dessous
                job = None
            if job is None:
                logger.warning("docling sans Job Object : un arret du worker l'ORPHELINERAIT (pid %s)", proc.pid)
            try:
                import ctypes
                ctypes.WinDLL("ntdll").NtResumeProcess(ctypes.c_void_p(int(proc._handle)))
            except Exception:  # sans reprise, le processus resterait gele : le dire et le tuer
                logger.exception("docling : reprise du processus suspendu impossible, abandon")
                proc.kill()
        depasse = threading.Event()
        pic = [0]

        def _arbre():
            try:
                p = _ps.Process(proc.pid)
                return [p] + p.children(recursive=True)
            except Exception:  # muet-ok : processus fini entre deux mesures
                return []

        def _garde():
            while proc.poll() is None:
                total = 0
                procs = _arbre()
                for p in procs:
                    try:
                        total += p.memory_info().rss
                    except Exception:  # muet-ok : enfant fini pendant la mesure
                        pass
                pic[0] = max(pic[0], total)
                if total > cap_mb * 1024 * 1024:
                    depasse.set()
                    for p in reversed(procs):
                        try:
                            p.kill()
                        except Exception:  # muet-ok : deja mort
                            pass
                    return
                time.sleep(0.5)

        def _fermer_job():
            if job is not None:
                from forge_soif_juges import _fermer_job_win32_ctypes
                _fermer_job_win32_ctypes(job, terminer=True)  # emporte l'arbre, pas le lanceur seul

        if _ps is not None:
            threading.Thread(target=_garde, name="docling-garde-rss", daemon=True).start()
        try:
            out, err = proc.communicate(timeout=delai)
        except subprocess.TimeoutExpired:
            _fermer_job()
            proc.kill()
            try:
                out, err = proc.communicate(timeout=10)
            except Exception:  # muet-ok : kill fait, sortie partielle sans valeur
                out, err = "", ""
            return -1, out or "", err or "", "docling hors delai (%d s)" % delai
        _fermer_job()
        if depasse.is_set():
            return (proc.returncode if proc.returncode is not None else -9, out or "", err or "",
                    "docling au-dela du plafond memoire (%d Mo, pic %d Mo) : arbre coupe"
                    % (cap_mb, pic[0] // (1024 * 1024)))
        return proc.returncode, out or "", err or "", ""

    @classmethod
    def _convert_docling(cls, path: Path) -> Tuple[str, dict, str]:
        """docling en sous-processus (tools/forge_docling_convert.py, python du venv heritier). Rend
        (markdown, meta, ecarte) : markdown vide = docling ecarte, et `ecarte` dit POURQUOI. Interrupteur global
        NOKIDO_DOCLING, lu a chaque appel ; delai NOKIDO_DOCLING_TIMEOUT_S (900 s : 1er appel = modeles a charger).
        04/12 ~23 h (option owner « réactivation sur mesure ») : coupe un temps sur une mesure FAUSSE (1 500 s sans
        page = interblocage du harnais, Popen stdout=PIPE jamais lu) ; chemin reel job_19596c24f82f : 26 pages en 47 s
        (1,8 s/page). Actif par defaut, NOKIDO_DOCLING=0 le coupe. NR tests/nr/test_pdf_pages_gardees_nr.py."""
        if os.environ.get("NOKIDO_DOCLING", "1") == "0":
            return "", {}, "docling coupe (NOKIDO_DOCLING=0)"
        py = cls._python_docling()
        if not py.exists():
            return "", {}, "venv docling absent (%s)" % py
        # 04/12 job_9a100cc8ab68 : docling a PENDU 1 500 s sur un telechargement de modele reste a 0 octet. L'enfant
        # tourne hors-ligne (HF_HUB_OFFLINE) ; ici, modele de mise en page absent du cache partage = ecart IMMEDIAT,
        # sans lancer le sous-processus (meme cache que l'enfant : HF_HUB_CACHE, sinon sandbox/workspace/hf_cache).
        # Les telecharger = geste explicite : l'enfant lance avec HF_HUB_OFFLINE=0, en job, sur un petit PDF.
        racine = Path(__file__).resolve().parents[1]
        cache = Path(os.environ.get("HF_HUB_CACHE") or racine / "sandbox" / "workspace" / "hf_cache")
        snaps = cache / "models--docling-project--docling-layout-heron" / "snapshots"
        if not (snaps.is_dir() and any(p.is_dir() and any(p.iterdir()) for p in snaps.iterdir())):
            return "", {}, "modeles docling absents de %s (prefetch requis : HF_HUB_OFFLINE=0, en job)" % cache
        script = racine / "tools" / "forge_docling_convert.py"
        delai = int(os.environ.get("NOKIDO_DOCLING_TIMEOUT_S", "900"))
        # 07/12 : borne MEMOIRE en plus de la duree (pid 17288, 12,8 Go sur un PDF arXiv, admission bloquee).
        cap = cls._docling_cap_mb()
        # 07/12 CACHE NEGATIF : arxiv 1307.5059v1 converti deux fois (12,8 puis 22 Go), deux dossiers temporaires.
        cle = cls._empreinte(path)
        deja = cls._ecart_memorise(cle, cap, delai)
        if deja:
            logger.info(f"[docling] {path.name} : {deja}")
            return "", {}, deja
        try:
            rc, out, err, motif = cls._run_docling_borne([str(py), str(script), str(path)], delai, cap)
        except OSError as e:
            return "", {}, "docling non lancable : %s" % e
        if motif:
            logger.warning(f"[docling] {path.name} ecarte : {motif}")
            cls._memoriser_ecart(cle, path.name, motif, cap, delai)
            return "", {}, motif
        lignes = [l for l in (out or "").splitlines() if l.strip()]
        try:
            res = json.loads(lignes[-1])
        except (IndexError, ValueError):
            return "", {}, "sortie docling illisible (rc=%s) : %s" % (rc, (err or "")[-300:])
        if not res.get("ok"):
            return "", {}, "docling : %s" % res.get("erreur")
        pages = [p for p in res.get("pages") or [] if str(p.get("markdown") or "").strip()]
        if not pages:
            return "", {}, "docling : aucune page avec du texte (%s page(s), OCR coupe ?)" % res.get("n_pages")
        md = "\n\n".join("<!-- page %d -->\n%s" % (int(p["page"]), p["markdown"]) for p in pages)
        texte, spans = cls.extraire_pages(cls._clean_markdown(md, path.stem, garder_pages=True))
        meta = {"backend": "docling", "docling_version": res.get("version"), "ocr": bool(res.get("ocr")),
                "pages": int(res.get("n_pages") or len(pages)), "chars": len(texte), "page_spans": spans}
        logger.info(f"[docling] {path.name} -> {len(texte):,} car., {meta['pages']} pages")
        return texte, meta, ""


# =============================================================================
# 2. MARKDOWN CHUNKER — Split par headers
# =============================================================================


class MarkdownChunker:
    """
    Découpe du Markdown par headers (## / ###) avec overlap.
    Inspiré du MarkdownHeaderTextSplitter de LangChain.
    """

    @staticmethod
    def chunk(md: str, max_chunk_chars: int = 2000, overlap_chars: int = 200) -> List[Dict]:
        """
        Split le markdown par sections (headers).
        Chaque chunk contient : text, header_path, level.
        """
        chunks = []
        current_headers = {}  # level → header text
        current_text = []
        current_len = 0

        for line in md.split("\n"):
            # Détecter les headers
            m = re.match(r"^(#{1,4})\s+(.+)", line)
            if m:
                # Flush le chunk courant
                if current_text:
                    chunks.append(
                        {
                            "text": "\n".join(current_text),
                            "headers": dict(current_headers),
                            "header_path": " > ".join(
                                current_headers.get(i, "")
                                for i in sorted(current_headers.keys())
                                if current_headers.get(i)
                            ),
                        }
                    )
                    # Overlap : garder les dernières lignes
                    if overlap_chars > 0:
                        overlap_lines = []
                        olen = 0
                        for ol in reversed(current_text):
                            if olen + len(ol) > overlap_chars:
                                break
                            overlap_lines.insert(0, ol)
                            olen += len(ol)
                        current_text = overlap_lines
                        current_len = olen
                    else:
                        current_text = []
                        current_len = 0

                level = len(m.group(1))
                header = m.group(2).strip()
                current_headers[level] = header
                # Nettoyer les sous-niveaux
                for l in list(current_headers.keys()):
                    if l > level:
                        del current_headers[l]
                current_text.append(line)
                current_len += len(line)
                continue

            # Texte normal — accumuler
            current_text.append(line)
            current_len += len(line)

            # Chunk trop long → split
            if current_len >= max_chunk_chars:
                chunks.append(
                    {
                        "text": "\n".join(current_text),
                        "headers": dict(current_headers),
                        "header_path": " > ".join(
                            current_headers.get(i, "") for i in sorted(current_headers.keys()) if current_headers.get(i)
                        ),
                    }
                )
                current_text = current_text[-3:]  # overlap 3 lignes
                current_len = sum(len(l) for l in current_text)

        # Dernier chunk
        if current_text:
            chunks.append(
                {
                    "text": "\n".join(current_text),
                    "headers": dict(current_headers),
                    "header_path": " > ".join(
                        current_headers.get(i, "") for i in sorted(current_headers.keys()) if current_headers.get(i)
                    ),
                }
            )

        return chunks


# =============================================================================
# 3. QDRANT STORE — Connecteur vectoriel (local Docker + cloud)
# =============================================================================


# EXG-C17 (owner 13/12) : Qdrant authentifie. Les cles vivent au coffre DPAPI, jamais en clair ni dans un fichier
# versionne. Chaque consommateur demande la PLUS FAIBLE qui lui suffit : lecture seule pour chercher et sonder,
# ecriture pour remplir et synchroniser. Seule source des cles pour TOUS les clients (QdrantClient et HTTP direct).
CLE_QDRANT_ECRITURE = "QDRANT_API_KEY"
CLE_QDRANT_LECTURE = "QDRANT_READ_ONLY_API_KEY"


def cle_qdrant(ecriture: bool = False) -> str:
    """Cle Qdrant du coffre, ou "" si elle n'existe pas encore (deploiement : le client l'envoie SI elle existe).
    Coffre ILLISIBLE pour ce compte : journalise (UNKNOWN != NO), rend "" -- le serveur, lui, refusera (401)."""
    nom = CLE_QDRANT_ECRITURE if ecriture else CLE_QDRANT_LECTURE
    try:
        try:
            from nokido_agent.app.forge_secrets import get_secret
        except ImportError:
            from forge_secrets import get_secret
        return get_secret(nom) or ""
    except Exception as e:  # noqa: BLE001
        logger.warning("[Qdrant] cle %s ILLISIBLE pour ce compte (%s) | consequence: requete sans cle, refusee si "
                       "le serveur l'exige", nom, type(e).__name__)
        return ""


def entetes_qdrant(ecriture: bool = False) -> dict:
    """En-tete HTTP `api-key` pour les clients REST directs ; {} tant qu'aucune cle n'existe."""
    cle = cle_qdrant(ecriture)
    return {"api-key": cle} if cle else {}


def requete_qdrant(url: str):
    """Pour les SONDES (urlopen generique) : une Request portant la cle LECTURE SEULE si l'URL vise Qdrant (:6333),
    sinon l'URL telle quelle. Une sonde sans cle lirait un 401 comme une mort (UNKNOWN pris pour NO)."""
    if ":6333/" not in url:
        return url
    import urllib.request as _u

    return _u.Request(url, headers=entetes_qdrant())


@dataclass
class QdrantConfig:
    """Configuration Qdrant."""

    mode: str = "local"  # "local" | "cloud" | "memory" | "embedded"
    host: str = "localhost"
    port: int = 6333
    grpc_port: int = 6334
    api_key: str = ""  # pour Qdrant Cloud
    cloud_url: str = ""  # ex: "https://xxx.qdrant.io"
    # mode embedded (blueprint SSoT RAG 2026, COMMUNICATIONS.md 2026-07-06) :
    # moteur Rust in-process via PyO3, JAMAIS de conteneur Docker pour le RAG
    # local. ATTENTION : verrou mono-process sur le storage -> à héberger dans
    # UN process dédié (sidecar), pas dans le hub (GIL + partage impossible).
    path: str = ""  # ex: "RAG/qdrant_storage" (embedded uniquement)
    collection: str = "laforge"
    vector_size: int = 1024  # MiniLM-L6-v2 = 384, BGE-M3 = 1024
    distance: str = "Cosine"
    on_disk: bool = True  # stocker les vecteurs sur disque (économie RAM)


class QdrantStore:
    """
    Connecteur Qdrant avec support :
      - local Docker (port 6333)
      - Qdrant Cloud (API key + URL)
      - mode mémoire (tests)
    Prêt pour migration future depuis le RAG en mémoire.
    """

    def __init__(self, config: QdrantConfig = None) -> None:
        """Init.

        Args:
            config: Description.
        """
        self.config = config or QdrantConfig()
        self._client = None
        self._available = None

    @property
    def available(self) -> bool:
        """Available."""
        if self._available is None:
            try:
                from qdrant_client import QdrantClient

                self._available = True
            except ImportError:
                self._available = False
        return self._available

    def connect(self) -> bool:
        """Connexion au serveur Qdrant."""
        if not self.available:
            logger.info("[Qdrant] qdrant-client non installé")
            return False
        try:
            from qdrant_client import QdrantClient

            cfg = self.config

            if cfg.mode == "cloud" and cfg.cloud_url:
                self._client = QdrantClient(
                    url=cfg.cloud_url,
                    api_key=cfg.api_key,
                    timeout=10,
                )
            elif cfg.mode == "embedded" and cfg.path:
                # Embedded PyO3 : storage local, verrou mono-process (sidecar only)
                self._client = QdrantClient(path=cfg.path)
            elif cfg.mode == "memory":
                self._client = QdrantClient(location=":memory:")
            else:
                self._client = QdrantClient(
                    host=cfg.host,
                    port=cfg.port,
                    grpc_port=cfg.grpc_port,
                    timeout=5,
                    api_key=cfg.api_key or cle_qdrant(ecriture=True) or None,  # EXG-C17 : le store ecrit
                    https=False,  # loopback : sans https=False, une api_key bascule le client en HTTPS
                )

            # Test connexion
            self._client.get_collections()
            logger.info(f"[Qdrant] Connecté ({cfg.mode} {cfg.host}:{cfg.port})")
            return True
        except Exception as e:
            logger.warning(f"[Qdrant] Connexion échouée: {e}")
            self._client = None
            return False

    def ensure_collection(self) -> bool:
        """Crée la collection si elle n'existe pas."""
        if not self._client:
            return False
        try:
            from qdrant_client.models import Distance, VectorParams

            cfg = self.config
            collections = [c.name for c in self._client.get_collections().collections]
            if cfg.collection not in collections:
                self._client.create_collection(
                    collection_name=cfg.collection,
                    vectors_config=VectorParams(
                        size=cfg.vector_size,
                        distance=Distance.COSINE if cfg.distance == "Cosine" else Distance.DOT,
                        on_disk=cfg.on_disk,
                    ),
                )
                logger.info(f"[Qdrant] Collection '{cfg.collection}' créée (dim={cfg.vector_size})")
            return True
        except Exception as e:
            logger.warning(f"[Qdrant] ensure_collection: {e}")
            return False

    def _notify_brain(self, n_points: int):
        """Notification ZMQ pour brain_worker:5557 (job_b46f349e).

        Cartographie ZMQ P1 (ecart 5) : passe par forge_nudge_embed.nudge_embed, seul porteur du controle
        (ecouteur present, :5557 retire par politique, socket ferme) ; un PUSH brut vers un port ferme est
        accepte sans erreur et laissait un socket ouvert a chaque upsert.
        """
        try:
            from nokido_agent.app import forge_nudge_embed

            msg = {"event": "rag_upsert", "collection": self.config.collection, "count": n_points, "ts": time.time()}
            etat = forge_nudge_embed.nudge_embed(n=n_points, port=5557, source="forge_rag_store", payload=msg)
            logger.debug(f"[Qdrant] notify brain_worker: {n_points} points -> {etat.get('etat')}")
        except Exception as e:
            logger.debug(f"[Qdrant] notify brain_worker failed: {e}")

    def upsert(self, chunks: List[Dict]) -> int:
        """Insère des chunks avec leurs embeddings."""
        if not self._client:
            return 0
        try:
            from qdrant_client.models import PointStruct

            points = []
            for i, chunk in enumerate(chunks):
                emb = chunk.get("embedding")
                if emb is None:
                    continue
                pid = hashlib.md5(chunk.get("text", "").encode()).hexdigest()
                points.append(
                    PointStruct(
                        id=pid,
                        vector=emb,
                        payload={
                            "text": chunk.get("text", ""),
                            "source": chunk.get("source", ""),
                            "domain": chunk.get("domain", "general"),
                            "role_hint": chunk.get("role_hint", "chat"),
                            "content_type": chunk.get("content_type", "texte"),
                        },
                    )
                )
            if points:
                self._client.upsert(
                    collection_name=self.config.collection,
                    points=points,
                )
                self._notify_brain(len(points))
            return len(points)
        except Exception as e:
            logger.warning(f"[Qdrant] upsert: {e}")
            return 0

    def search(self, query_vector: list, k: int = 5, filters: dict = None) -> List[Dict]:
        """Recherche vectorielle."""
        if not self._client:
            return []
        try:
            from qdrant_client.models import Filter, FieldCondition, MatchValue

            _filter = None
            if filters:
                conditions = []
                for key, val in filters.items():
                    conditions.append(FieldCondition(key=key, match=MatchValue(value=val)))
                _filter = Filter(must=conditions)

            results = self._client.search(
                collection_name=self.config.collection,
                query_vector=query_vector,
                limit=k,
                query_filter=_filter,
            )
            return [
                {
                    "content": r.payload.get("text", ""),
                    "source": r.payload.get("source", ""),
                    "score": r.score,
                    "domain": r.payload.get("domain", "general"),
                }
                for r in results
            ]
        except Exception as e:
            logger.warning(f"[Qdrant] search: {e}")
            return []

    def count(self) -> int:
        """Count."""
        if not self._client:
            return 0
        try:
            info = self._client.get_collection(self.config.collection)
            return info.points_count
        except Exception:
            return 0

    def delete_collection(self) -> bool:
        """Delete collection."""
        if not self._client:
            return False
        try:
            self._client.delete_collection(self.config.collection)
            return True
        except Exception:
            return False


# =============================================================================
# 4. MIGRATION HELPER — RAG mémoire → Qdrant
# =============================================================================


async def migrate_to_qdrant(rag_engine, qdrant_config: QdrantConfig = None, log_fn=None) -> int:
    """
    Migre tous les chunks du RAG mémoire vers Qdrant.
    Non destructif — le RAG mémoire continue de fonctionner.
    """
    from nokido_agent.app.forge_app_context import app_ctx as _actx

    _ac = _actx()
    rag_engine = _ac.rag_engine
    _log = log_fn or (lambda m: logger.info(m))
    store = QdrantStore(qdrant_config or QdrantConfig())
    if not store.connect():
        _log("[migration] Qdrant non disponible")
        return 0
    store.ensure_collection()

    chunks = rag_engine.chunks
    total = len(chunks)
    migrated = 0
    batch_size = 100

    _log(f"[migration] {total} chunks à migrer…")
    for i in range(0, total, batch_size):
        batch = chunks[i : i + batch_size]
        n = store.upsert(batch)
        migrated += n
        if (i // batch_size) % 5 == 0:
            _log(f"[migration] {migrated}/{total} …")

    _log(f"[migration] ✅ {migrated} chunks migrés vers Qdrant ({store.config.collection})")
    return migrated


# =============================================================================
# EXPORTS
# =============================================================================

__all__ = [
    "MarkerConverter",
    "MarkdownChunker",
    "QdrantStore",
    "QdrantConfig",
    "migrate_to_qdrant",
]
