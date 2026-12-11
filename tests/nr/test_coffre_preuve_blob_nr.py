"""NR coffre P0 : VERIFIED = test reussi prouve par junit + blob identique. Depot git factice, aucun reseau."""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

_P = Path(__file__).resolve().parents[2] / "tools" / "forge_coffre_obsidian.py"
_spec = importlib.util.spec_from_file_location("forge_coffre_obsidian", _P)
co = importlib.util.module_from_spec(_spec)
sys.modules["forge_coffre_obsidian"] = co
_spec.loader.exec_module(co)

NR = "test_mod_nr"


def _g(d, *a):
    return subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=n", *a], cwd=d, check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def depot(tmp_path, monkeypatch):
    _g(tmp_path, "init", "-q")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "mod.py").write_text("X = 1\n")
    _g(tmp_path, "add", ".")
    _g(tmp_path, "commit", "-qm", "un")
    monkeypatch.setattr(co, "ROOT", tmp_path)
    return tmp_path


def _junit(d, nom, etat, sha, cls=NR, ts="2026-12-09T10:00:00"):
    corps = {"ok": "", "failed": "<failure message='x'/>", "skipped": "<skipped/>", "error": "<error/>"}[etat]
    p = d / nom
    p.write_text(f'<testsuites><testsuite timestamp="{ts}"><testcase classname="tests.nr.{cls}" name="test_a">'
                 f"{corps}</testcase></testsuite></testsuites>")
    return {"sha": sha, "ts": ts, "cas": co.lire_junit(p, sha)["cas"]}


def _etat(depot, junits, lies=(NR,)):
    sha = _g(depot, "rev-parse", "HEAD")
    return co.etat_preuve("tools/mod.py", list(lies), junits, sha)


def test_reussi_blob_identique_verified(depot):
    sha = _g(depot, "rev-parse", "HEAD")
    r = _etat(depot, [_junit(depot, "j.xml", "ok", sha)])
    assert r["etat"] == "VERIFIED" and r["verified_blob_sha"] == r["current_blob_sha"]
    assert r["verified_at"] == "2026-12-09T10:00:00" and r["verified_by"] == [f"{NR}::test_a"]


def test_module_modifie_apres_preuve_stale(depot):
    sha = _g(depot, "rev-parse", "HEAD")
    j = _junit(depot, "j.xml", "ok", sha)
    (depot / "tools" / "mod.py").write_text("X = 2\n")
    _g(depot, "commit", "-qam", "deux")
    r = _etat(depot, [j])
    assert r["etat"] == "STALE" and r["verified_blob_sha"] != r["current_blob_sha"]


def test_echec_failed(depot):
    sha = _g(depot, "rev-parse", "HEAD")
    assert _etat(depot, [_junit(depot, "j.xml", "failed", sha)])["etat"] == "FAILED"
    assert _etat(depot, [_junit(depot, "j.xml", "error", sha)])["etat"] == "FAILED"


def test_test_absent_du_junit_declared(depot):
    sha = _g(depot, "rev-parse", "HEAD")
    assert _etat(depot, [_junit(depot, "j.xml", "ok", sha, cls="test_autre_nr")])["etat"] == "DECLARED"


def test_aucun_junit_zero_verified(depot):
    assert _etat(depot, [])["etat"] == "DECLARED"
    assert _etat(depot, [], lies=())["etat"] == "UNKNOWN"


def test_skipped_n_est_pas_reussi(depot):
    sha = _g(depot, "rev-parse", "HEAD")
    assert _etat(depot, [_junit(depot, "j.xml", "skipped", sha)])["etat"] == "DECLARED"


def test_junit_sans_sha_jamais_devine(depot):
    j, rejets = co.charger_junits([str(depot / "absent.xml")], [])
    assert j == [] and rejets


def test_sha_lu_du_manifeste_voisin(depot):
    sha = _g(depot, "rev-parse", "HEAD")
    _junit(depot, "j.xml", "ok", sha)
    (depot / "manifest.json").write_text(f'{{"commit_sha": "{sha}"}}')
    j, rejets = co.charger_junits([str(depot / "j.xml")], [])
    assert len(j) == 1 and j[0]["sha"] == sha and not rejets


def test_note_porte_les_champs_de_preuve():
    n = co.note("o", "organe", "tools/mod.py", [], "# x", [], source_sha="a" * 40, evidence_status="VERIFIED",
                preuve={"current_blob_sha": "b1", "verified_blob_sha": "b1", "verified_commit_sha": "c1",
                        "verified_by": ["nr::t"], "verified_at": "2026-12-09T10:00:00"})
    for s in ("verified_blob_sha: b1", "current_blob_sha: b1", "verified_commit_sha: c1",
              "verified_by: [nr::t]", "verified_at: 2026-12-09T10:00:00"):
        assert s in n
