# -*- coding: utf-8 -*-
"""NR 17/12 : le garde des jetons de caviardage BLOQUE sur le code et les donnees, avertit sur la doc.

Vecu 17/12 : 33e203e60 (lot AGY) a embarque le jeton d'adresse interne caviardee comme `host` d'un test -- le garde,
en OBSERVATION depuis le
26/10, n'a fait qu'avertir. Bruit mesure avant promotion : 6 declenchements sur 4423 commits rejoues
(job_c9a0f528c143), dont 1 test legitime (marqueur de ligne `caviardage-ok`)."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
JETON = "[" + "IP_INTERNAL_1" + "]"  # assemble : ce fichier ne porte lui-meme aucun jeton ajoute


@pytest.fixture(name="gate")
def _gate():
    """Module forge_git_gate charge par son chemin."""
    spec = importlib.util.spec_from_file_location("nr_gate_caviardage", ROOT / "tools/forge_git_gate.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _diff(fichier: str, ajout: str, retrait: str = "") -> str:
    lignes = ["diff --git a/%s b/%s" % (fichier, fichier), "--- a/" + fichier, "+++ b/" + fichier, "@@ -1 +1 @@"]
    if retrait:
        lignes.append("-" + retrait)
    lignes.append("+" + ajout)
    return "\n".join(lignes) + "\n"


def _avec_diff(gate, monkeypatch, texte):
    monkeypatch.setattr(gate, "_git", lambda args: SimpleNamespace(stdout=texte, returncode=0))


def test_jeton_ajoute_dans_du_code_bloque(gate, monkeypatch, capsys):
    """Un jeton ajoute dans un .py : 1 (bloque), le fichier nomme."""
    _avec_diff(gate, monkeypatch, _diff("tests/nr/test_x_nr.py", 'host = "%s"' % JETON))
    assert gate._jetons_caviardage_gate(["tests/nr/test_x_nr.py"]) == 1
    assert "test_x_nr.py" in capsys.readouterr().out


def test_jeton_dans_une_donnee_json_bloque(gate, monkeypatch):
    """Les donnees (.json, .toml) bloquent aussi : le jeu de reference du 17/12 en portait trois."""
    _avec_diff(gate, monkeypatch, _diff("docs/rapports/golden.json", '"r": "http://%s:8766"' % JETON))
    assert gate._jetons_caviardage_gate(["docs/rapports/golden.json"]) == 1


def test_jeton_dans_la_doc_avertit_seulement(gate, monkeypatch, capsys):
    """Un .md avertit (une revue peut citer un jeton) : 0, mais le dit."""
    _avec_diff(gate, monkeypatch, _diff("docs/revue.md", "adresse %s vue au journal" % JETON))
    assert gate._jetons_caviardage_gate(["docs/revue.md"]) == 0
    assert "warn" in capsys.readouterr().out


def test_marqueur_de_ligne_exempte_le_test_legitime(gate, monkeypatch):
    """`caviardage-ok` sur la ligne : test qui manipule volontairement un texte caviarde -> 0."""
    _avec_diff(gate, monkeypatch, _diff("tests/nr/test_tray_nr.py", 'texte = "%s"  # caviardage-ok' % JETON))
    assert gate._jetons_caviardage_gate(["tests/nr/test_tray_nr.py"]) == 0


def test_jeton_deplace_n_est_pas_ajoute(gate, monkeypatch):
    """Ligne reformulee qui garde un jeton deja present : rien d'ajoute -> 0."""
    _avec_diff(gate, monkeypatch, _diff("tests/nr/test_x_nr.py", 'h = "%s"  # neuf' % JETON, 'h = "%s"' % JETON))
    assert gate._jetons_caviardage_gate(["tests/nr/test_x_nr.py"]) == 0


def test_caviardage_est_derogeable_avec_trace(gate):
    """Comme ts/ps1 : derogation nommee et tracee (jamais --no-verify, qui desarme le scan de secrets)."""
    assert "caviardage" in gate._DEROGEABLES
