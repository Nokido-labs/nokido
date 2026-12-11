"""NR proprioception lot 5 -- reussites automatiques consignees, la decision de l'integrateur prime (hermetique)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402


def _isoler(monkeypatch, tmp_path):
    import nokido_agent.app.forge_motivation as M
    reg = tmp_path / "motivation_resultats.jsonl"
    monkeypatch.setenv("NOKIDO_VERDICT_AUTO", "1")          # le conftest le coupe
    monkeypatch.setenv("NOKIDO_MOTIVATION_SANS_CORPS", "1")  # ni hormone ni grosse base
    monkeypatch.setattr(M, "RESULTATS", reg)
    monkeypatch.setattr(M, "_TASKS_DB", tmp_path / "absente.db")
    return M, reg


def test_une_reussite_automatique_laisse_une_ligne_au_registre(monkeypatch, tmp_path):
    M, reg = _isoler(monkeypatch, tmp_path)
    T._consigner_verdict_auto("CODEX", "job_aaaa1111", True, "commits produits : 1", "OK", None)
    lignes = M.lire_resultats(reg)
    assert len(lignes) == 1
    assert lignes[0]["verdict"] == "SUCCES_AUTO" and lignes[0]["source"] == "auto"
    assert lignes[0]["repondeur"] == "CODEX" and lignes[0]["job_id"] == "job_aaaa1111"


def test_la_reussite_auto_ne_casse_ni_la_force_ni_la_pertinence(monkeypatch, tmp_path):
    M, reg = _isoler(monkeypatch, tmp_path)
    T._consigner_verdict_auto("CODEX", "job_aaaa1111", True, "commits produits : 1", "OK", None)
    assert M.force_repondeurs(M.lire_resultats(reg), "M:ecrit")["CODEX"]["n"] == 0
    assert M.taux_pertinence("CODEX", M.lire_resultats(reg))["n"] == 0


def test_integree_apres_echec_auto_compte_une_reussite_et_marque_la_ligne(monkeypatch, tmp_path):
    M, reg = _isoler(monkeypatch, tmp_path)
    T._consigner_verdict_auto("CODEX", "job_bbbb2222", False, "[AUCUN EFFET] commits produits : 0", "fini", None)
    avant = M.taux_reussite("CODEX", M.lire_resultats(reg))
    assert avant["reussites"] == 0 and avant["n"] == 1
    dec = M.decider_integration("job_bbbb2222", "CODEX", "INTEGREE", sha="abc", motif="garde trop stricte")
    lignes = M.lire_resultats(reg)
    taux = M.taux_reussite("CODEX", lignes)
    assert taux["reussites"] == 1 and taux["n"] == 1
    auto = [x for x in lignes if x.get("source") != "integrateur"]
    assert len(auto) == 1 and auto[0]["verdict"] == "VIDE"          # rien n'est supprime
    assert auto[0]["remplace_par"] == dec["ligne"]["ts"]


def test_sans_decision_la_ligne_auto_n_est_pas_marquee(monkeypatch, tmp_path):
    M, reg = _isoler(monkeypatch, tmp_path)
    T._consigner_verdict_auto("CODEX", "job_cccc3333", True, "commits produits : 1", "OK", None)
    assert "remplace_par" not in M.lire_resultats(reg)[0]
    assert M.taux_reussite("CODEX", M.lire_resultats(reg))["reussites"] == 1
