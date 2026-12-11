# -*- coding: utf-8 -*-
"""NR 16/11 (owner : « il y a aussi du markdown sur chaque page ») -- forge_ingest_llms_txt.

antigravity.google liste des pages HTML dans son llms.txt, mais sert `<page>.md` en text/markdown.
L'ingesteur les rendait par crawl4ai (serialise, ~2,5 s/page, plus lossy). Contrat :
1. URL HTML -> on essaie d'abord `<url>.md` sur le MEME hote ; markdown servi -> pris tel quel, sans rendu.
2. Variante absente ou servie en HTML -> repli sur le rendu (comportement d'avant).
3. Racine de site (chemin vide) -> pas de variante : `https://exemple.google` + `.md` serait un AUTRE hote.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_ingest_llms_txt as ing  # noqa: E402


class _Rep:
    def __init__(self, corps, ctype):
        self._c, self.headers = corps.encode("utf-8"), {"content-type": ctype}

    def read(self):
        return self._c

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _brancher(monkeypatch, servis):
    vus, rendus = [], []

    def faux_urlopen(rq, timeout=None):
        url = getattr(rq, "full_url", rq)
        vus.append(url)
        if url in servis:
            return _Rep(*servis[url])
        raise OSError("404")

    monkeypatch.setattr(ing.urllib.request, "urlopen", faux_urlopen)
    monkeypatch.setattr(ing, "_rendre", lambda u, t: rendus.append(u) or "RENDU " + u)
    return vus, rendus


def test_variante_md_servie_prise_sans_rendu(monkeypatch):
    vus, rendus = _brancher(monkeypatch, {
        "https://antigravity.google/docs/cli/headless.md": ("# Headless mode\n" + "x" * 300, "text/markdown; charset=utf-8")})
    texte = ing._telecharger("https://antigravity.google/docs/cli/headless", 5, 0)
    assert texte.startswith("# Headless mode")
    assert rendus == []


def test_variante_html_ou_absente_repli_rendu(monkeypatch):
    vus, rendus = _brancher(monkeypatch, {
        "https://exemple.org/page.md": ("<!DOCTYPE html><html>", "text/html")})
    assert ing._telecharger("https://exemple.org/page", 5, 0) == "RENDU https://exemple.org/page"
    assert ing._telecharger("https://exemple.org/autre/", 5, 0) == "RENDU https://exemple.org/autre/"
    assert rendus == ["https://exemple.org/page", "https://exemple.org/autre/"]


def test_crawl_prend_le_markdown_natif_avant_crawl4ai(monkeypatch):
    """La primitive de crawl (veille, outil crawl) prend `<url>.md` servi, sans Docker ni navigateur."""
    import forge_crawl_tool as ct
    vus = []

    def faux_urlopen(rq, timeout=None):
        url = getattr(rq, "full_url", rq)
        vus.append(url)
        if url == "https://antigravity.google/docs/changelog.md":
            return _Rep("# Changelog\n" + "y" * 300, "text/markdown")
        raise OSError("crawl4ai ou autre : ne doit pas etre appele")

    monkeypatch.setattr(ct.urllib.request, "urlopen", faux_urlopen)
    monkeypatch.setattr(ct, "_url_interdite", lambda u: None)
    monkeypatch.setattr(ct, "_robots_decision", lambda u: {"autorise": True, "motif": ""})
    monkeypatch.setattr(ct, "firewall_web", lambda t, u: (t, None))
    det = ct.crawl_url_detail("https://antigravity.google/docs/changelog", 5, reveiller_docker=False)
    assert det["text"].startswith("# Changelog")
    assert det["backend"] == "markdown" and det["qualite"] == "full"
    assert vus == ["https://antigravity.google/docs/changelog.md"]


def test_negociation_accept_markdown_meme_url(monkeypatch):
    """Sans `<url>.md`, la MEME URL demandee en `Accept: text/markdown` (Markdown for Agents, Cloudflare) ;
    pris seulement si le serveur repond text/markdown. Vaut aussi pour une racine (meme hote)."""
    import forge_crawl_tool as ct
    vus = []

    def faux_urlopen(rq, timeout=None):
        url = getattr(rq, "full_url", rq)
        acc = (rq.get_header("Accept") or "") if hasattr(rq, "get_header") else ""
        vus.append((url, acc))
        if url in ("https://blog.exemple.com/post", "https://blog.exemple.com") and "text/markdown" in acc:
            return _Rep("# Post\n" + "z" * 300, "text/markdown; charset=utf-8")
        if url == "https://html.exemple.com/page":
            return _Rep("<!DOCTYPE html>", "text/html")
        raise OSError("404")

    monkeypatch.setattr(ct.urllib.request, "urlopen", faux_urlopen)
    assert ct.variante_markdown("https://blog.exemple.com/post", 5).startswith("# Post")
    assert ct.variante_markdown("https://blog.exemple.com", 5).startswith("# Post")
    assert ct.variante_markdown("https://html.exemple.com/page", 5) is None
    assert not any(u.endswith(".com.md") for u, _a in vus)


def test_racine_de_site_jamais_variante_autre_hote(monkeypatch):
    vus, rendus = _brancher(monkeypatch, {})
    assert ing._telecharger("https://antigravity.google", 5, 0) == "RENDU https://antigravity.google"
    assert ing._telecharger("https://antigravity.google/", 5, 0) == "RENDU https://antigravity.google/"
    assert not any(".google.md" in u for u in vus)
