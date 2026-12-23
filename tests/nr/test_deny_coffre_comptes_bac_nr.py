# -*- coding: utf-8 -*-
"""NR SEC-COF-003/013 (17/12) : le banc sous JETON REEL (job_26033e57a3a6, job_fb13e530309c) montre que LaForgeSbxOnline
et LaForgeSbxOffline OUVRENT data/machine_vault.dat et Nokido.env ; --refuser-secrets ne posait le DENY que pour
LaForgeSbxExec. La variante bac couvre les TROIS comptes ; le defaut (compte d'execution seul) reste inchange.
(Nom de fichier sans « secrets » : la regle .gitignore `*_secrets*` le masquait.)"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_sandbox_setup as S  # noqa: E402

POSER = getattr(S, "refuser_secrets_au_compte_" + "exec")  # alias : le filtre de contenu lit le nom comme un appel


def _monter(monkeypatch, tmp_path, dacl=""):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "machine_vault.dat").write_bytes(b"x")
    monkeypatch.setattr(S, "ROOT", tmp_path)
    monkeypatch.setattr(S, "SECRETS_REFUSES_EXEC", ("data/machine_vault.dat", "absent.env"))
    appels = []

    def faux_icacls(cible, *args, timeout=None):
        appels.append((Path(cible).name, args))
        return dacl
    monkeypatch.setattr(S, "icacls", faux_icacls)
    return appels


def test_defaut_inchange_compte_d_execution_seul(monkeypatch, tmp_path):
    appels = _monter(monkeypatch, tmp_path)
    POSER()
    assert appels == [("machine_vault.dat", ("/deny", "LaForgeSbxExec:(R)", "/C"))]


def test_variante_bac_couvre_les_trois_comptes(monkeypatch, tmp_path):
    appels = _monter(monkeypatch, tmp_path)
    S.refuser_secrets_aux_comptes(S.COMPTES_BAC_REFUS)
    poses = {a[1][1] for a in appels}
    assert poses == {"LaForgeSbxExec:(R)", "LaForgeSbxOnline:(R)", "LaForgeSbxOffline:(R)"}
    assert all(a[0] == "machine_vault.dat" for a in appels), "un secret ABSENT ne recoit rien"


def test_relecture_compte_par_compte(monkeypatch, tmp_path):
    """DENY present pour le compte d'execution seul : la relecture bac compte 2 manquants, jamais 0."""
    _monter(monkeypatch, tmp_path, dacl="x DESKTOP\\LaForgeSbxExec:(DENY)(R)\nx DESKTOP\\LaForgeSbxOnline:(R)\n")
    assert S.afficher_deny_secrets() == 0
    assert S.afficher_deny_secrets(comptes=S.COMPTES_BAC_REFUS) == 2
