"""NR -- ecrire_message(valider=False) laisse la transaction a l'appelant ; la quarantaine des pairs en depend.

Trou trouve a la relecture de la migration lot 2 (9d21209ed, 16/12) : `forge_pair_quarantaine._livrer` ecrivait
dans la transaction de `approuver` (livrer + `_suivre` marque le depot), validee a la sortie du `with`. Le commit
interne d'ecrire_message la coupait : `_suivre` en echec -> message livre, depot toujours en quarantaine,
re-approbation -> DOUBLE livraison.
"""
from __future__ import annotations

import importlib
import pathlib
import sqlite3
import sys

RACINE = pathlib.Path(__file__).resolve().parents[2]
for sous in ("app", "tools"):
    if str(RACINE / sous) not in sys.path:
        sys.path.insert(0, str(RACINE / sous))
m2m = importlib.import_module("forge_m2m_protocol")


def _base(tmp_path):
    con = sqlite3.connect(str(tmp_path / "m.db"))
    con.execute("CREATE TABLE agent_messages(id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, "
                "correlation_id TEXT, method TEXT, payload TEXT, result TEXT, status TEXT, created_at TEXT, "
                "enveloppe TEXT)")
    con.commit()
    return con


def test_valider_false_rollback_annule_le_message(tmp_path):
    con = _base(tmp_path)
    r = m2m.ecrire_message(con, id="a1", from_agent="X", to_agent="Y", method="m", payload={"k": 1},
                           mode="observe", valider=False)
    assert r["ecrit"] is True
    con.rollback()
    assert con.execute("SELECT COUNT(*) FROM agent_messages").fetchone()[0] == 0


def test_defaut_valide(tmp_path):
    con = _base(tmp_path)
    m2m.ecrire_message(con, id="a2", from_agent="X", to_agent="Y", method="m", payload={"k": 1}, mode="observe")
    con.rollback()
    assert con.execute("SELECT COUNT(*) FROM agent_messages").fetchone()[0] == 1


def test_quarantaine_livre_dans_la_transaction_de_l_appelant(tmp_path):
    q = importlib.import_module("forge_pair_quarantaine")
    con = _base(tmp_path)
    q._livrer(con, "corr", "CLAUDE", "pair.approuve", {"intent": "FACT_PROPOSED"})
    con.rollback()  # _suivre en echec -> la livraison doit disparaitre avec la transaction
    assert con.execute("SELECT COUNT(*) FROM agent_messages").fetchone()[0] == 0
