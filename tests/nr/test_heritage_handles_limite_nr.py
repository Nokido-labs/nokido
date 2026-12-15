"""NR EXG-C19 (13/12) : un enfant du bac n'herite QUE de ses handles standard.
Mesure job_1425d936ddeb : sans PROC_THREAD_ATTRIBUTE_HANDLE_LIST, un handle temoin heritable du parent est present
chez l'enfant (le hub SYSTEM lance des bacs en parallele : un bac heritait des sorties d'un autre)."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
SBX = (RACINE / "app" / "forge_sandbox_exec.py").read_text(encoding="utf-8")
LANCEUR = (RACINE / "tools" / "forge_lanceur_conteneur.py").read_text(encoding="utf-8")


def test_aucun_spawn_pywin32_a_heritage_total():
    import ast

    tree = ast.parse(SBX)
    calls_creer = 0
    defs_creer = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in ("_creer_processus", "_creer_processus_as_user"):
            defs_creer += 1
        elif isinstance(node, ast.Call):
            if (
                isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "win32process"
                and node.func.attr in ("CreateProcessAsUser", "CreateProcess")
            ):
                raise AssertionError(f"Appel direct interdit: win32process.{node.func.attr}")
            if isinstance(node.func, ast.Name) and node.func.id in ("_creer_processus", "_creer_processus_as_user"):
                calls_creer += 1
    assert defs_creer == 2
    assert calls_creer >= 5


def test_lanceur_conteneur_pose_la_handle_list(monkeypatch, tmp_path):
    import ctypes
    import tools.forge_lanceur_conteneur as lc

    assert lc._ATTR_HANDLE_LIST == 0x00020002
    attrs_passed = []

    class _FakeK32:
        def __getattr__(self, name):
            if name == "GetStdHandle":
                return lambda num: 100 + abs(int(num.value if hasattr(num, "value") else num))
            if name == "UpdateProcThreadAttribute":
                def _upd(_liste, _flags, attr, *_a):
                    attrs_passed.append(attr)
                    return True
                return _upd
            if name in ("InitializeProcThreadAttributeList", "CreateJobObjectW"):
                return lambda *a, **kw: 1
            return lambda *a, **kw: 0

    monkeypatch.setattr(ctypes, "WinDLL", lambda *_a, **_kw: _FakeK32())
    monkeypatch.setattr(lc, "sid_conteneur", lambda: ctypes.c_void_p(1))
    monkeypatch.setattr(lc, "ouvrir_station_au_conteneur", lambda _psid: [])

    lc.executer(str(tmp_path), "python.exe", 5)
    assert 0x00020002 in attrs_passed


ENFANT = ("import ctypes,ctypes.wintypes as W,sys;k=ctypes.WinDLL('kernel32',use_last_error=True);f=W.DWORD();"
          "print('PRESENT' if k.GetHandleInformation(W.HANDLE(int(sys.argv[1])),ctypes.byref(f)) else 'ABSENT')")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows seulement")
@pytest.mark.parametrize("avec_jeton", [False, True], ids=["CreateProcessW", "CreateProcessAsUserW"])
def test_temoin_heritable_absent_chez_l_enfant(tmp_path, avec_jeton):
    win32file = pytest.importorskip("win32file")
    import win32api
    import win32con
    import win32process
    import win32security
    sys.path.insert(0, str(RACINE / "app"))
    import forge_sandbox_exec as S

    sa = win32security.SECURITY_ATTRIBUTES()
    sa.bInheritHandle = True
    temoin = win32file.CreateFile(str(tmp_path / "temoin"), win32file.GENERIC_WRITE, 0, sa,
                                  win32file.CREATE_NEW, 0, None)
    sortie = win32file.CreateFile(str(tmp_path / "out"), win32file.GENERIC_WRITE, win32file.FILE_SHARE_READ, sa,
                                  win32file.CREATE_NEW, 0, None)
    nul = win32file.CreateFile("NUL", win32file.GENERIC_READ, win32file.FILE_SHARE_READ, sa,
                               win32file.OPEN_EXISTING, 0, None)
    si = win32process.STARTUPINFO()
    si.dwFlags = win32process.STARTF_USESTDHANDLES
    si.hStdInput, si.hStdOutput, si.hStdError = nul, sortie, sortie
    cmd = '"%s" -c "%s" %d' % (sys.executable, ENFANT, int(temoin))
    jeton = None
    if avec_jeton:
        propre = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.MAXIMUM_ALLOWED)
        jeton = win32security.DuplicateTokenEx(propre, win32security.SecurityImpersonation,
                                               win32con.MAXIMUM_ALLOWED, win32security.TokenPrimary)
    try:
        hp, ht, _pid, _tid = S._creer_processus_as_user(jeton, None, cmd, None, None, True, 0x08000000,
                                                         dict(os.environ), str(tmp_path), si)
    except Exception as e:  # noqa: BLE001
        if avec_jeton and getattr(e, "winerror", None) == 1314:
            pytest.skip("jeton propre non assignable sans SeAssignPrimaryToken sur ce compte")
        raise
    import win32event
    win32event.WaitForSingleObject(hp, 30000)
    for h in (sortie, nul, temoin, ht, hp):
        h.Close()
    assert (tmp_path / "out").read_text(errors="replace").strip() == "ABSENT"
