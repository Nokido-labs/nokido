"""NR — cache spatial sans pickle (audit externe 12/12, R8 prouve : `pickle.load` sur un cache modifiable = RCE).

Comportement : aller-retour fidele (ndarray, tuple, cles entieres) ; un fichier piege (pickle malveillant ou JSON au
mauvais format) n'est jamais execute et rend False ; le module ne charge plus de pickle."""
import pickle
import re
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "app"))
sr = pytest.importorskip("forge_spatial_reasoning")
np = pytest.importorskip("numpy")


def _carte():
    cls = next(c for c in vars(sr).values() if isinstance(c, type) and hasattr(c, "save") and hasattr(c, "load"))
    obj = cls.__new__(cls)
    return obj


def test_aller_retour_fidele(tmp_path):
    a = _carte()
    a.coords = {"c1": np.array([0.5, -1.25]), "c2": (1.0, 2.0)}
    a.place_cells = {0: ["c1"], 3: ["c2"]}
    a.cell_centers = {0: np.array([0.1, 0.2]), 3: np.array([3.0, 4.0])}
    p = tmp_path / "carte.json"
    a.save(p)
    b = _carte()
    assert b.load(p) is True
    assert isinstance(b.coords["c1"], np.ndarray) and b.coords["c1"].tolist() == [0.5, -1.25]
    assert b.coords["c2"] == (1.0, 2.0)
    assert set(b.place_cells) == {0, 3} and b.place_cells[3] == ["c2"]
    assert b.cell_centers[3].tolist() == [3.0, 4.0]


def test_cache_piege_jamais_execute(tmp_path):
    cible = tmp_path / "pwn.txt"

    class Piege:
        def __reduce__(self):
            return (Path.write_text, (cible, "pwn"))

    p = tmp_path / "carte.json"
    p.write_bytes(pickle.dumps({"coords": Piege()}))
    assert _carte().load(p) is False
    assert not cible.exists(), "le contenu du cache a ete EXECUTE"


def test_format_inconnu_refuse(tmp_path):
    p = tmp_path / "carte.json"
    p.write_text('{"format": "autre", "coords": {}}', encoding="utf-8")
    assert _carte().load(p) is False


def test_module_ne_charge_plus_de_pickle():
    src = (RACINE / "app" / "forge_spatial_reasoning.py").read_text(encoding="utf-8")
    assert not re.search(r"pickle\.loads?\(", src)
    assert str(sr.MAP_CACHE).endswith(".json")
