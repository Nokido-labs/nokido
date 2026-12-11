# -*- coding: utf-8 -*-
"""NR -- 26/11 : l'alerte reconciliateur:lot_pret_sauvegarde proposait `--fichiers RAG/embeddings.db ... --apply`
(RAG/embeddings.db de l'arbre = %NOKIDO_DATA%\embeddings.db, 48 Go). La commande proposee est filtree par la MEME liste que la
porte (forge_merge_gate.DONNEES_JAMAIS_FUSIONNEES) ; le nombre ecarte est dit ; sauvegarde sans reste = pas d'alerte."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_worktree as fw  # noqa: E402


def _sauvegarde(root, agent, tache, fichiers):
    d = root / "sandbox" / "sauvegardes_executeurs" / agent / tache
    d.mkdir(parents=True)
    (d / "manifeste.json").write_text(json.dumps({"tache": tache, "fichiers": fichiers}), encoding="utf-8")


def _balayer(tmp_path, monkeypatch):
    monkeypatch.setenv("NOKIDO_RECONCILIATEUR_ACTIF", "1")
    monkeypatch.setattr(fw, "interrupteur_reconciliateur_actif", lambda *_a, **_k: True)
    monkeypatch.setattr(fw, "garde_ressources_au_rouge", lambda *_a, **_k: False)  # pas la RAM de la machine
    alertes = []
    (tmp_path / "wt").mkdir()
    fw.balayer_et_reconcilier(root=tmp_path, wt_root=tmp_path / "wt", tasks_db=tmp_path / "tasks.db",
                              registre=set(), notifier=lambda *a: alertes.append(a))
    return alertes


def test_alerte_ne_propose_aucune_base(tmp_path, monkeypatch):
    _sauvegarde(tmp_path, "AGY", "job_x", ["RAG/embeddings.db", "RAG/swarm.db", "data_nr/a.json", "tools/forge_ok.py"])
    alertes = [a for a in _balayer(tmp_path, monkeypatch) if "lot_pret_sauvegarde" in a[0]]
    assert len(alertes) == 1
    detail = alertes[0][2]
    assert "RAG/" not in detail and "data_nr/" not in detail
    assert "tools/forge_ok.py" in detail and "3 base(s)" in detail


def test_sauvegarde_de_bases_seules_pas_d_alerte(tmp_path, monkeypatch):
    _sauvegarde(tmp_path, "AGY", "job_y", ["RAG/embeddings.db", "RAG/embeddings.db-wal"])
    assert not [a for a in _balayer(tmp_path, monkeypatch) if "lot_pret_sauvegarde" in a[0]]
