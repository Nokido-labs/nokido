"""NR 08/12 : docker_keeper declarait Docker MORT sur un simple echec de transport.

Regle : acces refuse / timeout -> ILLISIBLE ; pipe absent + processus moteur vivant (ou illisible) -> ILLISIBLE ;
pipe absent sans aucun moteur -> mort (le capteur reste arme). ILLISIBLE n'est jamais un « organe mort »."""
import pytest

from nokido_agent.app import forge_health_diagnostic as diag
from nokido_agent.tools import forge_docker_keeper as k

_PIPE = "failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine; "
ABSENT = _PIPE + "open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified."
REFUS = _PIPE + "open //./pipe/dockerDesktopLinuxEngine: Access is denied."
REFUS_API = "permission denied while trying to connect to the Docker daemon socket"


def _organe(stats):
    fonctionnel, motif = diag._verdict_fonctionnel({"stats": stats})
    return {"docker_keeper": {"alive": True, "fonctionnel": fonctionnel, "fonctionnel_motif": motif,
                              "intention_fraiche": True}}


@pytest.mark.parametrize("erreur,cause", [(REFUS, "acces refuse"), (REFUS_API, "acces refuse"),
                                          ("docker ps timeout (socket stale ?)", "timeout")])
def test_pipe_injoignable_par_droits_est_illisible(erreur, cause):
    stats = k._etat_sonde_ko(erreur, moteur=False)
    assert stats["daemon_up"] is None
    assert stats["sonde"] == "ILLISIBLE" and stats["sonde_cause"] == cause
    assert diag.organes_morts(_organe(stats)) == []


@pytest.mark.parametrize("moteur", [True, None])
def test_pipe_absent_moteur_vivant_ou_illisible_pas_d_organe_mort(moteur):
    stats = k._etat_sonde_ko(ABSENT, moteur=moteur)
    assert stats["daemon_up"] is None and stats["sonde_cause"] == "pipe absent"
    assert diag.organes_morts(_organe(stats)) == []


def test_pipe_absent_sans_moteur_reste_mort():
    stats = k._etat_sonde_ko(ABSENT, moteur=False)
    assert stats["daemon_up"] is False
    assert [o["organe"] for o in diag.organes_morts(_organe(stats))] == ["docker_keeper"]


def test_pipe_joignable_est_vivant():
    assert diag._verdict_fonctionnel({"stats": {"daemon_up": True}})[0] is True


def test_la_sonde_ne_tronque_pas_la_cause(monkeypatch):
    """Le message reel depasse 200 caracteres : la cause est en QUEUE."""
    long_refus = ("failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine; check if the "
                  "path is correct and if the daemon is running: open //./pipe/dockerDesktopLinuxEngine: "
                  "Access is denied.")

    class _R:
        returncode, stdout, stderr = 1, "", long_refus

    monkeypatch.setattr(k.subprocess, "run", lambda *a, **kw: _R())
    ok, info = k._docker_ready()
    assert not ok and k._etat_sonde_ko(info, moteur=False)["sonde_cause"] == "acces refuse"


class _Proc:
    def __init__(self, nom):
        self.info = {"name": nom}


@pytest.mark.parametrize("noms,attendu", [(["com.docker.sailor.exe"], True), (["Docker Desktop.exe"], False)])
def test_observateur_moteur(monkeypatch, noms, attendu):
    import psutil
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: [_Proc(n) for n in noms])
    assert k._moteur_vivant() is attendu


def test_observateur_illisible_n_est_pas_non(monkeypatch):
    import psutil

    def _boum(attrs=None):
        raise OSError("refus")

    monkeypatch.setattr(psutil, "process_iter", _boum)
    assert k._moteur_vivant() is None


def test_le_diagnostic_dit_la_sonde_illisible():
    workers = _organe(k._etat_sonde_ko(REFUS, moteur=False))
    assert workers["docker_keeper"]["fonctionnel"] is None
    assert "ILLISIBLE" in workers["docker_keeper"]["fonctionnel_motif"]


def test_forme_reelle_du_pouls_reste_illisible():
    """`_write_heartbeat` publie des champs en racine et les stats imbriquees."""
    pouls = {"service": "NokidoDockerKeeper", "ts": 1.0, "iter": 3, "pid": 42, "health": "degraded",
             "stats": k._etat_sonde_ko(REFUS, moteur=True)}
    fonctionnel, motif = diag._verdict_fonctionnel(pouls)
    assert fonctionnel is None and "ILLISIBLE" in motif


def test_veille_e2e_ne_range_pas_illisible_en_ko(monkeypatch, tmp_path):
    import json

    from nokido_agent.tools import forge_veille_e2e_check as veille

    pouls = tmp_path / "docker_keeper.json"
    pouls.write_text(json.dumps({"health": "degraded", "stats": k._etat_sonde_ko(REFUS, moteur=True)}),
                     encoding="utf-8")
    monkeypatch.setattr(veille, "HB_KEEPER", pouls)
    rendu = veille.etage_prothese()
    assert rendu["etat"] == "INDETERMINE" and "ILLISIBLE" in rendu["raison"]


def test_acces_refuse_ne_compte_pas_vers_le_recyclage():
    """Un compte qui ne peut pas LIRE ne doit pas finir par tuer un Docker qui sert."""
    assert k._echec_compte_pour_recyclage(k._etat_sonde_ko(REFUS, moteur=True)) is False
    # pipe absent / timeout moteur vivant = signature « fige au demarrage » : le garde reste arme (inchange).
    assert k._echec_compte_pour_recyclage(k._etat_sonde_ko(ABSENT, moteur=True)) is True
    assert k._echec_compte_pour_recyclage(k._etat_sonde_ko("docker ps timeout", moteur=True)) is True
