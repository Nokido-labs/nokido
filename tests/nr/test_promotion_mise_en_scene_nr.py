# -*- coding: utf-8 -*-
"""NR 05/12 soir (choix owner « run_job + publication gouvernee ») : le jury dure plusieurs minutes -- trusted_script
est coupe a 300 s par le client MCP, run_job (bac) ne peut pas ecrire docs/veilles (job_874a84d66ade PermissionError).
Mise en scene : `--docs-dir <zone du bac>` ecrit la fiche HORS docs/, SANS revalider la veille (la fiche n'est pas
encore publiee), et refuse si la fiche canonique existe deja (jamais d'ecrasement par la porte de derriere)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_watch_agent as W  # noqa: E402


def _preparer(monkeypatch, tmp_path):
    cand = tmp_path / "cand.md"
    cand.write_text("x", encoding="utf-8")
    appels = {"revalider": 0}
    monkeypatch.setattr(W, "entete_candidat", lambda c: ({"brouillon": "b.md", "brouillon_sha12": "s", "modele": "cloud",
                                                         "provenance": "p", "fiche": "fiche_t.md", "job_id": "wj_t"},
                                                        "CORPS"))
    monkeypatch.setattr(W, "_brouillon_identifie", lambda *a: (True, ""))
    monkeypatch.setattr(W, "valider_contenu_fiche_pipeline_b", lambda *a, **k: (True, ""))
    (tmp_path / "b.md").write_text("brouillon", encoding="utf-8")
    monkeypatch.setattr(W, "juger_candidat_delegue", lambda *a, **k: {"statut": "OK", "corps": "CORPS", "bilan": "ok"})
    monkeypatch.setattr(W, "verifier_affirmations_code", lambda corps, **k: {"affirmations": 0, "certifiees": 0,
                                                                            "corps": corps, "code_head": "h"})
    monkeypatch.setattr(W, "verifier_lacunes", lambda corps, **k: {"lacunes": 0, "gardees": 0, "unknown": 0,
                                                                   "manifeste": {}, "corps": corps})
    monkeypatch.setattr(W, "_controles_promotion", lambda *a: [])
    monkeypatch.setattr(W, "report_digestion_takehome", lambda *a, **k: ("SANS_OBJET", ""))

    def _rev(*a, **k):
        appels["revalider"] += 1
        return {"status": "x"}
    monkeypatch.setattr(W, "revalider_verdict_veille", _rev)
    return cand, appels


def test_mise_en_scene_ecrit_hors_docs_sans_revalider(monkeypatch, tmp_path):
    cand, appels = _preparer(monkeypatch, tmp_path)
    scene = tmp_path / "scene"
    r = W.promouvoir_candidat(cand, surface=W.SURFACE_ORGANE_VEILLE, racine=tmp_path, docs_dir=scene,
                              revalider=False)
    assert r["statut"] == "PROMUE", r
    # 06/12 (NR test_couverture_matiere_nr) : la promotion ajoute le pied de couverture de la matiere
    # 06/12 (NR test_manifeste_compact_fiche_nr) : puis le manifeste compact, AVANT le pied de couverture
    fiche = (scene / "fiche_t.md").read_text(encoding="utf-8")
    assert fiche.startswith("CORPS\n\n> Manifeste : ") and "\n\n> Couverture de la matiere : " in fiche, fiche
    assert not (tmp_path / "docs" / "veilles" / "fiche_t.md").exists()
    assert appels["revalider"] == 0


def test_mise_en_scene_refuse_si_la_fiche_canonique_existe(monkeypatch, tmp_path):
    cand, _ = _preparer(monkeypatch, tmp_path)
    canon = tmp_path / "docs" / "veilles"
    canon.mkdir(parents=True)
    (canon / "fiche_t.md").write_text("AUTRE", encoding="utf-8")
    r = W.promouvoir_candidat(cand, surface=W.SURFACE_ORGANE_VEILLE, racine=tmp_path, docs_dir=tmp_path / "scene",
                              revalider=False)
    assert r["statut"] == "REFUSE_ECRASEMENT", r
