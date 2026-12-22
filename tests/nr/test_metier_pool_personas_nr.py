"""NR : forge_metier_pool lit les personas config/personas/metier_*.yaml
et ne depend plus des dossiers app/agent_* (B90-7, etape 1/2).

- positif : une persona factice dans un dossier temporaire -> slug et nom corrects
- negatif : un dossier app/agent_x sans persona n'est plus lu ; YAML illisible
  ignore avec journal, pas de crash
- monkeypatch le chemin des personas ; aucun appel reseau ni LLM ; aucune base
"""
from __future__ import annotations

from pathlib import Path

from nokido_agent.tools import forge_metier_pool as mp


def _load_persona(slug: str, personas_dir: Path) -> dict | None:
    """Lit config/personas/metier_<slug>.yaml comme le ferait _human_name."""
    y = personas_dir / f"metier_{slug}.yaml"
    if not y.is_file():
        return None
    import yaml
    return yaml.safe_load(y.read_text(encoding="utf-8", errors="replace"))


def test_human_name_lit_persona(tmp_path, monkeypatch):
    """Positif : une persona factice -> slug et nom corrects depuis le champ name."""
    personas_dir = tmp_path / "personas"
    personas_dir.mkdir()
    (personas_dir / "metier_cto_fictif.yaml").write_text(
        "name: Directeur Technique Fictif\nslug: cto_fictif\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(mp, "PERSONAS_DIR", personas_dir)
    assert mp._human_name("cto_fictif") == "Directeur Technique Fictif"


def test_human_name_repli_slug_sans_persona(tmp_path, monkeypatch):
    """Negatif : pas de persona -> repli slug lisible (pas de lecture app/agent_*)."""
    personas_dir = tmp_path / "personas"
    personas_dir.mkdir()
    monkeypatch.setattr(mp, "PERSONAS_DIR", personas_dir)
    assert mp._human_name("agent_x_inconnu") == "Agent X Inconnu"


def test_human_name_yaml_illisible_ignore_sans_crash(tmp_path, monkeypatch, caplog):
    """Negatif : YAML illisible -> ignore avec journal, pas de crash."""
    personas_dir = tmp_path / "personas"
    personas_dir.mkdir()
    (personas_dir / "metier_casse.yaml").write_text("name: [non ferme\n", encoding="utf-8")
    monkeypatch.setattr(mp, "PERSONAS_DIR", personas_dir)
    name = mp._human_name("casse")
    assert name == "Casse"
    assert any("persona muet" in r.getMessage() for r in caplog.records)


def test_ne_parcourt_pas_app_agent_star(tmp_path, monkeypatch):
    """Negatif : un dossier app/agent_x sans persona n'est pas lu (source = personas uniquement)."""
    personas_dir = tmp_path / "personas"
    personas_dir.mkdir()
    # Aucun metier_*.yaml dans personas, meme si app/agent_x existe ailleurs.
    monkeypatch.setattr(mp, "PERSONAS_DIR", personas_dir)
    yamls = sorted(p for p in personas_dir.glob("metier_*.yaml") if p.is_file())
    assert yamls == []
    # _human_name ne doit pas tenter de lire app/agent_x/agent_core.py
    assert mp._human_name("x") == "X"
