"""NR 16/12 (owner : « oui 3, mais le RSI ne doit pas etre qu'un mecanisme de routage ») : le mandant peut sortir une
tache de l'essai rsi_routage_moderee par une ligne `hors_essai: <motif>` ; l'exclusion n'est JAMAIS silencieuse, elle
est ecrite au journal de l'essai (donnee pour son analyse), et un motif vide n'exclut pas.
Mesure : 3 delegations AGY du 16/12 (temps 2 hub, disjoncteur) tirees vers des OpenCode gratuits a quota epuise.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import datetime  # noqa: E402

import forge_rsi_adaptateur_routage as rsi

CLASSE = rsi.ESSAI_PROSPECTIF["classe"]


def _tirer(desc, journal):
    # heure FIXEE dans la fenetre de l'essai : avec l'horloge du poste, ces tests tombaient a sa cloture (24/12, 00 h)
    return rsi.tirer_affectation_prospective(desc, {}, journal=journal, suspendu=lambda b: False,
                                             maintenant=datetime.datetime(2026, 12, 10, 12, 0),
                                             classe_de=lambda d: CLASSE, alea=0)


def test_hors_essai_motive_exclut_et_journalise(tmp_path):
    j = tmp_path / "essai.jsonl"
    agent, aff, err = _tirer("consigne:x.md@0\nhors_essai: directive owner clore avec AGY\n", j)
    assert agent is None and aff is None
    assert "hors essai" in err.lower() and "directive owner" in err
    lignes = [json.loads(l) for l in j.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert any(l.get("essai_exclusion") == rsi.ESSAI_PROSPECTIF["id"] and "directive owner" in l.get("motif", "")
               for l in lignes)


def test_exclusion_ne_consomme_pas_le_budget(tmp_path):
    j = tmp_path / "essai.jsonl"
    _tirer("hors_essai: raison\n", j)
    assert rsi._lignes_essai(j, rsi.ESSAI_PROSPECTIF["id"]) == []


def test_motif_vide_n_exclut_pas(tmp_path):
    j = tmp_path / "essai.jsonl"
    agent, aff, err = _tirer("hors_essai:   \n", j)
    assert agent is not None and aff is not None and err is None


def test_sans_ligne_tirage_inchange(tmp_path):
    j = tmp_path / "essai.jsonl"
    agent, aff, err = _tirer("consigne ordinaire\n", j)
    assert agent in rsi.ESSAI_PROSPECTIF["bras"] and err is None
