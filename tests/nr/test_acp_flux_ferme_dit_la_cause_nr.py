"""NR 20/11 : un agent ACP qui ferme son flux doit DIRE pourquoi (code de sortie + fin de stderr EXPURGEE).

Mesure : 2e sonde MAMMOUTH_HEADLESS (job_8f99cb5d_1795200655) -> « erreur ACP Mammouth (RuntimeError): flux agent
ferme », sans rc ni stderr : la cause etait collectee (_stderr_fin) puis perdue. `_mort` existait deja mais n'etait pas
appele a ces deux sites, et n'expurgeait pas : un secret du stderr aurait fini dans tasks.db.
"""
import collections
import queue
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_acp_client as A  # noqa: E402

FAUX_JETON = "ghp_" + "a1B2c3D4e5" * 4


class _Proc:
    def __init__(self, rc):
        self.rc = rc

    def poll(self):
        return self.rc

    def wait(self, timeout=None):
        return self.rc


def _client(rc=3):
    c = A.ACPClient.__new__(A.ACPClient)
    c.proc = _Proc(rc)
    c._stderr_fin = collections.deque(["Error: provider groq not configured", "jeton " + FAUX_JETON], maxlen=20)
    c._inbox = queue.Queue()
    c._alive = False
    return c


def test_flux_ferme_dit_rc_et_stderr_expurge():
    c = _client()
    c._inbox.put(None)
    with pytest.raises(RuntimeError) as e:
        c._pump_until(1, timeout=5)
    m = str(e.value)
    assert "flux agent ferme" in m and "rc=3" in m
    assert "provider groq not configured" in m
    assert FAUX_JETON not in m


def test_termine_prematurement_dit_rc_et_stderr():
    c = _client()
    with pytest.raises(RuntimeError) as e:
        c._pump_until(1, timeout=5)
    m = str(e.value)
    assert "rc=3" in m and "provider groq not configured" in m
    assert FAUX_JETON not in m
