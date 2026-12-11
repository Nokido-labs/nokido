# -*- coding: utf-8 -*-
"""NR critique externe 06/12 (choix owner « LEGACY_UNVERIFIED ») : les fiches promues SANS jury des preuves restent
conservees mais ne sont plus presentees comme validees. Liste BLANCHE : n'est verifiee que la fiche dont le journal de
promotion porte une entree PROMUE avec un bilan de jury ; toute autre recoit une ligne LEGACY_UNVERIFIED (reversible,
idempotente, jamais de suppression). Journal illisible : ILLISIBLE, rien n'est marque."""
import json

from nokido_agent.app import forge_watch_agent as W


def _racine(tmp_path, journal=True):
    rep = tmp_path / "docs" / "veilles"
    rep.mkdir(parents=True)
    for nom in ("fiche_jugee_2026-12-05.md", "fiche_ancienne_2026-12-02.md", "fiche_sans_bilan_2026-12-03.md"):
        # 06/12 (NR test_fiche_sans_manifeste_legacy_nr) : verifiee = jugee ET manifeste -> la fiche jugee le porte
        man = ("\n%s modele m ; detail : journal de promotion\n" % W._LIGNE_MANIFESTE) if "jugee" in nom else ""
        (rep / nom).write_text("# Fiche %s\n\n## PATTERNS\n- x\n%s" % (nom, man), encoding="utf-8")
    if journal:
        lignes = [{"statut": "PROMUE", "fiche": "fiche_jugee_2026-12-05.md", "jury": "2/2 certifiees"},
                  {"statut": "PROMUE", "fiche": "fiche_sans_bilan_2026-12-03.md"},           # promue sans jury
                  {"statut": "INCOMPLET", "fiche": "fiche_ancienne_2026-12-02.md", "jury": "x"}]  # pas une promotion
        (rep / W.JOURNAL_PROMOTIONS).write_text("\n".join(json.dumps(l) for l in lignes) + "\n", encoding="utf-8")
    return tmp_path


def test_liste_blanche_du_jury(tmp_path):
    r = _racine(tmp_path)
    assert W.fiches_sans_jury(r) == ["fiche_ancienne_2026-12-02.md", "fiche_sans_bilan_2026-12-03.md"]


def test_marquage_reversible_et_idempotent(tmp_path):
    r = _racine(tmp_path)
    m = W.marquer_legacy(r)
    assert m["etat"] == "MARQUE" and m["marquees"] == 2, m
    rep = r / "docs" / "veilles"
    t = (rep / "fiche_ancienne_2026-12-02.md").read_text(encoding="utf-8")
    assert t.splitlines()[0] == "# Fiche fiche_ancienne_2026-12-02.md" and W.MARQUE_LEGACY in t.splitlines()[2]
    assert W.MARQUE_LEGACY not in (rep / "fiche_jugee_2026-12-05.md").read_text(encoding="utf-8")
    assert W.marquer_legacy(r)["marquees"] == 0  # idempotent
    W.retirer_marque_legacy(r, "fiche_ancienne_2026-12-02.md")
    assert (rep / "fiche_ancienne_2026-12-02.md").read_text(encoding="utf-8") == \
        "# Fiche fiche_ancienne_2026-12-02.md\n\n## PATTERNS\n- x\n"


def test_journal_illisible_rien_marque(tmp_path):
    r = _racine(tmp_path, journal=False)
    assert W.fiches_sans_jury(r) is None
    assert W.marquer_legacy(r)["etat"] == "ILLISIBLE"
    assert W.MARQUE_LEGACY not in (r / "docs" / "veilles" / "fiche_ancienne_2026-12-02.md").read_text(encoding="utf-8")
