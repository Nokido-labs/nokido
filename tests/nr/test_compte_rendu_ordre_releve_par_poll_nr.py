"""NR 03/12 (owner : « corrige ») : l'issue d'un ordre (_notifier_demandeur) n'etait deposee QUE dans
agent_messages (`ordre.atteint`), que `hub poll` ne lit pas : poll releve pending_notifications et le courrier
postal (forge_postal.secretaire). Mesure : 3 comptes rendus `pending` vers agt_oauth_nkc_... (ordres
47c1e5f0dab8, f976ec18d7b3, 396c53756082), jamais lus. Correctif : le compte rendu part AUSSI par le postal,
comme `notify` (post + facteur du canal) -- la ou poll lit. L'archive agent_messages reste.

Contrats :
1. ce que _notifier_demandeur depose pour un demandeur, secretaire(meme demandeur) le releve (delivered) ;
2. il n'atteint pas un autre agent ;
3. l'archive agent_messages (ordre.atteint) est toujours ecrite ;
4. postal indisponible -> l'archive reste ecrite et l'echec est dit (pas d'exception).
"""
from __future__ import annotations

import sqlite3

import pytest

from nokido_agent.app import forge_db_path
from nokido_agent.app import forge_ordres_bureau as ob
from nokido_agent.app import forge_postal


@pytest.fixture
def bases(tmp_path, monkeypatch):
    m2m = tmp_path / "m2m.db"
    c = sqlite3.connect(m2m)
    c.execute("CREATE TABLE agent_messages(id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, correlation_id TEXT,"
              " method TEXT, payload TEXT, status TEXT, created_at TEXT DEFAULT (datetime('now')), read_at TEXT)")
    c.commit()
    c.close()
    monkeypatch.setattr(forge_db_path, "open_m2m", lambda timeout=3: sqlite3.connect(m2m, timeout=timeout))
    monkeypatch.setattr(forge_postal, "DB", tmp_path / "postal.db")
    monkeypatch.setattr(forge_postal, "_rag_trace", lambda *a, **k: None)
    monkeypatch.setattr(forge_postal, "_emit", lambda *a, **k: None)
    return m2m


def _archive(m2m):
    c = sqlite3.connect(m2m)
    try:
        return c.execute("SELECT method, payload FROM agent_messages").fetchall()
    finally:
        c.close()


def test_le_compte_rendu_est_releve_par_le_secretaire(bases):
    assert ob._notifier_demandeur("OAUTH_x", '{"intent": "OK_DONE", "pointer_ref": "ordre:ordre-1"}')
    corps = [m["body"] for m in forge_postal.secretaire("OAUTH_x")]
    assert any("ordre:ordre-1" in b for b in corps), corps
    assert forge_postal.secretaire("OAUTH_autre") == []


def test_l_archive_reste_ecrite(bases):
    ob._notifier_demandeur("OAUTH_x", "cr")
    assert _archive(bases) == [("ordre.atteint", "cr")]


def test_postal_indisponible_archive_seule_sans_exception(bases, monkeypatch):
    def _panne(*a, **k):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(forge_postal, "post", _panne)
    assert ob._notifier_demandeur("OAUTH_x", "cr") is True
    assert _archive(bases) == [("ordre.atteint", "cr")]
