"""NR EXG-C16 G1 : charger_profil ouvert a LaForgeSbxExec (profil AppContainer du lanceur), jamais aux autres comptes
du bac. Sans profil Windows, CreateProcess en conteneur = erreur 2 (job_b31962090f24)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import forge_sandbox_exec as SX  # noqa: E402


class _PasseLeGarde(Exception):
    pass


def _arret_apres_garde(monkeypatch):
    def stop(_command):
        raise _PasseLeGarde
    monkeypatch.setattr(SX, "check_bios_access", stop)


@pytest.mark.parametrize("compte", [SX.USER_EXEC, SX.USER_TRUSTED])
def test_profil_accepte_pour_exec_et_trusted(monkeypatch, compte):
    _arret_apres_garde(monkeypatch)
    with pytest.raises(_PasseLeGarde):
        SX.spawn_as_sandbox("cmd /c echo x", user=compte, charger_profil=True)


@pytest.mark.parametrize("compte", [SX.USER_OFFLINE, SX.USER_ONLINE])
def test_profil_refuse_aux_autres_comptes_du_bac(monkeypatch, compte):
    _arret_apres_garde(monkeypatch)
    with pytest.raises(SX.SandboxError, match="charger_profil refuse"):
        SX.spawn_as_sandbox("cmd /c echo x", user=compte, charger_profil=True)
