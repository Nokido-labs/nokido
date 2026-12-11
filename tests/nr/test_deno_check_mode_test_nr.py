"""NR 05/12 : aucune voie gouvernee n'EXECUTAIT un test Deno (le bac n'a pas le droit d'executer deno : WinError 5 ;
forge_deno_check ne faisait que `deno check`) -- le NR du superviseur (supervisor_disabled_frais_test.ts) ne pouvait
etre vu ni rouge ni vert. Mode `test <fichier>` : `deno test -A` sur ce fichier ; sans mode, `deno check` inchange."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_deno_check as D  # noqa: E402


def test_mode_test_execute_le_fichier():
    cmd, cible = D._commande(["test", "proxy_deno/core/x_test.ts"], "deno")
    assert cmd[:3] == ["deno", "test", "-A"] and cible.endswith("x_test.ts") and cmd[-1] == cible


def test_sans_mode_check_inchange():
    cmd, cible = D._commande(["proxy_deno/core/supervisor.ts"], "deno")
    assert cmd == ["deno", "check", cible]
    cmd, cible = D._commande([], "deno")
    assert cible.endswith("supervisor.ts") and cmd[1] == "check"
