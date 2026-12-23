"""NR -- SEC-COF-010 : le harness CLI (Copilot, Claude, Codex, Vibe) n'herite plus de tout l'environnement (17/12).

Mesure : `app/forge_cli_harness.py:66` (pipe) et `:154` (pty) passaient `{**os.environ, **self.env}` ; le harness
worker tourne sous le compte OWNER (`runAs = "interactive"`, services.toml) : tout l'environnement owner atteignait
le CLI delegue (rapport OpenCode GPT-OSS 40c75a2b8, verifie a la source). Primitive unique de tools/forge_acp_client :
  1. enforce : un secret canari n'atteint pas l'enfant, l'env assigne si ;
  2. observation : comportement inchange ;
  3. enforce et primitive introuvable : REFUS (fail-closed), jamais l'environnement entier ;
  4. cablage : les deux backends passent par `_env_enfant`, plus aucun `env={**os.environ`.
Assertions sur des NOMS seulement : un echec n'affiche jamais une valeur d'environnement.
"""
# pylint: disable=protected-access,wrong-import-position,import-error  # NR de l'interne du harness
import inspect
import io
import sys
from pathlib import Path

import pytest

ROOT_DEPOT = Path(__file__).resolve().parents[2]
for _p in (ROOT_DEPOT / "tools", ROOT_DEPOT / "app", ROOT_DEPOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_cli_harness as h  # noqa: E402

_CANARI = "valeur-canari-harness-ne-doit-jamais-sortir"


class _FauxProc:
    def __init__(self):
        self.stdout = io.BytesIO(b"")
        self.stdin = io.BytesIO()
        self.pid = 0

    def poll(self):
        return 0


def _lancer(monkeypatch, mode):
    vu = {}

    def _popen(cmd, **kw):
        vu.update(kw)
        return _FauxProc()

    if mode is None:
        monkeypatch.delenv("NOKIDO_ENV_DELEGUE_MODE", raising=False)
    else:
        monkeypatch.setenv("NOKIDO_ENV_DELEGUE_MODE", mode)
    monkeypatch.setenv("FORGE_TOKEN_CANARI", _CANARI)
    monkeypatch.setattr(h.subprocess, "Popen", _popen)
    h._PipeBackend(["cli-factice"], env={"X_ASSIGNE": "1"}).start()
    return sorted(vu.get("env") or ()), vu


def test_enforce_canari_absent(monkeypatch):
    noms, vu = _lancer(monkeypatch, "enforce")
    assert "FORGE_TOKEN_CANARI" not in noms
    assert (_CANARI in vu["env"].values()) is False
    assert "X_ASSIGNE" in noms


def test_defaut_sans_variable_liste_blanche(monkeypatch):
    noms, _vu = _lancer(monkeypatch, None)
    assert "FORGE_TOKEN_CANARI" not in noms and "X_ASSIGNE" in noms


def test_primitive_introuvable_refuse_dans_tous_les_modes(monkeypatch):
    def _introuvable():
        raise ImportError("primitive absente (test)")

    monkeypatch.setattr(h, "_charger_primitive_env", _introuvable)
    for mode in (None, "observe"):
        with pytest.raises(RuntimeError):
            _lancer(monkeypatch, mode)


def test_observation_inchange(monkeypatch):
    noms, _vu = _lancer(monkeypatch, "observe")
    assert "FORGE_TOKEN_CANARI" in noms and "X_ASSIGNE" in noms


def test_enforce_primitive_introuvable_refuse(monkeypatch):
    def _introuvable():
        raise ImportError("primitive absente (test)")

    monkeypatch.setattr(h, "_charger_primitive_env", _introuvable)
    with pytest.raises(RuntimeError):
        _lancer(monkeypatch, "enforce")


def _arbre_de(obj):
    import ast
    from pathlib import Path
    return ast.parse(Path(inspect.getsourcefile(obj)).read_text(encoding="utf-8"))


def _fonction_ast(f):
    """Noeud AST de la fonction `f` (repere par son nom et sa ligne : `start` existe dans plusieurs classes)."""
    import ast
    ligne = f.__code__.co_firstlineno
    cands = [n for n in ast.walk(_arbre_de(f)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
             and n.name == f.__name__]
    return next((n for n in cands if ligne in [n.lineno] + [d.lineno for d in n.decorator_list]), cands[0])


def _appels(noeud):
    import ast
    return {c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", None)
            for c in ast.walk(noeud) if isinstance(c, ast.Call)}


def _deplie_environ(noeud) -> bool:
    """Un dict `{**os.environ, ...}` (l'environnement entier de l'hote passe a l'enfant) ?"""
    import ast
    return any(isinstance(d, ast.Dict) and any(k is None and isinstance(v, ast.Attribute) and v.attr == "environ"
                                               for k, v in zip(d.keys, d.values)) for d in ast.walk(noeud))


def test_cablage_deux_backends():
    # 20/12 (cliquet CI-HERM-SOURCE-002) : lu sur l'ARBRE syntaxique, plus sur une sous-chaine du texte source.
    assert not _deplie_environ(_arbre_de(h)), "un backend passe encore {**os.environ} a l'enfant"
    assert "_env_enfant" in _appels(_fonction_ast(h._PipeBackend.start))
    assert "_env_enfant" in _appels(_fonction_ast(h._WinPtyBackend.start))
