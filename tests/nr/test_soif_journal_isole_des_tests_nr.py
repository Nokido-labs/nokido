"""NR 02/12 : le journal de la soif portait, comme DERNIERE ligne reelle, « PISTES lancees (4) pour lacune k864 :
['wj_x', 'wj_x', 'wj_x', 'wj_x'] » (30/11 17:12, heure du gate du lot soif) : test_soif_pistes_methodes_nr ecrivait
dans logs/epistemic_daemon.log du depot. Un lecteur du journal (owner, medecin, Claude) prenait ce faux pour un cycle
vivant. Sous pytest, `_journal` n'ecrit jamais dans le journal de l'organe, ni dans le repli C:/tmp."""
from pathlib import Path

from nokido_agent.tools import forge_epistemic_daemon as dm


def test_journal_sous_pytest_ne_touche_pas_le_journal_reel(monkeypatch, tmp_path):
    monkeypatch.setattr(dm, "ROOT", tmp_path)
    repli = Path(r"C:/tmp/epistemic_daemon.log")
    avant = repli.stat().st_size if repli.exists() else None
    dm._journal("PISTES lancees (1) pour lacune test : ['wj_x']")
    assert not (tmp_path / "logs" / "epistemic_daemon.log").exists()
    assert (repli.stat().st_size if repli.exists() else None) == avant


def test_journal_hors_pytest_ecrit_toujours(monkeypatch, tmp_path):
    monkeypatch.setattr(dm, "ROOT", tmp_path)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    dm._journal("cycle reel")
    assert "cycle reel" in (tmp_path / "logs" / "epistemic_daemon.log").read_text(encoding="utf-8")
