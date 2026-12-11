"""NR 01/12 : le broker docker_action fabriquait un faux « moteur absent ».

Mesure : `docker_action ps` -> « open //./pipe/docker_engine: The system cannot find the file specified » pendant que
le keeper (autre compte, contexte desktop-linux) constatait daemon_up=true et que SearXNG servait ensuite (HTTP 200).
Le compte du hub n'a pas le contexte desktop-linux : le CLI nu vise le pipe par defaut, absent sous Docker Desktop.
Regle : sans DOCKER_HOST/DOCKER_CONTEXT explicite, pipe defaut absent + pipe Desktop present -> viser le pipe Desktop."""
from nokido_agent.app import forge_docker_agent as fda


def _existe(*presents):
    return lambda p: any(x in p for x in presents)


def test_pipe_defaut_absent_desktop_present_vise_desktop():
    env = fda._env_moteur({}, existe=_existe("dockerDesktopLinuxEngine"), windows=True)
    assert env["DOCKER_HOST"] == "npipe:////./pipe/dockerDesktopLinuxEngine"


def test_reglage_explicite_respecte():
    assert fda._env_moteur({"DOCKER_HOST": "tcp://x:2375"}, existe=_existe("dockerDesktopLinuxEngine"),
                           windows=True) is None
    assert fda._env_moteur({"DOCKER_CONTEXT": "autre"}, existe=_existe("dockerDesktopLinuxEngine"),
                           windows=True) is None


def test_pipe_defaut_present_ne_change_rien():
    assert fda._env_moteur({}, existe=_existe("docker_engine", "dockerDesktopLinuxEngine"), windows=True) is None


def test_hors_windows_ne_change_rien():
    assert fda._env_moteur({}, existe=_existe("dockerDesktopLinuxEngine"), windows=False) is None


def test_run_docker_transmet_le_pipe_desktop(monkeypatch):
    vus = {}

    class _P:
        returncode, stdout, stderr = 0, "ok", ""

    def faux_run(cmd, **kw):
        vus["env"] = kw.get("env")
        return _P()

    monkeypatch.setattr(fda, "decide", lambda argv: ("ALLOW", "test"))
    monkeypatch.setattr(fda, "_audit", lambda rec: None)
    monkeypatch.setattr(fda.subprocess, "run", faux_run)
    monkeypatch.setattr(fda, "_env_moteur", lambda base=None, **kw: {"DOCKER_HOST": "npipe:////./pipe/dockerDesktopLinuxEngine"})
    fda.run_docker(["ps"])
    assert vus["env"]["DOCKER_HOST"].endswith("dockerDesktopLinuxEngine")
