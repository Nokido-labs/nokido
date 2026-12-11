# -*- coding: utf-8 -*-
"""NR -- 24/11 bases.wal_max_mo couvre la base RAG de V: (os.stat seul, jamais d'ouverture de base).

Le lot C2 (eb6ef2d1c) ne regardait que sandbox/, RAG/ et logs/ : le WAL de %NOKIDO_DATA%\embeddings.db, le plus gros et le
plus risque, echappait a la mesure. Contrat :
(a) la liste des dossiers est `_DOSSIERS_WAL` et contient la racine de V: ;
(b) le plus gros *.db-wal de ces dossiers est rendu en Mo (stat seul) ;
(c) le module ne porte plus l'`assert` d'import du lot D (ignore sous -O, crash si subprocess importe un jour).
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _module():
    spec = importlib.util.spec_from_file_location("vitals_wal_nr", ROOT / "app" / "forge_vitals_channels.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_dossiers_wal_couvrent_v():
    m = _module()
    assert any(str(d).replace("\\", "/").rstrip("/").upper() == "V:" for d in m._DOSSIERS_WAL)


def test_plus_gros_wal_en_mo(tmp_path, monkeypatch):
    m = _module()
    (tmp_path / "a.db-wal").write_bytes(b"x" * (2 * 2 ** 20))
    (tmp_path / "b.db-wal").write_bytes(b"x" * (2 ** 20))
    (tmp_path / "c.db").write_bytes(b"x" * (5 * 2 ** 20))
    monkeypatch.setattr(m, "_DOSSIERS_WAL", (tmp_path,))
    vals, _note = m.grp_stockage({})
    assert vals.get("bwal") == 2.0


def test_pas_d_assert_d_import():
    source = (ROOT / "app" / "forge_vitals_channels.py").read_text(encoding="utf-8")
    assert 'assert not ("subprocess" in globals())' not in source
