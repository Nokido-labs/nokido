"""NR 09/12 (job_f29fc06e, job_3791f88c) : un document non servable n'etait refuse qu'a la LIVRAISON, apres travail.

Exigence : une consigne dont un document cite ne sera pas servi est refusee a l'assignation avec le motif exact (hors
racines, introuvable, incertain, prive pour ce ring) ; la garde de livraison reste en place (defense en profondeur).
Une seule logique : `controler_documents_cites` (pure), partagee avec `servir_documents_cites`.

Le pre-controle est plus strict que la garde de livraison : la garde ignore un document inexistant et passe des qu'UN
document a ete servi. Les 5 cas « meme verdict » sont ceux que les deux voies savent trancher."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "tools", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_task_executor as fte  # noqa: E402


@pytest.fixture
def depot(tmp_path, monkeypatch):
    racine = tmp_path / "depot"
    consignes = racine / "sandbox" / "consignes"
    consignes.mkdir(parents=True)
    (consignes / "ok.md").write_text("contenu servable\n", encoding="utf-8")
    (consignes / "secret.md").write_text("MARQUE_PRIVEE\n", encoding="utf-8")
    (tmp_path / "hors").mkdir()
    (tmp_path / "hors" / "x.md").write_text("hors depot\n", encoding="utf-8")
    monkeypatch.setattr(fte, "ROOT", racine)
    monkeypatch.setattr(fte, "_CONSIGNES_DIR", consignes)
    monkeypatch.setattr(fte, "_consigne_sujet_prive", lambda t: "MARQUE_PRIVEE" in str(t))
    monkeypatch.setattr(fte, "_contexte_prive_servable",
                        lambda a: (a == "MAITRE", 1 if a == "MAITRE" else 3))
    return racine


def _pointeur(depot, nom, corps):
    (depot / "sandbox" / "consignes" / nom).write_text(corps, encoding="utf-8")
    return "consigne:%s@%s" % (nom, hashlib.sha256(corps.encode("utf-8")).hexdigest()[:12])


def test_document_sous_sandbox_consignes_accepte(depot):
    assert fte.refus_contexte_a_l_assignation("Lire sandbox/consignes/ok.md puis agir.", "CODEX") is None


def test_document_hors_racines_refuse(depot):
    motif = fte.refus_contexte_a_l_assignation("Lire C:/tmp/x.md avant tout.", "CODEX")
    assert motif and "CONTEXTE_NON_SERVI" in motif and "C:/tmp/x.md" in motif and "hors racines" in motif


def test_introuvable_et_incertain_refuses(depot):
    assert "introuvable" in fte.refus_contexte_a_l_assignation("Lire docs/absent.md.", "CODEX")
    for rel in ("docs", "app"):
        (depot / rel).mkdir()
        (depot / rel / "double.md").write_text("a", encoding="utf-8")
    assert "INCERTAIN" in fte.refus_contexte_a_l_assignation("Lire double.md puis agir.", "CODEX")


def test_prive_selon_le_ring(depot):
    desc = "Lire sandbox/consignes/secret.md puis agir."
    assert "ring 3 de CODEX" in fte.refus_contexte_a_l_assignation(desc, "CODEX")
    assert fte.refus_contexte_a_l_assignation(desc, "MAITRE") is None


def test_consigne_pointee_resolue_avant_controle(depot):
    desc = _pointeur(depot, "lot.md", "Lire C:/tmp/drafts/y.md avant tout.\n")
    motif = fte.refus_contexte_a_l_assignation(desc, "CODEX")
    assert motif and "C:/tmp/drafts/y.md" in motif and "hors racines" in motif


def test_livrable_du_contrat_jamais_refuse(depot):
    desc = ('Produire docs/neuf.md.\n[LIVRABLE_CONTRAT] {"livrable": {"type": "fichier", '
            '"chemins": ["docs/neuf.md"]}}')
    assert fte.refus_contexte_a_l_assignation(desc, "CODEX") is None


def test_precontrole_sans_ledger_ni_ecriture(depot, monkeypatch):
    def _interdit(*a, **k):
        raise AssertionError("ledger touche par le pre-controle")

    monkeypatch.setattr(fte, "ContextLedger", _interdit)
    avant = sorted(depot.rglob("*"))
    assert fte.refus_contexte_a_l_assignation("Lire sandbox/consignes/ok.md puis agir.", "CODEX") is None
    assert sorted(depot.rglob("*")) == avant


@pytest.mark.parametrize("modele,accepte", [
    ("Lire sandbox/consignes/ok.md puis agir.", True),
    ("Corriger la fonction puis lancer les tests.", True),
    ('Produire docs/neuf.md.\n[LIVRABLE_CONTRAT] {{"livrable": {{"chemins": ["docs/neuf.md"]}}}}', True),
    ("Lire {hors} avant tout.", False),
    ("Lire sandbox/consignes/secret.md puis agir.", False),
])
def test_garde_de_livraison_et_precontrole_meme_verdict(depot, modele, accepte):
    desc = modele.format(hors=(depot.parent / "hors" / "x.md").as_posix())
    servie, _ = fte.servir_documents_cites(desc, workdir=depot, racines_autorisees=[depot],
                                           ledger_db=depot / "ledger.db", agent="CODEX")
    garde, _cause = fte.garde_livraison_contexte(desc, servie, "rendu", None)
    precontrole = fte.refus_contexte_a_l_assignation(desc, "CODEX") is None
    assert garde == precontrole == accepte
