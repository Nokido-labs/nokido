"""NR owner 30/11 : une fiche-depot n'efface jamais un contenu integral ACTIF du depot.

Paye le 30/11 : relancer egglog, souper, openevolve et stoke en mode fiche (defaut) a desactive 4 681 + 225 + 5 484 +
5 692 fragments ingeres expres en integral ; reactives par `--integral`. Desormais la fiche se pose a cote, et seul
`--remplacer` desactive. La sonde est INDEXEE (plage sur idx_rag_source, LIMIT 1) : jamais un balayage de rag_chunks.
"""
from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FICHIERS = [("README.md", "# Egglog\n\nequality saturation " * 30), ("src/lib.rs", "fn x() {}\n" * 50)]


def _m():
    spec = importlib.util.spec_from_file_location("nr_fiche_conserve", ROOT / "tools" / "forge_ingest_github_repo.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _base(m, lignes):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, domain TEXT, active INTEGER DEFAULT 1,"
              " superseded_by TEXT)")
    c.execute("CREATE INDEX idx_rag_source ON rag_chunks(source)")
    for cid, src, actif in lignes:
        c.execute("INSERT INTO rag_chunks (id, source, text, domain, active) VALUES (?, ?, 't', 'd', ?)", (cid, src, actif))
    return c


def _main(m, monkeypatch, argv, actif):
    vu = {"desactive": False}
    monkeypatch.setattr(m, "fetch", lambda *a, **k: (list(FICHIERS), {"retenus": 2}))
    monkeypatch.setattr(m, "index", lambda fichiers, slug, domain: {"inserted": 1})
    monkeypatch.setattr(m, "contenu_actif_du_depot", lambda slug, garder: actif)
    monkeypatch.setattr(m, "desactiver_fichiers_du_depot", lambda slug, garder: vu.update(desactive=True) or 7)
    monkeypatch.setattr("sys.argv", ["x", "--url", "https://github.com/egraphs-good/egglog", *argv])
    assert m.main() == 0
    return vu


def test_fiche_ne_desactive_pas_un_contenu_actif(monkeypatch, capsys):
    m = _m()
    vu = _main(m, monkeypatch, [], actif=True)
    assert vu["desactive"] is False
    assert "contenu_conserve" in capsys.readouterr().out


def test_remplacer_desactive_explicitement(monkeypatch):
    assert _main(_m(), monkeypatch, ["--remplacer"], actif=True)["desactive"] is True


def test_sans_contenu_actif_la_fiche_desactive_comme_avant(monkeypatch):
    assert _main(_m(), monkeypatch, [], actif=False)["desactive"] is True


def test_sonde_plage_exacte_fiche_exclue_inactifs_ignores():
    m = _m()
    fiche = "github:egraphs-good/egglog/%s" % m.FICHE_NOM
    garder = {fiche}
    assert m.contenu_actif_du_depot("egraphs-good/egglog", garder,
                                    conn=_base(m, [("a", "github:egraphs-good/egglog/src/lib.rs", 1)])) is True
    assert m.contenu_actif_du_depot("egraphs-good/egglog", garder, conn=_base(m, [("f", fiche, 1)])) is False
    assert m.contenu_actif_du_depot("egraphs-good/egglog", garder,
                                    conn=_base(m, [("a", "github:egraphs-good/egglog/x.rs", 0)])) is False
    assert m.contenu_actif_du_depot("egraphs-good/egglog", garder,
                                    conn=_base(m, [("z", "github:egraphs-good/egglog-python/x.py", 1)])) is False


def test_sonde_utilise_l_index_jamais_un_scan(monkeypatch):
    m = _m()
    c = _base(m, [("a", "github:egraphs-good/egglog/src/lib.rs", 1)])
    plans = []
    vrai_execute = c.execute

    class Espion:
        def execute(self, sql, params=()):
            plans.extend(r[-1] for r in vrai_execute("EXPLAIN QUERY PLAN " + sql, params).fetchall())
            return vrai_execute(sql, params)

    m.contenu_actif_du_depot("egraphs-good/egglog", {"github:egraphs-good/egglog/x"}, conn=Espion())
    assert any("USING INDEX idx_rag_source" in p or "USING COVERING INDEX idx_rag_source" in p for p in plans), plans
    assert not any(p.startswith("SCAN rag_chunks") and "INDEX" not in p for p in plans), plans
