"""NR famille « cle API dans l'URL » (trouvee le 20/12 via CodeQL py/clear-text-logging-sensitive-data).

Une cle en parametre de requete (`...:generateContent?key=<cle>`) finit dans les journaux : le blocage AIR-GAP de
forge_llm_transport ecrivait l'URL complete, et une exception d'urllib/requests la cite (« for url: ... »).
Gemini accepte l'en-tete `x-goog-api-key` : la cle quitte l'URL. Cliquet sur app/ et tools/.
"""
import ast
import re
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for p in (RACINE, RACINE / "app", RACINE / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

# Une f-string ou une concatenation qui pose une cle en query : ?key={...} / &key={...} / "?key=" + x
CLE_EN_QUERY = re.compile(r"""[?&](?:key|api_key|apikey|token|access_token)=(?:\{|["']\s*\+)""")
EXCLUS = {"tests", "legacy", "node_modules", ".venv", "worktrees", "__pycache__"}


def _sources():
    for base in ("app", "tools"):
        for f in (RACINE / base).rglob("*.py"):
            if EXCLUS.intersection(f.relative_to(RACINE).parts):
                continue
            yield f


def test_cliquet_aucune_cle_en_parametre_d_url():
    fautifs = []
    for f in _sources():
        try:
            texte = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for i, ligne in enumerate(texte.splitlines(), 1):
            if CLE_EN_QUERY.search(ligne) and "cle-url-ok" not in ligne:
                fautifs.append(f"{f.relative_to(RACINE)}:{i}: {ligne.strip()[:100]}")
    assert not fautifs, "cle API posee dans l'URL (en-tete attendu) :\n" + "\n".join(fautifs)


@pytest.mark.parametrize("ligne", [
    'url = f"https://x/v1beta/models/{m}:generateContent?key={api_key}"',
    '    url += "?key=" + value',
    'f"{model}:streamGenerateContent?key={self.api_key}&alt=sse"',
    '"url": "https://g/v1/m:generateContent?key={key}",',
])
def test_cliquet_detecte_la_forme_fautive(ligne):
    assert CLE_EN_QUERY.search(ligne)


def test_cliquet_ignore_la_forme_saine():
    assert not CLE_EN_QUERY.search('headers={"x-goog-api-key": api_key}')
    assert not CLE_EN_QUERY.search('url = f"https://x/{m}:streamGenerateContent?alt=sse"')


def test_call_gemini_cle_dans_l_en_tete_pas_dans_l_url(monkeypatch):
    import forge_llm_transport as t
    cls = next(v for v in vars(t).values() if isinstance(v, type) and hasattr(v, "call_gemini"))
    obj = object.__new__(cls)
    obj.headers = {"Content-Type": "application/json"}
    obj.default_timeout = 5
    monkeypatch.setattr(obj, "_check_airgap", lambda url: True, raising=False)
    monkeypatch.setattr(obj, "_get_mood_factor", lambda: 1.0, raising=False)
    monkeypatch.setattr(obj, "_track_usage", lambda *a, **k: None, raising=False)
    vus = {}

    class _R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"candidates":[{"content":{"parts":[{"text":"ok"}]}}],"usageMetadata":{}}'

    def _faux(req, timeout=None):
        vus["url"] = req.full_url
        vus["cle"] = req.get_header("X-goog-api-key")
        return _R()

    monkeypatch.setattr(t.urllib.request, "urlopen", _faux)
    assert obj.call_gemini("CLE_TEST_123", "gemini-2.5-flash", "bonjour") == "ok"
    assert "CLE_TEST_123" not in vus["url"]
    assert vus["cle"] == "CLE_TEST_123"


def test_air_gap_ne_journalise_pas_la_requete():
    src = (RACINE / "app" / "forge_llm_transport.py").read_text(encoding="utf-8")
    arbre = ast.parse(src)
    for n in ast.walk(arbre):
        if isinstance(n, ast.JoinedStr) and "AIR-GAP" in ast.unparse(n):
            assert "{url}" not in ast.unparse(n), "le journal AIR-GAP ecrit l'URL complete (query comprise)"
