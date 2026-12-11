# -*- coding: utf-8 -*-
"""NR alerte 709 : la branche « 3 fails -> restart » de main() ne doit pas laisser
d'ecouteur orphelin sur le port 8080.

Chemin REEL : main() est execute une iteration de boucle (3 echecs de probe), docker,
psutil et sommeil sont FACTICES. Sur l'ancien code, main() faisait `docker restart` alors
qu'un ecouteur etait encore vivant -> 2 ecouteurs (echec par assertion).
Propriete : l'ecouteur d'un conteneur publie est le proxy Docker, prouve par le conteneur
(inspect), jamais par l'ascendance.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import forge_searxng_keeper as k  # noqa: E402


class Monde:
    def __init__(self, pids, noms, conteneur_publie=True, descendants=()):
        self.pids = set(pids)
        self.noms = noms
        self.conteneur_publie = conteneur_publie
        self.descendants = set(descendants)
        self.appels = []
        self.kills = []
        self.lancements = 0
        self.max_ecouteurs = len(self.pids)
        self.sondes = 0

    def docker(self, *args, **kw):
        self.appels.append(args[0])
        if args[0] == "restart":  # ancien comportement : le nouvel ecouteur s'ajoute
            self.pids.add(9999)
            self.max_ecouteurs = max(self.max_ecouteurs, len(self.pids))
        out = "{}"
        if args[0] == "inspect":
            out = '{"8080/tcp":[{"HostPort":"8080"}]}' if self.conteneur_publie else "{}"
        return subprocess.CompletedProcess(args, 0, out, "")

    def ensure(self):
        if self.sondes == 0:  # _ensure_running initial de main() : pas une relance
            return
        self.lancements += 1
        self.pids = {9000}
        self.max_ecouteurs = max(self.max_ecouteurs, len(self.pids))

    def probe(self):
        self.sondes += 1
        if self.sondes >= 4:
            k._STOP = True
        return False, "down"

    def tuer(self, pid):
        self.kills.append(pid)
        self.pids.discard(pid)


def _main(monkeypatch, m):
    monkeypatch.setattr(k, "_STOP", False)
    monkeypatch.setattr(k, "INTERVAL_S", 1)
    monkeypatch.setattr(k.signal, "signal", lambda *a, **kw: None)
    monkeypatch.setattr(k.time, "sleep", lambda s: None)
    monkeypatch.setattr(k, "_docker", m.docker)
    monkeypatch.setattr(k, "_docker_daemon_up", lambda: True)
    monkeypatch.setattr(k, "_ensure_running", m.ensure)
    monkeypatch.setattr(k, "_container_state", lambda: "running")
    monkeypatch.setattr(k, "_heartbeat", lambda s: None)
    monkeypatch.setattr(k, "_probe_http", m.probe)
    monkeypatch.setattr(k, "_ecouteurs_port", lambda port=8080: sorted(m.pids), raising=False)
    monkeypatch.setattr(k, "_est_descendant", lambda pid: pid in m.descendants, raising=False)
    monkeypatch.setattr(k, "_nom_processus", lambda pid: m.noms.get(pid, ""), raising=False)
    monkeypatch.setattr(k, "_tuer_arbre", m.tuer, raising=False)
    k.main()


def test_a_restart_jamais_avec_ecouteur_vivant_deux_ecouteurs(monkeypatch):
    # ecouteur descendant du keeper, non libere par l'arret : il est tue, puis relance
    m = Monde({100}, {100: "python.exe"}, descendants={100})
    _main(monkeypatch, m)
    assert "restart" not in m.appels, "docker restart lance alors que le port est tenu"
    assert m.max_ecouteurs <= 1, "2 ecouteurs"
    assert m.kills == [100] and m.lancements == 1


def test_b_port_tenu_par_proxy_du_conteneur_notre_redemarrage_autorise(monkeypatch):
    m = Monde({200}, {200: "com.docker.backend.exe"}, conteneur_publie=True)
    _main(monkeypatch, m)
    assert "restart" not in m.appels
    assert m.lancements == 1, "redemarrage refuse a tort : SearXNG resterait arrete"
    assert m.kills == [], "le proxy Docker ne doit jamais etre tue"


def test_c_port_tenu_par_processus_etranger_refus_nomme(monkeypatch):
    m = Monde({300}, {300: "nginx.exe"}, conteneur_publie=True)
    _main(monkeypatch, m)
    assert "restart" not in m.appels
    assert m.lancements == 0 and m.kills == []


def test_d_proxy_docker_mais_conteneur_ne_publie_pas_refus(monkeypatch):
    m = Monde({400}, {400: "wslrelay.exe"}, conteneur_publie=False)
    _main(monkeypatch, m)
    assert m.lancements == 0 and m.kills == []
