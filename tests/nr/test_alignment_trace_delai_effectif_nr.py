"""NR 21/11 -- emit_introspection BORNE vraiment son ecriture (5 s), meme si la base bloque.

Mesure : version non committee de tools/forge_alignment_trace.py bornait l'ecriture par `result(timeout=5)` DANS un
`with ThreadPoolExecutor(...)` : la sortie du `with` attend le thread (shutdown(wait=True)) -> le delai est INOPERANT,
l'appelant reste bloque toute la duree de l'ecriture (piege deja consigne dans forge_task_executor._appeler_conseiller).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_alignment_trace as A  # noqa: E402


class _BaseLente:
    def execute(self, *a, **k):
        time.sleep(8)

    def commit(self):
        pass

    def close(self):
        pass


def test_ecriture_bloquee_rend_la_main_avant_le_delai(monkeypatch):
    monkeypatch.setattr(A, "_conn", lambda: _BaseLente())
    t0 = time.monotonic()
    ok = A.emit_introspection("CLAUDE", "lecture", "app/x.py")
    duree = time.monotonic() - t0
    assert duree < 6.5, "delai inoperant : %.1f s" % duree
    assert ok is False
