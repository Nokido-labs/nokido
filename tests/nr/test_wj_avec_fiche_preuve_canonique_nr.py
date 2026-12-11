# -*- coding: utf-8 -*-
"""NR critique externe 06/12 (P0) : une MENTION de veille ne solde jamais une veille.

_wj_avec_fiche lisait tout docs/veilles/*.md et retirait de la file de rattrapage tout wj_ rencontre : un plan, un
rapport ou un compte rendu suffisait a faire disparaitre une veille et a laisser declarer TERMINE. Seule une fiche
Pipeline B VALIDE (fiche_*.md, valider_fiche_pipeline_b pour ce job_id) la retire ; illisible ou invalide = due."""
import pytest

from nokido_agent.app import forge_watch_agent as W

_SECTIONS = ("PATTERNS", "NOKIDO_EXISTING", "EVIDENCE", "GAPS", "MINIMAL_EXPERIMENT", "NR", "DECISION")


def _fiche_valide(wj: str) -> str:
    corps = {s: "- [DECLARED] contenu de test (preuve: E1)" for s in _SECTIONS}
    corps["DECISION"] = "valeur: NOUVEAU"
    corps["NR"] = wj
    return "# fiche\n\n" + "\n\n".join("## %s\n%s" % (s, corps[s]) for s in _SECTIONS) + "\n\n> Veille : `%s`\n" % wj


@pytest.fixture
def racine(tmp_path, monkeypatch):
    rep = tmp_path / "docs" / "veilles"
    rep.mkdir(parents=True)
    monkeypatch.setattr(W, "report_digestion_takehome", lambda nom, contenu: ("HORS_TAKEHOME", ""))
    return tmp_path


def test_mention_dans_un_rapport_ne_solde_pas(racine):
    rep = racine / "docs" / "veilles"
    (rep / "PLAN_ARRIERE_DIGESTION.md").write_text("a digerer : wj_aaaaaaaa11, wj_bbbbbbbb22\n", encoding="utf-8")
    (rep / "compte_rendu.md").write_text("vu wj_cccccccc33 en passant\n", encoding="utf-8")
    assert W._wj_avec_fiche(racine) == set()


def test_fiche_valide_solde_sa_veille(racine):
    rep = racine / "docs" / "veilles"
    wj = "wj_dddddddd44"
    assert W.valider_fiche_pipeline_b.__name__  # la preuve canonique existe
    (rep / "fiche_x_2026-12-06.md").write_text(_fiche_valide(wj), encoding="utf-8")
    ok, raison = W.valider_fiche_pipeline_b(rep / "fiche_x_2026-12-06.md", job_id=wj)
    assert ok, raison  # garde de la fixture : sinon le test ne prouve rien
    assert W._wj_avec_fiche(racine) == {wj}


def test_fiche_invalide_ne_solde_pas(racine):
    rep = racine / "docs" / "veilles"
    (rep / "fiche_creuse_2026-12-06.md").write_text("# fiche creuse\n\nwj_eeeeeeee55\n", encoding="utf-8")
    assert W._wj_avec_fiche(racine) == set()


def test_fiche_illisible_ne_solde_pas(racine, monkeypatch):
    rep = racine / "docs" / "veilles"
    wj = "wj_ffffffff66"
    (rep / "fiche_y_2026-12-06.md").write_text(_fiche_valide(wj), encoding="utf-8")
    monkeypatch.setattr(W, "valider_fiche_pipeline_b", lambda p, job_id=None: (False, "fiche illisible (OSError)"))
    assert W._wj_avec_fiche(racine) == set()


def test_mention_rapport_reste_rattrapable_donc_pas_termine(racine, monkeypatch):
    """Chemin reel de la cloture : veilles_rattrapables ne doit pas perdre une veille seulement mentionnee."""
    rep = racine / "docs" / "veilles"
    (rep / "rapport.md").write_text("wj_aaaaaaaa11\n", encoding="utf-8")
    assert "wj_aaaaaaaa11" not in W._wj_avec_fiche(racine)
