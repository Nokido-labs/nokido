"""NR 15/12 -- REL-NOTES : un commit d'integration garde le sujet et les notes `Changelog:` de sa livraison.

Mesure 15/12 (section 449d948ac..4a3219291) : 6 integrations rangees en « Autres » sous « integre(...): livraison »,
le trailer `Changelog: Security: ...` de 5cb7fe36d perdu. Desormais : `forge_merge_gate._resume_source` lit le sujet
source et les trailers de alpha..sha, `message_reconciliation` les reporte, `forge_changelog.rubrique` range par le
type du sujet source.
"""
# pylint: disable=missing-function-docstring,redefined-outer-name
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(os.environ.get("NR_RACINE_CODE") or Path(__file__).resolve().parents[2])


def _charger(nom, rel):
    spec = importlib.util.spec_from_file_location(nom, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nom] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def cl(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    return _charger("forge_changelog_integ_nr", "tools/forge_changelog.py")


@pytest.fixture
def mg(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    monkeypatch.syspath_prepend(str(ROOT / "app"))
    return _charger("forge_merge_gate_integ_nr", "tools/forge_merge_gate.py")


def test_integration_rangee_par_le_type_du_sujet_source(cl):
    nom, ligne = cl.rubrique("integre(OAUTH_x): feat(promotion): preuve signee exigee (lot 1) "
                             "(reconcilie 5cb7fe36d, fichiers nommes seuls)")
    assert nom != cl.AUTRES and "**promotion**" in ligne and "preuve signee exigee (lot 1)" in ligne


def test_integration_livraison_seule_reste_dans_autres(cl):
    nom, _ = cl.rubrique("integre(OAUTH_x): livraison (reconcilie abc1234, fichiers nommes seuls)")
    assert nom == cl.AUTRES


def test_sujet_ordinaire_inchange(cl):
    assert cl.rubrique("fix(hub): x") == cl.rubrique("fix(hub): x") and cl.rubrique("fix(hub): x")[0] != cl.AUTRES


def test_message_reporte_les_notes(mg):
    msg = mg.message_reconciliation("5cb7fe36d", "A", "feat(p): y", ["Security: signed proof required"])
    tete, corps = msg.split("\n\n", 1)
    assert tete == "integre(A): feat(p): y (reconcilie 5cb7fe36d, fichiers nommes seuls)"
    assert corps == "Changelog: Security: signed proof required"
    assert "\n" not in mg.message_reconciliation("s", "A", "", [])


def _git(d, *a):
    subprocess.run(["git", "-c", "user.name=nr", "-c", "user.email=nr@example.invalid", *a], cwd=d, check=True,
                   capture_output=True, text=True, encoding="utf-8", errors="replace")


def test_resume_source_lit_sujet_et_trailers_de_la_livraison(mg, tmp_path):
    d = tmp_path / "depot"
    d.mkdir()
    _git(d, "init", "-q", "-b", "alpha")
    (d / "a.txt").write_text("a", encoding="utf-8")
    _git(d, "add", "a.txt")
    _git(d, "commit", "-q", "-m", "init\n\nChangelog: Ancien: deja publie")
    _git(d, "checkout", "-q", "-b", "chantier")
    (d / "b.txt").write_text("b", encoding="utf-8")
    _git(d, "add", "b.txt")
    _git(d, "commit", "-q", "-m", "test(x): rouge\n\nChangelog: aucun")
    (d / "c.txt").write_text("c", encoding="utf-8")
    _git(d, "add", "c.txt")
    _git(d, "commit", "-q", "-m", "feat(x): vert\n\nChangelog: Security: signed proof")
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=d, capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stdout.strip()
    sujet, notes = mg._resume_source(sha, d)  # pylint: disable=protected-access
    assert sujet == "feat(x): vert"
    assert notes == ["Security: signed proof"]   # « aucun » ecarte, alpha (deja publie) hors plage


def test_resume_source_illisible_dit_et_rend_vide(mg, tmp_path, capsys):
    d = tmp_path / "vide"
    d.mkdir()
    _git(d, "init", "-q", "-b", "alpha")
    assert mg._resume_source("0" * 40, d) == ("", [])  # pylint: disable=protected-access
    assert "illisible" in capsys.readouterr().err
