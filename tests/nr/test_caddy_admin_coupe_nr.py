"""NR EXG-C15 (12/12) -- l'API d'admin de Caddy est coupee dans la config generee.

Mesure job_ede1e75ec4b4 : localhost:2019 repondait 200 au compte du bac ; un POST /load suffisait a imposer une
config (file_server sur data/) au Caddy de confiance."""
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_tls_caddy as tc  # noqa: E402


def test_config_generee_coupe_l_admin(tmp_path, monkeypatch):
    monkeypatch.setattr(tc, "CADDYFILE", tmp_path / "Caddyfile")
    cfg = tc.write_config()
    bloc_global = cfg.split("}", 1)[0]
    assert "admin off" in bloc_global, "API d'admin Caddy encore ouverte"
    assert "bind 127.0.0.1 ::1" in cfg


def test_arret_sans_api_d_admin_et_seulement_notre_caddy(tmp_path, monkeypatch):
    monkeypatch.setattr(tc, "CADDYFILE", tmp_path / "Caddyfile")
    termines = []

    class _P:
        def __init__(self, pid, nom, ligne):
            self.pid, self.info = pid, {"name": nom, "cmdline": ligne}

        def terminate(self):
            termines.append(self.pid)

        def wait(self, timeout=None):
            return 0

    ps = types.ModuleType("psutil")
    ps.NoSuchProcess = ps.AccessDenied = ps.TimeoutExpired = RuntimeError
    ps.process_iter = lambda attrs=None: [
        _P(1, "caddy.exe", ["caddy.exe", "run", "--config", str(tmp_path / "Caddyfile")]),
        _P(2, "caddy.exe", ["caddy.exe", "run", "--config", "C:/autre/Caddyfile"]),
        _P(3, "python.exe", ["python.exe", str(tmp_path / "Caddyfile")]),
    ]
    monkeypatch.setitem(sys.modules, "psutil", ps)
    monkeypatch.setattr(tc.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("caddy stop appele")))
    assert tc.cmd_stop() == 0 and termines == [1]
