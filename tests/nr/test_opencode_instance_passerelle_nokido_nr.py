"""NR 28/11 (choix owner « via la passerelle :7777 ») : une instance OpenCode dont le modele commence par `nokido/`
passe par NokidoOpenAIProxy (pare-feu semantique + identite), jamais en direct ni par Zen.

Mesure 27/11 : les executeurs OpenCode chargeaient la config globale (MCP seul) et partaient en direct chez Zen ;
gratuits Zen epuises (job_0e5ea3c2 : deepseek-v4.1-flash-free puis nemotron-3.5-super-vl-free « limite gratuite »).
nvidia/nemotron-3.5-super-vl-120b-a12b est servi par :7777 et mesure APPELLE (24/11, nod).
"""
import json
from pathlib import Path

import nokido_agent.tools.forge_task_executor as TE

M = "nokido/nvidia/nemotron-3.5-super-vl-120b-a12b"


def test_fournisseur_nokido_vers_la_passerelle():
    cfg = TE._config_opencode_instance("OPENCODE_NEMOTRON", M)
    p = cfg["provider"]["nokido"]
    assert p["options"]["baseURL"].rstrip("/").endswith(":7777/v1")
    assert "{env:FORGE_TOKEN_OPENCODE_NEMOTRON}" in p["options"]["apiKey"]
    assert "nvidia/nemotron-3.5-super-vl-120b-a12b" in p["models"]
    assert cfg["model"] == M and cfg["small_model"] == M
    assert cfg["enabled_providers"] == ["nokido"]  # ni Zen ni direct : la passerelle seule


def test_aucune_cle_de_fournisseur_injectee():
    assert TE._env_cle_fournisseur(M) is None  # la passerelle authentifie par le jeton derive de l'instance


def test_instance_nemotron_declaree_sur_la_passerelle():
    inst = json.loads((Path(__file__).resolve().parents[2] / "config" / "opencode_instances.json").read_text(encoding="utf-8"))
    assert inst["OPENCODE_NEMOTRON"]["modele"] == M
