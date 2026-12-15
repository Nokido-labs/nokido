"""NR — audit Copilot 12/12 (exec) + EXG-C15 : `juge_code` executait le code ecrit par un modele distant sous le
compte du banc ; couper `socket` en Python ne l'isolait pas. Hors compte du bac : INCONNU (NonSupporte), jamais un
faux 0 ni une execution."""
import getpass
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_free_tier_census as census  # noqa: E402

ITEM = {"fonction": "f", "tests": [[[1], 2]]}
TEXTE = "```python\ndef f(x):\n    return x + 1\n```"


def test_hors_bac_rien_ne_s_execute(monkeypatch):
    lances = []
    monkeypatch.setattr(getpass, "getuser", lambda: "user")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: lances.append(a))
    with pytest.raises(census.NonSupporte, match="hors compte du bac"):
        census.juge_code(ITEM, TEXTE)
    assert lances == [], "le code du modele ne doit pas etre lance hors du bac"


def test_sous_compte_du_bac_le_juge_tourne(monkeypatch):
    monkeypatch.setattr(getpass, "getuser", lambda: "LaForgeSbxExec")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 0})())
    assert census.juge_code(ITEM, TEXTE) is True


def test_banc_rend_inconnu_et_pas_zero(monkeypatch):
    monkeypatch.setattr(getpass, "getuser", lambda: "LaForgeTrusted")
    u = {"bancs": {}, "etat": "OK"}
    D = type("D", (), {})()
    monkeypatch.setattr(census, "_requetes", lambda nom, D: [(ITEM, {"q": 1})])
    census._banc_unite("c", "m", ["code"], u, lambda modele, req: ({"texte": TEXTE}, 0, 1), D, "t")
    b = u["bancs"]["code"]
    assert b["echantillon"] == 0 and b["reussis"] == 0 and "hors compte du bac" in b["motif"]
