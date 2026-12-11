"""Convertisseur PDF -> markdown PAR PAGE via docling, execute DANS le venv heritier sandbox/venvs/docling.

Choix owner 04/12 : venv cree avec --system-site-packages depuis laforge_py314 (torch 2.13 de la base reutilise,
docling 2.130 et ses dependances isoles ; l'env des organes inchange, job_8fde306ac5d2). Appele en sous-processus
par forge_rag_store.MarkerConverter, moteur prioritaire : la PAGE de chaque passage reste connue (revue owner n°4,
provenance remontable). pdfplumber ecrivait deja « <!-- page N --> » puis _clean_markdown l'effacait.

Pourquoi un module neuf (consultation 04/12 : introspect + forge_retrieval_sweep, ABSENT sur 8/8 surfaces) :
- forge_rag_store.MarkerConverter est le convertisseur PDF du crawl, mais il tourne dans laforge_py314 ou docling
  n'est PAS installe (choix owner : venv separe heritier) ; il faut un point d'entree execute PAR le python du venv,
  que MarkerConverter appelle en sous-processus. La logique de pages reste dans MarkerConverter.
- tools/ingest_pdf.py est un CLI d'ingestion pdfplumber qui RECOLLE les pages : pas un convertisseur appelable.
- forge_hot_ingest._ocr_pdf fait l'OCR des PDF image (rapidocr) : autre besoin.
- Marker (MarkerConverter._convert_marker) est absent de laforge_py314 depuis juillet.

Usage : sandbox/venvs/docling/Scripts/python.exe tools/forge_docling_convert.py <fichier.pdf>
Sortie : la DERNIERE ligne de stdout est un JSON
  {"ok": true, "version": "2.130.0", "n_pages": N, "ocr": false, "pages": [{"page": 1, "markdown": "..."}]}
ou {"ok": false, "erreur": "..."} : jamais un demi-resultat muet, l'appelant retombe sur pdfplumber et le DIT.
OCR coupe par defaut (PDF nes numeriques : arXiv) ; NOKIDO_DOCLING_OCR=1 l'active.
"""
__FORGE_COLOR__ = "Digestif/Sens (ingestion/web)"

import json
import os
import sys
from pathlib import Path

_RACINE = Path(__file__).resolve().parents[1]


def convertir(chemin: str) -> dict:
    """PDF -> markdown page par page (docling DocumentConverter, export_to_markdown(page_no=n))."""
    # Caches : convention de tools/forge_debate_run_job.py. Le compte du bac (run_job) a pour profil
    # C:\Users\Default, non inscriptible (job_c57c1186e6a8 : PermissionError au premier telechargement de
    # docling-layout-heron). Caches partages dans sandbox/workspace/hf_cache ; un choix de l'appelant prime.
    hfc = _RACINE / "sandbox" / "workspace" / "hf_cache"
    hfc.mkdir(parents=True, exist_ok=True)
    for k in ("HF_HOME", "HF_HUB_CACHE", "TRANSFORMERS_CACHE", "SENTENCE_TRANSFORMERS_HOME", "XDG_CACHE_HOME"):
        os.environ.setdefault(k, str(hfc))
    os.environ.setdefault("DOCLING_CACHE_DIR", str(hfc / "docling"))
    # 04/12 job_9a100cc8ab68 : un telechargement implicite reste a 0 octet a PENDU 1 500 s. Hors-ligne par defaut :
    # modele absent = erreur immediate. Prefetch = geste explicite, l'appelant pose HF_HUB_OFFLINE=0.
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", os.environ["HF_HUB_OFFLINE"])
    # docling n'existe QUE dans le venv heritier : imports tardifs voulus. Gate qualite du commit 92c9a2f4c (pylint
    # 5,4/10) : dans l'env des organes, ou ce module peut etre lu sans etre execute, ils sortaient en import-error.
    # pylint: disable=import-outside-toplevel,import-error
    from importlib.metadata import version

    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    opts = PdfPipelineOptions()
    opts.do_ocr = os.environ.get("NOKIDO_DOCLING_OCR") == "1"
    conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
    doc = conv.convert(chemin).document
    pages = [{"page": int(n), "markdown": doc.export_to_markdown(page_no=int(n))} for n in sorted(doc.pages)]
    return {"ok": True, "version": version("docling"), "n_pages": len(pages), "ocr": opts.do_ocr, "pages": pages}


def main(argv=None) -> int:
    """Point d'entree : un chemin de PDF -> une ligne JSON finale sur stdout (rc 0 si ok, 1 sinon)."""
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        res = {"ok": False, "erreur": "usage : forge_docling_convert.py <fichier.pdf>"}
    else:
        try:
            res = convertir(argv[0])
        # Toute cause est RENDUE a l'appelant, qui retombe sur pdfplumber et le dit : jamais un echec muet.
        except Exception as exc:  # noqa: BLE001  # pylint: disable=broad-exception-caught
            res = {"ok": False, "erreur": f"{type(exc).__name__}: {str(exc)[:300]}"}
    # JSON ASCII (\uXXXX) : sous Windows, un stdout en tuyau est en cp1252 (Python 3.14, mode UTF-8 non par defaut) ;
    # le premier symbole mathematique d'un article arXiv leverait UnicodeEncodeError et la sortie serait perdue.
    sys.stdout.write("\n" + json.dumps(res) + "\n")
    sys.stdout.flush()
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
