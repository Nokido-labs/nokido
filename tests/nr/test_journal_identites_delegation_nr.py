"""NR DLG-003/004 (16/12) : le journal chaine de l'assignation porte les identites, l'essai, sa version, les
probabilites et la cause de l'ecart. DLG-004 : la probabilite journalisee suit la version CHARGEE (2 bras -> 1/2)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from tests.nr import test_couture_essai_rsi_dispatcher_nr as C
from app import forge_mcp_registry as R

import forge_rsi_adaptateur_routage as rsi


def _journal(tmp_path):
    txt = (tmp_path / "sandbox" / "journal_taches.jsonl").read_text(encoding="utf-8")
    return [json.loads(x) for x in txt.splitlines() if x.strip()]


def test_champs_dlg003_avec_tirage(tmp_path, monkeypatch):
    def tire(d, a):
        return "OPENCODE_GLM", {"essai": "rsi_v2", "task_id": "essai_0123456789abcdef", "rang_essai": 3, "prob": 0.5,
                                "probs": {"OPENCODE_GLM": 0.5, "OPENCODE_GPTOSS": 0.5}}, None
    reg, db, _ = C._reg(tmp_path, monkeypatch, tire)
    C._assign(reg, {"agent": "CODEX", "task": "consigne moderee"})
    ev = _journal(tmp_path)[-1]
    assert ev["agent_demande"] == "CODEX" and ev["agent_assigne"] == "OPENCODE_GLM"
    assert "executant_reel" in ev and ev["essai"] == "rsi_v2" and ev["essai_version"] == "rsi_v2"
    assert ev["probs"] == {"OPENCODE_GLM": 0.5, "OPENCODE_GPTOSS": 0.5} and "rsi_v2" in ev["cause_ecart"]


def test_cause_nulle_sans_ecart(tmp_path, monkeypatch):
    reg, db, _ = C._reg(tmp_path, monkeypatch, lambda d, a: (None, None, "hors essai"))
    monkeypatch.setattr(R, "_previol_destination", lambda a: {"etat": "ILLISIBLE", "motif": "m"})
    C._assign(reg, {"agent": "ANTIGRAVITY", "task": "x", "mode": "OWNER_DIRECTED"})
    ev = _journal(tmp_path)[-1]
    assert ev["mode"] == "OWNER_DIRECTED" and ev["agent_assigne"] == "ANTIGRAVITY" and ev["cause_ecart"] is None
    assert ev["previol_cible"]["etat"] == "ILLISIBLE"


def test_dlg004_version_chargee_deux_bras(tmp_path):
    import datetime

    j = tmp_path / "e.jsonl"
    # heure FIXEE dans la fenetre de l'essai : avec l'horloge du poste, ce test tombait a sa cloture (24/12, 00 h)
    ag, aff, err = rsi.tirer_affectation_prospective(
        "c", {}, journal=j, classe_de=lambda d: rsi.ESSAI_PROSPECTIF["classe"], alea=0, suspendu=lambda b: False,
        maintenant=datetime.datetime(2026, 12, 10, 12, 0))
    assert aff["essai"] == rsi.ESSAI_PROSPECTIF["id"] and len(aff["bras"]) == 2
    assert abs(sum(aff["probs"].values()) - 1.0) < 1e-9
    assert all(abs(p - 1 / 3) > 1e-6 for p in aff["probs"].values())
