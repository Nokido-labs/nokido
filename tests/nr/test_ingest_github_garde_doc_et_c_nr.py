# -*- coding: utf-8 -*-
"""NR -- 23/11 : la veille tmux/tmux n'a ingere ni le manuel `tmux.1` (LA doc du projet) ni le code C, et la veille
n8n-io/nod a perdu ses pages `.mdx` : `_garder` ne connaissait que .py/.js/.ts/.md/... L'owner : « dans les veilles
documentaires raté car mal ingéré ». Les formats de doc (mdx, rst, adoc, pages de manuel) et les sources C/Go/Rust
sont gardes ; les binaires et artefacts restent ecartes."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_ingest_github_repo as G  # noqa: E402


def test_doc_et_sources_gardes():
    """Formats de doc (mdx, rst, adoc, pages de manuel) et sources C/Go/Rust sont gardes."""
    for nom in ("tmux.1", "doc/tmux.5", "cmd-send-keys.c", "tmux.h",
                "docs/src/content/docs/contribute/index.mdx", "README.rst", "guide.adoc",
                "cmd/main.go", "src/lib.rs"):
        assert G._garder(nom), nom


def test_un_manuel_n_est_pas_borne_comme_du_code():
    """23/11 : apres le correctif des suffixes, tmux.1 (~250 Ko) tombait dans `trop_gros` (3 ecartes). Une page de
    DOC a la borne des manuels (2 Mo, deja celle d'OpenStax) ; le code garde MAX_FILE_SIZE."""
    assert G._max_fichier("tmux.1", openstax=False) >= 1_000_000
    assert G._max_fichier("docs/guide.mdx", openstax=False) >= 1_000_000
    assert G._max_fichier("tty-keys.c", openstax=False) == G.MAX_FILE_SIZE


def test_binaires_et_artefacts_toujours_ecartes():
    """Binaires, archives, polices et node_modules restent ecartes (lib.so.1 n'est pas une page de manuel)."""
    for nom in ("logo.png", "app.exe", "lib.so.1", "archive.tar.gz", "node_modules/x/index.md", "font.woff2"):
        assert not G._garder(nom), nom
