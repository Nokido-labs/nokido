# -*- coding: utf-8 -*-
"""NR critique externe 06/12 (question 1, choix owner LEGACY_UNVERIFIED puis « rejeu par lots ») : une fiche promue
sans jury est REJUGEE par la promotion de l'organe (memes jurys, memes controles), jamais par une chaine parallele.
Candidat de rejeu = corps de la fiche (sans marque LEGACY, manifeste ni pied) + en-tete vers SON brouillon (empreinte
verifiee). Promue en mise en scene malgre la fiche canonique (rejeu=True) ; publiee seulement sur demande : la fiche
rejugee remplace la LEGACY, marque retiree. Refus du jury ou brouillon absent : la fiche reste LEGACY, raison dite."""
from pathlib import Path

from nokido_agent.app import forge_watch_agent as W

FICHE = ("# Fiche t\n\n%s Fiche promue avant le jury.\n\n## DECISION\nvaleur: NOUVEAU\n\n"
         "> Veille : `wj_aaaaaaaaaa`\n\n> Manifeste : vieux\n\n> Couverture de la matiere : vieille\n")


def _racine(tmp_path, brouillon=True):
    v = tmp_path / "docs" / "veilles"
    (v / "brouillons").mkdir(parents=True)
    (v / "fiche_t.md").write_text(FICHE % W.MARQUE_LEGACY, encoding="utf-8")
    if brouillon:
        (v / "brouillons" / "brouillon_wj_aaaaaaaaaa_t_2026-12-01.md").write_text("# B\n[E1 0 https://a] x\n",
                                                                                   encoding="utf-8")
    return tmp_path


def _faux_promouvoir(statut, vus):
    def f(cand, **kw):
        vus.update(kw, cand=Path(cand))
        if statut == "PROMUE":
            (Path(kw["docs_dir"]) / "fiche_t.md").write_text("# Fiche t\nREJUGEE\n", encoding="utf-8")
        return {"statut": statut, "raison": "r", "ok": statut == "PROMUE"}
    return f


def test_candidat_de_rejeu_et_publication(tmp_path, monkeypatch):
    r, vus = _racine(tmp_path), {}
    monkeypatch.setattr(W, "promouvoir_candidat", _faux_promouvoir("PROMUE", vus))
    res = W.rejouer_jury_legacy(r, "fiche_t.md", publier=True)
    tete, corps = W.entete_candidat(vus["cand"].read_text(encoding="utf-8"))
    b = r / tete["brouillon"]
    assert tete["brouillon_sha12"] == W.empreinte_brouillon(b) and tete["fiche"] == "fiche_t.md"
    assert W.MARQUE_LEGACY not in corps and "> Manifeste" not in corps and "Couverture de la matiere" not in corps
    assert vus["rejeu"] is True and vus["fiche"] == "fiche_t.md"
    assert res["etat"] == "REJUGEE_PUBLIEE", res
    assert (r / "docs" / "veilles" / "fiche_t.md").read_text(encoding="utf-8") == "# Fiche t\nREJUGEE\n"


def test_refus_du_jury_garde_legacy(tmp_path, monkeypatch):
    r, vus = _racine(tmp_path), {}
    monkeypatch.setattr(W, "promouvoir_candidat", _faux_promouvoir("NON_CONFORME", vus))
    res = W.rejouer_jury_legacy(r, "fiche_t.md", publier=True)
    assert res["etat"] == "JURY_REFUSE" and res["statut"] == "NON_CONFORME"
    assert W.MARQUE_LEGACY in (r / "docs" / "veilles" / "fiche_t.md").read_text(encoding="utf-8")


def test_brouillon_sans_preuves_n_est_pas_un_refus(tmp_path, monkeypatch):
    # lot 1 (job_65c7ed646700) : brouillons d'avant le 04/12 sans E<n> -> INCOMPLET SANS_MATIERE, le jury n'a pas siege
    r, vus = _racine(tmp_path), {}

    def f(cand, **kw):
        return {"statut": "INCOMPLET", "raison": "SANS_MATIERE : brouillon sans preuves numerotees E<n>"}
    monkeypatch.setattr(W, "promouvoir_candidat", f)
    assert W.rejouer_jury_legacy(r, "fiche_t.md")["etat"] == "BROUILLON_A_REGENERER"


def test_fiche_sans_citations_dite(tmp_path, monkeypatch):
    # lot 1 bis (job_e4971af81b09) : brouillons regeneres, mais la fiche LEGACY ne cite aucun E<n>
    r = _racine(tmp_path)
    monkeypatch.setattr(W, "promouvoir_candidat", lambda c, **kw: {
        "statut": "INCOMPLET", "raison": "jury de l'organe : aucune affirmation citee par identifiant de preuve (E<n>)"})
    assert W.rejouer_jury_legacy(r, "fiche_t.md")["etat"] == "FICHE_SANS_CITATIONS"


def test_candidat_redige_promu_a_la_place(tmp_path, monkeypatch):
    # une fiche sans citations est REDIGEE a nouveau par l'organe (candidat_cli) ; le rejeu promeut CE candidat
    r, vus = _racine(tmp_path), {}
    monkeypatch.setattr(W, "promouvoir_candidat", _faux_promouvoir("PROMUE", vus))
    cand = tmp_path / "cand__organe.md"
    cand.write_text("---\nfiche: fiche_t.md\n---\ncorps\n", encoding="utf-8")
    res = W.rejouer_jury_legacy(r, "fiche_t.md", candidat=cand, publier=True)
    assert vus["cand"] == cand and vus["rejeu"] is True and res["etat"] == "REJUGEE_PUBLIEE", res


def test_rejeu_remplace_sa_propre_mise_en_scene(tmp_path, monkeypatch):
    # rejeu v22 bis (job_2ddf240b823a) : REFUSE_ECRASEMENT sur la fiche de SCENE du rejeu precedent, etiquete
    # JURY_REFUSE. La scene est l'atelier du rejeu : l'ancienne fiche est mise de cote (jamais supprimee), pas un refus.
    r, vus = _racine(tmp_path), {}
    scene = tmp_path / "scene"
    scene.mkdir()
    (scene / "fiche_t.md").write_text("ANCIENNE", encoding="utf-8")
    monkeypatch.setattr(W, "promouvoir_candidat", _faux_promouvoir("PROMUE", vus))
    res = W.rejouer_jury_legacy(r, "fiche_t.md", scene=scene)
    assert res["etat"] == "REJUGEE", res
    assert not (scene / "fiche_t.md").exists() or vus.get("cand")
    assert [p.read_text(encoding="utf-8") for p in (scene / "precedents").glob("fiche_t*.md")] == ["ANCIENNE"]


def test_refus_autre_que_jury_dit_son_statut(tmp_path, monkeypatch):
    r = _racine(tmp_path)
    monkeypatch.setattr(W, "promouvoir_candidat", lambda c, **kw: {"statut": "REFUSE_ECRASEMENT", "raison": "x"})
    assert W.rejouer_jury_legacy(r, "fiche_t.md")["etat"] == "REFUSE_ECRASEMENT"


def test_sans_brouillon_reste_legacy(tmp_path):
    res = W.rejouer_jury_legacy(_racine(tmp_path, brouillon=False), "fiche_t.md")
    assert res["etat"] == "SANS_BROUILLON"


def test_cli_publie_le_candidat_montre():
    # 06/12 (owner « Publier » la v22 redigee par Claude) : la CLI de rejeu ne transmettait pas le candidat -- publier
    # aurait rejuge le BROUILLON, pas la fiche montree a l'owner
    import inspect
    from nokido_agent.app import forge_watch_agent as _W
    src = inspect.getsource(_W)
    assert '_p.add_argument("--rejeu-candidat", default="")' in src
    assert "candidat=_a.rejeu_candidat or None" in src


def test_non_legacy_intouchee(tmp_path):
    r = _racine(tmp_path)
    (r / "docs" / "veilles" / "fiche_t.md").write_text("# Fiche\n", encoding="utf-8")
    assert W.rejouer_jury_legacy(r, "fiche_t.md")["etat"] == "NON_LEGACY"
