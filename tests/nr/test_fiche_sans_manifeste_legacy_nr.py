# -*- coding: utf-8 -*-
"""NR 06/12 (lot 2, job_28ff65f02ada) : 6 fiches promues la nuit du 06/12 par l'ANCIEN code (gemini-flash-lite, sans
manifeste) comptaient comme verifiees parce que le journal portait une entree PROMUE avec jury. Liste BLANCHE : une
fiche n'est verifiee que si le journal la juge ET qu'elle porte le manifeste (preuve du contrat actuel) ; sinon elle
est rendue par fiches_sans_jury (-> LEGACY_UNVERIFIED -> rejeu)."""
import json

from nokido_agent.app import forge_watch_agent as W


def _depot(tmp_path, fiches):
    v = tmp_path / "docs" / "veilles"
    v.mkdir(parents=True)
    with (v / W.JOURNAL_PROMOTIONS).open("w", encoding="utf-8") as f:
        for nom, texte in fiches.items():
            (v / nom).write_text(texte, encoding="utf-8")
            f.write(json.dumps({"ts": "2026-12-06T01:00:00+00:00", "statut": "PROMUE", "fiche": nom,
                                "jury": {"verdict": "OK"}}) + "\n")
    return tmp_path


def test_promue_avec_jury_mais_sans_manifeste_est_rendue(tmp_path):
    r = _depot(tmp_path, {"fiche_ancienne.md": "# Ancienne\n\n## PATTERNS\n- x\n",
                          "fiche_moderne.md": "# Moderne\n\n%s modele m ; detail : journal de promotion, ligne du "
                                              "2026-12-06T01:00:00+00:00\n" % W._LIGNE_MANIFESTE})
    assert W.fiches_sans_jury(r) == ["fiche_ancienne.md"]


def test_marquer_legacy_marque_la_fiche_sans_manifeste(tmp_path):
    r = _depot(tmp_path, {"fiche_ancienne.md": "# Ancienne\n\n## PATTERNS\n- x\n"})
    res = W.marquer_legacy(r)
    assert res["fiches"] == ["fiche_ancienne.md"], res
    assert W.MARQUE_LEGACY in (r / "docs" / "veilles" / "fiche_ancienne.md").read_text(encoding="utf-8")
