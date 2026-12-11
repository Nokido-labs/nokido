# -*- coding: utf-8 -*-
"""NR -- 24/11 : apres le lot F, /reports etait FIGE (sonde N10 RENDU_FIGE > 20 s). Mesure : logs/ = 12 626 fichiers,
_lister() relisait 209 Mo A CHAQUE AFFICHAGE pour compter les lignes (6,4 s puis 12 s). Un fichier inchange n'est
plus relu (compte memorise par chemin, taille, mtime) ; au-dela de 1 Mo le compte n'est pas fait (« — »)."""
from __future__ import annotations

import builtins
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    sys.path.insert(0, str(_p))

from app.web_hub import reports_views as R  # noqa: E402


def test_second_affichage_ne_relit_aucun_journal_inchange(monkeypatch, tmp_path):
    """Deux _lister() de suite : le second n'ouvre aucun fichier."""
    for i in range(5):
        (tmp_path / ("hub_%d.log" % i)).write_text("a\nb\nc\n", encoding="utf-8")
    monkeypatch.setattr(R, "LOGS_DIR", tmp_path)
    ouverts = []
    vrai_open = builtins.open

    def espion(f, *a, **k):
        ouverts.append(str(f))
        return vrai_open(f, *a, **k)

    monkeypatch.setattr(R, "open", espion, raising=False)
    premier = R._lister()
    assert premier["total_lignes"] == 15
    ouverts.clear()
    second = R._lister()
    assert second["total_lignes"] == 15
    assert ouverts == [], ouverts


def test_premier_rendu_a_froid_borne_par_budget(monkeypatch, tmp_path):
    """26/11 : cache vide apres reboot -> 12 597 journaux comptes d'un coup, 47,4 s (job_96471252ac53), sonde
    RENDU_FIGE. Budget epuise : les journaux restants sont « — » (INCONNU, jamais 0), le nombre est DIT, et le
    rendu suivant les compte."""
    for i in range(4):
        (tmp_path / ("hub_%d.log" % i)).write_text("a\nb\n", encoding="utf-8")
    monkeypatch.setattr(R, "LOGS_DIR", tmp_path)
    monkeypatch.setattr(R, "_COMPTES", {})
    monkeypatch.setattr(R, "BUDGET_COMPTE_S", 0.0)
    froid = R._lister()
    assert froid["non_comptes"] == 4
    assert all(f["lignes"] is None for f in froid["fichiers"])
    assert froid["total_fichiers"] == 4
    monkeypatch.setattr(R, "BUDGET_COMPTE_S", 5.0)
    chaud = R._lister()
    assert chaud["non_comptes"] == 0 and chaud["total_lignes"] == 8


def test_gros_journal_non_compte(monkeypatch, tmp_path):
    """Un journal de plus de 1 Mo n'est pas lu pour compter ses lignes."""
    (tmp_path / "gros.log").write_bytes(b"x\n" * (600 * 1024))
    monkeypatch.setattr(R, "LOGS_DIR", tmp_path)
    assert R.COMPTE_MAX_OCTETS <= 1024 * 1024
    assert R._lister()["fichiers"][0]["lignes"] is None
