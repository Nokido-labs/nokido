"""NR : la garde de branche est cablee au hook pre-push REEL (.githooks/pre-push).

Le hook est execute sur un depot temporaire (copie du hook + du gate), stdin simule, aucun reseau,
aucun push. Egress/cliquets absents du depot temporaire -> neutralises.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ZERO = "0" * 40


def _git(cwd, *a):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=cwd,
                          capture_output=True, text=True, check=True).stdout.strip()


def _depot(tmp_path):
    d = tmp_path / "r"
    (d / "tools").mkdir(parents=True)
    (d / ".githooks").mkdir()
    shutil.copy(REPO / ".githooks" / "pre-push", d / ".githooks" / "pre-push")
    shutil.copy(REPO / "tools" / "forge_pre_push_gate.py", d / "tools" / "forge_pre_push_gate.py")
    _git(d, "init", "-q")
    (d / "f").write_text("1")
    _git(d, "add", "f")
    _git(d, "commit", "-qm", "c1")
    c1 = _git(d, "rev-parse", "HEAD")
    (d / "f").write_text("2")
    _git(d, "commit", "-qam", "c2")
    c2 = _git(d, "rev-parse", "HEAD")
    _git(d, "checkout", "-q", "-b", "autre", c1)
    (d / "g").write_text("x")
    _git(d, "add", "g")
    _git(d, "commit", "-qm", "diverge")
    c3 = _git(d, "rev-parse", "HEAD")
    return d, c1, c2, c3


def _hook(d, ligne):
    env = dict(os.environ)
    env.pop("GIT_DIR", None)
    return subprocess.run([sys.executable, str(d / ".githooks" / "pre-push"), "origin", "file:///nul"],
                          cwd=d, input=ligne + "\n", text=True, capture_output=True, env=env, timeout=60)


def test_wip_refuse(tmp_path):
    d, c1, c2, _ = _depot(tmp_path)
    r = _hook(d, f"refs/heads/wip/x {c2} refs/heads/wip/x {ZERO}")
    assert r.returncode == 1 and "wip" in r.stderr


def test_force_push_alpha_refuse(tmp_path):
    d, c1, c2, c3 = _depot(tmp_path)
    r = _hook(d, f"refs/heads/alpha {c2} refs/heads/alpha {c3}")
    assert r.returncode == 1 and "force-push" in r.stderr


def test_fast_forward_alpha_accepte(tmp_path):
    d, c1, c2, _ = _depot(tmp_path)
    r = _hook(d, f"refs/heads/alpha {c2} refs/heads/alpha {c1}")
    assert r.returncode == 0, r.stderr


def test_suppression_branche_non_protegee_acceptee(tmp_path):
    d, c1, c2, _ = _depot(tmp_path)
    r = _hook(d, f"(delete) {ZERO} refs/heads/feature {c1}")
    assert r.returncode == 0, r.stderr
