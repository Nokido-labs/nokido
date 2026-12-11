"""NR 17/11 : l'autotest de forge_tier_guard tourne sur une base FACTICE (plus de balayage ni d'UPDATE sur la base
vivante), la bascule du trigger est atomique et controlee par sqlite_master, un autotest non prouve n'installe rien."""
import sqlite3

from nokido_agent.tools import forge_tier_guard_install as tg


def test_autotest_factice_prouve_les_deux_paliers():
    res = tg.selftest()
    assert res["selftest_cold"].startswith("PASS"), res
    assert res["selftest_hot"].startswith("PASS"), res


def test_install_ne_lit_aucune_ligne_et_pose_un_trigger_conforme(tmp_path, monkeypatch):
    st = tg.selftest()  # base memoire : calcule AVANT l'espion, qui ne doit voir que la base « vivante »
    monkeypatch.setattr(tg, "selftest", lambda: st)
    db = tmp_path / "embeddings.db"
    c = sqlite3.connect(str(db))
    c.execute("CREATE TABLE rag_chunks(id TEXT PRIMARY KEY, source TEXT, domain TEXT, embedding BLOB)")
    c.commit()
    c.close()
    lus = []
    vrai_connect = sqlite3.connect

    def espion(*a, **k):
        con = vrai_connect(*a, **k)
        con.set_trace_callback(lambda s: lus.append(s))
        return con

    tg.sqlite3.connect = espion
    try:
        res = tg.install(db)
    finally:
        tg.sqlite3.connect = vrai_connect
    assert res["installed"] and res["conforme_en_base"], res
    assert not [s for s in lus if "FROM rag_chunks" in s or "UPDATE rag_chunks" in s], lus


def test_autotest_non_prouve_ne_touche_pas_la_base(tmp_path, monkeypatch):
    db = tmp_path / "embeddings.db"
    sqlite3.connect(str(db)).close()
    monkeypatch.setattr(tg, "selftest", lambda: {"selftest_cold": "PASS", "selftest_hot": "ILLISIBLE"})
    res = tg.install(db)
    assert res["installed"] is False
    c = sqlite3.connect(str(db))
    assert c.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger'").fetchone()[0] == 0
    c.close()
