from pathlib import Path
from tools import forge_ci_proof as f

REEL = Path(f.__file__).resolve().parent.parent / "ci_proof.json"


def test_reel_refuse_sans_redirection(monkeypatch):
    monkeypatch.delenv("CI_PROOF_TMP", raising=False)
    avant = REEL.read_bytes() if REEL.exists() else None
    ok, motif = f.ecrire(REEL, {"a": 1})
    assert not ok and "REFUS" in motif
    assert (REEL.read_bytes() if REEL.exists() else None) == avant


def test_reel_redirige_vers_tmp(monkeypatch, tmp_path):
    monkeypatch.setenv("CI_PROOF_TMP", str(tmp_path))
    avant = REEL.read_bytes() if REEL.exists() else None
    ok, _ = f.ecrire(REEL, {"a": 1})
    assert ok and (tmp_path / "ci_proof.json").exists()
    assert (REEL.read_bytes() if REEL.exists() else None) == avant
