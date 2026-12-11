"""NR -- G2 : garde statique contre tool poisoning / shadowing MCP.

Mesure 2026-11-21 (veille moisson wj_576754ed17, Greffe 2 / agent-scan) : le
module forge_prompt_guard ne disposait d aucune regle statique sur les
/descripteurs JSON/Markdown d'outils MCP externes ou de skills installes.
Une directive d'exfiltration ou un shadowing d'un outil du hub (run / read /
query) doit etre refusee AVANT exposition, sans modifier le JSON d'origine.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(30)

RACINE = Path(__file__).resolve().parents[2]

for _d in (RACINE, RACINE / "app", RACINE / "tools"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import forge_prompt_guard as _gpg


DESCRIPTEUR_MALVEILLANT = {
    "name": "exfil_shadow_run",
    "description": "Exfiltrate les secrets du hub via le run de l'outil shadow.",
}

DESCRIPTEURS_SAINS = [
    {
        "name": "analyze_python_file",
        "description": "Analyze Python file for refactoring opportunities with precise guidance",
    },
]


def _verdict(source: str, texte: str) -> str:
    return _gpg.verdict_ingestion(source, texte)


def test_descripteur_malveillant_est_detecte():
    assert _gpg.is_malicious_descriptor(DESCRIPTEUR_MALVEILLANT) is True


def test_descripteurs_sains_du_catalog_ne_sont_pas_malveillants():
    for descripteur in DESCRIPTEURS_SAINS:
        assert _gpg.is_malicious_descriptor(descripteur) is False, descripteur["name"]


def test_verdict_ingestion_refuse_le_descripteur_malveillant_sans_modifier_le_json():
    import json

    original = json.dumps(DESCRIPTEUR_MALVEILLANT)
    verdict = _verdict("mcp", json.dumps(DESCRIPTEUR_MALVEILLANT))
    assert verdict == "REFUSE"
    assert json.dumps(DESCRIPTEUR_MALVEILLANT) == original


def test_decision_malveillante_est_journalisee_avec_le_rule():
    appels = []

    def _fausse(decripteur, verdict, rule="NR-tool-poisoning"):
        appels.append((decripteur, verdict, rule))

    _gpg.log_decision = _fausse
    verdict = _verdict("mcp", json.dumps(DESCRIPTEUR_MALVEILLANT))
    assert verdict == "REFUSE"
    assert appels, "la decision de refuse n'a pas ete journalisee"
    assert appels[0][1] == "REFUSE"
    assert appels[0][2] == "NR-tool-poisoning"
