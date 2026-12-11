# -*- coding: utf-8 -*-
"""NR — chemins d'erreur autrefois muets sont maintenant journalises (caplog).

Verifie qu'une exception avalee dans _sauver_vus (forge_pipelines_gate)
emet un log warning mentionnant le type d'exception, sans contenu sensible
(le chemin du fichier n'est jamais journalise).
"""

from __future__ import annotations

from pathlib import Path

import pytest


def _forcer_echecriture(monkeypatch):
    def _ecrire(self, data, **kw):
        raise OSError("simule: ecriture impossible")
    monkeypatch.setattr(Path, "write_text", _ecrire)


def test_sauver_vus_echec_journalise_warning_sans_contenu_sensible(caplog, monkeypatch):
    import forge_pipelines_gate as PG

    _forcer_echecriture(monkeypatch)

    with caplog.at_level("WARNING", logger=PG.logger.name):
        PG._sauver_vus(Path("n'importe/quoi/fichier.json"), {"cle": 1.0})

    messages = [r.getMessage() for r in caplog.records]
    assert any("_sauver_vus echec" in m for m in messages), messages
    assert any("OSError" in m for m in messages), messages
    # jamais de contenu sensible : le chemin du fichier n'est pas journalise
    assert not any("n'importe/quoi/fichier.json" in m for m in messages)
