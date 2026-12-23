"""NR -- SEC-COF-010 : ACPClient (OpenCode, Mammouth, agents ACP) n'herite plus de tout l'environnement (17/12).

Mesure : `tools/forge_acp_client.py:222-225` faisait `dict(os.environ)` puis `update(self.env)` (rapport OpenCode GLM
a344c3279, verifie a la source) : OpenCode et Mammouth recevaient tout l'environnement de l'executeur. Meme primitive
que l'executeur AGY (25b482a44), en un seul endroit :
  1. enforce : un secret canari de l'environnement n'atteint pas l'enfant, l'env assigne et PATH si ;
  2. enforce sans env assigne : liste blanche seule (jamais l'heritage brut de Popen) ;
  3. observation, env assigne : comportement inchange ({**os.environ, **env}) ;
  4. observation sans env : aucun env passe a Popen (inchange) ;
  5. agent claude : CLAUDECODE toujours retire ;
  6. une seule primitive : l'executeur reutilise celle du client ACP.
"""
# pylint: disable=protected-access,wrong-import-position,import-error  # NR de l'interne du client ACP
import io
import sys
from pathlib import Path

ROOT_DEPOT = Path(__file__).resolve().parents[2]
for _p in (ROOT_DEPOT / "tools", ROOT_DEPOT / "app", ROOT_DEPOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_acp_client as acp  # noqa: E402

_CANARI = "valeur-canari-acp-ne-doit-jamais-sortir"


class _FauxProc:
    def __init__(self):
        self.stdout = io.StringIO("")
        self.stderr = io.StringIO("")
        self.stdin = io.StringIO()

    def poll(self):
        return 0


def _lancer(monkeypatch, mode, env, agent="opencode"):
    vu = {}

    def _popen(cmd, **kw):
        vu.update(kw)
        return _FauxProc()

    if mode is None:
        monkeypatch.delenv("NOKIDO_ENV_DELEGUE_MODE", raising=False)
    else:
        monkeypatch.setenv("NOKIDO_ENV_DELEGUE_MODE", mode)
    monkeypatch.setenv("FORGE_TOKEN_CANARI", _CANARI)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(acp.subprocess, "Popen", _popen)
    c = acp.ACPClient(cmd=["agent-factice"], agent=agent, env=env)
    c.start()
    return vu


# Assertions sur des NOMS et des booleens seulement : un echec ne doit jamais afficher l'environnement (valeurs).
def _noms(vu):
    return sorted(vu.get("env") or ())


def test_enforce_canari_absent(monkeypatch):
    vu = _lancer(monkeypatch, "enforce", {"OPENCODE_CONFIG_CONTENT": "{}"})
    canari_sorti = "FORGE_TOKEN_CANARI" in _noms(vu) or _CANARI in (vu["env"] or {}).values()
    assert not canari_sorti, "canari transmis a l'enfant"
    assert "OPENCODE_CONFIG_CONTENT" in _noms(vu)
    assert any(k.upper() == "PATH" for k in _noms(vu))


def test_enforce_sans_env_assigne_liste_blanche(monkeypatch):
    vu = _lancer(monkeypatch, "enforce", None)
    assert "env" in vu, "Popen sans env : heritage brut"
    assert "FORGE_TOKEN_CANARI" not in _noms(vu)


def test_defaut_sans_variable_liste_blanche(monkeypatch):
    vu = _lancer(monkeypatch, None, None)
    assert "FORGE_TOKEN_CANARI" not in vu["env"]


def test_observation_env_assigne_inchange(monkeypatch):
    vu = _lancer(monkeypatch, "observe", {"OPENCODE_CONFIG_CONTENT": "{}"})
    assert (vu["env"].get("FORGE_TOKEN_CANARI") == _CANARI) is True
    assert "OPENCODE_CONFIG_CONTENT" in _noms(vu)


def test_observation_sans_env_inchange(monkeypatch):
    vu = _lancer(monkeypatch, "observe", None)
    assert "env" not in vu


def test_claude_claudecode_retire(monkeypatch):
    for mode in (None, "enforce"):
        vu = _lancer(monkeypatch, mode, {"X_ASSIGNE": "1"}, agent="claude")
        assert "CLAUDECODE" not in _noms(vu)


def test_une_seule_primitive():
    import forge_task_executor as fte
    assert fte.environnement_delegue is acp.environnement_delegue
    assert fte.mode_env_delegue is acp.mode_env_delegue
