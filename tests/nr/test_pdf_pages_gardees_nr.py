"""NR 04/12, revue owner n°4 point 4 (provenance remontable : page de chaque passage).

Mesure : MarkerConverter._convert_pdfplumber ECRIVAIT « <!-- page N --> » a chaque page, puis _clean_markdown
EFFACAIT tous les commentaires HTML : la page etait connue puis jetee. Docling (venv heritier, choix owner) devient
le moteur prioritaire, en sous-processus ; son echec ou son absence se DIT, et pdfplumber reprend avec ses pages.
meta["pages"] reste un ENTIER (consommateurs existants) ; les intervalles vont dans meta["page_spans"].
"""
import json
import re
import types

from nokido_agent.app import forge_rag_store as S

MC = S.MarkerConverter


def test_marqueurs_de_page_deviennent_des_intervalles():
    md = "<!-- page 1 -->\nIntro text of the paper.\n\n<!-- page 2 -->\nSecond page text."
    texte, spans = MC.extraire_pages(MC._clean_markdown(md, "doc", garder_pages=True))
    assert "<!--" not in texte, texte
    assert [s["page"] for s in spans] == [1, 2], spans
    assert texte[spans[1]["debut"]:spans[1]["fin"]].strip() == "Second page text.", spans
    assert "Intro text" in texte[spans[0]["debut"]:spans[0]["fin"]]


def test_nettoyage_par_defaut_inchange():
    assert "<!--" not in MC._clean_markdown("<!-- page 1 -->\nx", "doc")


def _faux_pdf(tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    py = tmp_path / "python.exe"
    py.write_bytes(b"")
    return pdf, py


def _faux_modeles(tmp_path):
    """Cache HF factice ou le modele de mise en page de docling est present (snapshot non vide)."""
    snap = tmp_path / "hf" / "models--docling-project--docling-layout-heron" / "snapshots" / "abc"
    snap.mkdir(parents=True)
    (snap / "model.safetensors").write_bytes(b"x")
    return tmp_path / "hf"


# 04/12 job_9a100cc8ab68 : docling a PENDU 1 500 s sur un telechargement de modele reste a 0 octet (.incomplete).
# Modeles absents = ecart IMMEDIAT dit, sans lancer le sous-processus ; jamais 900 s d'attente par PDF crawle.
# 04/12 ~23 h (option owner « réactivation sur mesure ») : les 1 500 s « sans page » venaient du HARNAIS de mesure
# (Popen stdout=PIPE jamais lu = interblocage), pas de docling. Chemin reel job_19596c24f82f : 26 pages en 47 s
# (1,8 s/page). Docling ACTIF par defaut ; NOKIDO_DOCLING=0 le coupe, dit, sans lancer le sous-processus.
def test_docling_coupe_sur_interrupteur_sans_lancer(monkeypatch, tmp_path):
    pdf, py = _faux_pdf(tmp_path)
    monkeypatch.setenv("NOKIDO_DOCLING", "0")
    monkeypatch.setenv("NOKIDO_DOCLING_PYTHON", str(py))
    monkeypatch.setenv("HF_HUB_CACHE", str(_faux_modeles(tmp_path)))
    monkeypatch.setattr(MC, "is_available", classmethod(lambda cls: False))
    lances = []
    monkeypatch.setattr(S.subprocess, "run", lambda cmd, **k: lances.append(cmd))
    monkeypatch.setattr(MC, "_convert_pdfplumber", classmethod(
        lambda cls, p: ("texte", {"backend": "pdfplumber", "pages": 1, "chars": 5})))
    _md, meta = MC.convert(pdf)
    assert not lances, lances
    assert meta["backend"] == "pdfplumber" and "docling coupe" in meta["docling_ecarte"], meta


def test_modeles_docling_absents_ecarte_sans_lancer(monkeypatch, tmp_path):
    pdf, py = _faux_pdf(tmp_path)
    monkeypatch.setenv("NOKIDO_DOCLING", "1")
    monkeypatch.setenv("NOKIDO_DOCLING_PYTHON", str(py))
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "cache_vide"))
    monkeypatch.setattr(MC, "is_available", classmethod(lambda cls: False))
    lances = []
    monkeypatch.setattr(S.subprocess, "run", lambda cmd, **k: lances.append(cmd))
    monkeypatch.setattr(MC, "_convert_pdfplumber", classmethod(
        lambda cls, p: ("texte", {"backend": "pdfplumber", "pages": 1, "chars": 5})))
    _md, meta = MC.convert(pdf)
    assert not lances, lances
    assert meta["backend"] == "pdfplumber" and "modeles docling absents" in meta["docling_ecarte"], meta


def test_enfant_docling_hors_ligne_par_defaut():
    src = (S.Path(S.__file__).resolve().parents[1] / "tools" / "forge_docling_convert.py").read_text(encoding="utf-8")
    assert 'setdefault("HF_HUB_OFFLINE", "1")' in src


def test_docling_moteur_prioritaire_quand_le_venv_existe(monkeypatch, tmp_path):
    pdf, py = _faux_pdf(tmp_path)
    monkeypatch.delenv("NOKIDO_DOCLING", raising=False)  # actif PAR DEFAUT
    monkeypatch.setenv("NOKIDO_DOCLING_PYTHON", str(py))
    monkeypatch.setenv("HF_HUB_CACHE", str(_faux_modeles(tmp_path)))
    monkeypatch.setattr(MC, "is_available", classmethod(lambda cls: False))
    sortie = {"ok": True, "version": "2.130.0", "n_pages": 2, "ocr": False,
              "pages": [{"page": 1, "markdown": "# Title\n\nFirst page."}, {"page": 2, "markdown": "Second page."}]}
    vus = {}

    # 07/12 : le lancement passe par _run_docling_borne (borne memoire + pipes lus), plus par subprocess.run.
    def _run(cmd, delai, cap_mb):
        vus["cmd"] = cmd
        return 0, "log\n" + json.dumps(sortie) + "\n", "", ""
    monkeypatch.setattr(MC, "_run_docling_borne", staticmethod(_run))
    md, meta = MC.convert(pdf)
    assert vus["cmd"][0] == str(py) and vus["cmd"][-1] == str(pdf), vus
    assert meta["backend"] == "docling" and meta["pages"] == 2, meta
    assert [s["page"] for s in meta["page_spans"]] == [1, 2], meta
    assert "Second page." in md[meta["page_spans"][1]["debut"]:meta["page_spans"][1]["fin"]]


def test_echec_docling_dit_et_pdfplumber_reprend(monkeypatch, tmp_path):
    pdf, py = _faux_pdf(tmp_path)
    monkeypatch.setenv("NOKIDO_DOCLING", "1")
    monkeypatch.setenv("NOKIDO_DOCLING_PYTHON", str(py))
    monkeypatch.setenv("HF_HUB_CACHE", str(_faux_modeles(tmp_path)))
    monkeypatch.setattr(MC, "is_available", classmethod(lambda cls: False))
    monkeypatch.setattr(MC, "_run_docling_borne", staticmethod(lambda cmd, delai, cap_mb: (
        1, json.dumps({"ok": False, "erreur": "RuntimeError: modele absent"}), "", "")))
    monkeypatch.setattr(MC, "_convert_pdfplumber", classmethod(
        lambda cls, p: ("texte", {"backend": "pdfplumber", "pages": 1, "chars": 5})))
    md, meta = MC.convert(pdf)
    assert meta["backend"] == "pdfplumber" and "modele absent" in meta["docling_ecarte"], meta


def test_sans_venv_docling_ecarte_dit(monkeypatch, tmp_path):
    pdf, _py = _faux_pdf(tmp_path)
    monkeypatch.setenv("NOKIDO_DOCLING", "1")
    monkeypatch.setenv("NOKIDO_DOCLING_PYTHON", str(tmp_path / "absent" / "python.exe"))
    monkeypatch.setattr(MC, "is_available", classmethod(lambda cls: False))
    monkeypatch.setattr(MC, "_convert_pdfplumber", classmethod(
        lambda cls, p: ("texte", {"backend": "pdfplumber", "pages": 1, "chars": 5})))
    _md, meta = MC.convert(pdf)
    assert "venv docling absent" in meta["docling_ecarte"], meta


# Le texte qui VOYAGE (crawl -> ingestion) porte ses pages en marqueurs ; un seul analyseur, celui du convertisseur.
def test_marquer_puis_extraire_rend_texte_et_pages():
    texte = "# doc\n\n\nIntro.\n\n\nSuite."
    spans = [{"page": 1, "debut": 7, "fin": 15}, {"page": 2, "debut": 15, "fin": len(texte)}]
    assert MC.extraire_pages(MC.marquer_pages(texte, spans)) == (texte, spans)
    assert MC.marquer_pages(texte, []) == texte


def test_pages_des_fragments_par_le_decoupeur_reel():
    corps = "\n\n".join("<!-- page %d -->\n## Section %d\n\n%s" % (n, n, ("mot%d " % n) * 300) for n in (1, 2, 3))
    texte, spans = MC.extraire_pages(MC._clean_markdown(corps, "doc", garder_pages=True))
    frags = [{"text": c["text"]} for c in S.MarkdownChunker.chunk(texte, 2000, 200) if c["text"].strip()]
    MC.pages_des_fragments(texte, frags, spans)
    assert frags and all(f.get("pages") for f in frags), frags
    for f in frags:
        d, fin = f["position"]
        assert texte[d:fin] == f["text"]
    assert {p for f in frags for p in f["pages"]} == {1, 2, 3}


def test_crawl_pdf_garde_les_pages_dans_le_texte(monkeypatch):
    from nokido_agent.app import forge_crawl_tool as ct
    texte = "# doc\n\nP1 text.\n\nP2 text."
    spans = [{"page": 1, "debut": 7, "fin": 17}, {"page": 2, "debut": 17, "fin": len(texte)}]
    monkeypatch.setattr(MC, "convert", classmethod(lambda cls, p: (texte, {"backend": "docling", "page_spans": spans})))
    out = ct._pdf_bytes_to_markdown(b"%PDF-1.4 x", "https://arxiv.org/pdf/1.pdf")
    assert "<!-- page 2 -->" in out, out
    assert MC.extraire_pages(out) == (texte, spans)


# Etape C : l'ingestion de veille resout les marqueurs, par le chemin REEL (_step_ingest, base SQLite en memoire).
def _voisin_fts():
    """Base factice et neutralisations du NR d'ingestion voisin (meme schema, memes gardes) : reprises, pas recopiees."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "_nr_fts_voisin", Path(__file__).with_name("test_veille_fts_ko_signale_nr.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


_FTS = _voisin_fts()
alertes = _FTS.alertes  # fixture reprise : persist capte, _broadcast muet, embedding inline coupe


def test_ingestion_pose_pages_et_position_sur_les_fragments_pdf(alertes):
    W = _FTS.W
    c = _FTS._base(avec_fts=True)
    taille = int(W._INGEST_CHUNK_CHARS * 0.8)
    corps = "\n\n".join("<!-- page %d -->\n## Section %d\n\nEtude page %d. %s" % (n, n, n, (_FTS._PROSE * 40)[:taille])
                        for n in (1, 2, 3))
    r = {"url": "https://arxiv.org/pdf/2504.15965", "title": "Article PDF", "keyword": "routeur", "relevance": 9,
         "content": "# Article PDF\n\n" + corps}
    n = W._step_ingest(c, "wj_pages", "routeur", [r])
    lignes = c.execute("SELECT text, meta FROM rag_chunks").fetchall()
    assert n == len(lignes) >= 2, (n, len(lignes))
    assert not [t for t, _m in lignes if "<!--" in t], "marqueur de page stocke dans un fragment"
    par_frag = [(t, json.loads(m)) for t, m in lignes]
    # Texte de page -> pages + position ; titre synthetique (avant la 1re page) -> AUCUNE page : jamais devinee.
    assert all(m.get("pages") and m.get("position") for t, m in par_frag if "Etude page" in t), par_frag
    assert not [m.get("pages") for t, m in par_frag if "Etude page" not in t and m.get("pages")], par_frag
    assert {p for _t, m in par_frag for p in m.get("pages") or []} == {1, 2, 3}


# Etape D : le tag de preuve dit la PAGE ; l'analyseur des preuves (_RE_TAG_PREUVE) le relit sans changement.
def test_tag_de_preuve_porte_la_page_et_reste_lisible():
    W = _FTS.W
    s = W._section_matiere([("watch_ab_01", "https://arxiv.org/pdf/1", "The tournament keeps the best four. " * 3),
                            ("watch_ab_02", "https://ex/b", "Un second fragment sans page connue. " * 3)],
                           budget=5000, pages={"watch_ab_01": [3, 4]})
    assert re.search(r"\[E1 [0-9a-f]{8} watch_ab_01 p\.3-4 https://arxiv\.org/pdf/1\]", s), s
    assert re.search(r"\[E2 [0-9a-f]{8} watch_ab_02 https://ex/b\]", s), s
    assert [m.group(1) for m in W._RE_TAG_PREUVE.finditer(s)] == ["E1", "E2"], s


def test_digest_lit_les_pages_par_cle_primaire_sans_balayage():
    import inspect
    W = _FTS.W
    assert "pages=pages_par_id" in inspect.getsource(W._step_digest)
    c = _FTS._base(avec_fts=False)
    plan = " ".join(str(r[-1]) for r in c.execute("EXPLAIN QUERY PLAN " + W._SQL_DIGEST_PAGES.format(ph="?,?"),
                                                  ("a", "b")))
    assert "SEARCH" in plan and "SCAN" not in plan, plan
