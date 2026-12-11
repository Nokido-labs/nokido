"""NR 16/11 : `forge_veille_clone_ingest.py --help` lancait la campagne.

Mesure (job_691fd529b1b8) : sans argparse, `--help` n'etait pas reconnu ; main() declarait un besoin RAM,
cedait la priorite puis chargeait le registre complet et commencait a cloner/ingerer (60 s, 1,6 Go d'I/O)
avant d'etre tue par le delai de l'appelant. Une demande d'aide ne doit RIEN declencher.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import forge_veille_clone_ingest as vci  # noqa: E402


class _Arret(Exception):
    """Leve par le faux registre : la campagne s'arrete la, le verdict tombe sur l'assertion."""


@pytest.mark.parametrize("drapeau", ["--help", "-h"])
def test_aide_ne_declenche_rien(monkeypatch, capsys, drapeau):
    appels = []

    def _registre(*a, **k):
        appels.append("registre")
        raise _Arret()

    monkeypatch.setattr(vci, "_declarer_besoin_ram", lambda *a, **k: appels.append("ram"))
    monkeypatch.setattr(vci, "_ceder_la_priorite", lambda *a, **k: appels.append("priorite"))
    monkeypatch.setattr(vci, "charger_cibles", _registre)
    monkeypatch.setattr(sys, "argv", ["forge_veille_clone_ingest.py", drapeau])
    rc = None
    try:
        rc = vci.main()
    except _Arret:
        pass
    assert appels == [], "l'aide a declenche : %s" % appels
    assert rc == 0
    assert "usage" in capsys.readouterr().out.lower()
