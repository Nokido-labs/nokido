"""NR famille CodeQL py/incomplete-url-substring-sanitization (lot 20/12) : 12 sites de production.

Un domaine cherche comme SOUS-CHAINE (« "doi.org" in src ») se trompe sur « https://evil.com/doi.org » :
- tools/forge_epistemic_recompute._trust_weight_heuristic donnait 0.95 de confiance a n'importe quel hote
  portant « doi.org » dans son chemin (empoisonnement epistemique) ;
- app/forge_web_fetch.classify_url et app/forge_ingest_pipeline._classify_source rangeaient la source
  sous un domaine RAG usurpe ;
- app/forge_handoff._modele_nu et tools/forge_stats_publiques._get_json (URL interne, faux positif corrige
  quand meme). Desormais : comparaison sur l'HOTE (egal ou sous-domaine), source sans schema toleree.
"""
import io
import re
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for p in (RACINE, RACINE / "app", RACINE / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

FICHIERS = ["app/forge_web_fetch.py", "app/forge_ingest_pipeline.py", "app/forge_handoff.py",
            "tools/forge_epistemic_recompute.py", "tools/forge_stats_publiques.py"]
SOUS_CHAINE_DOMAINE = re.compile(r"""["'][a-z0-9.-]*[a-z0-9-]\.(?:org|com|io|net)(?:/[^"']*)?["']\s+in\s""")


# ------------------------------------------------------------ confiance epistemique

@pytest.mark.parametrize("src,poids", [
    ("https://doi.org/10.1000/x", 0.95),
    ("https://link.springer.com/article/1", 0.95),
    ("https://www.nature.com/articles/x", 0.95),
    ("https://arxiv.org/abs/2401.12345", 0.7),
    ("arxiv.org/abs/2401.12345", 0.7),
    ("https://openreview.net/forum?id=1", 0.7),
    ("https://github.com/a/b", 0.6),
    ("https://x.medium.com/p", 0.4),
    (None, 0.3),
])
def test_poids_confiance_hotes_legitimes(src, poids):
    from forge_epistemic_recompute import _trust_weight_heuristic
    assert _trust_weight_heuristic(src, None) == poids


@pytest.mark.parametrize("src", ["https://evil.com/doi.org", "https://evil.com/?r=ieee.org",
                                 "https://doi.org.evil.com/x", "https://evil.com/nature.com/a",
                                 "https://evil.com/q=arxiv.org/abs/1", "https://notgithub.com/a"])
def test_poids_confiance_hote_usurpe_non_eleve(src):
    from forge_epistemic_recompute import _trust_weight_heuristic
    assert _trust_weight_heuristic(src, None) <= 0.5


# ------------------------------------------------------------ classification RAG

def test_classify_url_hote_reel():
    from app.forge_web_fetch import classify_url
    assert classify_url("https://modelcontextprotocol.io/specification/2025-06-18/basic") == (
        "knowledge_mcp", "mcp:spec:2025-06-18:basic")
    assert classify_url("https://github.com/a/b/c")[0] == "knowledge_github"
    assert classify_url("https://arxiv.org/abs/2401.12345")[0] == "knowledge_papers"
    assert classify_url("https://docs.searxng.org/admin")[0] == "knowledge_searxng"


@pytest.mark.parametrize("url", ["https://evil.com/modelcontextprotocol.io/specification",
                                 "https://evil.com/github.com/a", "https://evil.com/arxiv.org/1",
                                 "https://evil.com/searxng.org"])
def test_classify_url_usurpation_refusee(url):
    from app.forge_web_fetch import classify_url
    assert classify_url(url)[0] not in ("knowledge_mcp", "knowledge_github", "knowledge_papers",
                                        "knowledge_searxng")


def test_classify_source_hote_reel():
    from app.forge_ingest_pipeline import _classify_source
    assert _classify_source("https://github.com/x/y") == "github"
    assert _classify_source("github.com/x/y") == "github"
    assert _classify_source("https://pypi.org/project/x") == "pypi"
    assert _classify_source("https://arxiv.org/abs/1") == "arxiv"
    assert _classify_source("https://evil.com/github.com") != "github"
    assert _classify_source("https://evil.com/pypi.org") != "pypi"


# ------------------------------------------------------------ handoff, stats publiques

def test_modele_nu_hote_ollama():
    from app.forge_handoff import _modele_nu
    assert _modele_nu("openai/nemotron-3-ultra", "https://ollama.com/v1") == "nemotron-3-ultra"
    assert _modele_nu("openai/gpt-oss-20b", "https://evil.com/ollama.com") == "openai/gpt-oss-20b"


def test_stats_publiques_accept_selon_hote(monkeypatch):
    import forge_stats_publiques as s
    vus = []

    class _R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def _faux(req, timeout=30):
        vus.append(req.get_header("Accept"))
        return _R(b"{}")

    monkeypatch.setattr(s.urllib.request, "urlopen", _faux)
    s._get_json("https://codeberg.org/api/v1/repos/x")
    s._get_json("https://evil.com/codeberg.org")
    assert vus == ["application/json", "application/vnd.github+json"]


# ------------------------------------------------------------ cliquet

def test_cliquet_plus_de_domaine_en_sous_chaine():
    fautifs = []
    for f in FICHIERS:
        for i, ligne in enumerate((RACINE / f).read_text(encoding="utf-8").splitlines(), 1):
            if SOUS_CHAINE_DOMAINE.search(ligne):
                fautifs.append(f"{f}:{i}: {ligne.strip()[:90]}")
    assert not fautifs, "domaine teste en sous-chaine :\n" + "\n".join(fautifs)


def test_cliquet_detecte_la_forme_fautive():
    assert SOUS_CHAINE_DOMAINE.search('    if "doi.org" in src or x:')
    assert SOUS_CHAINE_DOMAINE.search("if 'arxiv.org/abs' in s:")
    assert not SOUS_CHAINE_DOMAINE.search('    if _hote_dans(src, "doi.org"):')
