from pathlib import Path
from unittest.mock import patch
import pytest

from nokido_agent.app.forge_secret_guard import SecretGuardViolation, assert_can_read


REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "filename",
    [
        "credentials.json",
        ".mcp.json",
        "client_secret.json",
        "settings.local.json",
    ],
)
def test_sensitive_filenames_refused_even_if_git_tracked(filename, tmp_path):
    target = tmp_path / filename
    target.write_text("{}", encoding="utf-8")
    with patch("nokido_agent.app.forge_secret_guard._is_git_tracked", return_value=True):
        with pytest.raises(SecretGuardViolation):
            assert_can_read(target, agent="test_agent", ring=2)


def test_sensitive_filenames_refused_even_if_git_tracked_non_exempt_extension(tmp_path):
    target = tmp_path / "credentials.json"
    target.write_text("{}", encoding="utf-8")
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        with pytest.raises(SecretGuardViolation):
            assert_can_read(target, agent="test_agent", ring=2)


def test_tracked_forge_secrets_py_is_readable():
    target = REPO_ROOT / "app" / "forge_secrets.py"
    assert_can_read(target, agent="test_agent", ring=2)


def test_untracked_secret_notes_yml_is_refused(tmp_path):
    target = tmp_path / "secret_notes.yml"
    target.write_text("key: value\n", encoding="utf-8")
    with pytest.raises(SecretGuardViolation):
        assert_can_read(target, agent="test_agent", ring=2)


def test_tracked_forge_secrets_py_readable_with_relative_path(monkeypatch):
    # Entree 1 : chemin RELATIF depuis la racine du depot.
    monkeypatch.chdir(REPO_ROOT)
    assert_can_read("app/forge_secrets.py", agent="test_agent", ring=2)


def test_tracked_forge_secrets_py_readable_with_absolute_path():
    # Entree 2 : meme fichier, chemin ABSOLU.
    assert_can_read(REPO_ROOT / "app" / "forge_secrets.py", agent="test_agent", ring=2)


def test_tracked_py_symlink_to_env_is_refused(tmp_path, monkeypatch):
    # Entree 3 : un .py suivi qui pointe vers un .env factice doit etre REFUSE
    # (le nom RESOLU est un .env). Skip propre si Windows interdit les liens.
    import os
    fake_env = tmp_path / "fake.env"
    fake_env.write_text("FAKE=1\n", encoding="utf-8")
    link = tmp_path / "innocent_module.py"
    try:
        os.symlink(fake_env, link)
    except (OSError, NotImplementedError):
        pytest.skip("lien symbolique interdit sur cette machine")
    with patch("nokido_agent.app.forge_secret_guard._is_git_tracked", return_value=True):
        with pytest.raises(SecretGuardViolation):
            assert_can_read(link, agent="test_agent", ring=2)


def test_lien_au_nom_anodin_vers_cible_protegee_est_refuse(tmp_path, monkeypatch):
    """Revue du 19/11 : la cible RESOLUE est jugee aussi, pas seulement les noms « jamais exemptes ».

    La resolution du lien est SIMULEE : le cas s'execute aussi la ou Windows interdit les liens symboliques
    (le test precedent y est saute, donc n'y prouve rien). La cible `secret_notes.yml` est protegee par le
    socle sans figurer dans la liste « jamais exemptee » : c'est le trou que ce test ferme.
    """
    from nokido_agent.app.forge_secret_guard import is_protected_path

    cible = tmp_path / "secret_notes.yml"
    cible.write_text("key: value\n", encoding="utf-8")
    lien = tmp_path / "innocent_module.py"
    lien.write_text("", encoding="utf-8")
    assert is_protected_path(cible), "precondition : la cible est protegee par le socle"
    assert not is_protected_path(lien), "precondition : le nom du lien est anodin"
    vraie_resolution = Path.resolve

    def resolution_simulee(self, *args, **kwargs):
        if self.name == lien.name:
            return vraie_resolution(cible, *args, **kwargs)
        return vraie_resolution(self, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", resolution_simulee)
    with pytest.raises(SecretGuardViolation):
        assert_can_read(lien, agent="test_agent", ring=2)
