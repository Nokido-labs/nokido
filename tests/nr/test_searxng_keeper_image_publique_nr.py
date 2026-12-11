"""NR 16/11 (bascule Docker VMM) : la VM neuve n'avait plus l'image ; `ensure searxng` a echoue au pull de l'image
PUBLIQUE searxng/searxng sous le compte de service : « error getting credentials ... A specified logon session does not
exist ». La config docker par defaut impose un credsStore lie a une session ouverte. Une image publique n'en a pas
besoin : le keeper appelle docker avec un DOCKER_CONFIG dedie, sans credsStore (contexte npipe par defaut conserve).
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import forge_searxng_keeper as k  # noqa: E402


def test_docker_sans_magasin_d_identifiants(monkeypatch):
    vu = {}

    def _faux_run(argv, **kw):
        vu.update(kw)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(k.subprocess, "run", _faux_run)
    k._docker("pull", "searxng/searxng:latest")
    env = vu.get("env") or {}
    assert env.get("DOCKER_CONFIG"), "docker lance avec la config par defaut (credsStore de session) : pull public impossible"
    cfg = json.loads((Path(env["DOCKER_CONFIG"]) / "config.json").read_text(encoding="utf-8"))
    assert "credsStore" not in cfg and "currentContext" not in cfg
