"""NR 27/11 : une demande ACP deposee doit reveiller son consommateur.

Mesure : battement sandbox/acp_worker.heartbeat fige a 20:48:03Z (redemarrage de pile), demandes `acp` restees
REQUESTED (e11f95e0..., job_61c447fbd258) ; au retour du worker, les anciennes sont REFUSEES « job perime »
(logs/supervisor/NokidoAcpWorker.log 21:46:19 local). Meme patron que la veille (_reveiller_consommateur).
"""
import importlib.util
import inspect
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "tools" / "forge_acp_hub.py"


def _module():
    spec = importlib.util.spec_from_file_location("forge_acp_hub_nr_reveil", _SRC)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_le_depot_appelle_le_reveil():
    m = _module()
    src = inspect.getsource(m.deposer)
    assert "_reveiller_worker(" in src
    assert src.index("os.replace(") < src.index("_reveiller_worker(")  # le job existe avant le reveil


def test_reveil_vise_le_service_acp(monkeypatch):
    m = _module()
    vus = []
    assert m._reveiller_worker(_ouvrir=lambda url: vus.append(url)) == "DEMANDE"
    assert vus and "NokidoAcpWorker" in vus[0]


def test_reveil_en_echec_n_empeche_pas_le_depot(tmp_path):
    m = _module()

    def boom(_url):
        raise OSError("superviseur muet")
    assert m._reveiller_worker(_ouvrir=boom).startswith("ECHEC")


def test_sous_test_sans_ouvreur_aucun_vrai_superviseur():
    m = _module()
    assert m._reveiller_worker() == "SAUTE_SOUS_TEST"
