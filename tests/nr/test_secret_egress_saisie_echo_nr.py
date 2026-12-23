"""NR -- forge_secret_egress_gate refuse la saisie EN ECHO d'un secret (owner 17/12, actions sensibles).

Premier cas paye : `forge_secrets set` lisait le PAT par input(). Le garde attrape la famille, pas l'occurrence."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_secret_egress_gate as g  # noqa: E402


def _trouves(src):
    return g.analyser_source(src, "x.py")


def test_input_pour_un_secret_est_signale():
    t = _trouves('v = input(f"Valeur pour {cle}: ")\n')
    assert t and "saisie-en-echo" in str(t)


def test_input_jeton_signale():
    assert _trouves('t = input("GitHub token : ")\n')


def test_getpass_n_est_pas_signale():
    assert not _trouves('import getpass\nv = getpass.getpass("Valeur pour X : ")\n')


def test_input_banal_n_est_pas_signale():
    assert not _trouves('r = input("Continuer ? [o/N] ")\n')


def test_le_depot_n_a_plus_de_saisie_en_echo():
    trouves = [x for x in g.analyser([ROOT / "app", ROOT / "tools"]) if "saisie-en-echo" in str(x)]
    assert not trouves, trouves
