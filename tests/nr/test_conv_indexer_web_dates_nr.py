# -*- coding: utf-8 -*-
"""NR — dates des exports : `iter_desktop_conv_chunks` et `iter_gemini_web_chunks` émettent un 3-uplet
(source, texte, ts) avec la date du message/conversation si présente, sinon None.

Règle : jamais de repli sur le mtime du fichier (un mtime n'est pas la date d'une conversation,
cf. docstring de `couverture()`). Base factice en tmp_path, aucune RAGEngine, aucune réingestion.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import forge_conv_indexer as ci  # noqa: E402


def _desktop_conv(*, avec_date_conv, avec_date_msg):
    conv = {
        "uuid": "d1234567890abcdef",
        "name": "Bureau",
        "chat_messages": [
            {
                "sender": "human",
                "created_at": "2026-06-01T09:00:00Z" if avec_date_msg else None,
                "content": [{"type": "text",
                             "text": "Bonjour, c est un message du bureau suffisamment long pour passer le seuil de taille."}],
            }
        ],
    }
    if avec_date_conv:
        conv["created_at"] = "2026-06-01T08:00:00Z"
    return conv


def test_desktop_date_message_ou_conversation():
    """Date de message présente -> 3-uplet daté ; aucune date ni message ni conversation -> None."""
    avec = list(ci.iter_desktop_conv_chunks(_desktop_conv(avec_date_conv=True, avec_date_msg=True)))
    assert avec, "au moins un fragment attendu"
    for _source, _texte, ts in avec:
        assert ts is not None and ts > 0, f"fragment daté attendu, ts={ts!r}"

    sans = list(ci.iter_desktop_conv_chunks(_desktop_conv(avec_date_conv=False, avec_date_msg=False)))
    assert sans, "au moins un fragment attendu"
    for _source, _texte, ts in sans:
        assert ts is None, f"aucun ts attendu, obtenu {ts!r}"


def _ecrire_web(tmp_path, nom, avec_date):
    frontmatter = "---\nurl: https://gemini.google.com/c/sessionweb\ntitle: Ma session web\n"
    if avec_date:
        frontmatter += "date: 2026-07-15\n"
    frontmatter += "---\n\n"
    corps = ("Un long message utilisateur dans l export Gemini Web, assez long pour former un chunk "
             "et porter la date du frontmatter.\n\n"
             "Une longue reponse du modele, elle aussi assez longue pour former un second chunk "
             "dans la meme conversation web.\n")
    p = tmp_path / nom
    p.write_text(frontmatter + corps, encoding="utf-8")
    return p


def test_web_date_frontmatter(tmp_path):
    """Frontmatter avec `date` -> 3-uplet daté ; sans `date` -> None (jamais de repli mtime)."""
    avec = list(ci.iter_gemini_web_chunks(_ecrire_web(tmp_path, "avec_date.txt", avec_date=True)))
    assert avec, "au moins un fragment attendu"
    for _source, _texte, ts in avec:
        assert ts is not None and ts > 0, f"fragment daté attendu, ts={ts!r}"

    sans = list(ci.iter_gemini_web_chunks(_ecrire_web(tmp_path, "sans_date.txt", avec_date=False)))
    assert sans, "au moins un fragment attendu"
    for _source, _texte, ts in sans:
        assert ts is None, f"aucun ts attendu, obtenu {ts!r}"
