"""NR soif a couches, lot 2 : adaptateur paresseux des juges formels en sous-processus borne (temps + RAM).

Repris le 30/11 des NR proposes par AGY-GCP (job_3be93928, sandbox/workspace/nr_proposes/), code integre en
5be072cde (+ dec720c74, 56020eaa9). Verts sur l'arbre courant : job_fb050746c136 (42/42 avec le lot).
Un juge absent rend ILLISIBLE (jamais une installation) ; un depassement de temps rend INCONNU et tue le fils.
"""

from __future__ import annotations

import os
import sys
import time

from nokido_agent.app import forge_soif_juges as juges
from nokido_agent.app import forge_soif_instruments_prives as sip


def _pid_vivant(pid: int) -> bool:
    """Verifie de facon portable si un PID existe encore."""
    if not pid or pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes as wt

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return False
        try:
            code = wt.DWORD()
            if not k32.GetExitCodeProcess(h, ctypes.byref(code)):
                return False
            return code.value == STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def test_juge_absent_ou_inconnu_rend_illisible_sans_installation():
    r_inc = juges.verifier_fenetre({"juge": "juge_inexistant_xyz"}, timeout_s=2.0, ram_mb=128)
    assert r_inc["ok"] is False
    assert r_inc["verdict"] == "ILLISIBLE"
    assert "absent" in r_inc["motif"].lower()

    r_abc = juges.verifier_fenetre(
        {"juge": "ABC", "binaire": "binaire_abc_inexistant_99999", "commandes": "cec"},
        timeout_s=2.0,
        ram_mb=128,
    )
    assert r_abc["ok"] is False
    assert r_abc["verdict"] == "ILLISIBLE"
    assert "absent" in r_abc["motif"].lower()


def test_juge_gf2_sous_processus_trouve_et_impossible():
    # x0 ^ x1 = 1, x1 = 1 -> x0 = 0, x1 = 1
    r_ok = juges.verifier_fenetre(
        {"juge": "GF(2)", "action": "resoudre", "matrice": [[1, 1], [0, 1]], "cible": [1, 1]},
        timeout_s=5.0,
        ram_mb=256,
    )
    assert r_ok["ok"] is True
    assert r_ok["verdict"] == "TROUVE"
    assert r_ok["juge"] == "gf2"
    assert r_ok["temoin"]["solution"] == [0, 1]
    assert r_ok["pid"] is not None

    # x0 = 0 et x0 = 1 -> IMPOSSIBLE
    r_imp = juges.verifier_fenetre(
        {"juge": "gf2", "action": "resoudre", "matrice": [[1, 0], [1, 0]], "cible": [0, 1]},
        timeout_s=5.0,
        ram_mb=256,
    )
    assert r_imp["ok"] is True
    assert r_imp["verdict"] == "IMPOSSIBLE"

    # re-export depuis forge_soif_instruments_prives
    r_re = sip.verifier_fenetre(
        {"juge": "gf2", "action": "equiv", "matrice_a": [[1, 0], [0, 1]], "matrice_b": [[3, 2], [0, 1]]},
        timeout_s=5.0,
        ram_mb=256,
    )
    assert r_re["ok"] is True
    assert r_re["verdict"] == "TROUVE"


def test_depassement_temps_rend_inconnu_et_tue_le_processus():
    t0 = time.monotonic()
    r = juges.verifier_fenetre(
        {"juge": "gf2"},
        timeout_s=0.25,
        ram_mb=128,
        _worker_argv=[sys.executable, "-c", "import time; time.sleep(30)"],
    )
    ecoule = time.monotonic() - t0
    assert r["ok"] is True
    assert r["verdict"] == "INCONNU"
    assert r["timeout"] is True
    assert r["processus_tue"] is True
    assert r["pid"] is not None
    assert ecoule < 4.0
    time.sleep(0.05)
    assert _pid_vivant(r["pid"]) is False


def test_import_paresseux_ne_charge_pas_z3_ni_sympy_dans_parent():
    avant_z3 = "z3" in sys.modules
    avant_sympy = "sympy" in sys.modules
    juges.verifier_fenetre(
        {"juge": "gf2", "action": "rang", "matrice": [[1, 0], [0, 1]], "rang_attendu": 2},
        timeout_s=5.0,
        ram_mb=256,
    )
    assert ("z3" in sys.modules) == avant_z3
    assert ("sympy" in sys.modules) == avant_sympy


def test_juges_z3_et_sympy_paresseux_ou_illisible_si_absents():
    r_z3 = juges.verifier_fenetre(
        {"juge": "z3", "smt2": "(declare-const x Int)\n(assert (= (+ x 1) 42))\n"},
        timeout_s=5.0,
        ram_mb=256,
    )
    assert r_z3["verdict"] in ("TROUVE", "ILLISIBLE")
    if r_z3["verdict"] == "ILLISIBLE":
        assert "juge absent" in r_z3["motif"].lower()
    else:
        assert r_z3["temoin"]["x"] == "41"

    r_sym = juges.verifier_fenetre(
        {"juge": "sympy", "action": "equiv", "expr": "(x + 1)**2", "cible": "x**2 + 2*x + 1"},
        timeout_s=5.0,
        ram_mb=256,
    )
    assert r_sym["verdict"] in ("TROUVE", "ILLISIBLE")
    if r_sym["verdict"] == "ILLISIBLE":
        assert "juge absent" in r_sym["motif"].lower()
