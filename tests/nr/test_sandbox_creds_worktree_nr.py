"""NR repro CI 13/12 (job_fc32200be006, bloc 11 ; job_bd51ffa04626) : dans le worktree de preuve, le bac etait
« indisponible » -- CREDS_FILE derive de la racine du CODE (`<worktree>/sandbox/.sandbox_creds`, non versionne,
absent) alors que le meme test passe dans l'arbre principal sous le meme compte. Un worktree git lit les
identifiants du bac dans son DEPOT PRINCIPAL ; un chemin force (test, setup) reste respecte."""
from __future__ import annotations

import importlib.util
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _sbx():
    spec = importlib.util.spec_from_file_location("sbx_creds_wt", RACINE / "app" / "forge_sandbox_exec.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _worktree(tmp_path):
    """Depot principal avec ses identifiants + un worktree git (fichier `.git` -> gitdir) sans eux."""
    principal = tmp_path / "principal"
    (principal / ".git" / "worktrees" / "preuve").mkdir(parents=True)
    (principal / "sandbox").mkdir()
    (principal / "sandbox" / ".sandbox_creds").write_bytes(b"blob")
    wt = tmp_path / "preuve" / "worktree"
    (wt / "sandbox").mkdir(parents=True)
    (wt / ".git").write_text("gitdir: %s\n" % (principal / ".git" / "worktrees" / "preuve").as_posix(),
                             encoding="utf-8")
    return principal, wt


def test_un_worktree_lit_les_identifiants_du_depot_principal(tmp_path, monkeypatch):
    sbx = _sbx()
    principal, wt = _worktree(tmp_path)
    monkeypatch.setattr(sbx, "ROOT", wt)
    monkeypatch.setattr(sbx, "CREDS_FILE", wt / "sandbox" / ".sandbox_creds")
    monkeypatch.delenv("LAFORGE_SANDBOX_CREDS", raising=False)
    assert sbx._fichier_creds() == principal / "sandbox" / ".sandbox_creds"


def test_un_depot_principal_garde_ses_propres_identifiants(tmp_path, monkeypatch):
    sbx = _sbx()
    principal, _wt = _worktree(tmp_path)
    monkeypatch.setattr(sbx, "ROOT", principal)
    monkeypatch.setattr(sbx, "CREDS_FILE", principal / "sandbox" / ".sandbox_creds")
    monkeypatch.delenv("LAFORGE_SANDBOX_CREDS", raising=False)
    assert sbx._fichier_creds() == principal / "sandbox" / ".sandbox_creds"


def test_un_chemin_force_n_est_jamais_remplace_par_le_depot_principal(tmp_path, monkeypatch):
    sbx = _sbx()
    _principal, wt = _worktree(tmp_path)
    force = tmp_path / "ailleurs" / ".sandbox_creds"
    monkeypatch.setattr(sbx, "ROOT", wt)
    monkeypatch.setattr(sbx, "CREDS_FILE", force)
    monkeypatch.delenv("LAFORGE_SANDBOX_CREDS", raising=False)
    assert sbx._fichier_creds() == force, "absent mais force : l'erreur doit nommer CE chemin"


def test_sans_depot_principal_lisible_le_chemin_local_reste_nomme(tmp_path, monkeypatch):
    sbx = _sbx()
    wt = tmp_path / "isole"
    (wt / "sandbox").mkdir(parents=True)
    (wt / ".git").write_text("gitdir: %s\n" % (tmp_path / "nulle_part").as_posix(), encoding="utf-8")
    monkeypatch.setattr(sbx, "ROOT", wt)
    monkeypatch.setattr(sbx, "CREDS_FILE", wt / "sandbox" / ".sandbox_creds")
    monkeypatch.delenv("LAFORGE_SANDBOX_CREDS", raising=False)
    assert sbx._fichier_creds() == wt / "sandbox" / ".sandbox_creds"
