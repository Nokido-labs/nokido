"""NR — confinement PowerShellSandbox (Job Object sans enfant, PREFLIGHT sans execution, risk high, audit_log).

Constat du 2026-12-18 (audit externe, constats 1, 2, 26) :
1. `_build_clm_wrapper` n'activait ConstrainedLanguage que dans la session ;
   un processus enfant (`powershell -NoProfile -Command ...`) repartait en
   FullLanguage, et `__PSLockdownPolicy=4` passe dans l'env du processus est
   ignore par PowerShell (lu dans l'env MACHINE).
   Correction Job Object (18/12) : sous Windows, les modes CLM et JEA (et
   risk == "high") lancent `powershell.exe` avec `CREATE_SUSPENDED`,
   l'assignent a un Job Object Windows (`JOB_OBJECT_LIMIT_ACTIVE_PROCESS=1`
   interdisant tout enfant + `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`), puis
   reprennent via `NtResumeProcess` — fail-closed en cas d'echec du job.
2. `run()` en mode `PREFLIGHT` executait le code directement sous
   `-ExecutionPolicy Bypass`, et `risk == "high"` journalisait « CLM force »
   sans forcer le wrapper CLM.
26. `audit_log()` ne neutralisait ni `\\r` ni les caracteres de controle dans
   le code ou les champs journalises (injection de fausses lignes).
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_ps_sandbox as PS  # noqa: E402


def _patch_exec_capture(monkeypatch, captured: dict) -> None:
    """Intercepte l'execution (Popen+Job sous Windows, subprocess.run ailleurs)."""
    if sys.platform == "win32":
        class _FakePopen:
            def __init__(self, cmd, *args, **kwargs):
                captured["cmd"] = list(cmd)
                captured["env"] = kwargs.get("env")
                captured["creationflags"] = kwargs.get("creationflags", 0)
                self._handle = 0x1234
                self.returncode = 0
                self.stdout = None
                self.stderr = None

            def communicate(self, timeout=None):
                return "ok\n", ""

            def kill(self):
                pass

            def wait(self, timeout=None):
                return 0

        monkeypatch.setattr(PS.subprocess, "Popen", _FakePopen)
        monkeypatch.setattr(PS, "_win32_create_job", lambda: 0x5678)

        def _fake_assign(job_h, proc_h):
            captured["job_assigned"] = (job_h == 0x5678 and proc_h == 0x1234)
            return True

        def _fake_resume(proc_h):
            captured["resumed"] = (proc_h == 0x1234)
            return 0

        monkeypatch.setattr(PS, "_win32_assign_job", _fake_assign)
        monkeypatch.setattr(PS, "_win32_resume_process", _fake_resume)
        monkeypatch.setattr(PS, "_win32_close_handle", lambda h: captured.setdefault("closed", []).append(h))
    else:
        def _fake_run(cmd, *args, **kwargs):
            captured["cmd"] = list(cmd)
            captured["env"] = kwargs.get("env")
            return SimpleNamespace(returncode=0, stdout="ok\n", stderr="")

        monkeypatch.setattr(PS.subprocess, "run", _fake_run)


@pytest.mark.parametrize(
    "mode,jea_config",
    [
        ("CLM", None),
        ("JEA", None),
        ("JEA", "LaForge_SysAdmin"),
    ],
)
def test_env_clm_et_jea_contient_pslockdown_sans_muter_parent(
    mode, jea_config, tmp_path, monkeypatch
):
    """(a) L'env passe au sous-processus en CLM/JEA porte __PSLockdownPolicy=4
    sur une copie, sans modifier os.environ du processus parent."""
    monkeypatch.delenv("__PSLockdownPolicy", raising=False)
    monkeypatch.setattr(PS, "RUN_TMP", tmp_path)

    captured = {}
    _patch_exec_capture(monkeypatch, captured)
    env_avant = dict(os.environ)

    res = PS.PowerShellSandbox(mode=mode, timeout=5, jea_config=jea_config).run("Get-Date")

    assert res.ok is True
    assert captured.get("env") is not None
    assert captured["env"] is not os.environ
    assert captured["env"].get("__PSLockdownPolicy") == "4"
    assert "__PSLockdownPolicy" not in os.environ
    assert dict(os.environ) == env_avant
    if sys.platform == "win32":
        assert captured["creationflags"] & PS._CREATE_SUSPENDED == PS._CREATE_SUSPENDED
        assert captured.get("job_assigned") is True
        assert captured.get("resumed") is True
        assert captured.get("closed") == [0x5678]


@pytest.mark.parametrize(
    "code,expected_ok,expect_blocked",
    [
        ("Get-Date", True, False),
        ("Remove-Item C:\\Windows\\Temp\\x", False, True),
        ("Get-ChildItem C:\\Windows\\System32", True, False),
    ],
)
def test_preflight_n_appelle_jamais_subprocess_run(
    code, expected_ok, expect_blocked, tmp_path, monkeypatch
):
    """(b) Mode PREFLIGHT : rend le verdict du controle sans jamais executer
    ni appeler subprocess.run (ok selon le verdict, stdout vide)."""
    monkeypatch.setattr(PS, "RUN_TMP", tmp_path)

    def _interdit(*args, **kwargs):
        raise AssertionError("PREFLIGHT ne doit jamais appeler subprocess.run")

    monkeypatch.setattr(PS.subprocess, "run", _interdit)
    monkeypatch.setattr(PS.subprocess, "Popen", _interdit)

    res = PS.PowerShellSandbox(mode="PREFLIGHT", timeout=5).run(code)

    assert res.ok is expected_ok
    assert res.stdout == ""
    assert res.mode == "PREFLIGHT"
    if expect_blocked:
        assert res.blocked_by
    else:
        assert res.blocked_by is None


@pytest.mark.parametrize(
    "mode,jea_config",
    [
        ("CLM", None),
        ("JEA", "LaForge_SysAdmin"),
    ],
)
def test_risk_high_force_commande_clm(mode, jea_config, tmp_path, monkeypatch):
    """(c) risk == 'high' force reellement la commande CLM et __PSLockdownPolicy=4."""
    monkeypatch.delenv("__PSLockdownPolicy", raising=False)
    monkeypatch.setattr(PS, "RUN_TMP", tmp_path)

    captured = {}
    _patch_exec_capture(monkeypatch, captured)

    res = PS.PowerShellSandbox(mode=mode, timeout=5, jea_config=jea_config).run(
        "Get-ChildItem C:\\Windows\\System32"
    )

    assert res.ok is True
    assert res.mode == "CLM"
    cmd_str = " ".join(captured["cmd"])
    assert "ConstrainedLanguage" in cmd_str
    assert "New-PSSession" not in cmd_str
    assert captured["env"].get("__PSLockdownPolicy") == "4"
    assert "__PSLockdownPolicy" not in os.environ
    if sys.platform == "win32":
        assert captured["creationflags"] & PS._CREATE_SUSPENDED == PS._CREATE_SUSPENDED
        assert captured.get("job_assigned") is True
        assert captured.get("resumed") is True


def test_audit_log_neutralise_crlf_et_controle_en_une_ligne(tmp_path, monkeypatch):
    """(d) audit_log : CR/LF et caracteres de controle dans le code produisent
    une seule ligne de journal sans injection de fausse entree."""
    monkeypatch.setattr(PS, "ROOT", tmp_path)

    sb = PS.PowerShellSandbox(mode="CLM", timeout=5)
    code = "Get-Date\r\n[2026-12-18 00:00:00] FAKE_ENTRY\n\x00\x1b[31mINJECT"
    res = PS.SandboxResult(
        ok=True,
        stdout="",
        stderr="",
        elapsed_ms=1.2,
        blocked_by=None,
        mode="CLM\r\nFAKE_MODE",
    )

    sb.audit_log(code, res)

    log_file = tmp_path / "sandbox" / "ps_audit.log"
    assert log_file.is_file()
    contenu = log_file.read_text(encoding="utf-8")
    lignes = contenu.splitlines()
    assert len(lignes) == 1, f"plusieurs lignes ecrites dans audit_log: {lignes!r}"
    assert "\r" not in contenu
    assert contenu.count("\n") == 1
    assert "\x00" not in lignes[0]
    assert "\x1b" not in lignes[0]


def test_enfant_powershell_herite_clm(tmp_path, monkeypatch):
    """(e) Sous Windows avec powershell.exe present, un script CLM tentant de
    lancer un processus enfant est bloque par le Job Object (ActiveProcessLimit=1) :
    l'enfant ne tourne jamais et une erreur de creation de processus est attendue."""
    if sys.platform != "win32":
        pytest.skip("plateforme non-Windows : test Job Object powershell.exe inapplicable")
    if shutil.which("powershell.exe") is None:
        pytest.skip("powershell.exe absent du PATH")

    monkeypatch.setattr(PS, "RUN_TMP", tmp_path)
    monkeypatch.delenv("__PSLockdownPolicy", raising=False)

    sb = PS.PowerShellSandbox(mode="CLM", timeout=20)
    # Guillemets SIMPLES : sans eux le PARENT developpe la variable avant de lancer l'enfant.
    # Avec JOB_OBJECT_LIMIT_ACTIVE_PROCESS=1, CreateProcess pour l'enfant echoue
    # (ERROR_NOT_ENOUGH_QUOTA) et l'enfant ne s'execute jamais.
    res = sb.run("powershell -NoProfile -Command '$ExecutionContext.SessionState.LanguageMode'")

    assert res.ok is False, (
        f"le lancement d'un processus enfant aurait du echouer sous Job Object: "
        f"stdout={res.stdout!r}, stderr={res.stderr!r}"
    )
    assert "FullLanguage" not in res.stdout
    assert "ConstrainedLanguage" not in res.stdout
    assert res.stderr.strip(), "une erreur de creation de processus est attendue dans stderr"
    assert "__PSLockdownPolicy" not in os.environ


@pytest.mark.parametrize(
    "mode,jea_config,code",
    [
        ("CLM", None, "Get-Date"),
        ("JEA", "LaForge_SysAdmin", "Get-Date"),
        ("JEA", "LaForge_SysAdmin", "Get-ChildItem C:\\Windows\\System32"),
    ],
)
def test_echec_assignation_job_refuse_execution_sans_reprendre(
    mode, jea_config, code, tmp_path, monkeypatch
):
    """(f) Echec d'assignation au Job Object simule : aucune execution
    (NtResumeProcess / communicate jamais appeles), processus tue et blocked_by nomme."""
    monkeypatch.setattr(PS, "RUN_TMP", tmp_path)
    monkeypatch.setattr(PS.sys, "platform", "win32")

    etat = {
        "creationflags": 0,
        "communicate": 0,
        "kill": 0,
        "wait": 0,
        "resume": 0,
        "closed": [],
    }

    class _FakeSuspendedPopen:
        def __init__(self, cmd, *args, **kwargs):
            etat["creationflags"] = kwargs.get("creationflags", 0)
            self._handle = 0xCAFE
            self.returncode = None
            self.stdout = None
            self.stderr = None

        def communicate(self, timeout=None):
            etat["communicate"] += 1
            raise AssertionError("communicate ne doit jamais etre appele si assignation echoue")

        def kill(self):
            etat["kill"] += 1

        def wait(self, timeout=None):
            etat["wait"] += 1
            return 1

    def _resume_interdit(proc_h):
        etat["resume"] += 1
        raise AssertionError("NtResumeProcess ne doit jamais etre appele si assignation echoue")

    monkeypatch.setattr(PS.subprocess, "Popen", _FakeSuspendedPopen)
    monkeypatch.setattr(PS, "_win32_create_job", lambda: 0xBEEF)
    monkeypatch.setattr(PS, "_win32_assign_job", lambda jh, ph: False)
    monkeypatch.setattr(PS, "_win32_resume_process", _resume_interdit)
    monkeypatch.setattr(PS, "_win32_close_handle", lambda h: etat["closed"].append(h))

    res = PS.PowerShellSandbox(mode=mode, timeout=5, jea_config=jea_config).run(code)

    assert res.ok is False
    assert res.stdout == ""
    assert res.blocked_by == "job_object_assign_failed"
    assert etat["creationflags"] & PS._CREATE_SUSPENDED == PS._CREATE_SUSPENDED
    assert etat["resume"] == 0
    assert etat["communicate"] == 0
    assert etat["kill"] == 1
    assert etat["wait"] == 1
    assert etat["closed"] == [0xBEEF]


def test_echec_creation_job_refuse_execution_avant_popen(tmp_path, monkeypatch):
    """(g) Echec de creation du Job Object simule : refus fail-closed avant meme Popen."""
    monkeypatch.setattr(PS, "RUN_TMP", tmp_path)
    monkeypatch.setattr(PS.sys, "platform", "win32")

    popen_calls = {"n": 0}

    def _popen_interdit(*args, **kwargs):
        popen_calls["n"] += 1
        raise AssertionError("Popen ne doit pas etre appele si la creation du Job Object echoue")

    def _create_fail():
        raise PS._JobSandboxError("job_object_create_failed", "CreateJobObjectW err=5")

    monkeypatch.setattr(PS.subprocess, "Popen", _popen_interdit)
    monkeypatch.setattr(PS, "_win32_create_job", _create_fail)

    res = PS.PowerShellSandbox(mode="CLM", timeout=5).run("Get-Date")

    assert res.ok is False
    assert res.stdout == ""
    assert res.blocked_by == "job_object_create_failed"
    assert popen_calls["n"] == 0
