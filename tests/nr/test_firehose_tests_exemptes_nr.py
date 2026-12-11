"""NR -- le garde firehose n'accuse plus un CREATE TABLE de TEST (base en memoire / temporaire).

17/11 : commit 2e6e2d90b, deux NR (`CREATE TABLE rag_fts` dans une base `:memory:`) signales « croissance illimitee
(cabler une purge) » -- faux positif : une base de test ne grossit pas en production. Un detecteur qui accuse a tort
apprend a l'ignorer. La regle reste ENTIERE hors de tests/. Chemin reel : scan() sur deux fichiers temporaires.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIGNE = 'c.execute("CREATE TABLE table_neuve_sans_purge (id TEXT)")\n'


def _scan():
    spec = importlib.util.spec_from_file_location("nr_firehose", ROOT / "tools" / "forge_firehose_guard.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.scan


def test_create_table_dans_un_test_n_est_pas_signale(tmp_path):
    f = tmp_path / "tests" / "nr" / "test_x_nr.py"
    f.parent.mkdir(parents=True)
    f.write_text(LIGNE, encoding="utf-8")
    assert not [w for w in _scan()([str(f)]) if "CREATE TABLE" in w]


def test_create_table_en_production_reste_signale(tmp_path):
    f = tmp_path / "tools" / "forge_x.py"
    f.parent.mkdir(parents=True)
    f.write_text(LIGNE, encoding="utf-8")
    assert [w for w in _scan()([str(f)]) if "CREATE TABLE table_neuve_sans_purge" in w]
