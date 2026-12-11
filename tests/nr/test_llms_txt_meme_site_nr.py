"""NR 16/11 : forge_ingest_llms_txt n'ingère, par défaut, que les pages du SITE de l'index.

Payé le 16/11 : https://lmstudio.ai/llms.txt cite des profils GitHub, Wikipedia, la doc d'OpenAI
(platform.openai.com/docs/api-reference/chat, 348 chunks), pydantic, zod… Tout a été ingéré sous
`lmstudio_docs` : 1 659 chunks dont une large part hors LM Studio, servis ensuite comme doc LM Studio.
Un sous-domaine du même site (docs.<site>) reste admis ; `--tout-hote` lève le filtre explicitement.
Testé par le point d'entrée réel (main --dry-run), index factice.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_ingest_llms_txt as fil  # noqa: E402

_INDEX = """# LM Studio
- [Docs](https://lmstudio.ai/docs/app.md)
- [API](https://docs.lmstudio.ai/api/rest.md)
- [Contributeur](https://github.com/neotan)
- [Chat](https://platform.openai.com/docs/api-reference/chat)
- [Jinja](https://en.wikipedia.org/wiki/Jinja)
"""


def _dry_run(monkeypatch, capsys, *extra):
    monkeypatch.setattr(fil, "recuperer_index", lambda url, *a, **k: _INDEX)
    monkeypatch.setattr(sys, "argv", ["forge_ingest_llms_txt.py", "--url", "https://lmstudio.ai/llms.txt",
                                      "--domain", "lmstudio_docs", "--dry-run", *extra])
    assert fil.main() == 0
    return capsys.readouterr().out


def test_hors_site_ecarte_par_defaut(monkeypatch, capsys):
    out = _dry_run(monkeypatch, capsys)
    assert "https://lmstudio.ai/docs/app.md" in out
    assert "https://docs.lmstudio.ai/api/rest.md" in out
    assert "github.com/neotan" not in out
    assert "platform.openai.com" not in out
    assert "wikipedia.org" not in out


def test_fragment_ne_duplique_pas_la_page(monkeypatch, capsys):
    """16/11 : llms-full.txt de LM Studio cite la même page de blog sous N ancres `#:~:text=...` ; chaque ancre
    était une « page » de plus, téléchargée et ingérée N fois (même contenu)."""
    idx = ("- [a](https://lmstudio.ai/blog/v0.3.19#:~:text=,OpenAI%20streaming)\n"
           "- [b](https://lmstudio.ai/blog/v0.3.19#:~:text=,Ryzen%20AI)\n"
           "- [c](https://lmstudio.ai/blog/v0.3.19)\n")
    monkeypatch.setattr(fil, "recuperer_index", lambda url, *a, **k: idx)
    monkeypatch.setattr(sys, "argv", ["forge_ingest_llms_txt.py", "--url", "https://lmstudio.ai/llms.txt",
                                      "--domain", "lmstudio_docs", "--dry-run"])
    assert fil.main() == 0
    out = capsys.readouterr().out
    assert out.count("https://lmstudio.ai/blog/v0.3.19") == 1, out
    assert "#:~:text" not in out


def test_tout_hote_explicite_garde_tout(monkeypatch, capsys):
    out = _dry_run(monkeypatch, capsys, "--tout-hote")
    assert "github.com/neotan" in out
    assert "platform.openai.com" in out
