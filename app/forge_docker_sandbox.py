"""
forge_docker_sandbox.py — spawn de containers ephemeres ULTRA-restreints.

Phase 28 (2026-05-25). Inspire NANO Corp ingenierie + design user :
isolation matérielle Docker via HostConfig FIGÉ côté serveur (pas négocié
par l'agent). L'agent choisit SEULEMENT runtime + code + timeout.
Tout le reste (network, mounts, memory, CPU, rootfs) est verrouille.

CONTRAT MCP : spawn_sandbox_container(language_runtime, code_to_execute,
timeout_s) -> {success, exit_code, stdout, stderr, duration_s, container_id}

Sécurités matérielles INJECTÉES (non-négociables) :
  - network_mode='none'          : zéro internet, zéro LAN
  - read_only=True               : rootfs read-only (FS isolation)
  - tmpfs={'/tmp': '...'}        : tmpfs ephemere si écriture nécessaire
  - mem_limit='256m'             : RAM cap 256 MB (anti-OOM)
  - cpu_quota=100000             : 1 cœur CPU max (anti-spin)
  - pids_limit=128               : 128 process max (anti-fork-bomb)
  - cap_drop=['ALL']             : aucune capability Linux (anti-priv-esc)
  - security_opt=['no-new-privileges']  : pas d'élévation
  - auto_remove=False + remove(force=True) apres lecture des logs : nettoyage explicite (Phase 28, 2026-05-25)
  - timeout enforced via container.wait(timeout=N) + container.kill()

WHITELIST images : seulement runtimes legit (pas d'arbitrary image qui
pourrait contenir backdoors).

Code de l'agent monte READ-ONLY depuis tmp/lats_sandboxes/<uuid>/.
Container ne peut PAS modifier le code source apres injection.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

logger = logging.getLogger("forge_docker_sandbox")

ROOT = Path(__file__).resolve().parent.parent
SANDBOX_ROOT = ROOT / "sandbox" / "lats_sandboxes"

# Whitelist runtimes. CHAQUE image doit etre verifie + pinned (no :latest).
# `digest` : empreinte `sha256:<64 hex>` quand elle est connue/verifiee ; a None,
# tout pull automatique du tag mutable est REFUSE (fail-closed).
ALLOWED_RUNTIMES: dict[str, dict[str, Any]] = {
    "python:3.11-alpine": {
        "ext": "py",
        "cmd": ["python", "/app/script.py"],
        "digest": None,
    },
    "python:3.12-alpine": {
        "ext": "py",
        "cmd": ["python", "/app/script.py"],
        "digest": None,
    },
    "node:20-alpine": {
        "ext": "js",
        "cmd": ["node", "/app/script.js"],
        "digest": None,
    },
    "denoland/deno:alpine": {
        "ext": "ts",
        "cmd": ["deno", "run", "--allow-read=/app", "/app/script.ts"],
        "digest": None,
    },
    "alpine:3.19": {
        "ext": "sh",
        "cmd": ["sh", "/app/script.sh"],
        "digest": None,
    },
}

# Limites matérielles non-négociables.
_HOST_CONFIG_LOCKED = {
    "network_mode": "none",
    "read_only": True,
    "tmpfs": {"/tmp": "rw,size=64m,noexec,nosuid,nodev"},
    "mem_limit": "256m",
    "memswap_limit": "256m",  # no swap
    "cpu_period": 100000,
    "cpu_quota": 100000,  # 1 core max
    "pids_limit": 128,
    "cap_drop": ["ALL"],
    "security_opt": ["no-new-privileges"],
    # auto_remove desactive (Phase 28 fix 2026-05-25) : detruisait le container
    # AVANT que les logs soient recuperes -> 409 Conflict "container dead".
    # Remove manuel via container.remove(force=True) dans le finally apres logs.
    "auto_remove": False,
}

DEFAULT_TIMEOUT_S = 10
MAX_TIMEOUT_S = 60
MAX_CODE_BYTES = 256 * 1024  # 256 KB max code
MAX_LOG_BYTES = 64 * 1024  # 64 KB max stdout / stderr par flux
_TRUNCATION_MARKER = "\n...[truncated]"
DEFAULT_MAX_CONTAINERS = 4
ENV_MAX_CONTAINERS = "NOKIDO_DOCKER_MAX_CONTAINERS"
_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")

_CONCURRENCY_LOCK = threading.Lock()
_ACTIVE_CONTAINERS = 0


class SandboxError(RuntimeError):
    pass


def _max_concurrent_containers() -> int:
    """Retourne le plafond de conteneurs concurrents (defaut prudent, reglable par env)."""
    raw = os.environ.get(ENV_MAX_CONTAINERS, "").strip()
    if not raw:
        return DEFAULT_MAX_CONTAINERS
    try:
        val = int(raw)
    except ValueError:
        logger.warning(
            "invalid %s=%r, fallback to default %d",
            ENV_MAX_CONTAINERS,
            raw,
            DEFAULT_MAX_CONTAINERS,
        )
        return DEFAULT_MAX_CONTAINERS
    return max(0, val)


def active_containers_count() -> int:
    """Nombre de conteneurs sandbox actuellement en cours d'execution."""
    with _CONCURRENCY_LOCK:
        return _ACTIVE_CONTAINERS


def _resolve_image_ref(language_runtime: str, rt_spec: dict[str, Any]) -> tuple[str, bool]:
    """Resout la reference image : epinglee par @sha256:... si connue, sinon tag non epingle."""
    digest = rt_spec.get("digest")
    if digest is not None:
        if not isinstance(digest, str) or not _DIGEST_RE.fullmatch(digest.strip().lower()):
            raise SandboxError(f"invalid digest for runtime '{language_runtime}'")
        norm_digest = digest.strip().lower()
        base = language_runtime.split("@", 1)[0]
        return f"{base}@{norm_digest}", True
    if "@" in language_runtime:
        _, inline_digest = language_runtime.split("@", 1)
        if _DIGEST_RE.fullmatch(inline_digest.strip().lower()):
            return language_runtime, True
        raise SandboxError(f"invalid inline digest for runtime '{language_runtime}'")
    return language_runtime, False


def _format_truncated_bytes(buf: bytes, truncated: bool, max_bytes: int) -> str:
    if not truncated:
        return buf.decode("utf-8", errors="replace")
    limit = max(0, int(max_bytes))
    if limit == 0:
        return ""
    marker_bytes = _TRUNCATION_MARKER.encode("utf-8")
    if limit < len(marker_bytes):
        return _TRUNCATION_MARKER[:limit]
    head_budget = limit - len(marker_bytes)
    head = buf[:head_budget].decode("utf-8", errors="replace")
    while head and len(head.encode("utf-8")) > head_budget:
        head = head[:-1]
    return head + _TRUNCATION_MARKER


def _read_container_log_bounded(
    container: Any,
    *,
    stdout: bool,
    stderr: bool,
    max_bytes: int = MAX_LOG_BYTES,
) -> tuple[str, bool]:
    """Lit les logs d'un conteneur en flux borne pour eviter l'OOM du hub."""
    limit = max(0, int(max_bytes))
    raw = container.logs(stdout=stdout, stderr=stderr, timestamps=False, stream=True)
    if isinstance(raw, (bytes, bytearray, memoryview)):
        raw_b = bytes(raw)
        truncated = len(raw_b) > limit
        return _format_truncated_bytes(raw_b[:limit], truncated, limit), truncated
    if isinstance(raw, str):
        raw_b = raw.encode("utf-8", errors="replace")
        truncated = len(raw_b) > limit
        return _format_truncated_bytes(raw_b[:limit], truncated, limit), truncated

    buf = bytearray()
    truncated = False
    try:
        for chunk in raw:
            if not chunk:
                continue
            if isinstance(chunk, str):
                chunk_bytes = chunk.encode("utf-8", errors="replace")
            elif isinstance(chunk, (bytes, bytearray, memoryview)):
                chunk_bytes = bytes(chunk)
            else:
                chunk_bytes = str(chunk).encode("utf-8", errors="replace")
            remaining = limit - len(buf)
            if remaining <= 0:
                truncated = True
                break
            if len(chunk_bytes) > remaining:
                buf.extend(chunk_bytes[:remaining])
                truncated = True
                break
            buf.extend(chunk_bytes)
    finally:
        close_fn = getattr(raw, "close", None)
        if callable(close_fn):
            try:
                close_fn()
            except Exception:
                pass
    return _format_truncated_bytes(bytes(buf), truncated, limit), truncated


def _validate_inputs(language_runtime: str, code: str, timeout_s: int) -> int:
    if language_runtime not in ALLOWED_RUNTIMES:
        raise SandboxError(f"runtime '{language_runtime}' not allowed. Available: {list(ALLOWED_RUNTIMES.keys())}")
    if not isinstance(code, str) or not code:
        raise SandboxError("code_to_execute must be non-empty string")
    if len(code.encode("utf-8")) > MAX_CODE_BYTES:
        raise SandboxError(f"code exceeds {MAX_CODE_BYTES} bytes")
    t = int(timeout_s) if timeout_s else DEFAULT_TIMEOUT_S
    if t < 1 or t > MAX_TIMEOUT_S:
        raise SandboxError(f"timeout_s must be in [1, {MAX_TIMEOUT_S}]")
    return t


def _prepare_workspace(code: str, ext: str) -> tuple[Path, str]:
    SANDBOX_ROOT.mkdir(parents=True, exist_ok=True)
    if SANDBOX_ROOT.is_symlink():
        raise SandboxError("SANDBOX_ROOT is symlink — refuse")
    work_id = uuid.uuid4().hex[:12]
    work_dir = SANDBOX_ROOT / work_id
    if work_dir.exists():
        raise SandboxError(f"work_dir collision {work_dir}")
    work_dir.mkdir(mode=0o700)
    script_path = work_dir / f"script.{ext}"
    script_path.write_text(code, encoding="utf-8")
    return work_dir, work_id


def _cleanup_workspace(work_dir: Path) -> None:
    import shutil

    try:
        shutil.rmtree(work_dir, ignore_errors=True)
    except Exception as exc:
        logger.warning("cleanup workspace failed %s: %s", work_dir, exc)


def spawn_sandbox(language_runtime: str, code_to_execute: str, timeout_s: int = DEFAULT_TIMEOUT_S) -> dict[str, Any]:
    """Spawn container ephemere ultra-restreint. Returns structured result."""
    global _ACTIVE_CONTAINERS
    timeout = _validate_inputs(language_runtime, code_to_execute, timeout_s)
    rt_spec = ALLOWED_RUNTIMES[language_runtime]
    image_ref, is_pinned = _resolve_image_ref(language_runtime, rt_spec)

    try:
        import docker
        from docker.errors import APIError, ImageNotFound, ContainerError
    except ImportError as exc:
        return {
            "success": False,
            "error": f"docker-py SDK missing: {exc}",
            "hint": "pip install docker",
        }

    limit = _max_concurrent_containers()
    with _CONCURRENCY_LOCK:
        if _ACTIVE_CONTAINERS >= limit:
            logger.warning(
                "sandbox concurrency limit reached (%d/%d) for runtime=%s",
                _ACTIVE_CONTAINERS,
                limit,
                language_runtime,
            )
            return {
                "success": False,
                "error": f"sandbox concurrency limit reached ({_ACTIVE_CONTAINERS}/{limit})",
                "concurrency_limited": True,
                "runtime": language_runtime,
            }
        _ACTIVE_CONTAINERS += 1

    work_dir: Path | None = None
    t0 = time.monotonic()
    container: Any = None
    container_id: str | None = None
    removed = False
    try:
        work_dir, _ = _prepare_workspace(code_to_execute, rt_spec["ext"])
        client = docker.from_env(timeout=15)
        try:
            client.images.get(image_ref)
        except ImageNotFound:
            if not is_pinned:
                logger.warning(
                    "refusing auto-pull for unpinned mutable tag %s (no sha256 digest)",
                    language_runtime,
                )
                return {
                    "success": False,
                    "error": (
                        f"refusing auto-pull for unpinned mutable tag '{language_runtime}': "
                        "no @sha256 digest configured; pin digest or pull image manually"
                    ),
                    "runtime": language_runtime,
                    "image_pinned": False,
                    "pull_refused": True,
                    "duration_s": round(time.monotonic() - t0, 2),
                    "container_id": None,
                }
            logger.info("pulling pinned image %s", image_ref)
            client.images.pull(image_ref)

        if not is_pinned:
            logger.warning("running locally cached unpinned tag %s (no sha256 digest)", language_runtime)

        host_config = dict(_HOST_CONFIG_LOCKED)
        # Mount workspace READ-ONLY
        host_config["volumes"] = {str(work_dir): {"bind": "/app", "mode": "ro"}}

        container = client.containers.run(
            image=image_ref,
            command=rt_spec["cmd"],
            detach=True,
            **host_config,
        )
        container_id = container.short_id
        logger.info("sandbox spawn container=%s runtime=%s timeout=%ds", container_id, image_ref, timeout)

        # Wait avec timeout
        try:
            result = container.wait(timeout=timeout)
            exit_code = int(result.get("StatusCode", -1))
            timed_out = False
        except Exception:  # ReadTimeout etc
            try:
                container.kill()
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_docker_sandbox.py', 181, exc_info=True)
            exit_code = 124  # timeout exit code conventionnel
            timed_out = True

        # Recupere logs en flux borne AVANT remove (auto_remove=False Phase 28 fix)
        stdout_truncated = False
        stderr_truncated = False
        try:
            stdout, stdout_truncated = _read_container_log_bounded(
                container, stdout=True, stderr=False, max_bytes=MAX_LOG_BYTES
            )
            stderr, stderr_truncated = _read_container_log_bounded(
                container, stdout=False, stderr=True, max_bytes=MAX_LOG_BYTES
            )
        except Exception as exc:
            stdout = ""
            stderr = f"log fetch err: {exc}"
        # Cleanup container manuel (auto_remove desactive)
        try:
            container.remove(force=True)
            removed = True
        except Exception as exc:
            logger.warning("container remove failed %s: %s", container_id, exc)

        return {
            "success": exit_code == 0 and not timed_out,
            "exit_code": exit_code,
            "timed_out": timed_out,
            "duration_s": round(time.monotonic() - t0, 2),
            "container_id": container_id,
            "runtime": language_runtime,
            "image_ref": image_ref,
            "image_pinned": is_pinned,
            "stdout": stdout,
            "stderr": stderr,
            "stdout_truncated": stdout_truncated,
            "stderr_truncated": stderr_truncated,
        }
    except (APIError, ContainerError) as exc:
        return {
            "success": False,
            "error": f"docker API: {exc}",
            "duration_s": round(time.monotonic() - t0, 2),
            "container_id": container_id,
        }
    except Exception as exc:
        return {
            "success": False,
            "error": f"{type(exc).__name__}: {exc}",
            "duration_s": round(time.monotonic() - t0, 2),
            "container_id": container_id,
        }
    finally:
        if container is not None and not removed:
            try:
                container.remove(force=True)
            except Exception as exc:
                logger.warning("container remove failed %s: %s", container_id, exc)
        with _CONCURRENCY_LOCK:
            _ACTIVE_CONTAINERS = max(0, _ACTIVE_CONTAINERS - 1)
        if work_dir is not None:
            _cleanup_workspace(work_dir)


def list_allowed_runtimes() -> list[str]:
    return sorted(ALLOWED_RUNTIMES.keys())


if __name__ == "__main__":
    # smoke (requires Docker daemon up)
    import sys as _sys

    code = "print('hello from sandbox'); import sys; sys.exit(0)"
    res = spawn_sandbox("python:3.11-alpine", code, timeout_s=10)
    print(json.dumps(res, indent=2))
    _sys.exit(0 if res.get("success") else 1)
