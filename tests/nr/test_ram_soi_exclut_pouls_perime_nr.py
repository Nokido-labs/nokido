import json
import sys
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT / "app") not in sys.path:
    sys.path.insert(0, str(ROOT / "app"))

import forge_process_inventory as inv  # noqa: E402
import forge_resource_manager as rm  # noqa: E402


def _write_hb(sandbox: Path, name: str, payload: dict) -> None:
    (sandbox / name).write_text(json.dumps(payload), encoding="utf-8")


def test_pouls_vivant_compte_et_pouls_mort_ou_recycle_exclu(tmp_path, monkeypatch):
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir(parents=True)

    _write_hb(sandbox, "vivant.heartbeat", {"pid": 1111, "create_time": 1000.0, "agent": "live"})
    _write_hb(sandbox, "task_executor_codex.heartbeat", {"pid": 2222, "create_time": 1000.0, "agent": "codex"})
    _write_hb(sandbox, "recycle.heartbeat", {"pid": 3333, "create_time": 1000.0, "agent": "recycled"})

    monkeypatch.setattr(inv, "_donnees", lambda: tmp_path)
    monkeypatch.setattr(psutil, "pid_exists", lambda pid: pid in (1111, 3333))

    class _FakeProc:
        def __init__(self, pid: int):
            self._pid = pid

        def create_time(self) -> float:
            return 1000.0 if self._pid == 1111 else 2000.0

    monkeypatch.setattr(psutil, "Process", _FakeProc)

    vivants, perimes = inv._battements_par_pid_avec_perimes()

    assert 1111 in vivants
    assert vivants[1111]["identite"] == "vivant.heartbeat"
    assert 2222 not in vivants
    assert 3333 not in vivants

    perimes_noms = {p["identite"] for p in perimes}
    assert perimes_noms == {"task_executor_codex.heartbeat", "recycle.heartbeat"}

    ligne = rm.resume_attribution({
        "verdict": "SOI",
        "soi_gb": 1.0,
        "non_soi_gb": 0.5,
        "incertain_gb": 0.1,
        "illisibles": 0,
        "top_soi": [{"organe": "vivant.heartbeat", "gb": 1.0}],
        "pouls_perimes": perimes,
    })
    assert "soi: vivant.heartbeat 1.0 Go" in ligne
    assert "pouls perime:" in ligne
    assert "task_executor_codex.heartbeat" in ligne
    assert "recycle.heartbeat" in ligne


def test_pid_recycle_sans_create_time_dans_le_pouls(tmp_path, monkeypatch):
    """Cas reel 15/12 : les pouls n'ecrivent pas create_time. Un process NE APRES la derniere ecriture du pouls
    ne peut pas en etre l'auteur (pid recycle) : perime. Ne avant : vivant (constitution : sans preuve, pas NON)."""
    import os
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir(parents=True)
    _write_hb(sandbox, "ancien.heartbeat", {"pid": 4444, "agent": "ancien"})
    _write_hb(sandbox, "recycle_sans_ct.heartbeat", {"pid": 5555, "agent": "recycle"})
    for nom in ("ancien.heartbeat", "recycle_sans_ct.heartbeat"):
        os.utime(sandbox / nom, (5000.0, 5000.0))

    monkeypatch.setattr(inv, "_donnees", lambda: tmp_path)
    monkeypatch.setattr(psutil, "pid_exists", lambda pid: pid in (4444, 5555))

    class _FakeProc:
        def __init__(self, pid: int):
            self._pid = pid

        def create_time(self) -> float:
            return 4000.0 if self._pid == 4444 else 9000.0

    monkeypatch.setattr(psutil, "Process", _FakeProc)

    vivants, perimes = inv._battements_par_pid_avec_perimes()
    assert 4444 in vivants
    assert 5555 not in vivants
    assert {p["identite"] for p in perimes} == {"recycle_sans_ct.heartbeat"}


def test_orphelins_gardent_le_pouls_du_parent_mort(tmp_path, monkeypatch):
    """Regression vue 15/12 (job_85c8fdc534ba) : exclure le pouls perime de TOUTE lecture rendait l'orphelin
    invisible -- il se prouve justement par le pouls d'un parent mort. Seule l'ATTRIBUTION RAM l'ecarte."""
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir(parents=True)
    _write_hb(sandbox, "parent_mort.heartbeat", {"pid": 6666, "agent": "x", "enfants": [6667]})
    monkeypatch.setattr(inv, "_donnees", lambda: tmp_path)
    monkeypatch.setattr(psutil, "pid_exists", lambda pid: False)
    assert 6666 in inv._battements_par_pid()
    assert 6666 not in inv._battements_par_pid(vivants_seuls=True)
