"""NR 25/11 : l'index de veille hors base vit sur H: et lit les dossiers que declare le registre (owner « mets sur H: »).

Mesure job_cf2feece724f : recherche 0,21 s sur H: contre 7,86 s sur E: ; le hub coupe a 2 s (« veille E: ILLISIBLE »).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _c in (ROOT, ROOT / "tools"):
    if str(_c) not in sys.path:
        sys.path.insert(0, str(_c))

import forge_veille_index_e as X  # noqa: E402

pytestmark = pytest.mark.timeout(60)


@pytest.mark.skipif(bool(os.environ.get("NOKIDO_VEILLE_INDEX")), reason="index force par l'environnement")
def test_index_par_defaut_sur_h():
    assert str(X.INDEX).upper().startswith("H:")


def test_dossiers_du_registre_plus_recent_d_abord_archive_en_dernier():
    from forge_veille_registre import dossiers_dumps
    decl = [Path(d) for d in dossiers_dumps() if Path(d).name != "docs"]
    d = X._dossiers_par_defaut()
    assert d[-1] == X.ARCHIVE_V1
    assert all(p.name != "docs" for p in d)
    if decl:
        assert d[0] == decl[-1]   # dernier declare (dossier d'ecriture) lu en premier


def test_dump_modifie_se_reindexe_sans_transaction_imbriquee(tmp_path, monkeypatch):
    """25/11 nuit (job_4b8e141a418c) : un dump MODIFIE faisait `DELETE` hors transaction puis `BEGIN` -> sqlite3
    « cannot start a transaction within a transaction », index arrete au 4e depot. Le DELETE vit dans la transaction."""
    monkeypatch.setattr(X, "_outils", lambda: ((lambda f: [("a.md", f.read_text(encoding="utf-8"))]),
                                               (lambda nom: False)))
    dump = tmp_path / "gitingest_veille_demo.txt"
    dump.write_text("version un", encoding="utf-8")
    idx = tmp_path / "index.db"
    assert X.construire(index=idx, dossiers=[tmp_path])["depots"] == 1
    dump.write_text("version deux, plus longue", encoding="utf-8")
    r = X.construire(index=idx, dossiers=[tmp_path])
    assert r["depots"] == 1, r
    import sqlite3
    c = sqlite3.connect(idx)
    try:
        textes = [t for (t,) in c.execute("SELECT texte FROM veille_fts WHERE depot = 'demo'")]
    finally:
        c.close()
    assert textes == ["version deux, plus longue"], textes   # l'ancienne version est retiree, pas doublee


def test_extraits_identiques_fondus():
    r = [{"depot": "a", "chemin": "docs/v1/x.md", "extrait": "Flow  listen"},
         {"depot": "a", "chemin": "docs/v2/x.md", "extrait": "flow listen"},
         {"depot": "a", "chemin": "docs/v2/y.md", "extrait": "autre"},
         {"depot": "b", "chemin": "x.md", "extrait": "flow listen"}]
    s = X.fondre_doublons(r, 10)
    assert [x["chemin"] for x in s] == ["docs/v1/x.md", "docs/v2/y.md", "x.md"]
    assert s[0]["doublons"] == 1
    assert len(X.fondre_doublons(r, 2)) == 2


@pytest.mark.skipif(not Path(X.INDEX).exists(), reason="index de veille absent sur ce poste")
def test_mesure_reelle_crewai_sans_doublon():
    res = X.chercher("crewai flow router listen persist", 5, delai_s=30)
    assert isinstance(res, list) and res
    cles = [(r["depot"], " ".join(str(r["extrait"]).lower().split())) for r in res]
    assert len(cles) == len(set(cles)), cles


def test_registre_bascule_sur_h():
    lignes = [l.strip() for l in (ROOT / "sandbox" / "veille_dumps.dir").read_text(encoding="utf-8").splitlines()
              if l.strip() and not l.strip().startswith("#")]
    assert lignes and all(l.upper().startswith("H:") for l in lignes), lignes
