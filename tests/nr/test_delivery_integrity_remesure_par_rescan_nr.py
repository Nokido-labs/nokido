"""NR -- delivery_integrity : les 4 types de constats SANS re-mesure (18 constats jamais refermables, diagnostic
CLAUDE_DESKTOP 28/11, bb discovered_facts/delivery_integrity_diagnostic_20261128) se re-mesurent par RESCAN :
constat encore produit -> PERSISTE, disparu -> RESOLU, scan qui casse -> INCONNU (jamais RESOLU)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import forge_delivery_integrity as DI  # noqa: E402

CAS = [("attestation_contredite", "_scan_attestation_contredite"),
       ("pointeur_spec_recopie", "_scan_false_attestations"),
       ("commits_non_pousses", "_scan_unpushed"),
       ("ci_non_observable", "_scan_ci_failures")]


@pytest.mark.parametrize("kind, scan", CAS)
def test_persiste_si_le_rescan_le_reproduit(monkeypatch, kind, scan):
    monkeypatch.setattr(DI, scan, lambda *a, **k: [{"kind": kind, "target": "T1"}, {"kind": "autre", "target": "T1"}])
    assert DI.remesurer(kind, "T1")["etat"] == "PERSISTE"


@pytest.mark.parametrize("kind, scan", CAS)
def test_resolu_si_le_rescan_ne_le_produit_plus(monkeypatch, kind, scan):
    monkeypatch.setattr(DI, scan, lambda *a, **k: [{"kind": kind, "target": "AUTRE"}])
    assert DI.remesurer(kind, "T1")["etat"] == "RESOLU"


@pytest.mark.parametrize("kind, scan", CAS)
def test_inconnu_si_le_rescan_casse(monkeypatch, kind, scan):
    def _casse(*a, **k):
        raise RuntimeError("gh non authentifie")
    monkeypatch.setattr(DI, scan, _casse)
    assert DI.remesurer(kind, "T1")["etat"] == "INCONNU"
