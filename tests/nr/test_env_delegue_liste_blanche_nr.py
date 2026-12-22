"""NR -- SEC-COF-010 : l'environnement d'un agent DELEGUE se construit en liste BLANCHE (17/12).

Mesure 17/12 (job_c566d39e1542) : `_delegate_to_agy` construisait `env = {**os.environ, **env_slot}` puis retirait
trois cles Gemini : liste NOIRE, tout le reste de l'environnement de l'executeur (jetons, cles de fournisseurs)
atteignait AGY. Constitution : on classe par liste BLANCHE. Mesurer puis armer (comme RSP) :
  1. `environnement_delegue` rend (env, retirees) : retirees = NOMS hors liste blanche, jamais une valeur ;
  2. mode observation (EXPLICITE seulement, NOKIDO_ENV_DELEGUE_MODE=observe) : env INCHANGE, retirees journalisables ;
     defaut = enforce depuis le 18/12 (SEC-CMP-001 ; mesure job_92964eb08bd9 : 166 delegations sur 7 j heritaient de
     LAFORGE_AUTHORITY_BYPASS, LAFORGE_ALLOW_CRITICAL_WRITE, LAFORGE_APPLIER_ARMED, FORGE_DEV_MODE...) ;
  3. mode enforce (NOKIDO_ENV_DELEGUE_MODE=enforce) : un secret canari de la base n'atteint pas l'enfant, les
     variables systeme et le profil du slot si ;
  4. valeur inattendue de l'interrupteur -> enforce (fail-closed : une faute de frappe ne rouvre jamais l'heritage) ;
  5. les cles du slot ne sont jamais comptees retirees ;
  6. cablage : `_delegate_to_agy` passe par `environnement_delegue`, plus de `{**_os.environ, **env_slot}`.
"""
# pylint: disable=protected-access,wrong-import-position,import-error  # NR de l'interne de l'executeur
import inspect
import sys
from pathlib import Path

ROOT_DEPOT = Path(__file__).resolve().parents[2]
for _p in (ROOT_DEPOT / "tools", ROOT_DEPOT / "app", ROOT_DEPOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as fte  # noqa: E402

_CANARI = "valeur-canari-ne-doit-jamais-sortir"
BASE = {
    "PATH": r"C:\Windows\System32",
    "SYSTEMROOT": r"C:\Windows",
    "TEMP": r"C:\Temp",
    "FORGE_TOKEN_CANARI": _CANARI,
    "MISTRAL_API_KEY": _CANARI,
}
SLOT = {"USERPROFILE": r"C:\profils\agy_1", "HOME": r"C:\profils\agy_1", "GEMINI_CLI_HOME": r"C:\profils\agy_1"}


def test_enforce_canari_absent_systeme_et_slot_presents(monkeypatch):
    monkeypatch.setenv("NOKIDO_ENV_DELEGUE_MODE", "enforce")
    env, retirees = fte.environnement_delegue(SLOT, base=BASE)
    assert "FORGE_TOKEN_CANARI" not in env and "MISTRAL_API_KEY" not in env
    assert _CANARI not in env.values()
    assert env["PATH"] == BASE["PATH"] and env["SYSTEMROOT"] == BASE["SYSTEMROOT"]
    for k, v in SLOT.items():
        assert env[k] == v
    assert set(retirees) == {"FORGE_TOKEN_CANARI", "MISTRAL_API_KEY"}


def test_defaut_sans_variable_est_enforce(monkeypatch):
    monkeypatch.delenv("NOKIDO_ENV_DELEGUE_MODE", raising=False)
    assert fte.mode_env_delegue() == "enforce"
    env, _retirees = fte.environnement_delegue(SLOT, base={**BASE, "LAFORGE_AUTHORITY_BYPASS": "1"})
    assert _CANARI not in env.values() and "LAFORGE_AUTHORITY_BYPASS" not in env


def test_observation_env_inchange(monkeypatch):
    monkeypatch.setenv("NOKIDO_ENV_DELEGUE_MODE", "observe")
    env, retirees = fte.environnement_delegue(SLOT, base=BASE)
    assert env == {**BASE, **SLOT}
    assert set(retirees) == {"FORGE_TOKEN_CANARI", "MISTRAL_API_KEY"}


def test_retirees_noms_jamais_valeurs(monkeypatch):
    monkeypatch.setenv("NOKIDO_ENV_DELEGUE_MODE", "enforce")
    _env, retirees = fte.environnement_delegue(SLOT, base=BASE)
    assert all(_CANARI not in r for r in retirees)


def test_valeur_inattendue_donne_enforce(monkeypatch):
    for valeur in ("ENFORCEX", "observ", "off", "0", ""):
        monkeypatch.setenv("NOKIDO_ENV_DELEGUE_MODE", valeur)
        assert fte.mode_env_delegue() == "enforce", valeur
    monkeypatch.setenv("NOKIDO_ENV_DELEGUE_MODE", " Observe ")
    assert fte.mode_env_delegue() == "observe"


def test_cles_du_slot_jamais_retirees(monkeypatch):
    monkeypatch.setenv("NOKIDO_ENV_DELEGUE_MODE", "enforce")
    base = {**BASE, "USERPROFILE": r"C:\Users\owner"}
    env, retirees = fte.environnement_delegue(SLOT, base=base)
    assert "USERPROFILE" not in retirees
    assert env["USERPROFILE"] == SLOT["USERPROFILE"]


def test_cablage_delegate_to_agy():
    # 20/12 (cliquet CI-HERM-SOURCE-002) : lu sur l'ARBRE syntaxique, plus sur une sous-chaine du texte source.
    import ast
    from pathlib import Path
    f = fte._delegate_to_agy
    arbre = ast.parse(Path(inspect.getsourcefile(f)).read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == f.__name__)
    appels = {c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", None)
              for c in ast.walk(fn) if isinstance(c, ast.Call)}
    assert "environnement_delegue" in appels
    assert not any(isinstance(d, ast.Dict) and any(k is None and isinstance(v, ast.Attribute) and v.attr == "environ"
                                                   for k, v in zip(d.keys, d.values)) for d in ast.walk(fn)), (
        "_delegate_to_agy passe encore {**os.environ, ...} a l'enfant")
