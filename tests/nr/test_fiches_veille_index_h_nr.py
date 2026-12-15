# -*- coding: utf-8 -*-
"""NR 06/12 (decision owner « fiches + vecteurs sur H: » ; 4e critique ChatGPT, dense a zero) : les fiches de veille
promues etaient indexees par POST_COMMIT dans V: en domain mcp_result -> tier tool-output -> REFUSED_BY_POLICY : aucune
fiche trouvable en dense. Elles vivent desormais dans l'index de veille H: (forge_veille_index_e) : lexical + dense,
supersession (la version precedente passe active=0, jamais supprimee), embedder absent = PENDING (vecteur NULL), dit."""
import math
import sqlite3

from nokido_agent.tools import forge_veille_index_e as E


def _emb(textes):
    out = []
    for t in textes:
        v = [0.0] * 26
        for ch in t.lower():
            if "a" <= ch <= "z":
                v[ord(ch) - 97] += 1
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        out.append([x / n for x in v])
    return out


def _panne(_textes):
    raise RuntimeError("embedder endormi")


TXT = "## PATTERNS\n- keep_alive decharge le modele ollama apres inactivite\n" + "x " * 50


def test_indexe_cherche_lexical_et_dense(tmp_path):
    ix = tmp_path / "ix.db"
    r = E.indexer_fiche("fiche_k_2026-12-06.md", TXT, commit="abc", index=ix, embed_fn=_emb)
    assert r["etat"] == "INDEXEE" and r["morceaux"] >= 1 and r["vecteurs"] == r["morceaux"], r
    out = E.chercher_fiches("keep_alive ollama", index=ix, embed_fn=_emb)
    assert out["etat"] == "MESUREE" and out["dense"] == "MESURE", out
    res = out["resultats"]
    assert res and res[0]["fiche"] == "fiche_k_2026-12-06.md"
    assert set(res[0]["canaux"]) == {"lexical", "dense"}
    # l'id porte la cle docs_veilles_<fiche>_md : reutilisation_fiches (journal d'usage) la reconnait
    assert "docs_veilles_fiche_k_2026-12-06_md" in res[0]["id"]


def test_reindexation_identique_idempotente_et_supersession(tmp_path):
    ix = tmp_path / "ix.db"
    E.indexer_fiche("fiche_k.md", TXT, commit="a", index=ix, embed_fn=_emb)
    assert E.indexer_fiche("fiche_k.md", TXT, commit="a", index=ix, embed_fn=_emb)["etat"] == "DEJA_INDEXEE"
    r2 = E.indexer_fiche("fiche_k.md", TXT.replace("ollama", "llama-server"), commit="b", index=ix, embed_fn=_emb)
    assert r2["etat"] == "INDEXEE" and r2["remplaces"] >= 1, r2
    c = sqlite3.connect(ix)
    actifs = c.execute("SELECT COUNT(*) FROM fiches_morceaux WHERE fiche='fiche_k.md' AND active=1").fetchone()[0]
    anciens = c.execute("SELECT COUNT(*) FROM fiches_morceaux WHERE fiche='fiche_k.md' AND active=0 "
                        "AND remplace_par IS NOT NULL").fetchone()[0]
    assert actifs == r2["morceaux"] and anciens >= 1  # jamais supprimes
    out = E.chercher_fiches("ollama", index=ix, embed_fn=None)
    assert out["dense"] == "NON_DEMANDE"
    assert all("ollama" not in x["extrait"] for x in out["resultats"])  # l'ancienne version n'est plus servie


def test_dense_en_panne_dit_illisible(tmp_path):
    ix = tmp_path / "ix.db"
    E.indexer_fiche("fiche_k.md", TXT, commit="a", index=ix, embed_fn=_emb)
    out = E.chercher_fiches("keep_alive", index=ix, embed_fn=_panne)
    assert out["dense"].startswith("ILLISIBLE") and out["resultats"]  # le lexical sert quand meme, la panne est DITE


def test_embedder_absent_pending_puis_drain(tmp_path):
    ix = tmp_path / "ix.db"
    r = E.indexer_fiche("fiche_k.md", TXT, commit="a", index=ix, embed_fn=_panne)
    assert r["etat"] == "INDEXEE" and r["vecteurs"] == 0 and "embedder" in r["vecteurs_cause"]
    assert E.etat_vectoriel_fiches(index=ix) == {"AVAILABLE": 0, "PENDING": r["morceaux"]}
    d = E.vectoriser_fiches(index=ix, embed_fn=_emb)
    assert d["vectorises"] == r["morceaux"]
    assert E.etat_vectoriel_fiches(index=ix)["PENDING"] == 0


def test_index_absent_illisible(tmp_path):
    res = E.chercher_fiches("x", index=tmp_path / "absent.db")
    assert res["etat"] == "ILLISIBLE" and "resultats" not in res


def test_hub_sert_les_fiches_h_et_journalise_l_usage(monkeypatch):
    # ecart TDD 06/12 : code du hub ecrit avant ce test ; il fixe le contrat (fiches servies, usage note, panne dite)
    from nokido_agent.app import forge_mcp_registry as REG
    from nokido_agent.app import forge_rag_usage_signal as U
    notes = []
    monkeypatch.setattr(U, "noter", lambda q, ids, **k: notes.append(ids) or {"ok": True})
    monkeypatch.setattr(E, "chercher_fiches", lambda q, **k: {"etat": "MESUREE", "dense": "MESURE", "resultats": [
        {"id": "fiche_h_docs_veilles_fiche_k_md_p0_abc", "fiche": "fiche_k.md", "part": 0, "extrait": "keep_alive",
         "canaux": ["dense", "lexical"], "score": 1.0}]})
    out = REG.ToolRegistry._fiches_veille_h("keep_alive")
    assert "fiche_k.md" in out and "dense MESURE" in out and notes == [["fiche_h_docs_veilles_fiche_k_md_p0_abc"]]
    monkeypatch.setattr(E, "chercher_fiches", lambda q, **k: {"etat": "ILLISIBLE", "raison": "index absent"})
    assert "ILLISIBLE" in REG.ToolRegistry._fiches_veille_h("x")
    monkeypatch.setenv("NOKIDO_RAG_FICHES_H", "0")
    assert REG.ToolRegistry._fiches_veille_h("x") == ""


def test_post_commit_route_les_fiches_vers_h(tmp_path, monkeypatch):
    from nokido_agent.tools import forge_post_commit as P
    vus, hub = [], []
    monkeypatch.setattr(E, "indexer_fiche", lambda nom, texte, **k: vus.append(nom) or {"etat": "INDEXEE"})
    monkeypatch.setattr(P, "_index_doctrine", lambda *a, **k: hub.append(1) or True)
    f = P.ROOT / "docs" / "veilles" / "fiche_nr_routage_h.md"
    monkeypatch.setattr(P.Path, "read_text", lambda self, **k: TXT)
    monkeypatch.setattr(P, "_get_commit_sha", lambda: "abc")
    assert P.vectorise_file(f, use_hub=True) == "direct"
    assert vus == ["fiche_nr_routage_h.md"] and not hub  # jamais vers %NOKIDO_DATA%
