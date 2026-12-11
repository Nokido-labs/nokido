"""NR -- une veille ne perd plus un candidat sans `content` (27/11 : wj_712ffe464d RETENTION_ZERO, « 2 refus dur
[EXC KeyError: 'content'] » sur deux PDF non crawles). `_step_store` construisait l'entree biblio par r["title"] et
r["content"] ; `_entree_biblio` lit avec repli (content > snippet > text > vide ; title > url), http -> https garde.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from nokido_agent.app import forge_watch_agent as W
except ImportError:  # pragma: no cover
    from app import forge_watch_agent as W


def test_candidat_pdf_sans_content_ni_titre_donne_une_entree():
    e = W._entree_biblio({"url": "https://erj.example/a.pdf", "relevance": 8}, "idee")
    assert e["url"] == "https://erj.example/a.pdf"
    assert e["title"] == "https://erj.example/a.pdf"
    assert e["description"] == ""
    assert e["triggered_by_idea_id"] == "idee"


def test_repli_de_description_et_normalisation_https():
    e = W._entree_biblio({"url": "http://x.org/p", "title": "T", "snippet": "s" * 400}, "i")
    assert e["url"] == "https://x.org/p" and e["title"] == "T"
    assert e["description"] == "s" * 300


def test_content_prioritaire():
    e = W._entree_biblio({"url": "https://x", "title": "T", "content": "c", "snippet": "s"}, "i")
    assert e["description"] == "c"


def test_step_store_passe_par_entree_biblio():
    import inspect
    assert "_entree_biblio(" in inspect.getsource(W._step_store)
