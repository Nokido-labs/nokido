# -*- coding: utf-8 -*-
"""NR 16/11 (score a 100) : NokidoSearxng « revendique mais sourd » -- Docker endormi par regulation, le keeper
bouclait indefiniment (pouls frais, http=fail) : registre `running`, port 8080 muet. Au demarrage il sort deja si le
demon est absent ; en cours de route il ne le faisait pas. Contrat : sonde KO + demon endormi -> arret propre, DIT."""
import sys

from tools import forge_searxng_keeper as k


def test_docker_endormi_en_cours_de_route_arrete_le_keeper(monkeypatch):
    etats = iter([True])  # demon present au demarrage, puis endormi
    monkeypatch.setattr(k, "_docker_daemon_up", lambda: next(etats, False))
    monkeypatch.setattr(k, "_ensure_running", lambda: None)
    monkeypatch.setattr(k, "_probe_http", lambda: (False, "connexion refusee"))
    monkeypatch.setattr(k, "_container_state", lambda: "absent")
    monkeypatch.setattr(k, "_docker", lambda *a, **kw: None)
    monkeypatch.setattr(k, "_log", lambda m: None)
    monkeypatch.setattr(k, "INTERVAL_S", 0)
    pouls = []
    monkeypatch.setattr(k, "_heartbeat", lambda st: pouls.append(st))
    monkeypatch.setattr(sys, "argv", ["forge_searxng_keeper.py"])
    assert k.main() == 0
    assert pouls and pouls[-1].get("health") == "stopped" and pouls[-1].get("reason") == "docker_endormi", pouls
