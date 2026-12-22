"""NR -- point d'ecriture UNIQUE de agent_messages + passage observation -> refus (IDN-M2M-009/011).

Contrat de `forge_m2m_protocol.ecrire_message(conn, ...)` :
- mode `observe` (defaut) : tout message est ecrit ; le verdict d'origine (M2M_NON_SIGNE, M2M_ERR_*, OK) est COMPTE
  par emetteur dans `m2m_origine_taux` (taux mesurable avant toute bascule) ;
- mode `error` (LAFORGE_M2M_ORIGINE_MODE=error) : seul un message a enveloppe VALIDE est ecrit, sinon 0 ligne ;
- l'enveloppe acceptee est persistee avec le message (colonne `enveloppe`).
Cliquet IDN-M2M-009 : aucun NOUVEAU fichier ne fait `INSERT ... INTO agent_messages` (liste gelee 16/12, 19 fichiers,
a faire DESCENDRE en migrant vers ecrire_message, jamais monter).
"""
from __future__ import annotations

import pathlib
import re
import sqlite3

import pytest

from nokido_agent.app import forge_m2m_protocol as m2m
from nokido_agent.app import forge_signature_hub as fsh

RACINE = pathlib.Path(__file__).resolve().parents[2]
T0 = 1_800_000_000
PAYLOAD = {"q": "bonjour"}

_SCHEMA = ("CREATE TABLE agent_messages (id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, correlation_id TEXT, "
           "method TEXT, payload TEXT, result TEXT, status TEXT, created_at TEXT)")


@pytest.fixture()
def conn(tmp_path):
    c = sqlite3.connect(str(tmp_path / "msg.db"))
    c.row_factory = sqlite3.Row
    c.execute(_SCHEMA)
    yield c
    c.close()


def _s():
    coffre: dict = {}
    return fsh._signataire_logiciel("nr_m2m_ecr", coffre.get, coffre.__setitem__)


def _env(s, **k):
    return m2m.signer_enveloppe(payload=PAYLOAD, iss="agt_claude", aud="agt_gemini", instance_id="i",
                                generation=1, signataire=s, maintenant=T0, **k)


def _ecrire(conn, s=None, enveloppe=None, mid="m1", mode=None):
    return m2m.ecrire_message(conn, id=mid, from_agent="agt_claude", to_agent="agt_gemini", method="ask",
                              payload=PAYLOAD, enveloppe=enveloppe, maintenant=T0 + 1, mode=mode,
                              jwks={s.kid: s.jwk_publique()} if s else None)


def _n(conn):
    return conn.execute("SELECT COUNT(*) FROM agent_messages").fetchone()[0]


def _taux(conn, code):
    r = conn.execute("SELECT n FROM m2m_origine_taux WHERE iss=? AND code=?", ("agt_claude", code)).fetchone()
    return r[0] if r else 0


def test_observe_ecrit_le_non_signe_et_le_compte(conn):
    r = _ecrire(conn, mode="observe")
    assert r["ecrit"] is True and r["verdict"] == "M2M_NON_SIGNE" and _n(conn) == 1
    assert _taux(conn, "M2M_NON_SIGNE") == 1


def test_observe_ecrit_la_signature_fausse_mais_la_compte(conn):
    s, intrus = _s(), _s()
    coffre: dict = {}
    intrus = fsh._signataire_logiciel("nr_m2m_intrus", coffre.get, coffre.__setitem__)
    r = _ecrire(conn, s=s, enveloppe=_env(intrus), mode="observe")
    assert r["ecrit"] is True and r["verdict"] == "M2M_ERR_SIGNATURE"
    assert _taux(conn, "M2M_ERR_SIGNATURE") == 1


def test_error_refuse_le_non_signe_zero_ligne(conn):
    r = _ecrire(conn, mode="error")
    assert r["ecrit"] is False and r["verdict"] == "M2M_NON_SIGNE" and _n(conn) == 0


def test_error_ecrit_le_signe_valide_avec_son_enveloppe(conn):
    s = _s()
    env = _env(s)
    r = _ecrire(conn, s=s, enveloppe=env, mode="error")
    assert r["ecrit"] is True and r["verdict"] == "OK"
    row = conn.execute("SELECT enveloppe, payload FROM agent_messages WHERE id='m1'").fetchone()
    assert row["enveloppe"] == env


def test_error_refuse_le_rejeu(conn):
    s = _s()
    env = _env(s)
    assert _ecrire(conn, s=s, enveloppe=env, mid="m1", mode="error")["ecrit"]
    r = _ecrire(conn, s=s, enveloppe=env, mid="m2", mode="error")
    assert r["ecrit"] is False and r["verdict"] == "M2M_ERR_REJEU" and _n(conn) == 1


def test_mode_par_defaut_observe(conn, monkeypatch):
    monkeypatch.delenv("LAFORGE_M2M_ORIGINE_MODE", raising=False)
    assert _ecrire(conn)["ecrit"] is True


def test_mode_lu_a_chaque_appel(conn, monkeypatch):
    """Interrupteur global lu a chaque appel, jamais site par site."""
    monkeypatch.setenv("LAFORGE_M2M_ORIGINE_MODE", "error")
    assert _ecrire(conn)["ecrit"] is False


def test_doublon_ignorer_preserve_la_semantique_insert_or_ignore(conn):
    """11 des 25 sites font INSERT OR IGNORE (recensement 16/12) : la migration ne doit pas casser leur dedup."""
    assert _ecrire(conn, mid="d1", mode="observe")["ecrit"] is True
    r = m2m.ecrire_message(conn, id="d1", from_agent="agt_claude", to_agent="agt_gemini", method="ask",
                           payload=PAYLOAD, maintenant=T0 + 2, mode="observe", doublon="ignorer")
    assert r["ecrit"] is False and r["verdict"] == "M2M_NON_SIGNE" and r.get("doublon") is True
    assert _n(conn) == 1


def test_doublon_par_defaut_leve(conn):
    """Sans option, un id existant n'est jamais ecrase ni avale en silence : IntegrityError, comme INSERT."""
    assert _ecrire(conn, mid="d2", mode="observe")["ecrit"] is True
    with pytest.raises(sqlite3.IntegrityError):
        _ecrire(conn, mid="d2", mode="observe")


# ---- cliquet IDN-M2M-009 ----
_GELES: set = set()  # 16/12 : 19 -> 12 (lot 1) -> 2 (lot 2) -> 0 (CRITICAL, derogation owner) ; ne REMONTE jamais
_INSERT = re.compile(r"INSERT\s+(?:OR\s+\w+\s+)?INTO\s+agent_messages", re.I)


def test_aucun_nouvel_ecrivain_direct_de_agent_messages():
    import subprocess
    trouves = set()
    # Fichiers SUIVIS seulement : un script local non suivi n'existe pas dans un clone propre ni en CI.
    suivis = subprocess.run(["git", "-c", "safe.directory=*", "ls-files", "app", "tools"], cwd=str(RACINE),
                            capture_output=True, text=True, errors="replace", check=True).stdout.split()
    for rel in suivis:
        if rel.endswith(".py"):
            f = RACINE / rel
            if rel == "app/forge_m2m_protocol.py":
                continue  # le point unique
            try:
                if _INSERT.search(f.read_text(encoding="utf-8", errors="replace")):
                    trouves.add(rel)
            except OSError:
                continue
    nouveaux = trouves - _GELES
    assert not nouveaux, "nouvel ecrivain direct de agent_messages (passer par ecrire_message) : %s" % sorted(nouveaux)
