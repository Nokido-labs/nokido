"""NR — 4 `except` muets dans `app/forge_lane_admission.py` (garde de recidive 9d4e52f90).

Verrouille :
  1. `_plafond_lourdes_en_vol` journalise (avec exc_info) si `LAFORGE_MAX_HEAVY_IN_FLIGHT` est invalide
     et conserve le repli sur `MAX_LOURDES_EN_VOL` ;
  2. `_historique_agent` journalise (avec exc_info) sur `sqlite3.Error` (metriques tasks.db perdues)
     et rend `None` ;
  3. `_historique_agent` journalise (avec exc_info) sur `OSError` a la lecture d'un journal existant
     et poursuit (`continue`) vers les journaux suivants ;
  4. `_historique_agent` journalise (avec exc_info) sur exception inattendue autour de `logs_dir`
     et rend `None` ;
  5. Garde AST anti-recidive : aucun `except` muet (`pass`/`continue` nu sans `# muet-ok`) dans
     `app/forge_lane_admission.py`.
"""
from __future__ import annotations

import ast
import builtins
import logging
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_lane_admission as L  # noqa: E402


def test_plafond_lourdes_env_invalide_journalise_sans_changer_valeur(monkeypatch, caplog):
    monkeypatch.setenv("LAFORGE_MAX_HEAVY_IN_FLIGHT", "pas_un_entier")
    with caplog.at_level(logging.DEBUG, logger=L.__name__):
        res = L._plafond_lourdes_en_vol()
    assert res == max(1, int(L.MAX_LOURDES_EN_VOL))
    assert any(
        r.exc_info is not None and "LAFORGE_MAX_HEAVY_IN_FLIGHT" in r.getMessage()
        for r in caplog.records
    ), f"Attendu un log avec exc_info mentionnant LAFORGE_MAX_HEAVY_IN_FLIGHT, recu: {caplog.records}"


def test_historique_agent_sqlite_error_journalise_et_rend_none(caplog):
    conn = sqlite3.connect(":memory:")
    conn.close()  # toute requete leve sqlite3.ProgrammingError (sous-classe de sqlite3.Error)
    with caplog.at_level(logging.DEBUG, logger=L.__name__):
        res = L._historique_agent("CLAUDE", conn=conn, logs_dir=None)
    assert res is None
    assert any(
        r.exc_info is not None and "tasks.db" in r.getMessage()
        for r in caplog.records
    ), f"Attendu un log avec exc_info mentionnant tasks.db, recu: {caplog.records}"


def test_historique_agent_oserror_fichier_log_journalise_et_continue(tmp_path, monkeypatch, caplog):
    f1 = tmp_path / "task_executor_claude.log"
    f2 = tmp_path / "task_executor.log"
    f1.write_text("[metrics] agent=CLAUDE duree_s=999.0 rss_mo=999.0\n", encoding="utf-8")
    f2.write_text("[metrics] agent=CLAUDE duree_s=12.0 rss_mo=256.0\n", encoding="utf-8")

    real_open = builtins.open

    def fake_open(file, *args, **kwargs):
        try:
            if Path(file) == f1:
                raise PermissionError("acces refuse simule")
        except TypeError:
            pass
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", fake_open)

    with caplog.at_level(logging.DEBUG, logger=L.__name__):
        res = L._historique_agent("CLAUDE", conn=None, logs_dir=tmp_path)

    assert res == {"n_durees": 1, "duree_moy_s": 12.0, "n_rss": 1, "rss_moy_mo": 256.0}
    assert any(
        r.exc_info is not None and "task_executor_claude.log" in r.getMessage()
        for r in caplog.records
    ), f"Attendu un log avec exc_info mentionnant task_executor_claude.log, recu: {caplog.records}"


def test_historique_agent_exception_logs_dir_journalise_et_rend_none(caplog):
    with caplog.at_level(logging.DEBUG, logger=L.__name__):
        res = L._historique_agent("CLAUDE", conn=None, logs_dir=12345)  # type: ignore[arg-type]
    assert res is None
    assert any(
        r.exc_info is not None and "CLAUDE" in r.getMessage()
        for r in caplog.records
    ), f"Attendu un log avec exc_info mentionnant CLAUDE, recu: {caplog.records}"


def test_aucun_except_muet_dans_forge_lane_admission():
    cible = ROOT / "app" / "forge_lane_admission.py"
    src = cible.read_text(encoding="utf-8")
    lignes = src.splitlines()
    arbre = ast.parse(src, filename=str(cible))
    muets = []
    for noeud in ast.walk(arbre):
        if not isinstance(noeud, ast.ExceptHandler):
            continue
        corps = noeud.body
        if len(corps) == 1 and isinstance(corps[0], (ast.Pass, ast.Continue)):
            a_lire = {noeud.lineno, corps[0].lineno}
            if any("muet-ok" in lignes[n - 1] for n in a_lire if 0 < n <= len(lignes)):
                continue
            muets.append(noeud.lineno)
    assert muets == [], f"Handlers except muets detectes dans app/forge_lane_admission.py: {muets}"
