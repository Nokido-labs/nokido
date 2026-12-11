"""NR : le delestage (verdict de sommeil commun) epargne un executeur dont l'agent a une tache pending."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app import forge_resource_manager as rm  # noqa: E402


def _etat(monkeypatch, agent, n, libre=8.0):
    monkeypatch.setattr(rm, "_travail_en_vol", lambda s: [])
    monkeypatch.setattr(rm, "_agent_du_service", lambda s: agent)
    monkeypatch.setattr(rm, "_taches_de_l_agent", lambda a: n)
    monkeypatch.setattr(rm, "_ram_libre_gb", lambda: libre)
    monkeypatch.setattr(rm, "_supervisor_auth_headers", lambda: {})
    monkeypatch.setattr(rm, "_retenir_evince", lambda s: None)
    monkeypatch.setattr(rm, "_audit_lifecycle", lambda *a, **k: None)

    class _R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    import urllib.request as ur
    monkeypatch.setattr(ur, "urlopen", lambda *a, **k: _R())


def test_executeur_a_tache_pending_epargne(monkeypatch):
    _etat(monkeypatch, "OPENCODE_DEFAUT2", 2)
    ok, motif = rm._sleep_service_verdict("NokidoTaskExecutorOpencodeDefaut2")
    assert not ok and "TACHE_PENDING" in motif


def test_executeur_sans_tache_endormissable(monkeypatch):
    _etat(monkeypatch, "OPENCODE_DEFAUT2", 0)
    assert rm._sleep_service_verdict("NokidoTaskExecutorOpencodeDefaut2")[0] is True


def test_non_executeur_inchange(monkeypatch):
    _etat(monkeypatch, "X", 5)
    assert rm._sleep_service_verdict("NokidoAutre")[0] is True


def test_urgence_vitale_prime(monkeypatch):
    _etat(monkeypatch, "OPENCODE_DEFAUT2", 2, libre=0.0)
    assert rm._sleep_service_verdict("NokidoTaskExecutorOpencodeDefaut2")[0] is True
