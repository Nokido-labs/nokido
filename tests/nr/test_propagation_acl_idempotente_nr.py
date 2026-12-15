"""NR : le provisionnement ne repasse pas icacls /T sur un arbre dont la racine porte deja l'ACE heritable.

Owner 12/12 « toujours en cours, c'est pas normal » : 3 passes /T par provisionnement (workspace 2181 s, sandbox
3050 s, depot entier > 50 min) sur des fichiers deja regles ; et le /T reecrivait l'ACE en dur sur les artefacts
retires de l'heritage (EXG-C15)."""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_sandbox_setup as setup  # noqa: E402

SORTIE = ("C:\\x PC\\LaForgeSandboxUsers:(OI)(CI)(M)\n"
          "    BUILTIN\\Administrateurs:(I)(OI)(CI)(F)\n"
          "    PC\\LaForgeTrusted:(I)(OI)(CI)(M)\n"
          "1 fichiers correctement traites")


def _icacls_lecture(monkeypatch, sortie=SORTIE, rc=0):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=sortie, returncode=rc))


def test_ace_explicite_reconnue(monkeypatch):
    _icacls_lecture(monkeypatch)
    assert setup.ace_heritable_presente("C:\\x", "LaForgeSandboxUsers", "M")


def test_ace_heritee_ne_compte_pas(monkeypatch):
    _icacls_lecture(monkeypatch)
    assert not setup.ace_heritable_presente("C:\\x", "LaForgeTrusted", "M")


def test_droits_differents_ne_comptent_pas(monkeypatch):
    _icacls_lecture(monkeypatch)
    assert not setup.ace_heritable_presente("C:\\x", "LaForgeSandboxUsers", "RX")


def test_illisible_donne_faux(monkeypatch):
    _icacls_lecture(monkeypatch, sortie="", rc=2)
    assert not setup.ace_heritable_presente("C:\\absent", "LaForgeSandboxUsers", "M")


def test_propager_evite_la_passe_si_deja_heritable(monkeypatch):
    appels = []
    monkeypatch.setattr(setup, "ace_heritable_presente", lambda *a: True)
    monkeypatch.setattr(setup, "icacls", lambda *a, **k: appels.append(a))
    monkeypatch.setattr(sys, "argv", ["forge_sandbox_setup.py"])
    assert setup.propager("C:\\x", "G", "M") is False
    assert appels == []


def test_propager_lance_la_passe_si_absente(monkeypatch):
    appels = []
    monkeypatch.setattr(setup, "ace_heritable_presente", lambda *a: False)
    monkeypatch.setattr(setup, "icacls", lambda *a, **k: appels.append(a))
    monkeypatch.setattr(sys, "argv", ["forge_sandbox_setup.py"])
    assert setup.propager("C:\\x", "G", "M") is True
    assert appels and "/T" in appels[0] and "G:(OI)(CI)(M)" in appels[0]


def test_repropager_force_la_passe(monkeypatch):
    appels = []
    monkeypatch.setattr(setup, "ace_heritable_presente", lambda *a: True)
    monkeypatch.setattr(setup, "icacls", lambda *a, **k: appels.append(a))
    monkeypatch.setattr(sys, "argv", ["forge_sandbox_setup.py", "--repropager"])
    assert setup.propager("C:\\x", "G", "M") is True and appels


def test_set_acls_ne_parcourt_plus_workspace_a_part(monkeypatch, tmp_path):
    cibles = []
    monkeypatch.setattr(setup, "WORKSPACE", tmp_path / "sandbox" / "workspace")
    monkeypatch.setattr(setup, "SANDBOX_DIR", tmp_path / "sandbox")
    monkeypatch.setattr(setup, "RUN_TMP", tmp_path / ".run_tmp")
    monkeypatch.setattr(setup, "ROOT", tmp_path)
    monkeypatch.setattr(setup, "propager", lambda cible, *a, **k: cibles.append(Path(cible).name))
    monkeypatch.setattr(setup, "icacls", lambda cible, *a, **k: cibles.append("icacls:" + Path(cible).name))
    monkeypatch.setattr(setup, "ace_heritable_presente", lambda *a: True)
    monkeypatch.setattr(setup, "_acls_python", lambda *a, **k: None)
    setup.set_acls()
    assert "workspace" not in cibles and "icacls:workspace" not in cibles
    assert "sandbox" in cibles
