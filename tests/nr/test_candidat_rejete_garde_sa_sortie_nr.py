"""NR 06/12 (owner « corriger durablement l'ingestion de veille » ; Obsidian wj_0408cdd493 et canari torpeur).

Un candidat refuse (forme, citations, juge, controles) ne laissait AUCUNE trace : la sortie du grand modele etait
jetee, chaque INCOMPLET exigeait un job de reproduction pour savoir ce qu'il avait ecrit (v22, canari, Obsidian x2).
Le refus garde sa sortie brute et sa raison en `candidats/.rejets/` -- trace de diagnostic, jamais un candidat :
l'etat d'analyse du brouillon (_etat_analyse) ne la voit pas.
"""
from __future__ import annotations

from nokido_agent.app import forge_watch_agent as W


def _brouillon(tmp_path):
    br = tmp_path / "docs" / "veilles" / "brouillons" / "brouillon_wj_abcdef1234_x_2026-12-06.md"
    br.parent.mkdir(parents=True)
    br.write_text("# Brouillon Pipeline B — sujet\n\n> Veille : `wj_abcdef1234`\n\n## 1. PATTERNS\n\n| x | y |\n",
                  encoding="utf-8")
    return br


def test_le_refus_garde_la_sortie_et_la_raison(tmp_path):
    br = _brouillon(tmp_path)
    r = W.candidat_depuis_brouillon(br, racine=tmp_path, contexte_fn=lambda t: [],
                                    llm_fn=lambda p, **k: "SORTIE_DU_MODELE sans aucune section wj_abcdef1234")
    assert r["statut"] == "INCOMPLET", r
    rejets = list((tmp_path / "docs" / "veilles" / "candidats" / ".rejets").glob("*.md"))
    assert len(rejets) == 1 and r.get("rejet") == str(rejets[0]), (rejets, r)
    t = rejets[0].read_text(encoding="utf-8")
    assert "SORTIE_DU_MODELE" in t and r["raison"][:40] in t, t


def test_la_trace_n_est_pas_un_candidat(tmp_path):
    br = _brouillon(tmp_path)
    W.candidat_depuis_brouillon(br, racine=tmp_path, contexte_fn=lambda t: [],
                                llm_fn=lambda p, **k: "SORTIE_DU_MODELE wj_abcdef1234")
    assert W._etat_analyse(tmp_path / "docs" / "veilles" / "candidats", br) is None


def test_modele_muet_n_ecrit_rien(tmp_path):
    br = _brouillon(tmp_path)
    r = W.candidat_depuis_brouillon(br, racine=tmp_path, contexte_fn=lambda t: [], llm_fn=lambda p, **k: "")
    assert r["statut"] == "INCOMPLET" and "rejet" not in r
    assert not (tmp_path / "docs" / "veilles" / "candidats" / ".rejets").exists()
