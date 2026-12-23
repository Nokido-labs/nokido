"""NR DLG-002 (16/12) : le tirage RSI consulte le previol ; bras hors quota ecarte, bras ILLISIBLE journalise."""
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
GLM, GPT = rsi.ESSAI_PROSPECTIF["bras"]


def _tirer(j, pv):
    # heure FIXEE dans la fenetre de l'essai : avec l'horloge du poste, ces tests tombaient a sa cloture (24/12, 00 h)
    return rsi.tirer_affectation_prospective("consigne", {}, journal=j, classe_de=lambda d: CLASSE, alea=0,
                                             maintenant=datetime.datetime(2026, 12, 10, 12, 0),
                                             previol=pv, suspendu=lambda b: False)


def test_bras_hors_quota_ecarte(tmp_path):
    j = tmp_path / "e.jsonl"
    pv = lambda b: {"etat": "INDISPONIBLE" if b == GLM else "DISPONIBLE", "motif": "hors quota (census local)"}
    ag, aff, err = _tirer(j, pv)
    assert ag is None and aff is None and GLM in err and "indisponible" in err
    assert not j.exists() or "essai_bras" not in j.read_text(encoding="utf-8")


def test_bras_illisible_journalise_ni_exclu(tmp_path):
    j = tmp_path / "e.jsonl"
    pv = lambda b: {"etat": "ILLISIBLE", "motif": "census illisible"} if b == GPT else {"etat": "DISPONIBLE"}
    ag, aff, err = _tirer(j, pv)
    assert ag in (GLM, GPT) and err is None
    lignes = [json.loads(x) for x in j.read_text(encoding="utf-8").splitlines() if x.strip()]
    ill = [x for x in lignes if x.get("essai_bras_illisible")]
    assert len(ill) == 1 and ill[0]["bras"] == GPT and "census" in ill[0]["motif"]
