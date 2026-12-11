# -*- coding: utf-8 -*-
"""NR critique externe 06/12 (P1 « TEST_VERIFIED a besoin d'un recu plus fort ») : le registre d'un job
(sandbox/jobs/<id>.json) porte `head_sha`, le HEAD sous lequel il a tourne ; recu_test_vert le confronte au test et au
code cites. Hors depot git : None (illisible), jamais un SHA invente."""
import subprocess

from nokido_agent.app import forge_job_runner as J


def test_head_sha_d_un_depot(tmp_path):
    g = ["git", "-c", "safe.directory=*", "-c", "user.email=t@t", "-c", "user.name=t", "-C", str(tmp_path)]
    subprocess.run(g + ["init", "-q"], check=True)
    (tmp_path / "f.txt").write_text("x", encoding="utf-8")
    subprocess.run(g + ["add", "f.txt"], check=True)
    subprocess.run(g + ["commit", "-q", "-m", "x"], check=True)
    attendu = subprocess.run(g + ["rev-parse", "HEAD"], capture_output=True, text=True, encoding="utf-8",
                             errors="replace", check=True).stdout.strip()
    assert J._head_sha(tmp_path) == attendu


def test_hors_depot_illisible(tmp_path):
    assert J._head_sha(tmp_path / "absent") is None
