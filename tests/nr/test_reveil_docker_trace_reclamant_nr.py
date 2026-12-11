"""NR 27/11 (owner « pourquoi docker est allume ? », choix « reclamant obligatoire ») : Docker lance par le keeper a 15:01
sur un docker.wanted renouvele, docker.claims.json VIDE et docker.wanted.anonyme non rafraichi -> auteur ILLISIBLE.
`ensure_daemon` posait le drapeau sans trace. Chaque pose est desormais inscrite dans l'audit Docker EXISTANT
(forge_docker_audit.record : appelants + identite du processus) ; un motif vide = ANONYME, dit comme tel."""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE, RACINE / "app"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import forge_docker_agent as da  # noqa: E402


def _preparer(monkeypatch, tmp_path):
    traces = []
    monkeypatch.setattr(da, "daemon_up", lambda: False)
    monkeypatch.setattr(da, "WANT_FLAG", tmp_path / "docker.wanted")
    import importlib
    audit = importlib.import_module("nokido_agent.app.forge_docker_audit")   # celui qu'importe le code (pas tools/)
    monkeypatch.setattr(audit, "record", lambda action, reason, **extra: traces.append((action, reason, extra)))
    return traces


def test_pose_tracee_avec_motif(monkeypatch, tmp_path):
    traces = _preparer(monkeypatch, tmp_path)
    r = da.ensure_daemon("sidecar dense : Qdrant requis")
    assert r.get("action") == "docker_wanted_posted"
    assert traces and traces[-1][0] == "docker_wanted_pose"
    assert "Qdrant" in traces[-1][1]
    assert traces[-1][2].get("anonyme") is False


def test_pose_sans_motif_dite_anonyme(monkeypatch, tmp_path):
    traces = _preparer(monkeypatch, tmp_path)
    da.ensure_daemon("")
    assert traces and traces[-1][2].get("anonyme") is True
    assert "ANONYME" in traces[-1][1]
