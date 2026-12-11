"""NR 06/12 (critique ChatGPT, P1 « TEST_VERIFIED sans recu d'execution ») : un test CITE et RESOLU gardait
TEST_VERIFIED -- un test qui existe n'est pas un test vert. TEST_VERIFIED exige un recu : `(recu: job_<id>)` dont le
journal (sandbox/jobs/<id>.log) rapporte des tests passes, aucun echec, et nomme le fichier de test cite s'il y en a un.
Sans recu vert : NOKIDO_EXISTING redescend en OBSERVED ; EVIDENCE est refusee a la promotion (controle 7)."""
import json
import re
import subprocess

from nokido_agent.app import forge_watch_agent as W

VERT = "job_aaaaaaaaaaaa"
ROUGE = "job_bbbbbbbbbbbb"
SANS_NOM = "job_cccccccccccc"
SANS_SHA = "job_eeeeeeeeeeee"
RC_KO = "job_ffffffffffff"


def _git(r, *a):
    return subprocess.run(["git", "-c", "safe.directory=*", "-c", "user.email=t@t", "-c", "user.name=t", "-C", str(r),
                           *a], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          check=True).stdout.strip()


def _racine(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "m.py").write_text("class Cadence:\n    def tick(self):\n        return 1\n", encoding="utf-8")
    (tmp_path / "tests" / "nr").mkdir(parents=True)
    (tmp_path / "tests" / "nr" / "test_m_nr.py").write_text("def test_tick():\n    assert True\n", encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "app", "tests")
    _git(tmp_path, "commit", "-q", "-m", "x")
    sha = _git(tmp_path, "rev-parse", "HEAD")
    j = tmp_path / "sandbox" / "jobs"
    j.mkdir(parents=True)
    vert = "tests/nr/test_m_nr.py .\nBILAN pytest rc=0 : 1 passed in 0.1s\n"
    for jid, log, rc, head in ((VERT, vert, "0", sha),
                               (ROUGE, "tests/nr/test_m_nr.py F\n1 failed, 3 passed in 0.2s\n", "1", sha),
                               (SANS_NOM, "BILAN pytest rc=0 : 9 passed in 0.1s\n", "0", sha),
                               (SANS_SHA, vert, "0", None),       # job lance avant le 06/12 : aucun SHA enregistre
                               (RC_KO, vert, "137", sha)):        # journal vert mais processus tue
        (j / f"{jid}.log").write_text(log, encoding="utf-8")
        (j / f"{jid}.rc").write_text(rc, encoding="utf-8")
        (j / f"{jid}.json").write_text(json.dumps({"job_id": jid, "head_sha": head}), encoding="utf-8")
    return tmp_path


def _juge(prompt, meta=None):
    out = []
    for bloc in re.split(r"(?m)(?=^AFFIRMATION \d+ :)", prompt):
        m = re.match(r"AFFIRMATION (\d+) :", bloc)
        if m:
            out.append({"n": int(m.group(1)), "verdict": "SUPPORTED",
                        "preuves": sorted(set(re.findall(r"\[(C\d+)\]", bloc))), "raison": "faux juge"})
    return json.dumps(out)


def test_recu_test_vert(tmp_path):
    r = _racine(tmp_path)
    assert W.recu_test_vert(r, VERT, "tests/nr/test_m_nr.py")
    assert not W.recu_test_vert(r, ROUGE, "tests/nr/test_m_nr.py")       # un echec dans le journal
    assert not W.recu_test_vert(r, SANS_NOM, "tests/nr/test_m_nr.py")    # le journal ne nomme pas ce test
    # 06/12 (critique externe P1) : « ce test precis a passe sur ce code precis »
    assert not W.recu_test_vert(r, SANS_NOM)                             # aucun test nomme : rien a rattacher
    assert not W.recu_test_vert(r, "job_dddddddddddd")                  # journal absent : pas de recu
    assert not W.recu_test_vert(r, SANS_SHA, "tests/nr/test_m_nr.py")    # code teste inconnu
    assert not W.recu_test_vert(r, RC_KO, "tests/nr/test_m_nr.py")       # code de sortie non nul


def test_recu_perime_si_le_test_ou_le_code_a_change(tmp_path):
    r = _racine(tmp_path)
    (r / "tests" / "nr" / "test_m_nr.py").write_text("def test_tick():\n    assert 1\n", encoding="utf-8")
    assert not W.recu_test_vert(r, VERT, "tests/nr/test_m_nr.py")        # test modifie depuis le SHA du job
    _git(r, "checkout", "--", "tests")
    assert W.recu_test_vert(r, VERT, "tests/nr/test_m_nr.py")
    (r / "app" / "m.py").write_text("class Cadence:\n    pass\n", encoding="utf-8")
    assert not W.recu_test_vert(r, VERT, "tests/nr/test_m_nr.py", code_paths=["app/m.py"])  # code modifie


def _existing(recu=""):
    return ("## 2. NOKIDO_EXISTING\n"
            "- [TEST_VERIFIED] tick est teste par `tests/nr/test_m_nr.py:test_tick`%s.\n"
            "## 3. EVIDENCE\n- [DECLARED] x (preuve: E1)\n" % recu)


def test_test_cite_sans_recu_redescend(tmp_path):
    v = W.verifier_affirmations_code(_existing(), racine=_racine(tmp_path), juge_fn=_juge, code_head="abc123")
    assert v["corps"].splitlines()[1].startswith("- [OBSERVED]"), v["corps"]


def test_test_cite_recu_rouge_redescend(tmp_path):
    v = W.verifier_affirmations_code(_existing(f" (recu: {ROUGE})"), racine=_racine(tmp_path), juge_fn=_juge,
                                     code_head="abc123")
    assert v["corps"].splitlines()[1].startswith("- [OBSERVED]"), v["corps"]


def test_test_cite_recu_vert_garde_test_verified(tmp_path):
    v = W.verifier_affirmations_code(_existing(f" (recu: {VERT})"), racine=_racine(tmp_path), juge_fn=_juge,
                                     code_head="abc123")
    assert v["corps"].splitlines()[1].startswith("- [TEST_VERIFIED]"), v["corps"]


def _fiche(ligne_evidence):
    return ("## NOKIDO_EXISTING\n- app/m.py:1 x\n\n## EVIDENCE\n%s\n\n## GAPS\n- [UNKNOWN] neant\n\n"
            "## DECISION\nvaleur: NOUVEAU\n" % ligne_evidence)


def test_evidence_test_verified_sans_recu_refusee(tmp_path):
    r = _racine(tmp_path)
    m = W._controles_promotion(_fiche("- [TEST_VERIFIED] la source dit que c'est teste (preuve: E1)"), r)
    assert any(x.startswith("(7)") for x in m), m
    m = W._controles_promotion(_fiche(f"- [TEST_VERIFIED] tick vert (recu: {ROUGE}) (preuve: E1)"), r)
    assert any(x.startswith("(7)") for x in m), m


def test_evidence_test_verified_recu_vert_admise(tmp_path):
    r = _racine(tmp_path)
    m = W._controles_promotion(_fiche(f"- [TEST_VERIFIED] tick vert tests/nr/test_m_nr.py (recu: {VERT}) "
                                      "(preuve: E1)"), r)
    assert not any(x.startswith("(7)") for x in m), m
