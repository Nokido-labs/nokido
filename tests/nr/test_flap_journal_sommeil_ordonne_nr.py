"""NR : queue bornée, boot récent et sommeil ordonné du journal supervisor."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))

import forge_flap_journal as fj  # noqa: E402


def _setup(monkeypatch, tmp_path, prev, cur):
    events = []
    monkeypatch.setattr(fj, "SUPERVISOR_LOG", tmp_path / "laforge-master.log")
    monkeypatch.setattr(fj, "SOMMEIL_TRACE", tmp_path / "sommeils.json")
    monkeypatch.setattr(fj, "_fetch_status", lambda: {"services": cur})
    monkeypatch.setattr(fj, "_load_baseline", lambda: prev)
    monkeypatch.setattr(fj, "_save_baseline", lambda _obj: None)
    monkeypatch.setattr(fj, "_persist", lambda kind, _severity, _payload: events.append(kind))
    return events


def _states(prev_crash=1000, cur_crash=3, restarts=1):
    prev = {f"S{i}": {"restarts": 0, "uptime_s": 1000} for i in range(8)}
    cur = {f"S{i}": {"restarts": 0, "uptime_s": 1100} for i in range(8)}
    prev["Crash"] = {"restarts": 0, "uptime_s": prev_crash}
    cur["Crash"] = {"restarts": restarts, "uptime_s": cur_crash}
    return prev, cur


def test_journal_de_3_mo_seule_fin_lue(monkeypatch, tmp_path):
    path = tmp_path / "laforge-master.log"
    path.write_bytes(b"x" * (3 * 1024 * 1024) + b"\nFIN\n")
    monkeypatch.setattr(fj, "SUPERVISOR_LOG", path)
    real_open = Path.open
    read_sizes = []

    class TrackingFile:
        def __init__(self, wrapped):
            self.wrapped = wrapped

        def __enter__(self):
            self.wrapped.__enter__()
            return self

        def __exit__(self, *args):
            return self.wrapped.__exit__(*args)

        def seek(self, *args):
            return self.wrapped.seek(*args)

        def tell(self):
            return self.wrapped.tell()

        def read(self, size=-1):
            read_sizes.append(size)
            return self.wrapped.read(size)

    monkeypatch.setattr(Path, "open", lambda self, *a, **kw: TrackingFile(real_open(self, *a, **kw))
                        if self == path else real_open(self, *a, **kw))
    lines = fj._lire_fin_journal()
    assert lines == ["FIN"]
    assert read_sizes == [2 * 1024 * 1024]


def test_boot_recent_ne_cree_pas_de_flap(monkeypatch, tmp_path):
    prev, cur = _states()
    events = _setup(monkeypatch, tmp_path, prev, cur)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    (tmp_path / "laforge-master.log").write_text(
        f"[{stamp}.000] [SUPERVISOR] {fj._BOOT_MARKER} ...\n", encoding="utf-8")
    result = fj.run_cycle()
    assert "flap:Crash" not in events and result["events"] == 0


def test_message_ram_sleeping_ne_cree_pas_de_flap(monkeypatch, tmp_path):
    prev, cur = _states()
    events = _setup(monkeypatch, tmp_path, prev, cur)
    (tmp_path / "laforge-master.log").write_text(
        "[2026-11-19 10:00:00.000] RAM 91.4% > 88% — sleeping non-essential services\n",
        encoding="utf-8")
    result = fj.run_cycle()
    assert "flap:Crash" in events and result["events"] == 1


def test_mort_reelle_sans_ordre_est_un_flap(monkeypatch, tmp_path):
    prev, cur = _states()
    events = _setup(monkeypatch, tmp_path, prev, cur)
    (tmp_path / "laforge-master.log").write_text("journal sans ordre\n", encoding="utf-8")
    result = fj.run_cycle()
    assert "flap:Crash" in events and result["events"] == 1
