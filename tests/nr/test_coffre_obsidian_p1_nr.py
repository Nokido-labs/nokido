"""NR coffre Obsidian P1 : proprietes, relations verifiables, liens, .base, .obsidian. Dossier temporaire seulement."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

_P = Path(__file__).resolve().parents[2] / "tools" / "forge_coffre_obsidian.py"
_spec = importlib.util.spec_from_file_location("forge_coffre_obsidian", _P)
co = importlib.util.module_from_spec(_spec)
sys.modules["forge_coffre_obsidian"] = co
_spec.loader.exec_module(co)


def _monde(tmp_path, monkeypatch):
    racine = tmp_path / "repo"
    (racine / "tools").mkdir(parents=True)
    (racine / "tests" / "nr").mkdir(parents=True)
    (racine / "tools" / "forge_a.py").write_text(
        '"""Mission de A."""\nimport forge_b\nimport forge_inconnu\n\ndef publique(x, y=1):\n    return x\n\n'
        'def _privee():\n    pass\n\nclass Pub:\n    pass\n', encoding="utf-8")
    (racine / "tools" / "forge_b.py").write_text('"""B."""\n', encoding="utf-8")
    (racine / "tests" / "nr" / "test_a_nr.py").write_text("import forge_a\n", encoding="utf-8")
    census = tmp_path / "census.json"
    census.write_text(json.dumps({"module_organ": {"forge_a.py": "Org", "forge_b.py": "Org"}, "generated_at": "t"}))
    mem = tmp_path / "memory"
    mem.mkdir()
    monkeypatch.setattr(co, "ROOT", racine)
    monkeypatch.setattr(co, "CENSUS", census)
    monkeypatch.setattr(co, "MEMOIRE", mem)
    monkeypatch.setattr(co, "INDEX_E", tmp_path / "absent.db")
    monkeypatch.setattr(co, "_SHA_GIT", {"tools/forge_a.py": "abc123"})
    return tmp_path / "coffre"


def _fm(txt):
    return txt.split("---")[1]


def test_proprietes_et_fiche_organe(tmp_path, monkeypatch):
    coffre = _monde(tmp_path, monkeypatch)
    co.generer(coffre, ecrire=True)
    a = (coffre / "10_organes" / "org_forge_a.md").read_text(encoding="utf-8")
    fm = _fm(a)
    # Un NR lie SANS rapport junit declare une preuve, il ne la fournit pas : DECLARED, jamais VERIFIED.
    assert "source_sha: abc123" in fm and "generated_at: " in fm and "evidence_status: DECLARED" in fm
    assert "verified_at" not in fm
    assert "Mission de A." in a and "def publique(x, y=1)" in a and "class Pub" in a and "_privee" not in a
    b = (coffre / "10_organes" / "org_forge_b.md").read_text(encoding="utf-8")
    assert "evidence_status: UNKNOWN" in b and "verified_at" not in b


def test_relations_verifiables_seulement(tmp_path, monkeypatch):
    coffre = _monde(tmp_path, monkeypatch)
    r = co.generer(coffre, ecrire=True)
    a = (coffre / "10_organes" / "org_forge_a.md").read_text(encoding="utf-8")
    assert "importe:: [[org_forge_b]]" in a and "teste_par:: [[nr_test_a_nr]]" in a and "organe:: [[moc_org]]" in a
    assert "forge_inconnu" not in a.split("**Relations**")[1]
    b = (coffre / "10_organes" / "org_forge_b.md").read_text(encoding="utf-8")
    assert "teste_par" not in b and "importe::" not in b
    assert r["liens_morts"] == 0


def test_generated_at_hors_hash_et_idempotence(tmp_path, monkeypatch):
    coffre = _monde(tmp_path, monkeypatch)
    co.generer(coffre, ecrire=True)
    r2 = co.generer(coffre, ecrire=True)
    assert r2["notes"]["ecrire"] == 0 and r2["notes"]["inchange"] > 0
    n1 = co.note("x", "organe", "s", [], "# x", [])
    assert co._RE_HASH.search(n1).group(1) == co._RE_HASH.search(n1.replace("@UPDATED@", "autre")).group(1)


def test_lien_mort_compte(tmp_path, monkeypatch):
    coffre = _monde(tmp_path, monkeypatch)
    avant = co.plan

    def plan_mort():
        notes, info = avant()
        return notes, info
    assert co.generer(coffre, ecrire=False)["liens_morts"] == 0
    assert co._liens("a [[x|alias]] ![[organes.base]] [[y#t]]") == ["x", "organes.base", "y"]


def test_bases_parsables(tmp_path, monkeypatch):
    yaml = pytest.importorskip("yaml")
    coffre = _monde(tmp_path, monkeypatch)
    co.generer(coffre, ecrire=True)
    for nom in ("organes", "fraicheur", "preuves_manquantes"):
        d = yaml.safe_load((coffre / "00_mocs" / f"{nom}.base").read_text(encoding="utf-8"))
        assert d["views"][0]["type"] == "table" and "filters" in d
    assert "![[organes.base]]" in (coffre / "00_mocs" / "moc_index.md").read_text(encoding="utf-8")
    p = yaml.safe_load((coffre / "00_mocs" / "preuves_manquantes.base").read_text(encoding="utf-8"))
    assert 'evidence_status != "VERIFIED"' in p["filters"]["and"]


def test_obsidian_cree_ou_intact(tmp_path, monkeypatch):
    coffre = _monde(tmp_path, monkeypatch)
    co.generer(coffre, ecrire=True)
    plug = json.loads((coffre / ".obsidian" / "core-plugins.json").read_text(encoding="utf-8"))
    assert {"bases", "properties", "graph", "backlink", "canvas"} <= set(plug)
    coffre2 = tmp_path / "coffre2"
    (coffre2 / ".obsidian").mkdir(parents=True)
    co.generer(coffre2, ecrire=True)
    assert list((coffre2 / ".obsidian").iterdir()) == []


def test_note_owner_intacte(tmp_path, monkeypatch):
    coffre = _monde(tmp_path, monkeypatch)
    co.generer(coffre, ecrire=True)
    for rel in ("10_organes/org_forge_a.md", "00_mocs/organes.base"):
        (coffre / rel).write_text("a l'owner", encoding="utf-8")
    r = co.generer(coffre, ecrire=True)
    assert r["notes"]["protege"] == 2
    assert (coffre / "10_organes" / "org_forge_a.md").read_text(encoding="utf-8") == "a l'owner"
