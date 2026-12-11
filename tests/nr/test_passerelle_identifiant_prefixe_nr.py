# -*- coding: utf-8 -*-
"""NR -- 24/11 : NVIDIA NIM nomme ses modeles AVEC le prefixe du fournisseur (`nvidia/nemotron-...`). La sonde
l'enregistre sous (nvidia, nvidia/nemotron-...) ; nod demande `nvidia/nemotron-...` ; la passerelle coupait au
premier `/` et cherchait (nvidia, nemotron-...) -> « jamais mesure », refus d'un modele pourtant APPELLE."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    sys.path.insert(0, str(_p))

from nokido_agent.tools import forge_openai_proxy as PX  # noqa: E402


def test_identifiant_complet_du_fournisseur_retrouve_son_verdict(monkeypatch):
    """`nvidia/nemotron-x` est servi quand la sonde a mesure (nvidia, nvidia/nemotron-x) APPELLE."""
    monkeypatch.setattr(PX, "_verdicts_outils", lambda *a, **k: {("nvidia", "nvidia/nemotron-x"): "APPELLE"})
    monkeypatch.setattr(PX, "_surfaces_outils",
                        lambda: {"nvidia": ("NVIDIA_API_KEY", "https://integrate.api.nvidia.com/v1")})
    voie = PX._resoudre_voie_outils("nvidia/nemotron-x")
    assert voie["etat"] == "SERVI", voie
    assert voie["modele"] == "nvidia/nemotron-x"


def test_modele_mesure_sans_outils_prend_la_voie_directe(monkeypatch):
    """04/12 (n8n Assistant) : `nvidia/nemotron-x` servi AVEC outils, mais le test de connexion SANS outils
    partait vers `ask` -> « Provider 'nvidia' inconnu ». Un modele NOMME et mesure = UNE voie, outils ou non."""
    monkeypatch.setattr(PX, "_verdicts_outils", lambda *a, **k: {("nvidia", "nvidia/nemotron-x"): "APPELLE"})
    monkeypatch.setattr(PX, "_surfaces_outils",
                        lambda: {"nvidia": ("NVIDIA_API_KEY", "https://integrate.api.nvidia.com/v1")})
    assert PX._servi_en_direct("nvidia/nemotron-x") is True
    assert PX._servi_en_direct("nokido/auto") is False      # la cascade garde sa voie
    assert PX._servi_en_direct("groq-llama-70b") is False   # alias `ask` inchange
    assert PX._servi_en_direct("nvidia/jamais-mesure") is False
    src = (ROOT / "tools" / "forge_openai_proxy.py").read_text(encoding="utf-8")
    corps = src.split("async def chat_completions(", 1)[1]
    assert corps.index("_servi_en_direct(model)") < corps.index('hub_call("ask"'), \
        "la voie directe doit etre choisie AVANT l'appel ask"


def test_forme_courte_inchangee(monkeypatch):
    """`groq/openai/gpt-oss-120b` reste resolu sous (groq, openai/gpt-oss-120b) ; un non mesure reste refuse."""
    monkeypatch.setattr(PX, "_verdicts_outils", lambda *a, **k: {("groq", "openai/gpt-oss-120b"): "APPELLE"})
    monkeypatch.setattr(PX, "_surfaces_outils",
                        lambda: {"groq": ("GROQ_API_KEY", "https://api.groq.com/openai/v1")})
    assert PX._resoudre_voie_outils("groq/openai/gpt-oss-120b")["modele"] == "openai/gpt-oss-120b"
    assert PX._resoudre_voie_outils("groq/inconnu")["etat"] == "REFUSE"
