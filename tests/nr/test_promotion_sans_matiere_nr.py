# -*- coding: utf-8 -*-
"""NR 06/12 ~01 h (fiche Letta wj_9ca014ff5d promue puis retiree) : son brouillon n'avait PAS de matiere numerotee
E<n> ; juger_candidat_delegue rendait SANS_MATIERE et promouvoir_candidat CONTINUAIT -- 4 affirmations de veille
(source: wj_, OBSERVED) promues sans qu'aucun jure ne les ait jugees.
(1) promotion : SANS_MATIERE = INCOMPLET (refus de MATIERE, pas de contenu : aucune marque de re-analyse).
(2) rattrapage : un brouillon existant SANS matiere numerotee est regenere (avant : sa seule presence le sautait)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_watch_agent as W  # noqa: E402


def test_brouillon_avec_matiere_numerotee(tmp_path):
    rep = tmp_path / "brouillons"
    rep.mkdir()
    (rep / "brouillon_wj_aa01_t.md").write_text("# B\nchunks_lus=3\npas de preuves\n", encoding="utf-8")
    assert W._brouillon_avec_matiere(rep, "wj_aa01") is False
    assert W._brouillon_avec_matiere(rep, "wj_zz99") is False
    br = rep / "brouillon_wj_bb02_t.md"
    br.write_text("x", encoding="utf-8")
    import unittest.mock as um
    with um.patch.object(W, "preuves_de_matiere", lambda t: {"E1": "fragment"}):
        assert W._brouillon_avec_matiere(rep, "wj_bb02") is True


def test_promotion_sans_matiere_est_incomplete(tmp_path, monkeypatch):
    monkeypatch.setattr(W, "juger_candidat_delegue",
                        lambda corps, txt, **k: {"statut": "SANS_MATIERE", "corps": corps, "certifiees": 0,
                                                 "bilan": "sans_matiere_numerotee"})
    monkeypatch.setattr(W, "_brouillon_identifie", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(W, "valider_contenu_fiche_pipeline_b", lambda *a, **k: (True, "ok"))
    (tmp_path / "b.md").write_text("x", encoding="utf-8")
    cand = tmp_path / "brouillon_wj_aa01_t__organe.md"
    cand.write_text("---\nbrouillon: b.md\nbrouillon_sha12: x\nmodele: grand\nprovenance: ORGANE\n"
                    "fiche: fiche_x.md\njob_id: wj_aa01\n---\n## EVIDENCE\n- [DECLARED] x (source: wj_aa01)\n",
                    encoding="utf-8")
    r = W.promouvoir_candidat(cand, surface=W.SURFACE_ORGANE_VEILLE, racine=tmp_path, docs_dir=tmp_path / "docs")
    assert r["statut"] == "INCOMPLET" and r["raison"].startswith("SANS_MATIERE"), r
