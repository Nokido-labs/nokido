"""NR 04/12 (choix owner « Intention ou sommeil ») : n8n, Nod et n8n-sandbox renaissaient a chaque relance du moteur
Docker (restart: unless-stopped), sans intention. Le broker doit permettre de RETIRER cette politique, et rien d'autre :
seule la forme `update --restart no <cibles du cycle de vie>` passe ; toute autre option d'update reste retenue."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))

from forge_docker_agent import decide  # noqa: E402


def test_update_restart_no_sur_tiers_declares_autorise():
    assert decide(["update", "--restart", "no", "n8n", "nod-80f4-server-1"])[0] == "ALLOW"
    assert decide(["update", "--restart=no", "n8n-sandbox-sandbox-api-1"])[0] == "ALLOW"


def test_update_qui_rend_persistant_retenu():
    assert decide(["update", "--restart", "unless-stopped", "n8n"])[0] == "PARK"
    assert decide(["update", "--restart=always", "n8n"])[0] == "PARK"


def test_update_autre_option_retenue():
    assert decide(["update", "--memory", "1g", "n8n"])[0] == "PARK"
    assert decide(["update", "--restart", "no", "--cpus", "2", "n8n"])[0] == "PARK"


def test_update_cible_etrangere_ou_absente_retenue():
    assert decide(["update", "--restart", "no", "postgres-etranger"])[0] == "PARK"
    assert decide(["update", "--restart", "no"])[0] == "PARK"


class _Fini:
    def __init__(self, rc):
        self.returncode, self.stdout, self.stderr = rc, "", ""


def _isoler(monkeypatch, tmp_path, rc=0):
    import forge_docker_agent as A
    monkeypatch.setattr(A, "INTENTIONS_CONSOMMATEURS", tmp_path)
    monkeypatch.setattr(A, "_audit", lambda rec: None)
    monkeypatch.setattr(A.subprocess, "run", lambda *a, **k: _Fini(rc))
    return A


def test_start_reussi_pose_l_intention_stop_la_retire(monkeypatch, tmp_path):
    """L'emetteur de l'intention que lit forge_docker_keeper._tick_consommateurs : le geste explicite du broker."""
    A = _isoler(monkeypatch, tmp_path)
    A.run_docker(["start", "n8n"])
    assert float((tmp_path / "n8n.wanted").read_text(encoding="utf-8")) > 0
    A.run_docker(["stop", "n8n"])
    assert not (tmp_path / "n8n.wanted").exists()


def test_start_echoue_ou_refuse_ne_pose_rien(monkeypatch, tmp_path):
    A = _isoler(monkeypatch, tmp_path, rc=1)
    A.run_docker(["start", "n8n"])
    A.run_docker(["start", "etranger"])
    assert list(tmp_path.iterdir()) == []
