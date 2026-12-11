"""NR 16/11 : l'ingestion d'un docset ne sature plus le CPU.

Mesure : `forge_docset_ingest.ingest("Go")` prenait `cpu_count - 2` workers (14 sur 16 fils), sans admission CPU ;
le garde lisait 99 % de CPU et ORGAN_PULSE a leve l'alerte #715 (EMBOLIE event_loop + phantom_services, battements
des demons en retard). Defaut borne : max(2, cpu_count // 4), reglable par LAFORGE_DOCSET_WORKERS.
"""
import concurrent.futures as cf
import sqlite3
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import forge_docset_ingest as fdi  # noqa: E402


class _FauxPool:
    """Pool synchrone : enregistre max_workers, execute sur place (aucun processus lance)."""
    vus: list = []

    def __init__(self, max_workers=None):
        _FauxPool.vus.append(max_workers)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def submit(self, fn, *args):
        f = cf.Future()
        try:
            f.set_result(fn(*args))
        except Exception as e:  # noqa: BLE001
            f.set_exception(e)
        return f


@pytest.fixture
def docset(tmp_path, monkeypatch):
    racine = tmp_path / "docsets"
    res = racine / "Faux.docset" / "Contents" / "Resources"
    (res / "Documents").mkdir(parents=True)
    (res / "Documents" / "a.html").write_text("<html><body><p>" + "contenu de reference " * 40 + "</p></body></html>",
                                              encoding="utf-8")
    con = sqlite3.connect(res / "docSet.dsidx")
    con.execute("CREATE TABLE searchIndex(id INTEGER PRIMARY KEY, name TEXT, type TEXT, path TEXT)")
    con.execute("INSERT INTO searchIndex(name, type, path) VALUES('a', 'Guide', 'a.html')")
    con.commit()
    con.close()
    db = tmp_path / "rag.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE rag_chunks(id TEXT PRIMARY KEY, source TEXT, text TEXT, domain TEXT, ingested_at TEXT)")
    c.commit()
    c.close()
    monkeypatch.setattr(fdi, "DOCSETS_DIR", racine)
    monkeypatch.setattr(fdi, "DB", db)
    monkeypatch.setattr(fdi, "ProcessPoolExecutor", _FauxPool)
    monkeypatch.setattr(fdi.os, "cpu_count", lambda: 16)
    faux_lane = types.ModuleType("forge_lane_admission")
    faux_lane.admit = lambda *a, **k: {"admit": True}
    faux_lane.release = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_lane_admission", faux_lane)
    _FauxPool.vus = []
    return racine


def test_defaut_borne_au_quart_des_coeurs(docset, monkeypatch):
    monkeypatch.delenv("LAFORGE_DOCSET_WORKERS", raising=False)
    fdi.ingest("Faux")
    assert _FauxPool.vus and _FauxPool.vus[0] <= 4, "workers=%s sur 16 coeurs : le CPU sature" % _FauxPool.vus


class _FuturCompte(cf.Future):
    """Future dont la consommation (result) est comptee par le pool."""
    pool = None

    def result(self, timeout=None):
        _PoolCompteur.consommes += 1
        return super().result(timeout)


class _PoolCompteur(_FauxPool):
    """Mesure le nombre maximal de taches soumises et pas encore consommees (= resultats retenus en memoire)."""
    soumis = consommes = max_en_vol = 0

    def submit(self, fn, *args):
        f = _FuturCompte()
        try:
            f.set_result(fn(*args))
        except Exception as e:  # noqa: BLE001
            f.set_exception(e)
        _PoolCompteur.soumis += 1
        _PoolCompteur.max_en_vol = max(_PoolCompteur.max_en_vol, _PoolCompteur.soumis - _PoolCompteur.consommes)
        return f


def test_resultats_en_vol_bornes(docset, monkeypatch):
    """16/11 : job_abda1da82dcd (docset Go) tue a rc=137 par le plafond RSS (5,3 a 7 Go) : toutes les taches etaient
    soumises d'un coup et chaque Future gardait ses chunks jusqu'a la fin. Fenetre bornee : au plus 4 x workers en vol."""
    res = docset / "Faux.docset" / "Contents" / "Resources"
    con = sqlite3.connect(res / "docSet.dsidx")
    for i in range(49):
        (res / "Documents" / ("p%d.html" % i)).write_text("<html><body><p>" + ("page %d " % i) * 60 + "</p></body></html>",
                                                          encoding="utf-8")
        con.execute("INSERT INTO searchIndex(name, type, path) VALUES(?, 'Guide', ?)", ("p%d" % i, "p%d.html" % i))
    con.commit()
    con.close()
    monkeypatch.setattr(fdi, "ProcessPoolExecutor", _PoolCompteur)
    monkeypatch.setenv("LAFORGE_DOCSET_WORKERS", "2")
    _PoolCompteur.soumis = _PoolCompteur.consommes = _PoolCompteur.max_en_vol = 0
    r = fdi.ingest("Faux")
    assert _PoolCompteur.soumis == 50, r
    assert _PoolCompteur.max_en_vol <= 8, "%d resultats retenus en memoire a la fois (fenetre attendue : 8)" % _PoolCompteur.max_en_vol


def test_variable_d_environnement_respectee(docset, monkeypatch):
    monkeypatch.setenv("LAFORGE_DOCSET_WORKERS", "3")
    fdi.ingest("Faux")
    assert _FauxPool.vus == [3]
