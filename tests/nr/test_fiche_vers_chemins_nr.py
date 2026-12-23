"""NR GRC-006 : arete fiche memoire -> chemin de fichier (spec grille cognitive).

Repris de la livraison AGY (branche 5896ef2a4, job_cfc97fe2) et durci a la relecture : plafond 0 non tenu (`>` au lieu
de `>=`), point final de phrase capture dans le chemin, arete INERTE en production (fiches_dir jamais passe)."""
from __future__ import annotations

from pathlib import Path

from nokido_agent.app import forge_introspect
from nokido_agent.tools import forge_symptom_index as si


def _fiches(d: Path) -> Path:
    (d / "feedback_delegation_contrat.md").write_text(
        "Regle de delegation : verifier app/forge_x.py.\n", encoding="utf-8")
    (d / "concept_pur.md").write_text("Note purement conceptuelle sans chemin.\n", encoding="utf-8")
    return d


def test_fiche_vers_chemins_nr(tmp_path):
    si._CACHE_INDEX_CHEMIN.clear()
    idx = si.index_inverse_chemin(_fiches(tmp_path))
    assert idx.get("app/forge_x.py") == ["memory:feedback_delegation_contrat"], idx  # point final exclu
    assert "app/forge_inconnu.py" not in idx


def test_les_fiches_d_un_chemin_vont_de_la_plus_recente_a_la_plus_ancienne(tmp_path):
    """Constat 16/12 (hub pid 23900) : sur tools/forge_task_executor.py, cite par des dizaines de fiches, les 3 servies
    etaient les premieres par ORDRE ALPHABETIQUE (agy_..., decision_...) ; la fiche du jour (feedback_...) jamais."""
    import os
    si._CACHE_INDEX_CHEMIN.clear()
    for nom, age in (("a_vieille", 3000), ("b_moyenne", 2000), ("z_recente", 10)):
        p = tmp_path / ("%s.md" % nom)
        p.write_text("voir tools/forge_task_executor.py\n", encoding="utf-8")
        t = p.stat().st_mtime - age
        os.utime(p, (t, t))
    idx = si.index_inverse_chemin(tmp_path)
    assert idx["tools/forge_task_executor.py"] == ["memory:z_recente", "memory:b_moyenne", "memory:a_vieille"]


def test_fiche_sans_chemin_nr(tmp_path):
    si._CACHE_INDEX_CHEMIN.clear()
    idx = si.index_inverse_chemin(_fiches(tmp_path))
    assert all("memory:concept_pur" not in v for v in idx.values())


def test_plafond_nul_dit_non_consulte(tmp_path):
    si._CACHE_INDEX_CHEMIN.clear()
    non_consulte: list = []
    si.index_inverse_chemin(_fiches(tmp_path), plafond_s=0.0, non_consulte=non_consulte)
    assert any(e.get("organe") == "index_inverse_chemin" for e in non_consulte), non_consulte


def test_introspect_sert_la_fiche_par_le_chemin_sans_parametre(tmp_path, monkeypatch):
    """Cablage : sans fiches_dir explicite, _fiches_memory lit le dossier memoire par defaut."""
    si._CACHE_INDEX_CHEMIN.clear()
    monkeypatch.setattr(forge_introspect, "_dossier_fiches", lambda: _fiches(tmp_path))
    from nokido_agent.app import forge_keeper_base
    monkeypatch.setattr(forge_keeper_base, "find_fiches", lambda *a, **k: [])
    res = forge_introspect._fiches_memory("que fait app/forge_x.py ?", [])
    assert "memory:feedback_delegation_contrat" in [f.get("source") for f in res]


def test_dossier_illisible_se_dit(monkeypatch):
    monkeypatch.setattr(forge_introspect, "_dossier_fiches", lambda: None)
    from nokido_agent.app import forge_keeper_base
    monkeypatch.setattr(forge_keeper_base, "find_fiches", lambda *a, **k: [])
    non_consulte: list = []
    forge_introspect._fiches_memory("que fait app/forge_x.py ?", non_consulte)
    assert any("fiche -> chemin" in str(e.get("organe")) for e in non_consulte), non_consulte
