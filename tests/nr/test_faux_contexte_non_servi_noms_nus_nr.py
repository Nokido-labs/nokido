"""NR : resolution des noms nus sur liste fermee de racines, sans recursion, et exclusion des .py."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.forge_task_executor as fte


def _setup_racines(tmp_path: Path) -> None:
    for rel in fte._RACINES_NOM_NU:
        (tmp_path / rel).mkdir(parents=True, exist_ok=True)


def test_nom_nu_resolu_servi(tmp_path: Path):
    _setup_racines(tmp_path)
    doc = tmp_path / "docs" / "guide_unique.md"
    doc.write_text("Contenu unique de test.", encoding="utf-8")

    enrichie, manifeste = fte.servir_documents_cites(
        "Lis guide_unique.md avant de repondre.",
        workdir=tmp_path,
        racines_autorisees=[tmp_path],
        ledger_db=tmp_path / "ledger.db",
    )
    assert "[CONTEXTE SERVI par Nokido]" in enrichie
    assert "Contenu unique de test." in enrichie
    assert not manifeste.get("refuses")


def test_nom_nu_absent_non_servi(tmp_path: Path):
    _setup_racines(tmp_path)

    enrichie, manifeste = fte.servir_documents_cites(
        "Lis inexistant_total.md avant de repondre.",
        workdir=tmp_path,
        racines_autorisees=[tmp_path],
        ledger_db=tmp_path / "ledger.db",
    )
    assert "[CONTEXTE SERVI par Nokido]" not in enrichie
    # 10/12 : depuis 8eaa3506f (raccord (a) owner 30/11) un document cite introuvable est REFUSE avec son motif, plus de
    # disparition muette. L'invariant de ce NR -- aucun faux contexte servi -- tient ; le refus doit dire « introuvable ».
    refuses = manifeste.get("refuses") or []
    assert not manifeste.get("entrees")
    assert all("introuvable" in r for r in refuses), refuses


def test_nom_nu_ambigu_incertain(tmp_path: Path):
    _setup_racines(tmp_path)
    (tmp_path / "docs" / "doublon.md").write_text("Version docs", encoding="utf-8")
    (tmp_path / "sandbox" / "consignes" / "doublon.md").write_text("Version consignes", encoding="utf-8")

    enrichie, manifeste = fte.servir_documents_cites(
        "Lis doublon.md avant de repondre.",
        workdir=tmp_path,
        racines_autorisees=[tmp_path],
        ledger_db=tmp_path / "ledger.db",
    )
    assert "[CONTEXTE SERVI par Nokido]" not in enrichie
    refuses = manifeste.get("refuses") or []
    assert any("doublon.md" in r and "INCERTAIN" in r for r in refuses)


def test_py_cite_non_servi(tmp_path: Path):
    _setup_racines(tmp_path)
    (tmp_path / "app" / "module_test.py").write_text("def f():\n    return 1\n", encoding="utf-8")

    enrichie, manifeste = fte.servir_documents_cites(
        "Regarde module_test.py avant de repondre.",
        workdir=tmp_path,
        racines_autorisees=[tmp_path],
        ledger_db=tmp_path / "ledger.db",
    )
    assert "[CONTEXTE SERVI par Nokido]" not in enrichie
    assert "def f():" not in enrichie


def test_conseil_plan_resout_nom_nu_py(tmp_path: Path, monkeypatch):
    _setup_racines(tmp_path)
    (tmp_path / "app" / "forge_conv_exports.py").write_text("def exporter():\n    pass\n", encoding="utf-8")

    monkeypatch.setattr(fte, "ROOT", tmp_path)
    monkeypatch.setattr(fte, "_conseil_actif", lambda: True)
    monkeypatch.setattr(fte, "_appeler_conseiller", lambda *a, **kw: {"avis": "OK", "fournisseur": "test"})
    monkeypatch.setattr(fte, "_journaliser_conseil", lambda *a, **kw: None)

    conseil: dict = {}
    plan = fte._conseil_plan("Verifier forge_conv_exports.py", "agy", conseil)
    assert plan.startswith("Plan conseille :")
    notes = " ".join(conseil.get("notes") or [])
    assert "inexistant avant la tache" not in notes
