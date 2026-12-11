"""NR 2026-11-24 : l'API Claude (CLAUDE_HEADLESS, cle API) est rallumee par l'owner AVEC PLAFOND (« API avec plafond »).

Avant : defaut du code = "inf" (aucun plafond) -> 19,99 $ le 19/11. Le defaut du CODE porte la decision (un
redemarrage du service ne relit pas l'env de services.toml) : 10 $/jour, et au-dela le lancement est REFUSE."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_task_executor as fte  # noqa: E402


def test_plafond_par_defaut_10_dollars():
    import os
    import re

    src = (Path(fte.__file__)).read_text(encoding="utf-8")
    assert re.search(r'LAFORGE_CLAUDE_PLAFOND_JOUR_USD", "10\.0"\)', src)
    if "LAFORGE_CLAUDE_PLAFOND_JOUR_USD" not in os.environ:
        assert fte._CLAUDE_PLAFOND_JOUR_USD == 10.0


def test_plafond_atteint_refuse_le_lancement(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(fte, "_workdir_claude", lambda oauth=False: str(tmp_path))
    monkeypatch.setattr(fte, "_CLAUDE_PLAFOND_JOUR_USD", 10.0)
    monkeypatch.setattr(fte, "_depense_claude_du_jour", lambda jour=None: 10.5)
    ok, motif = fte._peut_lancer_claude(oauth=False)
    assert not ok and "PLAFOND JOURNALIER" in motif
    monkeypatch.setattr(fte, "_depense_claude_du_jour", lambda jour=None: 3.0)
    assert fte._peut_lancer_claude(oauth=False)[0]


def test_surcharge_datee_du_jour_releve_le_plafond(tmp_path, monkeypatch):
    """Owner 09/12 (« 20 $ aujourd'hui ») : une surcharge DATEE releve le plafond le jour dit seulement, lue a CHAQUE
    lancement ; un autre jour, une surcharge illisible ou non positive = plafond par defaut (jamais plus permissif)."""
    import json
    import time

    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(fte, "_workdir_claude", lambda oauth=False: str(tmp_path))
    monkeypatch.setattr(fte, "_CLAUDE_PLAFOND_JOUR_USD", 10.0)
    monkeypatch.setattr(fte, "_depense_claude_du_jour", lambda jour=None: 10.31)
    surcharge = tmp_path / "claude_plafond_jour.json"
    monkeypatch.setattr(fte, "_CLAUDE_PLAFOND_SURCHARGE", surcharge)
    aujourd_hui = time.strftime("%Y-%m-%d")
    assert not fte._peut_lancer_claude(oauth=False)[0]  # sans surcharge : 10 $
    surcharge.write_text(json.dumps({"jour": aujourd_hui, "usd": 20.0, "motif": "owner"}), encoding="utf-8")
    ok, motif = fte._peut_lancer_claude(oauth=False)
    assert ok and "20.00" in motif
    surcharge.write_text(json.dumps({"jour": "2026-12-08", "usd": 20.0}), encoding="utf-8")
    assert not fte._peut_lancer_claude(oauth=False)[0]  # surcharge d'un autre jour : ignoree
    surcharge.write_text("{illisible", encoding="utf-8")
    assert not fte._peut_lancer_claude(oauth=False)[0]
    surcharge.write_text(json.dumps({"jour": aujourd_hui, "usd": 0}), encoding="utf-8")
    assert not fte._peut_lancer_claude(oauth=False)[0]


def test_budget_illisible_refuse(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(fte, "_workdir_claude", lambda oauth=False: str(tmp_path))
    monkeypatch.setattr(fte, "_depense_claude_du_jour", lambda jour=None: None)
    assert not fte._peut_lancer_claude(oauth=False)[0]  # l'argent ne se devine pas
