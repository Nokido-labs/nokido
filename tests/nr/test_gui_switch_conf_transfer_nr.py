"""NR : transfert de config switch (SCP/SFTP dry-run par defaut) et commande PuTTY."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.netcfg.sftp_manager import (
    build_putty_command,
    download_running_config,
    upload_config,
)
from app.web_hub.wired_routes import router


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_download_running_config_dry_run_default():
    res = download_running_config("sw-core-01", "netadmin", "data/sw-core-01.cfg")
    assert res.success is True
    assert res.dry is True
    assert res.payload["host"] == "sw-core-01"
    assert res.payload["action"] == "download_running_config"


def test_upload_config_dry_run_and_real_requires_confirm():
    res_dry = upload_config("sw-core-01", "netadmin", "data/new.cfg")
    assert res_dry.success is True
    assert res_dry.dry is True

    res_blocked = upload_config("sw-core-01", "netadmin", "data/new.cfg", dry_run=False)
    assert res_blocked.success is False
    assert "confirm_real" in (res_blocked.error or "")

    calls: list[dict] = []

    def fake_transport(op: str, **kwargs):
        calls.append({"op": op, **kwargs})
        return {"bytes": 128}

    res_real = upload_config(
        "sw-core-01",
        "netadmin",
        "data/new.cfg",
        dry_run=False,
        confirm_real=True,
        transport=fake_transport,
    )
    assert res_real.success is True
    assert res_real.dry is False
    assert len(calls) == 1
    assert calls[0]["op"] == "upload"


def test_unknown_switch_rejected():
    res_dl = download_running_config("sw-unknown-99", "netadmin", "out.cfg")
    assert res_dl.success is False
    res_up = upload_config("sw-unknown-99", "netadmin", "in.cfg")
    assert res_up.success is False
    res_putty = build_putty_command("sw-unknown-99", "netadmin")
    assert res_putty.success is False


def test_putty_command_no_secret_in_cmdline():
    res = build_putty_command("sw-dist-01", "netadmin", port=2222)
    assert res.success is True
    cmd = res.payload["command"]
    assert cmd == "putty.exe -ssh netadmin@sw-dist-01 -P 2222"
    assert "-pw" not in cmd
    assert "forge_secrets://" in res.payload["secret_ref"]


def test_web_hub_routes_switch_transfer_and_putty():
    client = _client()
    r1 = client.post("/api/netcfg/switch/download", json={"host": "sw-core-01", "user": "netadmin"})
    assert r1.status_code == 200
    assert r1.json()["dry"] is True

    r2 = client.post("/api/netcfg/switch/upload", json={"host": "sw-core-01", "user": "netadmin", "src_path": "x.cfg"})
    assert r2.status_code == 200
    assert r2.json()["dry"] is True

    r3 = client.post("/api/netcfg/switch/putty", json={"host": "sw-core-01", "user": "netadmin"})
    assert r3.status_code == 200
    assert "putty.exe -ssh netadmin@sw-core-01" in r3.json()["payload"]["command"]

    r_bad = client.post("/api/netcfg/switch/putty", json={"host": "sw-inexistant", "user": "netadmin"})
    assert r_bad.status_code == 400
