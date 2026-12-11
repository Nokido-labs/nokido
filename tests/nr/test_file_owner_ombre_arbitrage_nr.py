# -*- coding: utf-8 -*-
"""NR -- arbitrage_owner dans file_owner_ombre (reapplique 01b1571fd).

Contrats : une cible arbitree sort de la file ; un dossier multi-cibles garde les non arbitrees ;
un arbitrage illisible laisse la cible en file (fail-closed) ; enregistrer_arbitrage_owner ecrit
dans le registre chaine et rejette toute decision hors liste blanche ; [PERIME] n'est pas un ecart.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_autonomous_loops as al  # noqa: E402


def _triage(dossier, cibles, treatment="ECART_DOC_CODE", verdict="A_TRAITER", ts="2026-11-24T10:00:00"):
    return {"kind": "triage", "dossier": dossier, "treatment": treatment, "organ": "intention_doc",
            "motif": "module absent du code", "ts": ts,
            "reexamen": {"verdict": verdict, "par_cible": dict(cibles)}}


def _arbitrage(dossier, cible, decision="CONSTRUIRE", ts="2026-11-24T23:00:00", pointer_ref="ref.md"):
    return {"kind": "arbitrage_owner", "dossier": dossier, "cible": cible, "decision": decision,
            "ts": ts, "pointer_ref": pointer_ref}


@pytest.mark.parametrize("decision", ["PERIMER", "NON_CIBLE", "CONSTRUIRE", "RETIRER_IMPORT"])
def test_cible_arbitree_sort_de_la_file(decision):
    reg = [_triage("d1", {"forge_x.py": "ECART_CONFIRME"}), _arbitrage("d1", "forge_x.py", decision)]
    assert al.file_owner_ombre(reg) == []


def test_dossier_plusieurs_cibles_seule_la_cible_arbitree_sort():
    reg = [_triage("d_multi", {"forge_a.py": "E", "forge_b.py": "E"}),
           _arbitrage("d_multi", "forge_a.py")]
    file = al.file_owner_ombre(reg)
    assert len(file) == 1 and file[0]["cibles"] == ["forge_b.py"]
    reg.append(_arbitrage("d_multi", "forge_b.py", "PERIMER"))
    assert al.file_owner_ombre(reg) == []


def test_arbitrage_d_un_autre_dossier_ne_sort_pas_la_cible():
    reg = [_triage("d1", {"forge_a.py": "E"}), _arbitrage("d_autre", "forge_a.py")]
    file = al.file_owner_ombre(reg)
    assert [d["dossier"] for d in file] == ["d1"] and file[0]["cibles"] == ["forge_a.py"]


@pytest.mark.parametrize("invalide", [
    {"kind": "arbitrage_owner", "dossier": "d1", "cible": "forge_a.py",
     "decision": "IGNORER", "ts": "t", "pointer_ref": "ref"},
    {"kind": "arbitrage_owner", "dossier": "d1", "cible": "forge_a.py", "ts": "t", "pointer_ref": "ref"},
    {"kind": "arbitrage_owner", "dossier": "d1", "cible": "forge_a.py",
     "decision": "CONSTRUIRE", "ts": "", "pointer_ref": "ref"},
    {"kind": "arbitrage_owner", "dossier": "d1", "cible": "forge_a.py",
     "decision": "CONSTRUIRE", "ts": "t", "pointer_ref": ""},
    {"kind": "arbitrage_owner", "dossier": "d1", "cible": "",
     "decision": "CONSTRUIRE", "ts": "t", "pointer_ref": "ref"},
    {"kind": "arbitrage_owner", "dossier": None, "cible": "forge_a.py",
     "decision": "CONSTRUIRE", "ts": "t", "pointer_ref": "ref"},
    "ligne_illisible",
    None,
])
def test_arbitrage_illisible_laisse_la_cible_en_file(invalide):
    file = al.file_owner_ombre([_triage("d1", {"forge_a.py": "E"}), invalide])
    assert len(file) == 1 and file[0]["cibles"] == ["forge_a.py"]


def test_enregistrer_arbitrage_owner_ecrit_entree_chainee_et_filtre(tmp_path, monkeypatch):
    ledger = tmp_path / "evolution_experiences.jsonl"
    monkeypatch.setattr(al, "_EVOLUTION_DIR", tmp_path)
    monkeypatch.setattr(al, "_EVOLUTION_LEDGER", ledger)
    monkeypatch.setattr(al, "_EVOLUTION_LEDGER_LEGACY", tmp_path / "legacy_absent.jsonl")
    assert al.enregistrer_arbitrage_owner("2834568e82a3", "forge_accelerator_router.py", "CONSTRUIRE", "ref.md")
    lignes = [json.loads(l) for l in ledger.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lignes) == 1
    rec = lignes[0]
    assert rec["kind"] == "arbitrage_owner" and rec["decision"] == "CONSTRUIRE" and rec["ts"]
    assert rec["chain_hash"] and rec["prev_hash"]
    assert al.verifier_chaine_evolution()["ok"] is True
    assert al.file_owner_ombre([_triage("2834568e82a3", {"forge_accelerator_router.py": "E"}), rec]) == []
    with pytest.raises(ValueError):
        al.enregistrer_arbitrage_owner("d1", "forge_x.py", "INCONNU", "ref")
    with pytest.raises(ValueError):
        al.enregistrer_arbitrage_owner("d1", "forge_x.py", "PERIMER", "")
    assert len([l for l in ledger.read_text(encoding="utf-8").splitlines() if l.strip()]) == 1


def test_mention_perime_exclue_de_modules_absents(tmp_path, monkeypatch):
    specs = tmp_path / "docs" / "specs"
    specs.mkdir(parents=True)
    (specs / "sample_spec.md").write_text(
        "# Spec test\n- `forge_ancien.py` [PERIME]\n- `forge_vivant_manquant.py` a construire\n",
        encoding="utf-8")
    monkeypatch.setattr(al, "ROOT", tmp_path)
    monkeypatch.setattr(al, "_docs_deportes", lambda: frozenset())
    absents = {it["module"] for it in al._modules_absents_des_docs()}
    assert "forge_ancien.py" not in absents
    assert "forge_vivant_manquant.py" in absents
