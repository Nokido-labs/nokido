# -*- coding: utf-8 -*-
"""NR 05/12 soir (rattrapage : 48 candidats, 0 fiche promue) : promouvoir_derniers prenait les `limite` premieres veilles
dans l'ordre d'apparition ; leurs candidats __deterministe sont REFUSE_MECANIQUE par construction (le tri classe,
l'analyse promeut) et consommaient la limite a CHAQUE lot -- les candidats __organe (redaction grand modele) n'etaient
jamais atteints. Les mecaniques sont ecartes AVANT la limite et comptes a part. Le worker journalise chaque lot."""
import importlib.util
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_watch_agent as W  # noqa: E402

_spec = importlib.util.spec_from_file_location("vr_mecanique", ROOT / "tools" / "forge_veille_redigerer.py")
VR = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(VR)


def test_les_mecaniques_ne_consomment_plus_la_limite(tmp_path, monkeypatch):
    cand = tmp_path / "docs" / "veilles" / "candidats"
    cand.mkdir(parents=True)
    t = time.time() - 100
    for i, wj in enumerate(("wj_a1", "wj_a2", "wj_a3")):
        p = cand / f"brouillon_{wj}_theme_2026-12-05__deterministe.md"
        p.write_text("x", encoding="utf-8")
        os.utime(p, (t + i, t + i))
    org = cand / "brouillon_wj_b1_theme_2026-12-05__organe.md"
    org.write_text("x", encoding="utf-8")
    monkeypatch.setattr(W, "_racine_depot", lambda: tmp_path)
    monkeypatch.setattr(VR, "_veilles_a_digerer", lambda *a: None)
    vus = []
    monkeypatch.setattr(W, "promouvoir_candidat", lambda c, **k: vus.append(Path(c).name) or {"statut": "PROMUE"})
    compte = VR.promouvoir_derniers(limite=2, imprimer=lambda *a, **k: None)
    assert vus == [org.name], vus
    assert compte.get("PROMUE") == 1 and compte.get("ATTENTE_ANALYSE") == 3, compte


def test_le_worker_journalise_le_bilan_du_lot(monkeypatch):
    spec = importlib.util.spec_from_file_location("ww_journal", ROOT / "tools" / "forge_watch_agent_worker.py")
    WW = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(WW)
    lignes = []
    monkeypatch.setattr(WW, "_log", lambda m: lignes.append(m))
    monkeypatch.setattr(WW, "_tick_digestion_nocturne", lambda now=None: {})
    monkeypatch.setattr(WW, "_tick_rattrapage", lambda: {"etat": "EN_COURS", "promotion": {"PROMUE": 1}})
    WW._tick_de_fond()
    assert any("rattrapage" in l and "PROMUE" in l for l in lignes), lignes
    lignes.clear()
    monkeypatch.setattr(WW, "_tick_rattrapage", lambda: {"etat": "REFRACTAIRE"})
    WW._tick_de_fond()
    assert not any("rattrapage" in l for l in lignes), lignes  # pas de bruit entre deux lots
