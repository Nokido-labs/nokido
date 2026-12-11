"""NR 21/11 -- le rejeu du contrat `tests_verts` rend le MESSAGE d'echec, pas seulement le nom du test.

Mesure : S1-bis (AGY job_5a80583b) recale « 2/3 NR rouges » avec les seuls noms ; AGY ne peut pas lancer pytest, il ne
savait pas QUOI corriger (cause reelle : `assert 0 == 1`, alerte non emise). La cause porte desormais, par test en echec,
la premiere ligne du message JUnit (bornee) : le delegue recoit de quoi corriger sans executer.
"""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as T  # noqa: E402


def test_cause_rouge_porte_le_message_d_assertion(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "_palier_pression", lambda: "NORMAL")
    (tmp_path / "test_faux_zz.py").write_text(
        "def test_alerte_emise():\n    alertes = []\n    assert len(alertes) == 1, 'alerte owner non emise'\n",
        encoding="utf-8")
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")   # borne : tmp_path est sous le depot en CI
    vu = tmp_path / "inipath.txt"
    (tmp_path / "conftest.py").write_text(
        "def pytest_configure(config):\n    open(%r, 'w', encoding='utf-8').write(str(config.inipath))\n" % str(vu),
        encoding="utf-8")
    etat, cause = T._rejouer_contrat_tests(str(tmp_path), ["test_faux_zz.py"])
    assert Path(vu.read_text(encoding="utf-8")).resolve() == (tmp_path / "pytest.ini").resolve(), vu.read_text("utf-8")
    assert etat == "ROUGE", cause
    assert "test_alerte_emise" in cause and "alerte owner non emise" in cause, cause
