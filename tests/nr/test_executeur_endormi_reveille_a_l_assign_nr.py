"""NR 15/11 : un executeur endormi par `endormir_executeurs_inactifs` ne doit pas laisser une tache sans preneur.

Reveil pilote par la DEMANDE (owner 31/10) : (1) on n'endort pas un executeur dont l'agent a une tache pending ;
(2) l'assignation demande le demarrage de l'executeur endormi, sans attendre la baisse de pression.
"""
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))

import forge_resource_manager as rm  # noqa: E402


def _etat(monkeypatch, pending):
    monkeypatch.setattr(rm, "_registre_corps", lambda: {"NokidoTaskExecutorAntigravity": 1})
    monkeypatch.setattr(rm, "_memoire_privee_mb", lambda pid: 900.0)
    monkeypatch.setattr(rm, "_free_now", lambda: 1.0)
    monkeypatch.setattr(rm, "_travail_en_vol", lambda nom: [])
    monkeypatch.setattr(rm, "_agent_du_service", lambda nom: "ANTIGRAVITY")
    monkeypatch.setattr(rm, "_taches_de_l_agent", lambda ag: 1 if pending else 0)
    dormis = []
    monkeypatch.setattr(rm, "_sleep_service_verdict", lambda nom: dormis.append(nom) or (True, "ACCEPTE"))
    return dormis


def test_executeur_avec_tache_pending_n_est_pas_endormi(monkeypatch):
    dormis = _etat(monkeypatch, pending=True)
    actions = rm.endormir_executeurs_inactifs(8.0, refresh=lambda: 1.0)
    assert dormis == []
    assert any("TACHE_PENDING" in a for a in actions)


def test_executeur_oisif_reste_endormissable(monkeypatch):
    dormis = _etat(monkeypatch, pending=False)
    rm.endormir_executeurs_inactifs(8.0, refresh=lambda: 1.0)
    assert dormis == ["NokidoTaskExecutorAntigravity"]


def test_assignation_demande_le_reveil_de_l_executeur_endormi(tmp_path, monkeypatch):
    from nokido_agent.app import forge_mcp_registry as mr
    (tmp_path / "proxy_deno" / "core").mkdir(parents=True)
    (tmp_path / "proxy_deno" / "core" / "services.toml").write_text(
        '[[service]]\nname = "NokidoTaskExecutorAntigravity"\n'
        'args = ["x.py", "--agent", "ANTIGRAVITY"]\n', encoding="utf-8")
    reg = mr.ToolRegistry.__new__(mr.ToolRegistry)
    reg.root = tmp_path
    vus = []

    class _Rep:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(__import__("urllib.request").request, "urlopen",
                        lambda req, timeout=None: vus.append(req.full_url) or _Rep())
    monkeypatch.setattr("threading.Thread", lambda target=None, **k: types.SimpleNamespace(start=target))
    reg._reveiller_executeur_de("ANTIGRAVITY")
    assert vus == ["http://127.0.0.1:8765/supervisor/service/start/NokidoTaskExecutorAntigravity"]
