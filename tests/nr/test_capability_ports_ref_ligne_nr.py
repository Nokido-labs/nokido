"""NR (CI b2c7efa81, 20/12) : le gate « ports arretes dans docs/ » prenait une reference de ligne
`fichier.py:7474` pour un port arrete cite vivant, et bloquait la CI de reference."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("forge_capability_audit", ROOT / "tools" / "forge_capability_audit.py")
CA = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CA)


def test_reference_de_ligne_n_est_pas_un_port():
    assert not CA._mention_port("monté à `tools/nokido_hub.py:7474`", "7474")
    assert not CA._mention_port("alpha `tools/forge_task_executor.py:5557-5568` refusent", "5557")
    assert not CA._mention_port("voir docs/x.md:8100 pour le detail", "8100")


def test_un_vrai_port_reste_detecte():
    assert CA._mention_port("le reranker ecoute sur localhost:8100", "8100")
    assert CA._mention_port("port :8100 (reranker)", "8100")
    assert CA._mention_port("http://127.0.0.1:7474/health", "7474")


def test_port_plus_long_n_est_pas_le_port():
    assert not CA._mention_port("service sur localhost:81000", "8100")


def test_ligne_mixte_reference_puis_vrai_port():
    assert CA._mention_port("nokido_hub.py:7474 puis localhost:7474", "7474")
