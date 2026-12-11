"""NR 2026-11-24 : le sondage vide de NokidoEmbedTrigger relisait 459 Mo (117 509 pages) toutes les 5 s.

Mesure job_593e21d648a6 : `SELECT ... WHERE embedding IS NULL AND <hot tier> LIMIT 16` rend 0 ligne mais
parcourt idx_emb_null_origin puis lit la TABLE pour chaque fragment froid (docsets *_docs, veille) que le
filtre domain exclut ; 92 Mo/s en continu (job_a86f929af64a), ~7,9 To/jour relus depuis le cache.
Correctif : la requete couteuse n'est rejouee que si MAX(rowid) a change depuis le dernier sondage VIDE,
ou apres SONDAGE_FORCE_S (filet : une remise a NULL par UPDATE ne change pas le rowid)."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_embed_auto_trigger as eat  # noqa: E402  (import explicite : un skip serait un faux vert)


def _etat():
    return {"rowid_vide": None, "t_vide": 0.0}


def test_premier_sondage_toujours_fait():
    assert eat.sondage_utile(10, 100.0, _etat()) is True


def test_rowid_inconnu_ne_saute_jamais():
    e = _etat()
    eat.noter_sondage({"embedded": 0, "errors": 0}, 10, 100.0, e)
    assert eat.sondage_utile(None, 101.0, e) is True  # UNKNOWN != NO : on sonde


def test_sondage_vide_puis_rowid_inchange_saute():
    e = _etat()
    eat.noter_sondage({"embedded": 0, "errors": 0}, 10, 100.0, e)
    assert eat.sondage_utile(10, 105.0, e) is False


def test_nouvelle_ligne_relance_le_sondage():
    e = _etat()
    eat.noter_sondage({"embedded": 0, "errors": 0}, 10, 100.0, e)
    assert eat.sondage_utile(11, 105.0, e) is True


def test_filet_force_apres_delai():
    e = _etat()
    eat.noter_sondage({"embedded": 0, "errors": 0}, 10, 100.0, e)
    assert eat.sondage_utile(10, 100.0 + eat.SONDAGE_FORCE_S, e) is True


def test_passe_productive_ne_memorise_pas():
    e = _etat()
    eat.noter_sondage({"embedded": 3, "errors": 0}, 10, 100.0, e)
    assert eat.sondage_utile(10, 101.0, e) is True


def test_max_rowid_lit_la_base(tmp_path, monkeypatch):
    db = tmp_path / "e.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, embedding BLOB)")
    c.executemany("INSERT INTO rag_chunks (id, text) VALUES (?, ?)", [("a", "x"), ("b", "y")])
    c.commit()
    c.close()
    monkeypatch.setattr(eat, "DB_PATH", db)
    assert eat._max_rowid() == 2


def test_max_rowid_illisible_rend_none(tmp_path, monkeypatch):
    monkeypatch.setattr(eat, "DB_PATH", tmp_path / "absente.db")
    assert eat._max_rowid() is None
