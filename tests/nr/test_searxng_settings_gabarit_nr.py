"""NR -- le gabarit settings.yml de SearXNG charge tous ses moteurs sans erreur.

Mesure 2026-11-19 (docker logs searxng-laforge) : a chaque demarrage, 5 moteurs en erreur.
wikipedia, wikidata et openstreetmap « requires general.contact_url » -> trois sources perdues
pour l'organe de recherche ; ahmia et torch « can't register engine » (proxy Tor absent).
Le gabarit doit poser general.contact_url (choix owner : le depot public, aucune donnee
personnelle) et RETIRER ahmia/torch -- un moteur seulement `disabled` est quand meme charge.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_searxng_keeper as K  # noqa: E402


def _generer(tmp_path, monkeypatch) -> str:
    monkeypatch.setattr(K, "SETTINGS_DIR", tmp_path)
    monkeypatch.setattr(K, "SETTINGS_FILE", tmp_path / "settings.yml")
    monkeypatch.setattr(K, "_log", lambda *_a, **_k: None)
    K._write_settings()
    return (tmp_path / "settings.yml").read_text(encoding="utf-8")


def test_contact_url_pose_sans_donnee_personnelle(tmp_path, monkeypatch):
    t = _generer(tmp_path, monkeypatch)
    assert "general:" in t and "contact_url:" in t
    assert "@" not in t.split("contact_url:")[1].splitlines()[0]


def test_moteurs_tor_retires_du_chargement(tmp_path, monkeypatch):
    t = _generer(tmp_path, monkeypatch)
    assert "remove:" in t and "- ahmia" in t and "- torch" in t
    assert "use_default_settings: true" not in t


def test_le_gabarit_reste_un_yaml_valide(tmp_path, monkeypatch):
    import yaml

    d = yaml.safe_load(_generer(tmp_path, monkeypatch))
    assert d["use_default_settings"]["engines"]["remove"] == ["ahmia", "torch"]
    assert d["server"]["limiter"] is False and "json" in d["search"]["formats"]
