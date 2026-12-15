"""NR 15/12 -- S3/F2 (FERMETURE_167 lot 1) : l'autorite de signature HUB est bornee a la racine du workflow canonique.

`forge_ci_reference.signer_run` refuse, AVANT toute lecture du journal ou de la preuve, un ci_proof.json situe hors
de `racine_preuves_workflow()`, et refuse aussi quand cette racine est illisible (jamais de repli). Une preuve DANS la
racine franchit ce garde (elle echoue ensuite sur le journal absent : le motif le prouve).
"""
# pylint: disable=missing-function-docstring,redefined-outer-name
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(os.environ.get("NR_RACINE_CODE") or Path(__file__).resolve().parents[2])


@pytest.fixture
def ref(monkeypatch):
    for sous in ("app", "tools"):
        monkeypatch.syspath_prepend(str(ROOT / sous))
    monkeypatch.delitem(sys.modules, "forge_ci_reference", raising=False)
    import forge_ci_reference as mod
    return mod


def _preuve(dossier):
    dossier.mkdir(parents=True)
    p = dossier / "ci_proof.json"
    p.write_text(json.dumps({"target_sha": "a" * 40}), encoding="utf-8")
    return p


def test_preuve_hors_racine_jamais_signee(ref, tmp_path):
    p = _preuve(tmp_path / "ailleurs" / "artefacts")
    r = ref.signer_run(p, "r1", None, journal=tmp_path / "absent.jsonl", racine_preuves=tmp_path / "canonique")
    assert r["ok"] is False and "hors de la racine" in r["motif"]


def test_racine_illisible_refuse(ref, tmp_path, monkeypatch):
    p = _preuve(tmp_path / "canonique" / "x" / "artefacts")

    def _absente(*_a, **_k):
        raise ValueError("racine absente du workflow")
    monkeypatch.setattr(ref, "racine_preuves_workflow", _absente)
    r = ref.signer_run(p, "r1", None, journal=tmp_path / "absent.jsonl")
    assert r["ok"] is False and "ILLISIBLE" in r["motif"]


def test_remontee_par_dotdot_refusee(ref, tmp_path):
    _preuve(tmp_path / "ailleurs")
    detour = tmp_path / "canonique" / ".." / "ailleurs" / "ci_proof.json"
    (tmp_path / "canonique").mkdir()
    r = ref.signer_run(detour, "r1", None, journal=tmp_path / "absent.jsonl", racine_preuves=tmp_path / "canonique")
    assert r["ok"] is False and "hors de la racine" in r["motif"]


def test_preuve_dans_la_racine_franchit_le_garde(ref, tmp_path):
    p = _preuve(tmp_path / "canonique" / "ci-reference-x" / "artefacts")
    r = ref.signer_run(p, "r1", None, journal=tmp_path / "absent.jsonl", racine_preuves=tmp_path / "canonique")
    assert r["ok"] is False and "journal des runs illisible" in r["motif"]
