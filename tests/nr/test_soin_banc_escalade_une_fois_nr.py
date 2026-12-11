"""NR 30/11 : le SOIN d'un oracle de banc douteux ne s'escalade qu'UNE fois tant qu'il ne s'aggrave pas.

`router_soin_banc` (soif a couches, 62ca6bf73 integre en 5be072cde) reconstruisait `sev_emise=None` a chaque
remesure : `_propose_care` voyait alors une douleur high NEUVE a chaque cycle et rejouait l'escalade algedonique
-- la regression que le correctif 2026-10-01 (« escalade sur transition seulement ») avait tuee. Le routage doit
lire `sev_emise` dans l'etat du soin (`_ETAT_SOIN`), comme toute autre douleur.
"""

from __future__ import annotations

import json

import tools.forge_epistemic_daemon as daemon

MESURE_SOIN = {"transition": "SOIN", "cible": "banc_oracle_diverge", "motif": "oracle DIVERGE=3"}


def test_soin_banc_escalade_une_seule_fois(monkeypatch, tmp_path):
    etat = tmp_path / "etat_soin.json"
    monkeypatch.setattr(daemon, "_ETAT_SOIN", etat)
    recus = []

    assert daemon.router_soin_banc("cle", {"instrument": "banc_couches"}, MESURE_SOIN, proposer_soin=recus.append)
    premier = recus[-1]
    assert premier["sev_emise"] is None          # ouverture : douleur neuve, elle s'escalade
    # `_propose_care` retient l'escalade par `_noter_emission` ; on rejoue ce que fait le vrai soin
    daemon._noter_emission(premier["sig"], premier["severity"])

    assert daemon.router_soin_banc("cle", {"instrument": "banc_couches"}, MESURE_SOIN, proposer_soin=recus.append)
    second = recus[-1]
    assert second["sig"] == premier["sig"]
    assert second["sev_emise"] == "high"         # deja escaladee : pas de nouvelle escalade algedonique
    assert json.loads(etat.read_text(encoding="utf-8"))[premier["sig"]]["sev_emise"] == "high"


def test_soin_banc_etat_illisible_reste_une_ouverture(monkeypatch, tmp_path):
    etat = tmp_path / "etat_soin.json"
    etat.write_text("{pas du json", encoding="utf-8")
    monkeypatch.setattr(daemon, "_ETAT_SOIN", etat)
    recus = []
    assert daemon.router_soin_banc("cle", {}, MESURE_SOIN, proposer_soin=recus.append)
    assert recus[-1]["sev_emise"] is None        # etat illisible : rien d'escalade connu, on n'invente pas
