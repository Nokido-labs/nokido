"""NR 27/11 (capture owner, Vibe 3.1.5) : « Agent 'laforge' sets 'safety', which an agent may not set; it is ignored »
et « Settings for model 'mistral-medium-3.5' are ignored: no such model is available ». Un reglage ignore en silence
donne une fausse securite : l'agent ne pose plus 'safety', et chaque modele declare porte un `name` reel."""
import tomllib
from pathlib import Path

VIBE = Path(__file__).resolve().parents[2] / "config" / "clients" / "vibe"


def test_agent_laforge_ne_pose_pas_safety():
    agent = tomllib.loads((VIBE / "agents" / "laforge.toml").read_text(encoding="utf-8"))
    assert "safety" not in agent


def test_chaque_modele_declare_a_un_name_et_le_modele_actif_existe():
    cfg = tomllib.loads((VIBE / "config.toml").read_text(encoding="utf-8"))
    modeles = cfg.get("models", [])
    assert modeles and all(m.get("name") for m in modeles), modeles
    assert cfg.get("active_model") in {m.get("alias") or m.get("name") for m in modeles}
    assert not any(m.get("alias") == "mistral-medium-3.5" for m in modeles)
