"""NR 06/12 (critique ChatGPT P2 « reutilisation non mesuree » : le cycle de connaissance n'est pas ferme). Une fiche
promue n'apporte que si elle SERT. Mesure sans toucher la base RAG : le journal d'usage (logs/rag_usage_signal.jsonl,
forge_rag_usage_signal) porte les ids des morceaux retrouves, qui encodent leur chemin source
(idx_POST_COMMIT_git_docs_veilles_fiche_x_2026-11-30_md_p0_<ts>). Une fiche non suivie par git n'est jamais indexee
par le POST_COMMIT : elle est DITE invisible au RAG. Journal absent = ILLISIBLE, jamais « 0 reutilisation »."""
import json

from nokido_agent.app import forge_watch_agent as W


def _racine(tmp_path, lignes):
    v = tmp_path / "docs" / "veilles"
    v.mkdir(parents=True)
    for n in ("fiche_a_2026-11-30.md", "fiche_b_2026-12-01.md", "fiche_c_2026-12-02.md"):
        (v / n).write_text("x", encoding="utf-8")
    if lignes is not None:
        (tmp_path / "logs").mkdir()
        (tmp_path / "logs" / "rag_usage_signal.jsonl").write_text(
            "\n".join(json.dumps(l) if isinstance(l, dict) else l for l in lignes) + "\n", encoding="utf-8")
    return tmp_path


def _rech(ids, positif, ts):
    return {"type": "recherche", "ids": ids, "positif": positif, "ts": ts, "source": "handle_rag"}


A = "idx_POST_COMMIT_git_docs_veilles_fiche_a_2026-11-30_md_p0_1792412321"
B = "idx_POST_COMMIT_git_docs_veilles_fiche_b_2026-12-01_md_p2_1792412399"


def test_compte_retrouvee_top1_et_derniere(tmp_path):
    r = _racine(tmp_path, [_rech([A, B], A, 10.0), _rech([B], B, 30.0), _rech(["autre"], "autre", 40.0), "{casse"])
    m = W.reutilisation_fiches(tmp_path, suivies={"fiche_a_2026-11-30.md", "fiche_b_2026-12-01.md"})
    d = m["detail"]
    assert (d["fiche_a_2026-11-30.md"]["retrouvee"], d["fiche_a_2026-11-30.md"]["top1"]) == (1, 1)
    assert (d["fiche_b_2026-12-01.md"]["retrouvee"], d["fiche_b_2026-12-01.md"]["top1"]) == (2, 1)
    assert d["fiche_b_2026-12-01.md"]["derniere"] == 30.0
    assert d["fiche_c_2026-12-02.md"]["retrouvee"] == 0
    assert (m["etat"], m["fiches"], m["reutilisees"], m["lignes_illisibles"]) == ("MESUREE", 3, 2, 1)
    assert m["non_suivies"] == ["fiche_c_2026-12-02.md"]  # jamais commitee = jamais indexee


def test_fiches_non_commitees_par_git(tmp_path):
    """Choix owner 06/12 « commit + signal » : 52 fiches promues jamais commitees, donc jamais indexees. Le bilan de
    promotion de chaque lot dit combien ; hors depot git = None (ILLISIBLE), jamais une liste vide inventee."""
    import subprocess
    _racine(tmp_path, [])
    g = ["git", "-c", "safe.directory=*", "-C", str(tmp_path)]
    subprocess.run(g + ["init", "-q"], check=True)
    subprocess.run(g + ["add", "docs/veilles/fiche_a_2026-11-30.md"], check=True)
    # critique externe 06/12 (P1) : suivie (staged) n'est pas commitee -- le RAG n'indexe qu'au commit
    assert W.fiches_non_commitees(tmp_path) is None  # aucun commit : HEAD illisible, jamais une liste inventee
    subprocess.run(g + ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "a"], check=True)
    subprocess.run(g + ["add", "docs/veilles/fiche_b_2026-12-01.md"], check=True)  # staged, pas commitee
    assert W.fiches_non_commitees(tmp_path) == ["fiche_b_2026-12-01.md", "fiche_c_2026-12-02.md"]
    assert W.fiches_non_commitees(tmp_path / "docs") is None  # pas de docs/veilles sous cette racine : illisible


def test_journal_absent_illisible_pas_zero(tmp_path):
    m = W.reutilisation_fiches(_racine(tmp_path, None), suivies=set())
    assert m["etat"] == "ILLISIBLE" and m["reutilisees"] is None
