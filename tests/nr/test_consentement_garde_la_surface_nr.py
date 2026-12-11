"""NR 21/11 -- le consentement au tray met a jour le ring et sa trace, sans ecraser la SURFACE declaree par l'owner.

Mesure : OAUTH_NKC_MAMMOUTH_HEADLESS_1 inscrit « surface: headless » (choix owner, ad2f09f91) ; apres le consentement de
18:46, le registre disait « interactive » (inscrire_client_oauth forcait la valeur par update). Meme defaut deja paye pour
`_note` le 20/11. Une identite NOUVELLE garde le defaut « interactive ».
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_ring_admin as R  # noqa: E402


def _store(tmp_path, monkeypatch, agents):
    s = tmp_path / "agent_identities.json"
    s.write_text(json.dumps({"agents": agents}), encoding="utf-8")
    monkeypatch.setattr(R, "_STORE", s)
    monkeypatch.setattr(R, "load", lambda: json.loads(s.read_text(encoding="utf-8")))
    monkeypatch.setattr(R, "_audit", lambda *a, **k: None)
    return s


def test_surface_headless_conservee_au_consentement(tmp_path, monkeypatch):
    s = _store(tmp_path, monkeypatch, {"OAUTH_NKC_X": {"ring": 1, "surface": "headless", "_note": "choix owner"}})
    assert R.inscrire_client_oauth("OAUTH_NKC_X", 1, "consentement owner au tray 18:46")["ok"]
    e = json.loads(s.read_text(encoding="utf-8"))["agents"]["OAUTH_NKC_X"]
    assert e["surface"] == "headless" and e["_note"] == "choix owner"
    assert e["_consentement"].startswith("consentement owner") and e["ring"] == 1


def test_identite_nouvelle_surface_interactive_par_defaut(tmp_path, monkeypatch):
    s = _store(tmp_path, monkeypatch, {})
    assert R.inscrire_client_oauth("OAUTH_NKC_Y", 2, "consentement")["ok"]
    e = json.loads(s.read_text(encoding="utf-8"))["agents"]["OAUTH_NKC_Y"]
    assert e["surface"] == "interactive" and e["ring"] == 2
