"""NR decision owner 02/12 (cortisol) : fail_count decroit de moitie toutes les 24 h sans nouvel echec ; dead_end se
leve quand le compteur decru repasse sous le seuil ; un succes remet le compteur ET dead_end a zero.

Constat : 0,995 de cortisol sur une identite apres une serie de rejets, sans aucune decroissance temporelle ; et
`reward` remettait failure_count a 0 en laissant dead_end a 1 (methode enterree a vie apres guerison)."""
import sqlite3
import types

import pytest

from nokido_agent.app import forge_motivation as M

T0 = 1_800_000_000.0
JOUR = 86400.0


@pytest.fixture
def env(tmp_path, monkeypatch):
    db = tmp_path / "motiv.db"
    monkeypatch.setattr(M, "DEFAULT_DB", db)
    horloge = [T0]
    monkeypatch.setattr(M, "time", types.SimpleNamespace(time=lambda: horloge[0]))
    from nokido_agent.app import forge_endocrine as E
    monkeypatch.setattr(E, "release", lambda *a, **k: None)
    monkeypatch.setattr(M, "_lire_reward_salience", lambda: (0.5, "test"))
    monkeypatch.setattr(M, "_coupler_reward_salience", lambda *a, **k: None)
    return db, horloge


def _poser(db, count, last_at, dead_end):
    c = sqlite3.connect(str(db))
    M._ensure_schema(c)
    c.execute("INSERT OR REPLACE INTO motivation_failures (method, target, failure_count, last_failure_at, last_error,"
              " dead_end) VALUES (?,?,?,?,?,?)", ("m", "t", count, last_at, "e", dead_end))
    c.commit()
    c.close()


def _ligne(db):
    c = sqlite3.connect(str(db))
    r = c.execute("SELECT failure_count, dead_end FROM motivation_failures WHERE method='m' AND target='t'").fetchone()
    c.close()
    return r


def test_echecs_rapproches_cumulent(env):
    db, h = env
    M.punish("m", "e", "t")
    assert M.punish("m", "e", "t")["fail_count"] == pytest.approx(2.0)


def test_demi_vie_24h_avant_increment(env):
    db, h = env
    _poser(db, 4, T0, 0)
    h[0] = T0 + JOUR
    assert M.punish("m", "e", "t")["fail_count"] == pytest.approx(3.0)  # 4 * 0,5 + 1


def test_cortisol_suit_le_compteur_decru(env):
    db, h = env
    _poser(db, 6, T0, 0)
    h[0] = T0 + 2 * JOUR
    r = M.punish("m", "e", "t")
    assert r["cortisol_level"] == pytest.approx(min(M.CORTISOL_MAX, M.CORTISOL_PER_FAIL * 2.5), abs=1e-3)


def test_dead_end_se_leve_quand_la_cause_cesse(env):
    db, h = env
    _poser(db, 8, T0, 1)
    assert M.is_dead_end("m", "t") is True
    h[0] = T0 + 2 * JOUR  # 8 * 0,25 = 2 < seuil
    assert M.is_dead_end("m", "t") is False
    assert _ligne(db)[1] == 0  # leve AUSSI en base : les lecteurs bruts (rapports) suivent


def test_dead_end_reste_tant_que_la_cause_dure(env):
    db, h = env
    _poser(db, 20, T0, 1)
    h[0] = T0 + JOUR  # 10 >= seuil
    assert M.is_dead_end("m", "t") is True


def test_succes_remet_compteur_et_dead_end(env):
    db, h = env
    _poser(db, 9, T0, 1)
    assert M.reward("m", time_s=1.0, n_steps=1, success=True, target="t")["ok"]
    assert _ligne(db) == (0, 0)
    assert M.is_dead_end("m", "t") is False
