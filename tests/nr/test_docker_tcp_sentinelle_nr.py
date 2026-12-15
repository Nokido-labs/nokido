"""NR 13/12 : l'API Docker ne doit plus etre exposee en TCP (2375/2376), quel que soit le backend (VMM, WSL).
Payé : portproxy 127.0.0.1:2375 -> WSL:2375 oublie depuis le pivot 8ef7a38d, toujours en ecoute Docker eteint."""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))
import forge_stack_presence_audit as SPA  # noqa: E402

NETSTAT_VIDE = "  TCP    127.0.0.1:6333   0.0.0.0:0   LISTENING   17716\n"


def test_portproxy_vers_2375_expose():
    r = SPA.probe_docker_tcp(_regles=[("v4tov4", "127.0.0.1/2375", "localhost/2375")], _netstat=NETSTAT_VIDE)
    assert r["verdict"] == "EXPOSE" and r["portproxy"]


def test_ecoute_2375_expose_sans_portproxy():
    ns = NETSTAT_VIDE + "  TCP    127.0.0.1:2375   0.0.0.0:0   LISTENING   5732\n"
    r = SPA.probe_docker_tcp(_regles=[], _netstat=ns)
    assert r["verdict"] == "EXPOSE" and r["ecoutes"] == ["127.0.0.1:2375"]


def test_rien_ferme_et_autre_portproxy_ignore():
    r = SPA.probe_docker_tcp(_regles=[("v4tov4", "127.0.0.1/8080", "localhost/8080")], _netstat=NETSTAT_VIDE)
    assert r["verdict"] == "FERME"


def test_23750_n_est_pas_2375():
    ns = "  TCP    127.0.0.1:23750   0.0.0.0:0   LISTENING   1\n"
    assert SPA.probe_docker_tcp(_regles=[], _netstat=ns)["verdict"] == "FERME"


def test_source_illisible_inconnu_jamais_ferme():
    class Casse(list):
        def __iter__(self):
            raise PermissionError("registre refuse")
    r = SPA.probe_docker_tcp(_regles=Casse(), _netstat=NETSTAT_VIDE)
    assert r["verdict"] == "INCONNU", r


def test_sonde_branchee_dans_l_audit(monkeypatch, capsys):
    import json
    import tools.forge_stack_presence_audit as audit

    monkeypatch.setattr(audit, "probe_docker_tcp", lambda: {"sentinel": "ok"})
    for fn in (
        "probe_qdrant",
        "probe_wasm",
        "probe_fts",
        "probe_bm25",
        "probe_mcts",
        "probe_llm_serving",
        "probe_delegated_services",
    ):
        monkeypatch.setattr(audit, fn, lambda: {})

    rc = audit.main()
    assert rc == 0
    report = json.loads(capsys.readouterr().out)
    assert report["docker_tcp"] == {"sentinel": "ok"}
