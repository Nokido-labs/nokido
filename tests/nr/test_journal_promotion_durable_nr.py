# -*- coding: utf-8 -*-
"""NR critique externe 06/12 (P1) : aucune promotion sans trace, journal CANONIQUE.

Avant : l'ecriture du journal etait dans un try/except qui avertissait seulement -- une promotion pouvait rendre
ok=True sans aucune ligne au journal ; et en mise en scene (docs_dir) le journal partait dans la zone temporaire.
Desormais : journal canonique docs/veilles/promotions_veille.jsonl ; repli dans la zone de mise en scene SEULEMENT
s'il est non inscriptible (bac run_job), marque ; aucune fiche ecrite si aucun journal n'est inscriptible."""
import json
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
    monkeypatch.setattr(W, "revalider_verdict_veille", lambda *a, **k: {"status": "x"})
    return cand


def _bloquer_canonique(tmp_path):
    """Un REPERTOIRE a la place du fichier journal : open('a') leve une OSError (non inscriptible)."""
    (tmp_path / "docs" / "veilles" / W.JOURNAL_PROMOTIONS).mkdir(parents=True)


def _lignes(p: Path) -> list:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_promotion_tracee_au_journal_canonique(monkeypatch, tmp_path):
    cand = _preparer(monkeypatch, tmp_path)
    r = W.promouvoir_candidat(cand, surface=W.SURFACE_ORGANE_VEILLE, racine=tmp_path)
    journal = tmp_path / "docs" / "veilles" / W.JOURNAL_PROMOTIONS
    assert r["statut"] == "PROMUE" and r["ok"], r
    assert r["journal"] == str(journal)
    assert [x["statut"] for x in _lignes(journal)] == ["PROMUE"]


def test_mise_en_scene_journalise_au_canonique(monkeypatch, tmp_path):
    cand = _preparer(monkeypatch, tmp_path)
    scene = tmp_path / "scene"
    r = W.promouvoir_candidat(cand, surface=W.SURFACE_ORGANE_VEILLE, racine=tmp_path, docs_dir=scene, revalider=False)
    assert r["statut"] == "PROMUE", r
    assert r["journal"] == str(tmp_path / "docs" / "veilles" / W.JOURNAL_PROMOTIONS)
    assert not (scene / W.JOURNAL_PROMOTIONS).exists()  # jamais perdu dans la zone temporaire


def test_mise_en_scene_repli_marque_si_canonique_non_inscriptible(monkeypatch, tmp_path):
    cand = _preparer(monkeypatch, tmp_path)
    _bloquer_canonique(tmp_path)
    scene = tmp_path / "scene"
    r = W.promouvoir_candidat(cand, surface=W.SURFACE_ORGANE_VEILLE, racine=tmp_path, docs_dir=scene, revalider=False)
    assert r["statut"] == "PROMUE" and r["ok"], r
    assert r["journal"] == str(scene / W.JOURNAL_PROMOTIONS) and r["journal_canonique"] is False
    assert _lignes(scene / W.JOURNAL_PROMOTIONS)[0]["mise_en_scene"] is True


def test_aucun_journal_inscriptible_aucune_fiche(monkeypatch, tmp_path):
    cand = _preparer(monkeypatch, tmp_path)
    _bloquer_canonique(tmp_path)
    r = W.promouvoir_candidat(cand, surface=W.SURFACE_ORGANE_VEILLE, racine=tmp_path)
    assert r["statut"] == "INCOMPLET" and not r["ok"], r
    assert r["journal"] == "NON_TRACE"
    assert not (tmp_path / "docs" / "veilles" / "fiche_t.md").exists()


def test_refus_non_trace_le_dit(monkeypatch, tmp_path):
    cand = _preparer(monkeypatch, tmp_path)
    _bloquer_canonique(tmp_path)
    r = W.promouvoir_candidat(cand, surface="AUTRE", racine=tmp_path)
    assert r["statut"] == "REFUSE_SURFACE" and r["journal"] == "NON_TRACE"
