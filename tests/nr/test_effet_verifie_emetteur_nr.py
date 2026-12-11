# -*- coding: utf-8 -*-
"""NR 06/12 (critique ChatGPT, echelle de reutilisation ; reste « EFFECT_VERIFIED sans emetteur ») : EFFECT_VERIFIED
= la fiche a ete APPLIQUEE (commit qui la cite et touche app/ ou tools/) ET l'effet est PROUVE par un recu
d'execution vert (recu_test_vert : journal de job, rc 0, head_sha, test et code inchanges) d'un test que CE commit
a pose. Sans recu (ou recu perime) : ACTED_ON, jamais deduit."""
import json
import subprocess

from nokido_agent.app import forge_watch_agent as W


def _git(r, *a):
    return subprocess.run(["git", "-c", "safe.directory=*", "-C", str(r), *a], check=True, capture_output=True,
                          text=True, encoding="utf-8", errors="replace").stdout.strip()


def _depot(tmp_path, *, recu="vert"):
    r = tmp_path
    for d in ("docs/veilles", "app", "tests/nr", "sandbox/jobs"):
        (r / d).mkdir(parents=True)
    _git(r, "init", "-q")
    _git(r, "config", "user.email", "nr@local")
    _git(r, "config", "user.name", "nr")
    (r / "docs" / "veilles" / "fiche_a.md").write_text("# a\nveille wj_aaaaaaaaaa\n", encoding="utf-8")
    _git(r, "add", "docs")
    _git(r, "commit", "-q", "-m", "docs: fiche")
    (r / "app" / "m.py").write_text("x = 1\n", encoding="utf-8")
    (r / "tests" / "nr" / "test_m_nr.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    _git(r, "add", "app", "tests")
    _git(r, "commit", "-q", "-m", "feat: applique la veille wj_aaaaaaaaaa")
    sha = _git(r, "rev-parse", "HEAD")
    if recu:
        j = r / "sandbox" / "jobs"
        log = ("NR tests/nr/test_m_nr.py\n1 passed in 0.1s\n" if recu == "vert"
               else "NR tests/nr/test_m_nr.py\n1 failed in 0.1s\n")
        (j / "job_000000000001.log").write_text(log, encoding="utf-8")
        (j / "job_000000000001.rc").write_text("0" if recu == "vert" else "1", encoding="utf-8")
        (j / "job_000000000001.json").write_text(json.dumps({"head_sha": sha}), encoding="utf-8")
    u = r / "usage.jsonl"
    u.write_text(json.dumps({"ids": ["idx_POST_COMMIT_git_docs_veilles_fiche_a_md_p0_1"], "ts": 1.0}) + "\n",
                 encoding="utf-8")
    return r, u


def test_recu_vert_du_test_du_commit_donne_effect_verified(tmp_path):
    r, u = _depot(tmp_path)
    m = W.reutilisation_fiches(r, journal=u)
    # 3e critique ChatGPT P1-4 : recu vert du test du commit = TEST_VERIFIED, pas l'effet revendique par la fiche
    assert m["detail"]["fiche_a.md"]["niveau"] == "TEST_VERIFIED", m["detail"]["fiche_a.md"]
    assert m["echelle"]["TEST_VERIFIED"] == 1 and m["echelle"]["EFFECT_VERIFIED"] == 0
    assert "EFFECT_VERIFIED" in m["sans_emetteur"]


def test_sans_recu_reste_acted_on(tmp_path):
    r, u = _depot(tmp_path, recu=None)
    m = W.reutilisation_fiches(r, journal=u)
    assert m["detail"]["fiche_a.md"]["niveau"] == "ACTED_ON" and m["echelle"]["TEST_VERIFIED"] == 0


def test_recu_rouge_reste_acted_on(tmp_path):
    r, u = _depot(tmp_path, recu="rouge")
    assert W.reutilisation_fiches(r, journal=u)["detail"]["fiche_a.md"]["niveau"] == "ACTED_ON"


def test_recu_perime_si_le_code_a_change(tmp_path):
    r, u = _depot(tmp_path)
    (r / "app" / "m.py").write_text("x = 2\n", encoding="utf-8")  # code modifie depuis le SHA du job
    assert W.reutilisation_fiches(r, journal=u)["detail"]["fiche_a.md"]["niveau"] == "ACTED_ON"
