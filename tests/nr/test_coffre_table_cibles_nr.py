"""NR : la table des cibles classe chaque lien (morte / a ecrire / renommee)."""
import importlib

co = importlib.import_module("tools.forge_coffre_obsidian")


def test_table_cibles_par_categorie():
    notes = {"10_organes/org_a.md": "[[fantome]] [[forge-rbac]] `[[cible]]`"}
    fiches = {"f": "[[a_ecrire]]"}
    r = co.classer_liens(notes, fiches, {"org_a", "f", "org_forge-rbac"})
    cat = {t["cible"]: t["categorie"] for t in r["table_cibles"]}
    assert cat["fantome"] == "morte_generateur"
    assert cat["a_ecrire"] == "a_ecrire_fiche_memoire"
    assert "cible" not in cat
    assert all(c in cat for c in r["liens_renommes"])
