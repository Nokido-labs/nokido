"""NR (19/11) : un refus d'ecriture du compte d'execution se dit REFUS DE DROITS, pas « Invalid argument ».

Mesure : reconcilier par trusted_script sur fa21360a0 -> « unable to unlink old 'app/forge_critical_events.py': Invalid
argument » ; cause reelle = LaForgeTrusted n'a que RX sur app/ (docs/rapports/mesure_acl_laforge_trusted_20261119.md).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import forge_merge_gate as mg  # noqa: E402


def test_unlink_refuse_dit_refus_de_droits():
    m = mg._motif_git("error: unable to unlink old 'app/x.py': Invalid argument")
    assert m.startswith("REFUS DE DROITS")
    assert "app/x.py" in m  # la sortie git reste citee


def test_autre_refus_inchange():
    m = mg._motif_git("fatal: bad revision 'zzz'")
    assert not m.startswith("REFUS DE DROITS")
    assert "bad revision" in m
