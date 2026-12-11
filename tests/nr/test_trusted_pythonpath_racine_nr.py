"""NR 04/12 : un script lance en trusted_script doit pouvoir importer `nokido_agent`.

Mesure : trois scripts (forge_machine_vault, forge_mcp_federation, ...) ont leve ModuleNotFoundError nokido_agent
le meme jour, corriges un par un. Cause commune : spawn_as_trusted ne mettait pas la racine du depot (ou vit le
paquet-pont nokido_agent) au PYTHONPATH. Ici on capture l'env transmis au lanceur, sans compte reel."""
from pathlib import Path

from nokido_agent.app import forge_sandbox_exec as S

RACINE = str(Path(S.__file__).resolve().parents[1])


def _capture(monkeypatch):
    vu = {}

    def faux(command, timeout=120, user=None, classe="NORMAL", env_extra=None):
        vu["env"] = dict(env_extra or {})
        return {"ok": True}

    monkeypatch.setattr(S, "spawn_as_sandbox", faux)
    return vu


def test_racine_au_pythonpath_sans_env(monkeypatch):
    vu = _capture(monkeypatch)
    S.spawn_as_trusted("python x.py")
    assert vu["env"].get("PYTHONPATH", "").split(";")[0] == RACINE, vu


def test_pythonpath_existant_conserve(monkeypatch):
    vu = _capture(monkeypatch)
    S.spawn_as_trusted("python x.py", env_extra={"PYTHONPATH": r"C:\autre", "NOKIDO_X": "1"})
    parts = vu["env"]["PYTHONPATH"].split(";")
    assert parts[0] == RACINE and r"C:\autre" in parts and vu["env"]["NOKIDO_X"] == "1", vu
