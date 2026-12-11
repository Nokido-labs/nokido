"""NR 04/12 (owner : veilles sur H) : les veilles vivent sur H depuis le 25/11 (forge_veille_index_e.INDEX =
H:/nokido_veille_index.db, 6,01 Go, -shm du jour) ; E:/nokido_veille_index.db (5,50 Go, 17/11) est la copie d'AVANT.
forge_coffre_obsidian lisait encore E: par défaut -> la projection Obsidian montrait un index périmé. Une seule
source : l'index de l'organe propriétaire (forge_veille_index_e)."""
import importlib.util
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _charger(nom):
    spec = importlib.util.spec_from_file_location(nom + "_nr", RACINE / "tools" / (nom + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_obsidian_lit_l_index_de_l_organe(monkeypatch):
    monkeypatch.delenv("NOKIDO_VEILLE_INDEX", raising=False)
    idx = _charger("forge_veille_index_e")
    obs = _charger("forge_coffre_obsidian")
    assert Path(obs.INDEX_E) == Path(idx.INDEX), (obs.INDEX_E, idx.INDEX)
    assert not str(obs.INDEX_E).upper().startswith("E:"), obs.INDEX_E
