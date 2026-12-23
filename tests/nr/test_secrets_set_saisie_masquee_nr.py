"""NR -- `nokido-secrets set` lit la valeur en saisie MASQUEE (getpass), jamais par input() en echo.

Constat 17/12 (depot du PAT Copilot dedie) : `set` faisait `input("Valeur pour ...")`, le secret s'affichait en
clair dans le terminal de l'owner et dans son historique de defilement."""
import builtins
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

import forge_secrets as fs  # noqa: E402


def _lancer(monkeypatch, saisie):
    poses = {}
    monkeypatch.setattr(sys, "argv", ["nokido-secrets", "set", "-k", "NR_CLE_FACTICE"])
    monkeypatch.setattr(fs, "set_secret", lambda k, v: poses.update({k: v}) or True)
    monkeypatch.setattr(builtins, "input", lambda *_a, **_k: (_ for _ in ()).throw(
        AssertionError("input() en echo interdit pour un secret")))
    import getpass
    monkeypatch.setattr(getpass, "getpass", lambda *_a, **_k: saisie)
    rc = fs.main()
    return rc, poses


def test_set_passe_par_getpass(monkeypatch):
    rc, poses = _lancer(monkeypatch, "  valeur-factice  ")
    assert rc == 0
    assert poses == {"NR_CLE_FACTICE": "valeur-factice"}


def test_set_valeur_vide_refusee(monkeypatch, capsys):
    rc, poses = _lancer(monkeypatch, "   ")
    assert poses == {}, "une saisie vide ne doit jamais ecraser un secret"
    assert rc != 0
    assert "vide" in capsys.readouterr().out.lower()
