# -*- coding: utf-8 -*-
"""NR - le sidecar de traces ne se tait plus quand il n'ecrit rien.

CONSTAT (alerte `trace_writer_stale`, trace_age_s 27 660 -> 28 595 s, audit
frais). Dans `_tail_loop`, deux chemins perdaient chaque ligne d'audit SANS
une ligne de journal :
  - `prev_emb is None or cur_emb is None` -> `continue` (embedding d'etat
    absent : encodeur indisponible, `_refresh_state` n'echoue qu'en DEBUG) ;
  - `except Exception: logging.debug(...)` autour de `record_trace`.
Le daemon vivait, le pouls battait, la base ne bougeait plus : 7,9 h d'un
silence que rien ne nommait. Ce NR impose que l'abstention soit DITE
(WARNING, avec le nombre de lignes perdues), throttlee pour ne pas inonder.

Jugement par AST : on n'importe pas le module (cf. NR import_inerte).
"""

import ast
import logging
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CIBLE = ROOT / "tools" / "forge_trace_sidecar.py"


def _fonction(nom):
    arbre = ast.parse(CIBLE.read_text(encoding="utf-8"))
    for n in arbre.body:
        if isinstance(n, ast.FunctionDef) and n.name == nom:
            return n
    return None


def _charger_helper():
    """Compile `_noter_abstention` et son etat, hors import du module."""
    arbre = ast.parse(CIBLE.read_text(encoding="utf-8"))
    morceaux = []
    for n in arbre.body:
        if isinstance(n, ast.FunctionDef) and n.name == "_noter_abstention":
            morceaux.append(n)
        elif isinstance(n, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id in ("_ABSTENTION", "_ABSTENTION_PERIODE_S")
                for t in n.targets):
            morceaux.append(n)
    assert any(isinstance(m, ast.FunctionDef) for m in morceaux), (
        "`_noter_abstention` absent : l'abstention du sidecar reste muette")
    ns = {"logging": logging, "time": __import__("time")}
    exec(compile(ast.Module(body=morceaux, type_ignores=[]), str(CIBLE), "exec"), ns)
    return ns


def test_abstention_est_un_warning_throttle_avec_compte(caplog):
    ns = _charger_helper()
    noter = ns["_noter_abstention"]
    with caplog.at_level(logging.WARNING):
        assert noter("embedding d'etat absent", now=1000.0) is True
        assert noter("embedding d'etat absent", now=1010.0) is False
        assert noter("embedding d'etat absent", now=1020.0) is False
        assert noter("embedding d'etat absent", now=1000.0 + 301) is True
    msgs = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(msgs) == 2
    assert "embedding d'etat absent" in msgs[0].getMessage()
    assert "3" in msgs[1].getMessage()  # 3 lignes perdues depuis le dernier signal


def test_tail_loop_appelle_l_helper_sur_les_deux_chemins_muets():
    src = ast.unparse(_fonction("_tail_loop"))
    assert src.count("_noter_abstention(") >= 2, (
        "les deux abstentions (embedding absent, record_trace en echec) "
        "doivent passer par `_noter_abstention`")
    assert "logging.debug(f'record_trace err" not in src
