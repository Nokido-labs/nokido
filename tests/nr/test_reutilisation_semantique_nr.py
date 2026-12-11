# -*- coding: utf-8 -*-
"""NR 06/12 (3e critique ChatGPT, P1-2 et P1-4) : l'echelle de reutilisation confondait les niveaux.
- top-1 d'une recherche (forge_rag_usage_signal.noter, positif FAIBLE) n'est PAS un usage : niveau TOP1, plus CONSUMED ;
- citation par une REPONSE = evenement `citation` (marquer_cite, chunk_id, FORT) : CITED_IN_ANSWER ;
- commit qui nomme la fiche ou sa veille : COMMIT_REFERENCED (plus « CITED ») ;
- recu vert du test du commit : TEST_VERIFIED ; EFFECT_VERIFIED (effet revendique mesure, preuve rattachee) n'a
  pas d'emetteur : DIT dans sans_emetteur, jamais atteint ;
- les compteurs de l'echelle sont PAR SIGNAL : une fiche nommee par un commit sans jamais etre retrouvee ne compte
  pas comme RETRIEVED."""
import json
import subprocess

from nokido_agent.app import forge_watch_agent as W

K = "idx_POST_COMMIT_git_docs_veilles_%s_md_p0_1"


def _git(r, *a):
    subprocess.run(["git", "-c", "safe.directory=*", "-C", str(r), *a], check=True, capture_output=True)


def _depot(tmp_path):
    r = tmp_path
    (r / "docs" / "veilles").mkdir(parents=True)
    _git(r, "init", "-q")
    _git(r, "config", "user.email", "nr@local")
    _git(r, "config", "user.name", "nr")
    for n in ("a", "b", "c", "d"):
        (r / "docs" / "veilles" / ("fiche_%s.md" % n)).write_text("# %s\n" % n, encoding="utf-8")
    _git(r, "add", "docs")
    _git(r, "commit", "-q", "-m", "docs: fiches")
    (r / "docs" / "note.md").write_text("n\n", encoding="utf-8")
    _git(r, "add", "docs/note.md")
    _git(r, "commit", "-q", "-m", "docs: voir fiche_d.md")
    j = r / "usage.jsonl"
    j.write_text("\n".join(json.dumps(d) for d in (
        {"type": "recherche", "id": "r1", "ids": [K % "fiche_a", K % "fiche_b", K % "fiche_c"],
         "positif": K % "fiche_a", "ts": 1.0},
        {"type": "citation", "ref": "r1", "chunk_id": K % "fiche_b", "force": "FORT", "ts": 2.0})) + "\n",
        encoding="utf-8")
    return r, j


def test_niveaux_par_emetteur_exact(tmp_path):
    r, j = _depot(tmp_path)
    m = W.reutilisation_fiches(r, journal=j)
    d = m["detail"]
    assert d["fiche_a.md"]["niveau"] == "TOP1", d["fiche_a.md"]
    assert d["fiche_b.md"]["niveau"] == "CITED_IN_ANSWER", d["fiche_b.md"]
    assert d["fiche_b.md"]["citee_reponse"] == 1
    assert d["fiche_c.md"]["niveau"] == "RETRIEVED", d["fiche_c.md"]
    assert d["fiche_d.md"]["niveau"] == "COMMIT_REFERENCED", d["fiche_d.md"]


def test_echelle_par_signal_et_effet_sans_emetteur(tmp_path):
    r, j = _depot(tmp_path)
    m = W.reutilisation_fiches(r, journal=j)
    e = m["echelle"]
    assert "CONSUMED" not in e and "CITED" not in e
    assert e["RETRIEVED"] == 3          # d n'a jamais ete retrouvee : pas comptee
    assert e["TOP1"] == 1 and e["CITED_IN_ANSWER"] == 1 and e["COMMIT_REFERENCED"] == 1
    assert e["TEST_VERIFIED"] == 0 and e["EFFECT_VERIFIED"] == 0
    assert "EFFECT_VERIFIED" in m["sans_emetteur"]
