"""NR 17/11 : pouls du WAL en MODE OMBRE (mesure + phase, aucune action sans drapeau), famine lue d'un pouls a
l'autre, illisible jamais 0, cable dans le tick d'homeostasie."""
from pathlib import Path

from nokido_agent.app import forge_db_path as dp


def test_phase_wal_pure():
    assert dp.phase_wal(None, 50, None) == "illisible"
    assert dp.phase_wal(600, 50, 10) == "clairance"
    assert dp.phase_wal(200, 50, 150) == "famine_suspecte"      # > 2 x 64 Mo et ne redescend pas
    assert dp.phase_wal(200, 50, 300) == "nominal"              # redescend : remise a zero a eu lieu
    assert dp.phase_wal(200, 50, None) == "nominal"             # un seul pouls ne fait pas une famine
    assert dp.phase_wal(10, 96, 10) == "vasoconstriction"
    assert dp.phase_wal(67, 87, 67) == "nominal"                # mesure du 17/11 : RAM 87 %, WAL 67 Mo


def _monde(tmp_path, monkeypatch, wal_octets):
    db = tmp_path / "embeddings.db"
    db.write_bytes(b"")
    (tmp_path / "embeddings.db-wal").write_bytes(b"\0" * wal_octets)
    monkeypatch.setattr(dp, "DB_PATH", str(db))
    monkeypatch.setattr(dp, "__file__", str(tmp_path / "app" / "forge_db_path.py"))
    appels = []
    monkeypatch.setattr(dp, "checkpoint_wal", lambda *a, **k: appels.append(1) or {"fait": True})
    return appels


def test_ombre_n_agit_pas_et_journalise(tmp_path, monkeypatch):
    appels = _monde(tmp_path, monkeypatch, 600 * 1024 * 1024)
    res = dp.pouls_wal(ram_pct=87.0)
    assert res["phase"] == "clairance" and res["mode"] == "ombre" and appels == []
    assert (tmp_path / "sandbox" / "logs" / "wal_pouls.jsonl").read_text(encoding="utf-8").count("\n") == 1


def test_drapeau_actif_reutilise_checkpoint_wal(tmp_path, monkeypatch):
    appels = _monde(tmp_path, monkeypatch, 600 * 1024 * 1024)
    (tmp_path / "sandbox" / "maintenance").mkdir(parents=True)
    (tmp_path / "sandbox" / "maintenance" / "wal_pouls.actif").write_text("")
    res = dp.pouls_wal(ram_pct=87.0)
    assert res["mode"] == "actif" and appels == [1]


def test_pouls_cable_dans_le_tick():
    src = (Path(dp.__file__).resolve().parent / "forge_homeostasis_orchestrator.py").read_text(encoding="utf-8")
    assert "pouls_wal(ram, state.get(\"wal_mo_precedent\"))" in src
