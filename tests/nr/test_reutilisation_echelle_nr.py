# -*- coding: utf-8 -*-
"""NR critique externe 06/12 (question 4) : reutilisation en ECHELLE RETRIEVED -> CONSUMED -> CITED -> ACTED_ON ->
EFFECT_VERIFIED, chaque echelon sur SON emetteur : journal d'usage RAG (ids, positif), commits qui citent la fiche ou
sa veille (wj_), commits qui touchent app/ ou tools/. EFFECT_VERIFIED n'a pas d'emetteur : DIT, jamais atteint par
deduction. Suivi git = arbre de HEAD (staged != commite)."""
import json
import subprocess

from nokido_agent.app import forge_watch_agent as W


def _git(r, *a):
    subprocess.run(["git", "-c", "safe.directory=*", "-C", str(r), *a], check=True, capture_output=True,
                   text=True, encoding="utf-8", errors="replace")


def _depot(tmp_path):
    r = tmp_path
    (r / "docs" / "veilles").mkdir(parents=True)
    (r / "app").mkdir()
    _git(r, "init", "-q")
    _git(r, "config", "user.email", "nr@local")
    _git(r, "config", "user.name", "nr")
    for n, wj in (("fiche_a.md", "wj_aaaaaaaaaa"), ("fiche_b.md", "wj_bbbbbbbbbb"), ("fiche_c.md", "wj_cccccccccc")):
        (r / "docs" / "veilles" / n).write_text("# t\nveille %s\n" % wj, encoding="utf-8")
    _git(r, "add", "docs")
    _git(r, "commit", "-q", "-m", "docs: fiches")
    (r / "app" / "m.py").write_text("x = 1\n", encoding="utf-8")
    _git(r, "add", "app")
    _git(r, "commit", "-q", "-m", "feat: applique la veille wj_aaaaaaaaaa")
    (r / "docs" / "note.md").write_text("n\n", encoding="utf-8")
    _git(r, "add", "docs/note.md")
    _git(r, "commit", "-q", "-m", "docs: voir fiche_b.md")
    k = lambda f: "idx_POST_COMMIT_git_docs_veilles_%s_md_p0_1" % f
    j = r / "usage.jsonl"
    j.write_text("\n".join(json.dumps(d) for d in (
        {"ids": [k("fiche_a"), k("fiche_c")], "positif": k("fiche_a"), "ts": 1.0},
        {"ids": [k("fiche_b")], "positif": "", "ts": 2.0})) + "\n", encoding="utf-8")
    return r, j


def test_echelle_par_emetteur(tmp_path):
    r, j = _depot(tmp_path)
    m = W.reutilisation_fiches(r, journal=j)
    d = m["detail"]
    assert d["fiche_a.md"]["niveau"] == "ACTED_ON", d["fiche_a.md"]
    assert d["fiche_b.md"]["niveau"] == "COMMIT_REFERENCED", d["fiche_b.md"]  # 3e critique : plus « CITED »
    assert d["fiche_c.md"]["niveau"] == "RETRIEVED", d["fiche_c.md"]
    # 3e critique ChatGPT P1-4 : le recu vert du test = TEST_VERIFIED ; EFFECT_VERIFIED sans emetteur, DIT
    assert m["echelle"]["ACTED_ON"] == 1 and m["echelle"]["TEST_VERIFIED"] == 0
    assert m["echelle"]["EFFECT_VERIFIED"] == 0 and "EFFECT_VERIFIED" in m["sans_emetteur"]


def test_staged_n_est_pas_suivi(tmp_path):
    r, j = _depot(tmp_path)
    (r / "docs" / "veilles" / "fiche_d.md").write_text("# d\n", encoding="utf-8")
    _git(r, "add", "docs/veilles/fiche_d.md")
    m = W.reutilisation_fiches(r, journal=j)
    assert m["detail"]["fiche_d.md"]["suivie_git"] is False and "fiche_d.md" in m["non_suivies"]
