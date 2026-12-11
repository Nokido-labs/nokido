"""NR (owner 01/12 ~20 h 45 : « coupe l'acces gcp, le free tier arrive a son terme ») : plus AUCUN chemin vers Vertex.

Le STOP du superviseur n'est qu'un sommeil (voulu_jusqua) : une tache agent=ANTIGRAVITY_GCP, ou le repli de la classe
FORT, le reveillait. Coupure durable : interrupteur lu a CHAQUE ouverture du slot (config/agy_gcp.json, echec ferme),
ANTIGRAVITY_GCP hors de la classe FORT, service desactive.
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE.parent, RACINE, RACINE / "tools"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))
_spec = importlib.util.spec_from_file_location("task_executor_nr_coupure_gcp", RACINE / "tools" / "forge_task_executor.py")
te = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(te)


def test_interrupteur_coupe_refuse_le_slot(tmp_path, monkeypatch):
    cfg = tmp_path / "agy_gcp.json"
    cfg.write_text(json.dumps({"coupe": True, "motif": "free tier termine"}), encoding="utf-8")
    monkeypatch.setattr(te, "AGY_GCP_CONFIG", cfg)
    with pytest.raises(te.SlotHeadlessNonAutorise, match="COUPE"):
        te._env_vertex_gcp({"APPDATA": str(tmp_path), "LAFORGE_AGY_GCP_PROJECT": "p"})


def test_interrupteur_illisible_reste_ferme(tmp_path, monkeypatch):
    cfg = tmp_path / "agy_gcp.json"
    cfg.write_text("{pas du json", encoding="utf-8")
    monkeypatch.setattr(te, "AGY_GCP_CONFIG", cfg)
    with pytest.raises(te.SlotHeadlessNonAutorise, match="COUPE"):
        te._env_vertex_gcp({"APPDATA": str(tmp_path), "LAFORGE_AGY_GCP_PROJECT": "p"})


def test_gcp_hors_de_la_classe_fort():
    assert "ANTIGRAVITY_GCP" not in te._CLASSES_CAPACITE["FORT"]


def test_config_reelle_coupee_et_service_desactive():
    assert json.loads((RACINE / "config" / "agy_gcp.json").read_text(encoding="utf-8"))["coupe"] is True
    toml = (RACINE / "proxy_deno" / "core" / "services.toml").read_text(encoding="utf-8")
    bloc = toml.split('name = "NokidoTaskExecutorAntigravityGcp"', 1)[1].split("[[service]]", 1)[0]
    assert re.search(r"^disabled\s*=\s*true", bloc, re.M), "service AGY-GCP encore active"
