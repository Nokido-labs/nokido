"""NR -- forge_ingest_llms_txt DEPLIE les sous-index `llms.txt` au lieu de les ingerer comme des pages.

17/11 (owner : « TOUTE la doc openai ») : developers.openai.com/llms.txt ne liste que 41 liens, dont 12
SOUS-INDEX (api/docs 247 pages, codex 212, apps-sdk 33...). L'ingesteur prenait chaque sous-index pour une
page : la veille forge_cli_version_watch ne rafraichissait que la SURFACE de la doc. Gardes : recursion bornee,
cycles, agregats llms-full ecartes, sous-index d'un autre site jamais suivis sans --tout-hote.
Chemin reel : main() en --dry-run, index servis par un faux recuperer_index.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
S = "https://docs.test"
INDEX = {
    S + "/llms.txt": "- [A](%s/a.md)\n- [Api](%s/api/llms.txt)\n- [Tout](%s/llms-full.txt)\n- [Ailleurs](https://autre.test/llms.txt)\n" % (S, S, S),
    S + "/api/llms.txt": "- [B](%s/api/b.md)\n- [C](%s/api/c.md)\n- [Docs](%s/api/docs/llms.txt)\n" % (S, S, S),
    S + "/api/docs/llms.txt": "- [D](%s/api/docs/d.md)\n- [Retour](%s/llms.txt)\n- [Profond](%s/x/llms.txt)\n" % (S, S, S),
    S + "/x/llms.txt": "- [E](%s/x/e.md)\n" % S,
    "https://autre.test/llms.txt": "- [Z](https://autre.test/z.md)\n",
}


@pytest.fixture
def module(monkeypatch):
    spec = importlib.util.spec_from_file_location("nr_llms_sous_index", ROOT / "tools/forge_ingest_llms_txt.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    appels = []

    def faux(url, timeout=30):
        appels.append(url)
        return INDEX[url]

    monkeypatch.setattr(m, "recuperer_index", faux)
    m._appels = appels
    return m


def _pages(m):
    return m.deplier_sous_index(m.extraire_pages(INDEX[S + "/llms.txt"], None), S + "/llms.txt",
                                recuperer=m.recuperer_index)


def test_les_sous_index_sont_deplies_en_pages(module):
    pages, deplies = _pages(module)
    urls = [u for _t, u in pages]
    assert S + "/api/b.md" in urls and S + "/api/c.md" in urls and S + "/api/docs/d.md" in urls
    assert not any(u.endswith("/llms.txt") for u in urls)
    assert S + "/api/llms.txt" in deplies and S + "/api/docs/llms.txt" in deplies


def test_profondeur_bornee_et_cycle_sans_boucle(module):
    pages, _deplies = _pages(module)
    urls = [u for _t, u in pages]
    assert S + "/x/e.md" not in urls                      # profondeur 3 > 2
    assert module._appels.count(S + "/llms.txt") == 0     # la racine n'est jamais refetchee (cycle)


def test_autre_site_jamais_suivi_par_defaut(module):
    _pages(module)
    assert "https://autre.test/llms.txt" not in module._appels


def test_main_dry_run_compte_les_pages_depliees(module, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["forge_ingest_llms_txt.py", "--url", S + "/llms.txt",
                                     "--domain", "nr_docs", "--dry-run"])
    assert module.main() == 0
    sortie = capsys.readouterr().out
    entete = json.loads(next(l for l in sortie.splitlines() if l.startswith("{") and "pages_retenues" in l))
    assert entete["pages_retenues"] == 4                  # a, b, c, d
    assert "llms-full.txt" not in "".join(l for l in sortie.splitlines() if l.startswith("   "))
