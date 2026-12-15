"""NR EXG-C15 (12/12) -- ollama n'est plus une voie de sortie du bac.

Mesure job_a6475d944b5e : depuis LaForgeSbxOffline, POST :11434/api/pull vers un hote arbitraire -> ollama tentait
HTTPS vers cet hote sous son propre compte. La sortie d'ollama.exe est coupee par le pare-feu (le loopback reste servi)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_sandbox_setup as fs  # noqa: E402


def _capture(monkeypatch, chemins):
    scripts = []
    monkeypatch.setattr(fs, "ps", lambda script, env=None, check=True, timeout=None: scripts.append(script))
    monkeypatch.setattr(fs, "chemins_ollama", lambda: chemins)
    return scripts


def test_couper_pose_une_regle_sortante_par_binaire(monkeypatch):
    scripts = _capture(monkeypatch, [r"C:\o\ollama.exe", r"D:\autre\ollama.exe"])
    assert fs.sortie_ollama(couper=True) == 0
    assert "Remove-NetFirewallRule" in scripts[0], "idempotent : anciennes regles retirees d'abord"
    regles = [s for s in scripts if "New-NetFirewallRule" in s]
    assert len(regles) == 2
    for s in regles:
        assert "-Direction Outbound" in s and "-Action Block" in s and "-Program" in s


def test_ouvrir_retire_sans_reposer(monkeypatch):
    scripts = _capture(monkeypatch, [r"C:\o\ollama.exe"])
    assert fs.sortie_ollama(couper=False) == 0
    assert not any("New-NetFirewallRule" in s for s in scripts)


def test_binaire_introuvable_echec_dit(monkeypatch, capsys):
    _capture(monkeypatch, [])
    assert fs.sortie_ollama(couper=True) == 1
    assert "NON posee" in capsys.readouterr().out


def test_provisionnement_complet_coupe_la_sortie(monkeypatch):
    import sys
    import tools.forge_sandbox_setup as setup

    calls = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "argv", ["forge_sandbox_setup.py"])
    monkeypatch.setattr(setup, "is_admin", lambda: True)
    monkeypatch.setattr(setup, "sortie_ollama", lambda *, couper: calls.append(couper) or 0)
    for fn in (
        "ensure_user",
        "ensure_trusted_user",
        "ensure_group",
        "ensure_trusted_group",
        "grant_batch_logon",
        "save_creds",
        "refuser_secrets_au_compte_exec",
        "set_firewall",
        "set_acls",
        "set_trusted_acls",
        "proteger_artefacts_de_confiance",
        "preparer_conteneur_si_actif",
        "verrouiller_creds",
        "status",
    ):
        monkeypatch.setattr(setup, fn, lambda *_a, **_kw: None)

    rc = setup.main()
    assert rc == 0
    assert calls == [True]
