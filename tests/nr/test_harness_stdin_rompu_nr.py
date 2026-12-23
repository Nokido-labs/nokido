# -*- coding: utf-8 -*-
"""NR -- un CLI qui ferme son entree standard avant la consigne ne doit pas effacer sa propre cause.

Mesure 17/12 (premier essai reel de l'executeur Copilot, job_83c68ec3) : le CLI s'est arrete en 55 s sans lire
stdin ; `_PipeBackend.write` levait BrokenPipeError, le worker rendait `{"ok": false, "error": "BrokenPipeError"}`
sans la sortie du CLI ni son code de retour : cause ILLISIBLE. Contrat : l'ecriture rompue est DITE (ligne de
harness avec rc) et la sortie du CLI reste lisible ; une ecriture normale est inchangee.
"""

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_cli_harness as fch  # noqa: E402


def _lire_tout(b, max_s=10.0):
    out = ""
    fin = time.time() + max_s
    while time.time() < fin:
        chunk = b.read(0.5)
        out += chunk
        if not chunk and not b.alive():
            out += b.read(0.5)
            break
    return out


def test_ecriture_rompue_dite_et_sortie_du_cli_conservee():
    cmd = [sys.executable, "-c", "import sys; print('refus: option inconnue', flush=True); sys.exit(3)"]
    b = fch._PipeBackend(cmd)
    b.start()
    b.proc.wait(timeout=20)
    gros = "x" * (1 << 20)
    b.write(gros)  # avant le correctif : BrokenPipeError / OSError leve ici
    b.write(gros)
    out = _lire_tout(b)
    assert "refus: option inconnue" in out
    assert "stdin ferme par le CLI" in out
    assert "rc=3" in out
    assert out.count("stdin ferme par le CLI") == 1  # dit une fois, pas a chaque ecriture
    b.stop()


def test_ecriture_normale_inchangee():
    cmd = [sys.executable, "-c", "import sys; print('lu:' + sys.stdin.readline().strip(), flush=True)"]
    b = fch._PipeBackend(cmd)
    b.start()
    b.write("bonjour\n")
    b.close_stdin()
    out = _lire_tout(b)
    assert "lu:bonjour" in out
    assert "stdin ferme par le CLI" not in out
    b.stop()


def test_rupture_signalee_meme_sans_rc_disponible(monkeypatch):
    """Processus encore vivant mais pipe rompu (rc inconnu) : la ligne dit rc=INCONNU, jamais rc=None."""
    cmd = [sys.executable, "-c", "import time; time.sleep(5)"]
    b = fch._PipeBackend(cmd)
    b.start()

    class _PipeCasse:
        def write(self, _d):
            raise BrokenPipeError(32, "Broken pipe")

        def flush(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(b.proc, "stdin", _PipeCasse())
    b.write("consigne")
    out = b.read(1.0)
    assert "stdin ferme par le CLI" in out and "rc=INCONNU" in out
    b.stop()
