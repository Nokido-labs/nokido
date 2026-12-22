"""NR 21/11 (revue integrateur du lot P Codex, d2242e517) : l'`env` d'un job du harness passait TEL QUEL a l'enfant.
Quiconque peut deposer un job pourrait poser NODE_OPTIONS / PATH / PYTHONPATH et faire executer du code sous le compte du
worker. Liste blanche : seules les cles de PROFIL de slot passent, et seulement si leur valeur est un chemin resolu SOUS
sandbox/profils_headless/ ; tout le reste est ecarte (et journalise).
"""
import importlib.util
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _module():
    spec = importlib.util.spec_from_file_location("hw_nr", RACINE / "tools" / "forge_harness_worker.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _module_isole(monkeypatch, tmp_path):
    """CI-HERM-ETAT-001 (17/12) : la base des profils est un dossier de test, jamais le vrai sandbox/profils_headless."""
    m = _module()
    base = tmp_path / "sandbox" / "profils_headless"
    monkeypatch.setattr(m, "_PROFILS_HEADLESS", base)
    return m, base


def test_cle_de_profil_sous_profils_headless_passe(monkeypatch, tmp_path):
    m, base = _module_isole(monkeypatch, tmp_path)
    p = str(base / "codex_1")
    assert m._env_job_filtre({"env": {"CODEX_HOME": p}}) == {"CODEX_HOME": p}


def test_cles_dangereuses_ecartees(monkeypatch, tmp_path):
    m, base = _module_isole(monkeypatch, tmp_path)
    p = str(base / "codex_1")
    env = {"CODEX_HOME": p, "NODE_OPTIONS": "--require x.js", "PATH": "C:/x", "PYTHONPATH": "C:/x"}
    assert m._env_job_filtre({"env": env}) == {"CODEX_HOME": p}


def test_valeur_hors_profils_headless_ecartee(monkeypatch, tmp_path):
    m, base = _module_isole(monkeypatch, tmp_path)
    for v in ("%USERPROFILE%/.codex", str(base / ".." / ".." / "app"), str(base / "codex_1") + "\n", 42):
        assert m._env_job_filtre({"env": {"CODEX_HOME": v}}) is None


def test_sans_env_ou_env_invalide():
    m = _module()
    assert m._env_job_filtre({}) is None
    assert m._env_job_filtre({"env": "CODEX_HOME=x"}) is None


def test_process_job_ne_transmet_que_l_env_filtre(monkeypatch):
    m = _module()
    vu = {}

    class _Arret(Exception):
        pass

    def faux_harness_for(agent, **kw):
        vu.update(kw)
        raise _Arret()

    import types
    import sys
    faux = types.ModuleType("forge_cli_harness_faux")
    faux.harness_for = faux_harness_for
    faux.kill_tree = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_cli_harness", faux)
    monkeypatch.setattr(m, "_bootstrap", lambda: None, raising=False)
    p = str(RACINE / "sandbox" / "profils_headless" / "codex_1")
    try:
        m.process_job({"agent": "codex", "env": {"CODEX_HOME": p, "NODE_OPTIONS": "--require x.js"}})
    except _Arret:
        pass
    assert vu.get("env_extra") == {"CODEX_HOME": p}
