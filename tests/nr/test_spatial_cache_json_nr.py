"""NR — R8 : cache SpatialMap en JSON uniquement (pas de pickle, gestion d'erreurs)."""
import ast
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "app"))


def test_spatial_cache_save_load_etat_identique(tmp_path, monkeypatch):
    import forge_spatial_reasoning as sr

    cache = tmp_path / "spatial_map.json"
    monkeypatch.setattr(sr, "MAP_CACHE", cache)

    m1 = sr.SpatialMap()
    m1.coords = {"a": (1.0, 2.0, 0)}
    m1.place_cells = {0: ["a"]}
    m1.cell_centers = {0: (1.0, 2.0)}
    m1.save(cache)

    m2 = sr.SpatialMap()
    assert m2.load(cache) is True
    assert m2.coords == m1.coords
    assert m2.place_cells == m1.place_cells
    assert m2.cell_centers == m1.cell_centers


def test_spatial_cache_json_invalide_retourne_false(tmp_path):
    import forge_spatial_reasoning as sr

    cache = tmp_path / "corrompu.json"
    cache.write_text("{ not json", encoding="utf-8")
    assert sr.SpatialMap().load(cache) is False


def test_spatial_cache_format_inconnu_retourne_false(tmp_path, monkeypatch):
    import forge_spatial_reasoning as sr

    cache = tmp_path / "autre_format.json"
    cache.write_text(json.dumps({"format": "pickle", "coords": {"di": []}}), encoding="utf-8")
    assert sr.SpatialMap().load(cache) is False

    monkeypatch.setattr(sr, "_FORMAT_CACHE", "autre-format")
    cache.write_text(json.dumps({"format": "nokido-spatial-v1", "coords": {"di": []}}), encoding="utf-8")
    assert sr.SpatialMap().load(cache) is False


def test_spatial_reasoning_sans_pickle():
    src = (RACINE / "app" / "forge_spatial_reasoning.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all("pickle" not in alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is None or "pickle" not in node.module
        elif isinstance(node, ast.Name):
            assert node.id != "pickle"
