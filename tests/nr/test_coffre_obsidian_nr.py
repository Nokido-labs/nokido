"""NR forge_coffre_obsidian v2 : noms ASCII surs, notes owner JAMAIS ecrasees, idempotence par source_hash,
copie memoire modifiee protegee, purge v1 limitee aux notes marquees, volume absent = ILLISIBLE."""
import importlib.util
import json
import sys
from pathlib import Path

_P = Path(__file__).resolve().parents[2] / "tools" / "forge_coffre_obsidian.py"
_spec = importlib.util.spec_from_file_location("forge_coffre_obsidian", _P)
co = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(co)


import pytest  # noqa: E402

# Timeout 180 s (CI b466f5329 du 20/12) : 15 s mesures, au-dela de 30 s sous charge un depassement tue le bloc entier.
pytestmark = pytest.mark.timeout(180)


def test_slug_ascii_snake_case():
    assert co.slug("Mémoire (hippocampe/RAG)") == "memoire_hippocampe_rag"
    assert co.slug("   ") == "sans_nom"


def test_collision_de_slug_ne_perd_aucune_note():
    ids = co.ids_modules(["Nokido.py", "nokido.py", "restart_daemon.py", "_restart_daemon.py", "forge_a.py"])
    assert len(set(ids.values())) == 5
    assert ids["forge_a.py"] == "org_forge_a"
    assert ids == co.ids_modules(["Nokido.py", "nokido.py", "restart_daemon.py", "_restart_daemon.py", "forge_a.py"])


def test_note_id_relations_et_hash_stable_hors_updated():
    a = co.note("org_x", "organe", "app/x.py", ["module"], "# x", [("organe", "moc_y")])
    assert "id: org_x" in a and co.GENERE in a and "- organe:: [[moc_y]]" in a
    assert a == co.note("org_x", "organe", "app/x.py", ["module"], "# x", [("organe", "moc_y")])
    assert co._RE_HASH.search(a).group(1) != co._RE_HASH.search(
        co.note("org_x", "organe", "app/x.py", ["module"], "# x modifie", [])).group(1)


def test_decider_ecriture_protege_l_owner_et_saute_l_inchange():
    neuf = co.note("a", "moc", "s", [], "# a", [])
    assert co.decider_ecriture(None, neuf) == "ecrire"
    assert co.decider_ecriture("---\nprovenance: owner\n---\n# mes notes", neuf) == "protege"
    assert co.decider_ecriture("# note sans frontmatter", neuf) == "protege"
    assert co.decider_ecriture(neuf.replace("@UPDATED@", "2026-11-17T17:00Z"), neuf) == "inchange"


def test_verified_sans_sha_reel_tombe_a_unknown():
    for sha in ("UNKNOWN", "NON_SUIVI", "SOURCE_ABSENTE", "", None):
        n = co.note("o", "organe", "tools/x.py", [], "# x", [], source_sha=sha, evidence_status="VERIFIED")
        assert "evidence_status: UNKNOWN" in n and "verified_at" not in n
    ok = co.note("o", "organe", "tools/x.py", [], "# x", [], source_sha="a" * 40, evidence_status="VERIFIED")
    assert "evidence_status: VERIFIED" in ok and "verified_at" in ok


def test_trois_etats_source(tmp_path, monkeypatch):
    monkeypatch.setattr(co, "ROOT", tmp_path)
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "a.py").write_text("x=1")
    (tmp_path / "tools" / "b.py").write_text("x=1")
    shas = {"tools/a.py": "abc"}
    assert co.etat_source("tools/a.py", shas) == "abc"
    assert co.etat_source("tools/b.py", shas) == "NON_SUIVI"
    assert co.etat_source("tools/zz.py", shas) == "SOURCE_ABSENTE"
    assert co.etat_source("", shas) == "SOURCE_ABSENTE"
    assert co.etat_source("tools/b.py", {}) == "UNKNOWN"  # git illisible


def test_liens_ignores_dans_le_code():
    t = "ok [[vrai]]\n```python\nx = [[cible]]\n```\net `[[Any]]` puis [[autre|alias]]"
    assert co._liens(t) == ["vrai", "autre"]


def test_classement_liens_trois_categories():
    cibles = {"org_forge_rbac", "moc_accueil"}
    notes = {"a.md": "[[moc_accueil]] [[fantome]]"}
    fiches = {"f": "[[a_ecrire]] [[forge-rbac]] [[moc_accueil]]"}
    r = co.classer_liens(notes, fiches, cibles)
    assert r["liens_morts"] == ["fantome"]
    assert r["liens_a_ecrire"] == ["a_ecrire"]
    assert r["liens_renommes"] == {"forge-rbac": "org_forge_rbac"}


def _faux_monde(tmp_path, monkeypatch):
    census = tmp_path / "census.json"
    census.write_text(json.dumps({"module_organ": {"forge_a.py": "Mémoire (RAG)"}, "generated_at": "t"}))
    mem = tmp_path / "memory"
    mem.mkdir()
    (mem / "fiche_x.md").write_text("fiche [[fiche_y]]", encoding="utf-8")
    monkeypatch.setattr(co, "CENSUS", census)
    monkeypatch.setattr(co, "MEMOIRE", mem)
    monkeypatch.setattr(co, "INDEX_E", tmp_path / "absent.db")
    return tmp_path / "coffre", mem


def test_bout_en_bout_owner_protege_et_idempotent(tmp_path, monkeypatch):
    coffre, mem = _faux_monde(tmp_path, monkeypatch)
    r1 = co.generer(coffre, ecrire=True)
    assert r1["ok"] and r1["notes"]["ecrire"] >= 3 and r1["memoire"]["copie"] == 1 and r1["veille"] == "ILLISIBLE"
    assert (coffre / "10_organes" / "org_forge_a.md").exists() and (coffre / "90_owner").is_dir()
    r2 = co.generer(coffre, ecrire=True)
    assert r2["notes"]["ecrire"] == 0 and r2["memoire"]["inchange"] == 1
    owner = coffre / "10_organes" / "org_forge_a.md"
    owner.write_text("---\nprovenance: owner\n---\nmes notes", encoding="utf-8")
    (coffre / "30_memoire" / "fiche_x.md").write_text("annote par l'owner", encoding="utf-8")
    (mem / "fiche_x.md").write_text("fiche modifiee [[fiche_y]]", encoding="utf-8")
    r3 = co.generer(coffre, ecrire=True)
    assert owner.read_text(encoding="utf-8").endswith("mes notes") and r3["notes"]["protege"] == 1
    assert r3["memoire"]["protege"] == 1
    assert (coffre / "30_memoire" / "fiche_x.md").read_text(encoding="utf-8") == "annote par l'owner"


def test_note_index_compteurs_liste_et_dataview(tmp_path, monkeypatch):
    coffre, _ = _faux_monde(tmp_path, monkeypatch)
    co.generer(coffre, ecrire=True)
    idx = (coffre / "00_mocs" / "moc_index.md").read_text(encoding="utf-8")
    assert "- 10_organes : 1 notes" in idx and "- 30_memoire : 1 notes" in idx
    assert "[[org_forge_a]]" in idx and "[[fiche_x]]" in idx
    assert "```dataview" not in idx and "![[organes.base]]" in idx
    assert "- index:: [[moc_index]]" in (coffre / "00_mocs" / "moc_accueil.md").read_text(encoding="utf-8")


def test_purge_v1_ne_touche_que_les_notes_marquees(tmp_path, monkeypatch):
    coffre, _ = _faux_monde(tmp_path, monkeypatch)
    (coffre / "Modules").mkdir(parents=True)
    (coffre / "Modules" / "gen.md").write_text(f"---\n{co.MARQUEUR_V1}\n---\n", encoding="utf-8")
    (coffre / "Modules" / "perso.md").write_text("ma note", encoding="utf-8")
    res = co.generer(coffre, ecrire=True, purger_v1=True)
    assert res["v1_purgees"] == 1
    assert not (coffre / "Modules" / "gen.md").exists() and (coffre / "Modules" / "perso.md").exists()


def test_volume_absent_dit_illisible_jamais_zero():
    if Path("Q:/").exists():
        return
    res = co.generer(Path("Q:/nokido_coffre_inexistant"), ecrire=False)
    assert res["ok"] is False and res["etat"] == "ILLISIBLE"
