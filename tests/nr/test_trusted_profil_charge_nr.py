"""NR 08/12 -- trusted_script lance LaForgeTrusted SANS profil (LogonUser + CreateProcessAsUser) : le trousseau leve
err 1312 (NO_SUCH_LOGON_SESSION) et DPAPI portee utilisateur err 2 (cle maitresse introuvable). Mesure : migrate_secrets
--depuis-coffre-machine LIVE 0/4. Choix owner « LoadUserProfile opt-in » : profil charge SEULEMENT pour une liste blanche
de scripts, SEULEMENT pour LaForgeTrusted (le bac n'a jamais de profil), decharge avant la fermeture du jeton.
"""
from __future__ import annotations

import importlib
import types

import pytest

SX = importlib.import_module("nokido_agent.app.forge_sandbox_exec")


def test_la_migration_des_secrets_demande_le_profil():
    racine = SX.Path(SX.__file__).resolve().parents[1]
    assert SX.profil_requis(str(racine / "tools" / "migrate_secrets_to_wcm.py")) is True
    assert SX.profil_requis("tools/migrate_secrets_to_wcm.py") is True


def test_un_autre_script_ne_charge_pas_de_profil():
    racine = SX.Path(SX.__file__).resolve().parents[1]
    assert SX.profil_requis(str(racine / "tools" / "forge_bump_superrepo.py")) is False
    assert SX.profil_requis(r"C:\ailleurs\tools\migrate_secrets_to_wcm.py") is False


def test_le_bac_ne_recoit_jamais_de_profil():
    with pytest.raises(SX.SandboxError):
        SX.spawn_as_sandbox("cmd /c echo x", user="LaForgeSbxOffline", charger_profil=True)


def test_charger_puis_decharger_sur_le_meme_jeton(monkeypatch):
    vus = []
    faux = types.SimpleNamespace(
        LoadUserProfile=lambda tok, info: vus.append(("load", tok, info.get("UserName"))) or "HPROF",
        UnloadUserProfile=lambda tok, h: vus.append(("unload", tok, h)),
    )
    monkeypatch.setattr(SX, "_win32profile", lambda: faux)
    h = SX._charger_profil("TOK", SX.USER_TRUSTED)
    SX._decharger_profil("TOK", h)
    assert vus == [("load", "TOK", SX.USER_TRUSTED), ("unload", "TOK", "HPROF")]


def test_un_profil_qui_ne_charge_pas_est_dit_jamais_tu(monkeypatch):
    def refuse(_tok, _info):
        raise OSError("refus")

    monkeypatch.setattr(SX, "_win32profile", lambda: types.SimpleNamespace(LoadUserProfile=refuse))
    with pytest.raises(SX.SandboxError):
        SX._charger_profil("TOK", SX.USER_TRUSTED)
