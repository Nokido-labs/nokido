"""Tests NR hermetiques pour tools/forge_proprioception_mesure.py (lot 1 proprioception)."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import pytest

from tools.forge_proprioception_mesure import (
    ILLISIBLE,
    _ouvrir_ro,
    formater_bilan,
    mesurer_taches,
)


def _creer_base(chemin: Path, avec_colonnes: bool = True) -> None:
    conn = sqlite3.connect(str(chemin))
    if avec_colonnes:
        conn.execute(
            """
            CREATE TABLE tasks (
                id TEXT PRIMARY KEY,
                agent TEXT,
                status TEXT,
                reaffectations TEXT,
                result TEXT,
                job_id TEXT,
                created_at REAL
            )
            """
        )
    else:
        conn.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, status TEXT)")
    conn.commit()
    conn.close()


def test_connexion_mode_ro_refuse_ecriture(tmp_path: Path) -> None:
    db = tmp_path / "tasks.db"
    _creer_base(db)
    conn = _ouvrir_ro(db)
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("INSERT INTO tasks (id, status) VALUES ('t1', 'pending')")
    finally:
        conn.close()


def test_base_absente_rend_illisible(tmp_path: Path) -> None:
    rapport = mesurer_taches(db_path=tmp_path / "inexistante.db")
    for cle in ("reaffectees", "done_non_success", "actives_sans_pouls", "reussites_non_consignees"):
        assert rapport["criteres"][cle]["statut"] == ILLISIBLE
        assert rapport["criteres"][cle]["compte"] is None
    assert ILLISIBLE in formater_bilan(rapport)


def test_colonne_absente_rend_critere_illisible(tmp_path: Path) -> None:
    db = tmp_path / "tasks.db"
    _creer_base(db, avec_colonnes=False)
    rapport = mesurer_taches(db_path=db, pouls_dir=tmp_path, registre_path=tmp_path / "reg.jsonl")
    assert rapport["criteres"]["reaffectees"]["statut"] == ILLISIBLE
    assert rapport["criteres"]["done_non_success"]["statut"] == ILLISIBLE
    assert rapport["criteres"]["reussites_non_consignees"]["statut"] == ILLISIBLE
    assert rapport["criteres"]["actives_sans_pouls"]["statut"] == "OK"


def test_quatre_comptages_sur_jeu_connu(tmp_path: Path) -> None:
    db = tmp_path / "tasks.db"
    _creer_base(db, avec_colonnes=True)
    now = time.time()

    conn = sqlite3.connect(str(db))
    # t1: reaffectee 1 fois, done, livraison VIDE (non SUCCESS)
    conn.execute(
        "INSERT INTO tasks VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            "t1",
            "CODEX",
            "done",
            json.dumps([{"de": "CLAUDE", "vers": "CODEX"}]),
            "[LIVRAISON VIDE]",
            "job_11111111",
            now - 100,
        ),
    )
    # t2: done, SUCCESS, consignee au registre
    conn.execute(
        "INSERT INTO tasks VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("t2", "CLAUDE", "done", "[]", "ok fichier cree", "job_22222222", now - 200),
    )
    # t3: done, SUCCESS, NON consignee au registre
    conn.execute(
        "INSERT INTO tasks VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("t3", "GEMINI", "done", "[]", "ok patch applique", "job_33333333", now - 300),
    )
    # t4: claimed sans pouls frais
    conn.execute(
        "INSERT INTO tasks VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("t4", "CODEX", "claimed", "[]", None, "job_44444444", now - 50),
    )
    # t5: running avec pouls frais
    conn.execute(
        "INSERT INTO tasks VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("t5", "CLAUDE", "running", "[]", None, "job_55555555", now - 20),
    )
    conn.commit()
    conn.close()

    (tmp_path / "task_executor_1.heartbeat").write_text(
        json.dumps({"tache": "t5", "travail_en_cours": True, "travail_depuis_s": 5}),
        encoding="utf-8",
    )
    reg = tmp_path / "motivation_resultats.jsonl"
    reg.write_text(json.dumps({"job_id": "job_22222222", "verdict": "INTEGREE"}) + "\n", encoding="utf-8")

    rapport = mesurer_taches(db_path=db, pouls_dir=tmp_path, registre_path=reg, maintenant=now)
    c = rapport["criteres"]

    assert c["reaffectees"]["compte"] == 1
    assert c["reaffectees"]["elements"][0]["id"] == "t1"

    assert c["done_non_success"]["compte"] == 1
    assert c["done_non_success"]["elements"][0]["id"] == "t1"

    assert c["actives_sans_pouls"]["compte"] == 1
    assert c["actives_sans_pouls"]["elements"][0]["id"] == "t4"

    assert c["reussites_non_consignees"]["compte"] == 1
    assert c["reussites_non_consignees"]["elements"][0]["id"] == "t3"
