"""NR — Garde executable : aucun acces BIOS/UEFI depuis Windows (consigne owner CLAUDE.md 6.ter n°1)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_BASH_GUARD = _ROOT / "tools" / "bash_guard.py"

BLOCKED_COMMANDS = [
    ("wmic_bios", "wmic bios get smbiosbiosversion"),
    ("wmi_win32_bios", "Get-WmiObject -Class Win32_BIOS"),
    ("cim_win32_bios", "Get-CimInstance Win32_BIOS | Select-Object SMBIOSBIOSVersion"),
    ("bcdedit_fwbootmgr", "bcdedit /set {fwbootmgr} displayorder {bootmgr}"),
    ("shutdown_fw", "shutdown /r /fw /t 0"),
    ("asus_afuwin", "AFUWINx64.exe bios.rom /p /b /n"),
    ("asus_ez_flash", "EZ Flash update.cap"),
    ("asus_update", "ASUS Update /flash"),
    ("mountvol_s", "mountvol X: /s"),
    ("set_firmware", "Set-FirmwareVariable -Name BootOrder"),
    ("uefi_var_api", "SetFirmwareEnvironmentVariableA"),
]


def _run_bash_guard(command: str) -> subprocess.CompletedProcess[str]:
    payload = json.dumps({"tool_input": {"command": command}})
    return subprocess.run(
        [sys.executable, str(_BASH_GUARD)],
        input=payload,
        text=True,
        capture_output=True,
        timeout=10,
    )


@pytest.mark.parametrize("family,cmd", BLOCKED_COMMANDS)
def test_bash_guard_blocks_bios_access(family: str, cmd: str) -> None:
    res = _run_bash_guard(cmd)
    assert res.returncode == 2, f"[{family}] attendu rc=2, obtenu {res.returncode}"
    assert "CLAUDE.md 6.ter" in res.stderr, f"[{family}] consigne owner absente de stderr: {res.stderr!r}"


def test_bash_guard_allows_echo_bios() -> None:
    res = _run_bash_guard("echo bios")
    assert res.returncode == 0, f"faux positif sur 'echo bios': rc={res.returncode}, stderr={res.stderr!r}"


@pytest.mark.parametrize("family,cmd", BLOCKED_COMMANDS)
def test_sandbox_exec_blocks_bios_access(family: str, cmd: str) -> None:
    from app.forge_sandbox_exec import spawn_as_sandbox

    res = spawn_as_sandbox(cmd)
    assert res["ok"] is False, f"[{family}] spawn_as_sandbox aurait du refuser {cmd!r}"
    assert "CLAUDE.md 6.ter" in res["stderr"], f"[{family}] consigne owner absente de stderr: {res['stderr']!r}"


def test_sandbox_exec_check_bios_allows_echo_bios() -> None:
    from app.forge_sandbox_exec import check_bios_access

    assert check_bios_access("echo bios") is None
