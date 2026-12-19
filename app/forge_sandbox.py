from __future__ import annotations

__FORGE_COLOR__ = "immunitaire/guard : sandbox"  # organe declare le 2026-09-06 (audit de raccordement)
import ast
import asyncio
import ctypes
import logging
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Dict, Tuple

from app.forge_code_ast import analyze_ast

if sys.platform == "win32":
    from ctypes import wintypes

    try:
        from app.forge_ps_sandbox import (
            _CREATE_SUSPENDED,
            _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
            _JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
            _KERNEL32,
            _NO_WINDOW,
            _JobSandboxError,
            _terminate_process_safely,
            _win32_assign_job,
            _win32_close_handle,
            _win32_resume_process,
        )
    except ImportError:
        from forge_ps_sandbox import (  # type: ignore[no-redef]
            _CREATE_SUSPENDED,
            _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
            _JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
            _KERNEL32,
            _NO_WINDOW,
            _JobSandboxError,
            _terminate_process_safely,
            _win32_assign_job,
            _win32_close_handle,
            _win32_resume_process,
        )

    _KERNEL32_TREE = ctypes.WinDLL("kernel32", use_last_error=True)
    _KERNEL32_TREE.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _KERNEL32_TREE.TerminateJobObject.restype = wintypes.BOOL

_READ_CHUNK_BYTES = 4096
_TRUNCATION_MARKER = "\n...[truncated]"

logger = logging.getLogger("forge.sandbox")

@dataclass
class SandboxResult:
    prompt: str
    code: str
    passed: bool
    stdout: str = ""
    stderr: str = ""
    error: str = ""
    ast_ok: bool = True
    duration_s: float = 0.0
    attempts: int = 1

    def summary(self) -> str:
        """Summary."""
        status = "✅ PASS" if self.passed else "❌ FAIL"
        lines = [f"{status} ({self.duration_s:.2f}s, {self.attempts} essai(s))"]
        if self.code:
            lines.append(f"```python\n{self.code[:600]}\n```")
        if self.stdout:
            lines.append(f"**Sortie :**\n```\n{self.stdout[:400]}\n```")
        if self.error:
            lines.append(f"**Erreur :**\n```\n{self.error[:300]}\n```")
        return "\n".join(lines)


#: Variables systeme qu'un interpreteur enfant peut recevoir : LISTE BLANCHE (audit externe 12/12, R2 prouve :
#: `os.environ.copy()` passait au code genere tout l'environnement du hub, jetons et cles compris).
ENV_LISTE_BLANCHE = ("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
                     "LANG", "LC_ALL", "LC_CTYPE", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE")


def env_minimal(base=None) -> dict:
    """Environnement d'un enfant qui execute du code non fiable : seules les variables de la liste blanche passent,
    plus les reglages Python sans effet de bord. Une variable absente d'ici (secret, jeton, chemin prive) ne passe pas."""
    src = os.environ if base is None else base
    haut = {k.upper(): k for k in src}
    env = {haut[k]: src[haut[k]] for k in ENV_LISTE_BLANCHE if k in haut}
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1", "PYTHONIOENCODING": "utf-8"})
    return env


def _truncate_text(text: str, max_chars: int, *, force_marker: bool = False) -> str:
    """Tronque `text` a `max_chars` caracteres avec marqueur explicite si depassement."""
    limit = max(0, int(max_chars))
    if not force_marker and len(text) <= limit:
        return text
    if limit == 0:
        return ""
    if limit <= len(_TRUNCATION_MARKER):
        return text[:limit]
    return text[: limit - len(_TRUNCATION_MARKER)] + _TRUNCATION_MARKER


def _read_stream_bounded(stream: object, max_bytes: int, dest: dict[str, object]) -> None:
    """Lit un flux binaire par morceaux jusqu'a EOF sans tamponner au-dela de `max_bytes`."""
    limit = max(0, int(max_bytes))
    buf = bytearray()
    truncated = False
    try:
        while True:
            chunk = stream.read(_READ_CHUNK_BYTES)  # type: ignore[attr-defined]
            if not chunk:
                break
            if isinstance(chunk, str):
                chunk_bytes = chunk.encode("utf-8", errors="replace")
            else:
                chunk_bytes = bytes(chunk)
            remaining = limit - len(buf)
            if remaining <= 0:
                truncated = True
                continue
            if len(chunk_bytes) > remaining:
                buf.extend(chunk_bytes[:remaining])
                truncated = True
            else:
                buf.extend(chunk_bytes)
    except Exception:
        pass
    finally:
        dest["bytes"] = bytes(buf)
        dest["truncated"] = truncated


def _win32_create_tree_job() -> int:
    """Cree un Job Object Windows avec KILL_ON_JOB_CLOSE (reutilise les primitives Win32 de forge_ps_sandbox)."""
    if sys.platform != "win32":
        raise RuntimeError("Job Object disponible uniquement sous Windows")
    job_handle = _KERNEL32.CreateJobObjectW(None, None)
    if not job_handle:
        err = ctypes.get_last_error()
        raise _JobSandboxError("job_object_create_failed", f"CreateJobObjectW err={err}")

    info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE

    ok = _KERNEL32.SetInformationJobObject(
        job_handle,
        _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
        ctypes.byref(info),
        ctypes.sizeof(info),
    )
    if not ok:
        err = ctypes.get_last_error()
        _win32_close_handle(int(job_handle))
        raise _JobSandboxError("job_object_config_failed", f"SetInformationJobObject err={err}")
    return int(job_handle)


def _kill_windows_tree(job_handle: int, proc: subprocess.Popen[bytes] | None, exit_code: int = 1) -> None:
    """Tue l'arbre complet du Job Object Windows et nettoie le processus racine."""
    if sys.platform != "win32":
        return
    if job_handle:
        try:
            _KERNEL32_TREE.TerminateJobObject(job_handle, exit_code)
        except Exception:
            pass
    if proc is not None:
        _terminate_process_safely(proc)  # type: ignore[arg-type]


def _kill_posix_tree(pgid: int, proc: subprocess.Popen[bytes] | None) -> None:
    """Tue le groupe de processus POSIX complet (enfant + petits-enfants)."""
    if pgid > 0 and hasattr(os, "killpg"):
        try:
            os.killpg(pgid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            pass
    if proc is not None:
        try:
            proc.kill()
        except Exception:
            pass
        try:
            proc.wait(timeout=2)
        except Exception:
            pass


class SafeRunner:
    """
    Exécute du code Python ou des modules WASM dans un environnement isolé.
    """

    def __init__(self, timeout: float = 5.0, max_output: int = 4096) -> None:
        self.timeout = timeout
        self.max_output = max_output

    async def run(self, code: str, mode: str = "python") -> Tuple[bool, str, str]:
        """
        Retourne (success, stdout, stderr).
        Supporte mode='python' (natif) et mode='wasm' (module compilé).
        """
        if mode == "wasm" or code.strip().startswith(b"\x00asm".decode(errors="ignore")):
            return await self._run_wasm(code)
            
        return await self._run_native_python(code)

    async def _run_wasm(self, wasm_content: str) -> Tuple[bool, str, str]:
        """Délègue l'exécution du module WASM au pont de Claude."""
        try:
            from app.forge_wasm_cervelet import run_wasm
            # On suppose que run_wasm gère le submit_wasm asynchrone
            res = await run_wasm(wasm_content)
            out = _truncate_text(str(res.get("stdout", "") or ""), self.max_output)
            err = _truncate_text(str(res.get("stderr", "") or ""), self.max_output)
            return res.get("ok", False), out, err
        except ImportError:
            return False, "", "WASM Subsystem (forge_wasm_cervelet) indisponible"
        except Exception as e:
            return False, "", f"WASM Execution Error: {e}"

    async def _run_native_python(self, code: str) -> Tuple[bool, str, str]:
        """Exécution standard en subprocess."""
        logger.debug(f"[CodeSandbox.run] native code={str(code)[:60]!r}")
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, prefix="sandbox_",
            dir=tempfile.gettempdir(), encoding="utf-8"
        ) as f:
            f.write(code)
            tmpfile = f.name

        try:
            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, self._run_sync, tmpfile)
        finally:
            try:
                os.unlink(tmpfile)
            except OSError:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_sandbox.py', 91, exc_info=True)

    def _run_sync(self, filepath: str) -> Tuple[bool, str, str]:
        cmd = [sys.executable, filepath]
        env = env_minimal()
        max_chars = max(0, int(self.max_output))
        max_raw_bytes = max_chars * 4
        proc: subprocess.Popen[bytes] | None = None
        job_handle = 0
        pgid = 0
        t_out: threading.Thread | None = None
        t_err: threading.Thread | None = None
        out_res: dict[str, object] = {"bytes": b"", "truncated": False}
        err_res: dict[str, object] = {"bytes": b"", "truncated": False}

        try:
            if sys.platform == "win32":
                job_handle = _win32_create_tree_job()
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    stdin=subprocess.DEVNULL,
                    env=env,
                    cwd=tempfile.gettempdir(),
                    creationflags=_NO_WINDOW | _CREATE_SUSPENDED,
                )
                proc_handle = getattr(proc, "_handle", None)
                if not proc_handle:
                    _terminate_process_safely(proc)  # type: ignore[arg-type]
                    raise _JobSandboxError(
                        "job_object_assign_failed",
                        "handle processus Popen indisponible",
                    )
                if not _win32_assign_job(job_handle, int(proc_handle)):
                    err = ctypes.get_last_error()
                    _terminate_process_safely(proc)  # type: ignore[arg-type]
                    raise _JobSandboxError(
                        "job_object_assign_failed",
                        f"AssignProcessToJobObject echoue (err={err})",
                    )
                ntstatus = _win32_resume_process(int(proc_handle))
                if ntstatus < 0:
                    _terminate_process_safely(proc)  # type: ignore[arg-type]
                    raise _JobSandboxError(
                        "job_object_resume_failed",
                        f"NtResumeProcess echoue (ntstatus={ntstatus:#x})",
                    )
            else:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    stdin=subprocess.DEVNULL,
                    env=env,
                    cwd=tempfile.gettempdir(),
                    start_new_session=True,
                )
                pgid = proc.pid

            if proc.stdout is not None:
                t_out = threading.Thread(
                    target=_read_stream_bounded,
                    args=(proc.stdout, max_raw_bytes, out_res),
                    daemon=True,
                )
                t_out.start()
            if proc.stderr is not None:
                t_err = threading.Thread(
                    target=_read_stream_bounded,
                    args=(proc.stderr, max_raw_bytes, err_res),
                    daemon=True,
                )
                t_err.start()

            try:
                returncode = proc.wait(timeout=self.timeout)
            except subprocess.TimeoutExpired:
                if sys.platform == "win32":
                    _kill_windows_tree(job_handle, proc, exit_code=1)
                    _win32_close_handle(job_handle)
                    job_handle = 0
                else:
                    _kill_posix_tree(pgid, proc)
                if t_out is not None:
                    t_out.join(timeout=1.0)
                if t_err is not None:
                    t_err.join(timeout=1.0)
                return False, "", f"Timeout ({self.timeout}s) dépassé"

            # Nettoyer d'eventuels petits-enfants orphelins qui tiendraient encore les pipes
            if sys.platform == "win32":
                _kill_windows_tree(job_handle, None, exit_code=0)
            else:
                _kill_posix_tree(pgid, None)

            if t_out is not None:
                t_out.join(timeout=2.0)
            if t_err is not None:
                t_err.join(timeout=2.0)

            out_raw = out_res["bytes"]
            err_raw = err_res["bytes"]
            out_text = (
                (out_raw if isinstance(out_raw, bytes) else b"")
                .decode("utf-8", errors="replace")
                .replace("\r\n", "\n")
                .replace("\r", "\n")
            )
            err_text = (
                (err_raw if isinstance(err_raw, bytes) else b"")
                .decode("utf-8", errors="replace")
                .replace("\r\n", "\n")
                .replace("\r", "\n")
            )
            stdout = _truncate_text(out_text, max_chars, force_marker=bool(out_res["truncated"]))
            stderr = _truncate_text(err_text, max_chars, force_marker=bool(err_res["truncated"]))
            return returncode == 0, stdout, stderr
        except Exception as e:
            return False, "", str(e)
        finally:
            if sys.platform == "win32":
                alive_proc = proc if (proc is not None and proc.poll() is None) else None
                if job_handle:
                    _kill_windows_tree(job_handle, alive_proc, exit_code=1)
                    _win32_close_handle(job_handle)
                elif alive_proc is not None:
                    _terminate_process_safely(alive_proc)  # type: ignore[arg-type]
            else:
                if proc is not None and proc.poll() is None:
                    _kill_posix_tree(pgid, proc)
            for stream in (
                getattr(proc, "stdout", None) if proc is not None else None,
                getattr(proc, "stderr", None) if proc is not None else None,
            ):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass


class AgentHistory:
    """
    Historique des exécutions par catégorie de tâche.
    Calcule un score prédictif : taux de succès pondéré par la durée.
    """

    def __init__(self, maxlen: int = 50) -> None:
        self._history: Dict[str, deque] = defaultdict(lambda: deque(maxlen=maxlen))

    def record(self, category: str, duration: float, success: bool) -> None:
        self._history[category].append({
            "duration": duration, "success": 1.0 if success else 0.0, "ts": time.monotonic()
        })

    def predicted_score(self, category: str, base_score: float = 0.5) -> float:
        history = list(self._history.get(category, []))
        if not history:
            return base_score
        avg_success = sum(h["success"] for h in history) / len(history)
        avg_duration = sum(h["duration"] for h in history) / len(history)
        score = (base_score + avg_success) / (1 + avg_duration / 10)
        return max(0.0, min(1.0, score))


class OllamaCodeGen:
    """Génère du code Python via Ollama local."""
    SYSTEM_PROMPT = (
        "Tu es un expert Python DevOps. Génère UNIQUEMENT du code Python valide, "
        "sans explication, sans balises markdown."
    )
    def __init__(self, ollama_url: str = "http://localhost:11434/api/chat", model: str = "llama3"):
        self.ollama_url = ollama_url
        self.model = model

    async def generate(self, prompt: str, rag_context: str = "") -> str:
        # Implémentation via facade LLM ou bridge (simplified for stub)
        from app.api_facade import get_async_facade
        f = get_async_facade()
        ctx = rag_context if rag_context else self.SYSTEM_PROMPT
        # Cleanup markdown if returned
        res = await f.ask_llm_async(prompt, backend="ollama", context=ctx)
        return self._clean(res)
        
    async def fix(self, code: str, error: str) -> str:
        # Same here
        prompt = f"Fix this python code:\n{code}\nError: {error}"
        from app.api_facade import get_async_facade
        res = await get_async_facade().ask_llm_async(prompt, backend="ollama", context=self.SYSTEM_PROMPT)
        return self._clean(res)
        
    def _clean(self, text: str) -> str:
        text = text.replace("```python", "").replace("```", "")
        return text.strip()


class CodeSandbox:
    """
    Orchestre : génération → analyse → test → correction auto.
    """
    def __init__(self, codegen: OllamaCodeGen, runner: SafeRunner, rag_engine: object = None, max_retries: int = 2):
        self.codegen = codegen
        self.runner = runner
        self.rag_engine = rag_engine
        self.max_retries = max_retries
        self.history = AgentHistory()

    async def generate_and_test(self, prompt: str, category: str = "python") -> SandboxResult:
        t0 = time.monotonic()
        rag_ctx = ""
        if self.rag_engine:
            try:
                # Use facade instead of raw engine if needed
                from app.api_facade import get_async_facade
                docs = await get_async_facade().rag_query_async(prompt, k=3)
                if docs:
                    rag_ctx = "\n".join(d.get("text", "")[:200] for d in docs[:3])       
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_sandbox.py', 187, exc_info=True)

        code = await self.codegen.generate(prompt, rag_context=rag_ctx)
        attempts = 1
        last_error = ""

        for attempt in range(self.max_retries + 1):
            if not code:
                return SandboxResult(prompt=prompt, code="", passed=False, error="Aucun code généré par le LLM", duration_s=time.monotonic() - t0, attempts=attempt + 1)

            # 1. Analyse AST
            ast_ok, ast_err = analyze_ast(code)
            if not ast_ok:
                if attempt < self.max_retries:
                    code = await self.codegen.fix(code, ast_err)
                    attempts += 1
                    continue
                return SandboxResult(prompt=prompt, code=code, passed=False, ast_ok=False, error=ast_err, duration_s=time.monotonic() - t0, attempts=attempts)

            # 2. Exécution sandbox
            success, stdout, stderr = await self.runner.run(code)
            last_error = stderr or ""
            attempts = attempt + 1

            if success:
                elapsed = time.monotonic() - t0
                self.history.record(category, elapsed, success=True)
                return SandboxResult(prompt=prompt, code=code, passed=True, stdout=stdout, stderr=stderr, duration_s=elapsed, attempts=attempts)
            
            if attempt < self.max_retries:
                code = await self.codegen.fix(code, stderr)

        elapsed = time.monotonic() - t0
        self.history.record(category, elapsed, success=False)
        return SandboxResult(prompt=prompt, code=code, passed=False, stderr=last_error, error="Echec après retries", duration_s=elapsed, attempts=attempts)
