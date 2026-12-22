"""Tests de non-regression (lot A ressources bacs a sable, audit 18/12)."""

from __future__ import annotations

import ctypes
import io
import os
import sys
import threading
import time
import types
from pathlib import Path

import pytest

from app import forge_docker_sandbox as ds
from app import forge_sandbox as fs
from app.forge_sandbox import SafeRunner, _read_stream_bounded


def _fake_docker_modules(monkeypatch: pytest.MonkeyPatch, client: object) -> None:
    class _Erreur(Exception):
        pass

    erreurs = types.SimpleNamespace(
        APIError=_Erreur,
        ImageNotFound=type("ImageNotFound", (_Erreur,), {}),
        ContainerError=_Erreur,
    )
    monkeypatch.setitem(
        sys.modules,
        "docker",
        types.SimpleNamespace(from_env=lambda timeout=15: client, errors=erreurs),
    )
    monkeypatch.setitem(sys.modules, "docker.errors", erreurs)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        process_query_limited = 0x1000
        still_active = 259
        handle = kernel32.OpenProcess(process_query_limited, False, pid)
        if not handle:
            return False
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == still_active
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


# ---------------------------------------------------------------------------
# Constat 1 : forge_docker_sandbox — lecture en flux borne des logs conteneur
# ---------------------------------------------------------------------------


def test_c1_positif_flux_logs_dans_plafond(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Usage normal : flux stdout/stderr sous le plafond lus sans troncature et fermes."""
    streams_closed: list[str] = []

    class _Stream:
        def __init__(self, label: str, chunks: list[bytes]) -> None:
            self._label = label
            self._chunks = chunks

        def __iter__(self):
            return iter(self._chunks)

        def close(self) -> None:
            streams_closed.append(self._label)

    class _Conteneur:
        short_id = "c1pos"

        def wait(self, timeout: int):
            return {"StatusCode": 0}

        def logs(self, *, stdout: bool, stderr: bool, timestamps: bool = False, stream: bool = False):
            assert stream is True
            if stdout:
                return _Stream("stdout", [b"ligne 1\n", b"ligne 2\n"])
            return _Stream("stderr", [b""])

        def remove(self, force: bool = False) -> None:
            pass

    client = types.SimpleNamespace(
        images=types.SimpleNamespace(get=lambda name: None, pull=lambda name: None),
        containers=types.SimpleNamespace(run=lambda **kw: _Conteneur()),
    )
    _fake_docker_modules(monkeypatch, client)
    monkeypatch.setattr(ds, "_prepare_workspace", lambda code, ext: (tmp_path, "w1"))
    monkeypatch.setattr(ds, "_cleanup_workspace", lambda d: None)

    res = ds.spawn_sandbox("python:3.11-alpine", "print('ok')", 5)
    assert res["success"] is True
    assert res["stdout"] == "ligne 1\nligne 2\n"
    assert res["stderr"] == ""
    assert res["stdout_truncated"] is False
    assert res["stderr_truncated"] is False
    assert streams_closed == ["stdout", "stderr"]


def test_c1_negatif_flux_logs_borne_coupe_avant_oom(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Attaque OOM : un flux geant est coupe des le plafond d'octets sans tout charger en RAM."""
    monkeypatch.setattr(ds, "MAX_LOG_BYTES", 1024)
    closed_flags: dict[str, bool] = {"stdout": False, "stderr": False}

    class _InfiniteStream:
        def __init__(self, label: str, fill: bytes) -> None:
            self._label = label
            self._fill = fill
            self._reads = 0

        def __iter__(self):
            return self

        def __next__(self) -> bytes:
            self._reads += 1
            if self._reads > 8:
                raise AssertionError(f"flux {self._label} lu sans borne ({self._reads} morceaux)")
            return self._fill * 256

        def close(self) -> None:
            closed_flags[self._label] = True

    class _Conteneur:
        short_id = "c1neg"

        def wait(self, timeout: int):
            return {"StatusCode": 0}

        def logs(self, *, stdout: bool, stderr: bool, timestamps: bool = False, stream: bool = False):
            assert stream is True
            if stdout:
                return _InfiniteStream("stdout", b"A")
            return _InfiniteStream("stderr", b"E")

        def remove(self, force: bool = False) -> None:
            pass

    client = types.SimpleNamespace(
        images=types.SimpleNamespace(get=lambda name: None, pull=lambda name: None),
        containers=types.SimpleNamespace(run=lambda **kw: _Conteneur()),
    )
    _fake_docker_modules(monkeypatch, client)
    monkeypatch.setattr(ds, "_prepare_workspace", lambda code, ext: (tmp_path, "w1"))
    monkeypatch.setattr(ds, "_cleanup_workspace", lambda d: None)

    res = ds.spawn_sandbox("python:3.11-alpine", "while True: print('A')", 5)
    assert res["success"] is True
    assert res["stdout_truncated"] is True
    assert res["stderr_truncated"] is True
    assert "[truncated]" in res["stdout"]
    assert "[truncated]" in res["stderr"]
    assert len(res["stdout"].encode("utf-8")) <= 1024
    assert len(res["stderr"].encode("utf-8")) <= 1024
    assert closed_flags == {"stdout": True, "stderr": True}


def test_c1_positif_limite_exacte_sans_troncature(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Flux egal exactement a MAX_LOG_BYTES : aucune troncature ni marqueur."""
    monkeypatch.setattr(ds, "MAX_LOG_BYTES", 64)
    exact = b"X" * 64

    class _Stream:
        def __init__(self, data: bytes) -> None:
            self._data = data

        def __iter__(self):
            yield self._data
            yield b""

        def close(self) -> None:
            pass

    class _Conteneur:
        short_id = "c1exact"

        def wait(self, timeout: int):
            return {"StatusCode": 0}

        def logs(self, *, stdout: bool, stderr: bool, timestamps: bool = False, stream: bool = False):
            assert stream is True
            return _Stream(exact if stdout else b"")

        def remove(self, force: bool = False) -> None:
            pass

    client = types.SimpleNamespace(
        images=types.SimpleNamespace(get=lambda name: None, pull=lambda name: None),
        containers=types.SimpleNamespace(run=lambda **kw: _Conteneur()),
    )
    _fake_docker_modules(monkeypatch, client)
    monkeypatch.setattr(ds, "_prepare_workspace", lambda code, ext: (tmp_path, "w1"))
    monkeypatch.setattr(ds, "_cleanup_workspace", lambda d: None)

    res = ds.spawn_sandbox("python:3.11-alpine", "print('exact')", 5)
    assert res["success"] is True
    assert res["stdout"] == "X" * 64
    assert res["stdout_truncated"] is False
    assert "[truncated]" not in res["stdout"]


def test_c1_negatif_multibyte_utf8_respecte_plafond_octets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Troncature sur UTF-8 multi-octets : plafond d'octets strictement respecte avec marqueur."""
    monkeypatch.setattr(ds, "MAX_LOG_BYTES", 20)
    payload = ("é" * 30).encode("utf-8")

    class _Conteneur:
        short_id = "c1utf8"

        def wait(self, timeout: int):
            return {"StatusCode": 0}

        def logs(self, *, stdout: bool, stderr: bool, timestamps: bool = False, stream: bool = False):
            assert stream is True
            if stdout:
                return iter([payload])
            return iter([b""])

        def remove(self, force: bool = False) -> None:
            pass

    client = types.SimpleNamespace(
        images=types.SimpleNamespace(get=lambda name: None, pull=lambda name: None),
        containers=types.SimpleNamespace(run=lambda **kw: _Conteneur()),
    )
    _fake_docker_modules(monkeypatch, client)
    monkeypatch.setattr(ds, "_prepare_workspace", lambda code, ext: (tmp_path, "w1"))
    monkeypatch.setattr(ds, "_cleanup_workspace", lambda d: None)

    res = ds.spawn_sandbox("python:3.11-alpine", "print('é')", 5)
    assert res["success"] is True
    assert res["stdout_truncated"] is True
    assert "[truncated]" in res["stdout"]
    assert len(res["stdout"].encode("utf-8")) <= 20


# ---------------------------------------------------------------------------
# Constat 2 : forge_docker_sandbox — plafond de conteneurs concurrents
# ---------------------------------------------------------------------------


def test_c2_positif_concurrence_dans_plafond_et_liberation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Usage normal : N <= plafond conteneurs concurrents aboutissent et liberent le compteur."""
    monkeypatch.setenv(ds.ENV_MAX_CONTAINERS, "2")
    barrier = threading.Barrier(2, timeout=5)

    class _Conteneur:
        short_id = "c2pos"

        def wait(self, timeout: int):
            return {"StatusCode": 0}

        def logs(self, **kw):
            return b"ok"

        def remove(self, force: bool = False) -> None:
            pass

    def _run_container(**kw):
        barrier.wait()
        return _Conteneur()

    client = types.SimpleNamespace(
        images=types.SimpleNamespace(get=lambda name: None, pull=lambda name: None),
        containers=types.SimpleNamespace(run=_run_container),
    )
    _fake_docker_modules(monkeypatch, client)
    monkeypatch.setattr(ds, "_prepare_workspace", lambda code, ext: (tmp_path, "w1"))
    monkeypatch.setattr(ds, "_cleanup_workspace", lambda d: None)

    results: list[dict] = []
    threads = [
        threading.Thread(target=lambda: results.append(ds.spawn_sandbox("python:3.11-alpine", "print(1)", 5)))
        for _ in range(2)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)

    assert len(results) == 2
    assert all(r["success"] is True for r in results)
    assert ds.active_containers_count() == 0


def test_c2_negatif_depassement_plafond_refuse_explicitement(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Saturation : au-dela du plafond configurable, spawn_sandbox refuse explicitement."""
    monkeypatch.setenv(ds.ENV_MAX_CONTAINERS, "1")
    entered = threading.Event()
    release = threading.Event()
    run_calls: list[int] = []

    class _Conteneur:
        short_id = "c2neg"

        def wait(self, timeout: int):
            return {"StatusCode": 0}

        def logs(self, **kw):
            return b"ok"

        def remove(self, force: bool = False) -> None:
            pass

    def _blocking_run(**kw):
        run_calls.append(1)
        entered.set()
        release.wait(timeout=5)
        return _Conteneur()

    client = types.SimpleNamespace(
        images=types.SimpleNamespace(get=lambda name: None, pull=lambda name: None),
        containers=types.SimpleNamespace(run=_blocking_run),
    )
    _fake_docker_modules(monkeypatch, client)
    monkeypatch.setattr(ds, "_prepare_workspace", lambda code, ext: (tmp_path, "w1"))
    monkeypatch.setattr(ds, "_cleanup_workspace", lambda d: None)

    first_result: list[dict] = []
    t1 = threading.Thread(
        target=lambda: first_result.append(ds.spawn_sandbox("python:3.11-alpine", "print(1)", 5))
    )
    t1.start()
    try:
        assert entered.wait(timeout=3)
        assert ds.active_containers_count() == 1

        second = ds.spawn_sandbox("python:3.11-alpine", "print(2)", 5)
        assert second["success"] is False
        assert second.get("concurrency_limited") is True
        assert "limit" in second["error"].lower()
        assert len(run_calls) == 1
    finally:
        release.set()
        t1.join(timeout=5)

    assert len(first_result) == 1
    assert first_result[0]["success"] is True
    assert ds.active_containers_count() == 0


def test_c2_negatif_depassement_default_max_containers_sans_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Sans variable d'env, DEFAULT_MAX_CONTAINERS s'applique et le (N+1)-ieme est refuse."""
    monkeypatch.delenv(ds.ENV_MAX_CONTAINERS, raising=False)
    limit = ds.DEFAULT_MAX_CONTAINERS
    assert limit >= 1

    ready_lock = threading.Lock()
    entered_count = 0
    all_entered = threading.Event()
    release = threading.Event()
    run_calls: list[int] = []

    class _Conteneur:
        short_id = "c2def"

        def wait(self, timeout: int):
            return {"StatusCode": 0}

        def logs(self, **kw):
            return b"ok"

        def remove(self, force: bool = False) -> None:
            pass

    def _blocking_run(**kw):
        nonlocal entered_count
        with ready_lock:
            run_calls.append(1)
            entered_count += 1
            if entered_count == limit:
                all_entered.set()
        release.wait(timeout=5)
        return _Conteneur()

    client = types.SimpleNamespace(
        images=types.SimpleNamespace(get=lambda name: None, pull=lambda name: None),
        containers=types.SimpleNamespace(run=_blocking_run),
    )
    _fake_docker_modules(monkeypatch, client)
    monkeypatch.setattr(ds, "_prepare_workspace", lambda code, ext: (tmp_path, "w1"))
    monkeypatch.setattr(ds, "_cleanup_workspace", lambda d: None)

    results: list[dict] = []
    res_lock = threading.Lock()

    def _worker() -> None:
        r = ds.spawn_sandbox("python:3.11-alpine", "print(1)", 5)
        with res_lock:
            results.append(r)

    threads = [threading.Thread(target=_worker) for _ in range(limit)]
    for t in threads:
        t.start()
    try:
        assert all_entered.wait(timeout=5)
        assert ds.active_containers_count() == limit

        over = ds.spawn_sandbox("python:3.11-alpine", "print('over')", 5)
        assert over["success"] is False
        assert over.get("concurrency_limited") is True
        assert f"{limit}/{limit}" in over["error"]
        assert len(run_calls) == limit
    finally:
        release.set()
        for t in threads:
            t.join(timeout=5)

    assert len(results) == limit
    assert all(r["success"] is True for r in results)
    assert ds.active_containers_count() == 0


def test_c2_negatif_env_invalide_fallback_default_et_zero_refuse(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Valeur env invalide -> fallback DEFAULT_MAX_CONTAINERS ; valeur 0 -> refus immediat."""
    monkeypatch.setenv(ds.ENV_MAX_CONTAINERS, "pas-un-entier")
    assert ds._max_concurrent_containers() == ds.DEFAULT_MAX_CONTAINERS

    monkeypatch.setenv(ds.ENV_MAX_CONTAINERS, "0")
    assert ds._max_concurrent_containers() == 0
    _fake_docker_modules(
        monkeypatch,
        types.SimpleNamespace(
            images=types.SimpleNamespace(get=lambda name: None, pull=lambda name: None),
            containers=types.SimpleNamespace(run=lambda **kw: None),
        ),
    )
    res = ds.spawn_sandbox("python:3.11-alpine", "print(1)", 5)
    assert res["success"] is False
    assert res.get("concurrency_limited") is True
    assert "0/0" in res["error"]
    assert ds.active_containers_count() == 0


# ---------------------------------------------------------------------------
# Constat 3 : forge_docker_sandbox — image epinglee par digest, refus pull mutable
# ---------------------------------------------------------------------------


def test_c3_positif_runtime_epingle_digest_pull_autorise(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Runtime avec digest @sha256:... connu : get/pull/run utilisent la reference epinglee."""
    digest = "sha256:" + ("a" * 64)
    monkeypatch.setitem(
        ds.ALLOWED_RUNTIMES,
        "python:3.11-alpine",
        {"ext": "py", "cmd": ["python", "/app/script.py"], "digest": digest},
    )

    class _Conteneur:
        short_id = "c3pos"

        def wait(self, timeout: int):
            return {"StatusCode": 0}

        def logs(self, **kw):
            return b"pinned"

        def remove(self, force: bool = False) -> None:
            pass

    pulled: list[str] = []
    ran_images: list[str] = []

    class _ImageNotFound(Exception):
        pass

    def _get_img(name: str):
        raise _ImageNotFound(name)

    def _pull_img(name: str):
        pulled.append(name)

    def _run_container(**kw):
        ran_images.append(kw["image"])
        return _Conteneur()

    erreurs = types.SimpleNamespace(
        APIError=RuntimeError,
        ImageNotFound=_ImageNotFound,
        ContainerError=RuntimeError,
    )
    client = types.SimpleNamespace(
        images=types.SimpleNamespace(get=_get_img, pull=_pull_img),
        containers=types.SimpleNamespace(run=_run_container),
    )
    monkeypatch.setitem(
        sys.modules,
        "docker",
        types.SimpleNamespace(from_env=lambda timeout=15: client, errors=erreurs),
    )
    monkeypatch.setitem(sys.modules, "docker.errors", erreurs)
    monkeypatch.setattr(ds, "_prepare_workspace", lambda code, ext: (tmp_path, "w1"))
    monkeypatch.setattr(ds, "_cleanup_workspace", lambda d: None)

    expected_ref = f"python:3.11-alpine@{digest}"
    res = ds.spawn_sandbox("python:3.11-alpine", "print(1)", 5)
    assert res["success"] is True
    assert res["image_pinned"] is True
    assert res["image_ref"] == expected_ref
    assert pulled == [expected_ref]
    assert ran_images == [expected_ref]


def test_c3_negatif_tag_mutable_sans_digest_refuse_pull_auto(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Sans digest configure, ImageNotFound refuse le pull automatique du tag mutable."""
    pulled: list[str] = []

    class _ImageNotFound(Exception):
        pass

    def _get_img(name: str):
        raise _ImageNotFound(name)

    def _pull_img(name: str):
        pulled.append(name)

    erreurs = types.SimpleNamespace(
        APIError=RuntimeError,
        ImageNotFound=_ImageNotFound,
        ContainerError=RuntimeError,
    )
    client = types.SimpleNamespace(
        images=types.SimpleNamespace(get=_get_img, pull=_pull_img),
        containers=types.SimpleNamespace(run=lambda **kw: None),
    )
    monkeypatch.setitem(
        sys.modules,
        "docker",
        types.SimpleNamespace(from_env=lambda timeout=15: client, errors=erreurs),
    )
    monkeypatch.setitem(sys.modules, "docker.errors", erreurs)
    monkeypatch.setattr(ds, "_prepare_workspace", lambda code, ext: (tmp_path, "w1"))
    monkeypatch.setattr(ds, "_cleanup_workspace", lambda d: None)

    res = ds.spawn_sandbox("python:3.11-alpine", "print(1)", 5)
    assert res["success"] is False
    assert res.get("pull_refused") is True
    assert res.get("image_pinned") is False
    assert "digest" in res["error"].lower()
    assert pulled == []
    assert ds.active_containers_count() == 0


def test_c3_positif_tag_local_sans_digest_pas_de_pull(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Tag sans digest deja present en cache local : execution autorisee sans pull et image_pinned=False."""
    pulled: list[str] = []

    class _Conteneur:
        short_id = "c3local"

        def wait(self, timeout: int):
            return {"StatusCode": 0}

        def logs(self, **kw):
            return b"cached"

        def remove(self, force: bool = False) -> None:
            pass

    client = types.SimpleNamespace(
        images=types.SimpleNamespace(get=lambda name: object(), pull=lambda name: pulled.append(name)),
        containers=types.SimpleNamespace(run=lambda **kw: _Conteneur()),
    )
    _fake_docker_modules(monkeypatch, client)
    monkeypatch.setattr(ds, "_prepare_workspace", lambda code, ext: (tmp_path, "w1"))
    monkeypatch.setattr(ds, "_cleanup_workspace", lambda d: None)

    res = ds.spawn_sandbox("python:3.11-alpine", "print(1)", 5)
    assert res["success"] is True
    assert res["image_pinned"] is False
    assert pulled == []


def test_c3_negatif_digest_invalide_refuse_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un digest malforme dans ALLOWED_RUNTIMES leve SandboxError avant tout appel Docker."""
    monkeypatch.setitem(
        ds.ALLOWED_RUNTIMES,
        "python:3.11-alpine",
        {"ext": "py", "cmd": ["python", "/app/script.py"], "digest": "sha256:invalide"},
    )
    with pytest.raises(ds.SandboxError, match="digest"):
        ds.spawn_sandbox("python:3.11-alpine", "print(1)", 5)


# ---------------------------------------------------------------------------
# Constat 4 : forge_sandbox.SafeRunner — capture bornee stdout / stderr
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_c4_positif_saferunner_sortie_normale_intacte() -> None:
    """Usage normal : stdout/stderr sous max_output restent intacts sans marqueur."""
    runner = SafeRunner(timeout=3.0, max_output=512)
    code = "import sys\nprint('ok-stdout')\nprint('ok-stderr', file=sys.stderr)\n"
    success, stdout, stderr = await runner.run(code)
    assert success is True
    assert stdout.strip() == "ok-stdout"
    assert stderr.strip() == "ok-stderr"
    assert "[truncated]" not in stdout
    assert "[truncated]" not in stderr


@pytest.mark.asyncio
async def test_c4_negatif_saferunner_sortie_geante_bornee() -> None:
    """Attaque flood stdout/stderr : SafeRunner borne et marque la sortie sans OOM."""
    runner = SafeRunner(timeout=5.0, max_output=512)
    code = (
        "import sys\n"
        "sys.stdout.write('A' * 200000)\n"
        "sys.stderr.write('E' * 200000)\n"
    )
    success, stdout, stderr = await runner.run(code)
    assert success is True
    assert len(stdout) <= 512
    assert len(stderr) <= 512
    assert "[truncated]" in stdout
    assert "[truncated]" in stderr

    # Verification directe que _read_stream_bounded ne stocke jamais au-dela du plafond
    dest: dict[str, object] = {}
    _read_stream_bounded(io.BytesIO(b"Z" * (2 * 1024 * 1024)), 1024, dest)
    assert len(dest["bytes"]) == 1024  # type: ignore[arg-type]
    assert dest["truncated"] is True


@pytest.mark.asyncio
async def test_c4_negatif_saferunner_max_output_nul() -> None:
    """Avec max_output=0, SafeRunner et _read_stream_bounded ne conservent aucun octet."""
    runner = SafeRunner(timeout=3.0, max_output=0)
    success, stdout, stderr = await runner.run("import sys; print('A'*200); print('E'*200, file=sys.stderr)")
    assert success is True
    assert stdout == ""
    assert stderr == ""

    dest: dict[str, object] = {}
    _read_stream_bounded(io.BytesIO(b"ABC"), 0, dest)
    assert dest["bytes"] == b""
    assert dest["truncated"] is True


# ---------------------------------------------------------------------------
# Constat 5 : forge_sandbox.SafeRunner — terminaison de l'arbre de processus
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_c5_positif_saferunner_sous_processus_normal_reussit() -> None:
    """Usage normal : un script qui lance un court sous-processus termine normalement."""
    runner = SafeRunner(timeout=5.0, max_output=1024)
    code = (
        "import subprocess, sys\n"
        "r = subprocess.run([sys.executable, '-c', 'print(\"child-ok\")'], capture_output=True, text=True, check=True)\n"
        "print('parent:' + r.stdout.strip())\n"
    )
    success, stdout, stderr = await runner.run(code)
    assert success is True, stderr
    assert "parent:child-ok" in stdout


@pytest.mark.asyncio
async def test_c5_negatif_saferunner_timeout_tue_petit_enfant(tmp_path: Path) -> None:
    """Timeout : l'enfant ET son petit-enfant endormi sont tues (pas de survivant)."""
    pid_file = tmp_path / "grandchild.pid"
    child_code = (
        f"import os, time; "
        f"open({str(pid_file)!r}, 'w', encoding='utf-8').write(str(os.getpid())); "
        f"time.sleep(60)"
    )
    parent_code = (
        "import os, subprocess, sys, time\n"
        f"subprocess.Popen([sys.executable, '-c', {child_code!r}])\n"
        f"for _ in range(100):\n"
        f"    if os.path.exists({str(pid_file)!r}) and os.path.getsize({str(pid_file)!r}) > 0:\n"
        f"        break\n"
        f"    time.sleep(0.05)\n"
        "time.sleep(60)\n"
    )

    runner = SafeRunner(timeout=2.0, max_output=1024)
    success, _stdout, stderr = await runner.run(parent_code)
    assert success is False
    assert "Timeout" in stderr or "dépassé" in stderr

    assert pid_file.exists(), "le petit-enfant aurait du ecrire son PID avant le timeout"
    grandchild_pid = int(pid_file.read_text(encoding="utf-8").strip())
    try:
        # Laisser un tres court delai au noyau pour finaliser la sortie du process
        deadline = time.monotonic() + 1.0
        while _pid_alive(grandchild_pid) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not _pid_alive(grandchild_pid), f"petit-enfant survivant pid={grandchild_pid}"
    finally:
        if _pid_alive(grandchild_pid):
            try:
                os.kill(grandchild_pid, 9)
            except OSError:
                pass


@pytest.mark.skipif(sys.platform != "win32", reason="Job Object Windows uniquement")
@pytest.mark.asyncio
async def test_c5_negatif_saferunner_echec_job_object_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Si la creation du Job Object Windows echoue, SafeRunner refuse (fail-closed) sans lancer Popen."""
    monkeypatch.setattr(
        fs,
        "_win32_create_tree_job",
        lambda: (_ for _ in ()).throw(RuntimeError("job_object_create_failed")),
    )
    monkeypatch.setattr(
        fs.subprocess,
        "Popen",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("Popen interdit sans Job Object")),
    )
    runner = SafeRunner(timeout=2.0, max_output=512)
    success, stdout, stderr = await runner.run("print('should-not-run')")
    assert success is False
    assert stdout == ""
    assert "job_object_create_failed" in stderr
