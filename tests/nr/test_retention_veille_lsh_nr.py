"""NR 01/12 -- le magasin MinHash/LSH de la voie deterministe (sandbox/veille_digest_lsh.db, digest_sig + digest_bande)
est borne par la retention (garde firehose au commit 2f61f4138 : tables sans purge = croissance illimitee). Borne par
COUNT (VEILLE_LSH_KEEP plus recentes), bandes des signatures retirees retirees avec elles (index job_id, jamais un
balayage), dry-run sans effet, et l'appel figure dans run_retention.
"""
from __future__ import annotations

import importlib.util
import inspect
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
wa = pytest.importorskip("forge_watch_agent")


def _retention():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("forge_log_retention_nr", ROOT / "tools" / "forge_log_retention.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _remplir(db: Path, n: int):
    c = wa._lsh_conn(db)
    try:
        for i in range(n):
            sig = wa.minhash_signature(" ".join("mot%d_%d" % (i, k) for k in range(40)))
            wa._lsh_enregistrer(c, sig, "wj_%06d" % i, "sha%d" % i)
            c.execute("UPDATE digest_sig SET created_at = ? WHERE job_id = ?", ("2026-12-01T00:00:%02d" % i, "wj_%06d" % i))
        c.commit()
    finally:
        c.close()


def test_borne_par_count_avec_les_bandes(tmp_path, monkeypatch):
    db = tmp_path / "lsh.db"
    _remplir(db, 5)
    monkeypatch.setenv("VEILLE_LSH_KEEP", "2")
    r = _retention()._purge_veille_lsh(False, db=db)
    assert r["signatures_retirees"] == 3
    c = wa._lsh_conn(db)
    try:
        restants = [x[0] for x in c.execute("SELECT job_id FROM digest_sig ORDER BY job_id")]
        assert restants == ["wj_000003", "wj_000004"]
        orphelines = c.execute("SELECT COUNT(*) FROM digest_bande WHERE job_id NOT IN (SELECT job_id FROM digest_sig)")
        assert orphelines.fetchone()[0] == 0
    finally:
        c.close()


def test_dry_run_sans_effet(tmp_path, monkeypatch):
    db = tmp_path / "lsh.db"
    _remplir(db, 4)
    monkeypatch.setenv("VEILLE_LSH_KEEP", "1")
    r = _retention()._purge_veille_lsh(True, db=db)
    assert r["signatures_retirees"] == 3 and r["dry_run"] is True
    c = wa._lsh_conn(db)
    try:
        assert c.execute("SELECT COUNT(*) FROM digest_sig").fetchone()[0] == 4
    finally:
        c.close()


def test_magasin_absent_dit(tmp_path):
    assert "skipped" in _retention()._purge_veille_lsh(False, db=tmp_path / "absent.db")


def test_cable_dans_run_retention():
    assert "_purge_veille_lsh(dry)" in inspect.getsource(_retention().run_retention)
