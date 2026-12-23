"""Gestionnaire minimal SCP/SFTP et commande PuTTY pour netcfg GUI (dry-run par defaut)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Callable

try:
    from app.netcfg.service import ALLOWED_SWITCHES, log_wal  # type: ignore[import-not-found]
except Exception:
    ALLOWED_SWITCHES: frozenset[str] = frozenset({
        "sw-core-01",
        "sw-dist-01",
        "sw-access-01",
        "sw-access-02",
    })
    _WAL_LOG: list[dict[str, Any]] = []

    def log_wal(event: str, details: dict[str, Any], dry_run: bool = True) -> dict[str, Any]:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "dry_run": dry_run,
            "details": details,
        }
        _WAL_LOG.append(entry)
        return entry


@dataclass
class Result:
    success: bool
    dry: bool
    payload: dict[str, Any]
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _validate_switch(host: str) -> str | None:
    h = (host or "").strip()
    if not h or h not in ALLOWED_SWITCHES:
        return f"equipement inconnu ou non autorise: {h!r}"
    return None


def download_running_config(
    host: str,
    user: str,
    dest_path: str,
    dry_run: bool = True,
    port: int = 22,
    transport: Callable[..., dict[str, Any]] | None = None,
) -> Result:
    """Recupere la running-config d'un switch autorise vers dest_path (dry-run par defaut)."""
    err = _validate_switch(host)
    if err:
        log_wal("switch_download_rejected", {"host": host, "user": user, "reason": err}, dry_run=dry_run)
        return Result(success=False, dry=dry_run, payload={"host": host}, error=err)

    details = {"host": host, "user": user, "dest_path": dest_path, "port": port}
    log_wal("switch_download_running_config", details, dry_run=dry_run)

    if dry_run:
        return Result(
            success=True,
            dry=True,
            payload={"action": "download_running_config", **details},
        )

    if transport is None:
        return Result(
            success=False,
            dry=False,
            payload=details,
            error="aucun transport SCP/SFTP configure pour l'execution reelle",
        )

    res = transport("download", host=host, user=user, path=dest_path, port=port)
    return Result(success=True, dry=False, payload={"action": "download_running_config", **details, "transport": res})


def upload_config(
    host: str,
    user: str,
    src_path: str,
    dry_run: bool = True,
    confirm_real: bool = False,
    port: int = 22,
    transport: Callable[..., dict[str, Any]] | None = None,
) -> Result:
    """Envoie une configuration locale vers un switch autorise (dry-run par defaut)."""
    err = _validate_switch(host)
    if err:
        log_wal("switch_upload_rejected", {"host": host, "user": user, "reason": err}, dry_run=dry_run)
        return Result(success=False, dry=dry_run, payload={"host": host}, error=err)

    details = {"host": host, "user": user, "src_path": src_path, "port": port}
    if not dry_run and not confirm_real:
        msg = "envoi reel refuse: drapeau explicite confirm_real=True requis (geste owner)"
        log_wal("switch_upload_blocked", {**details, "reason": msg}, dry_run=False)
        return Result(success=False, dry=False, payload=details, error=msg)

    log_wal("switch_upload_config", details, dry_run=dry_run)

    if dry_run:
        return Result(
            success=True,
            dry=True,
            payload={"action": "upload_config", **details},
        )

    if transport is None:
        return Result(
            success=False,
            dry=False,
            payload=details,
            error="aucun transport SCP/SFTP configure pour l'execution reelle",
        )

    res = transport("upload", host=host, user=user, path=src_path, port=port)
    return Result(success=True, dry=False, payload={"action": "upload_config", **details, "transport": res})


def build_putty_command(
    host: str,
    user: str,
    port: int = 22,
    secret_ref: str | None = None,
) -> Result:
    """Construit une ligne de commande PuTTY preconfiguree sans jamais exposer de secret."""
    err = _validate_switch(host)
    if err:
        return Result(success=False, dry=True, payload={"host": host}, error=err)

    u = (user or "").strip()
    if not u:
        return Result(success=False, dry=True, payload={"host": host}, error="utilisateur requis")

    p = int(port or 22)
    cmd = f"putty.exe -ssh {u}@{host} -P {p}"
    payload: dict[str, Any] = {
        "command": cmd,
        "host": host,
        "user": u,
        "port": p,
        "secret_ref": secret_ref or f"forge_secrets://netcfg/{host}",
    }
    log_wal("switch_putty_command", {"host": host, "user": u, "port": p}, dry_run=True)
    return Result(success=True, dry=True, payload=payload)
