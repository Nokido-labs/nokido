"""forge_maintenance_arret.py — maintenance de %NOKIDO_DATA%\embeddings.db QUAND LA STACK EST ARRETEE (owner 2026-11-17).

Owner 17/11 : VACUUM « a prevoir par script a l'arret ». Mesure du jour : 56,45 Go, freelist 280 pages (~0) ;
desactiver ~470 k fragments n'a libere AUCUNE page (lignes gardees, rien n'est supprime en base). Le gain d'un VACUUM
est donc la fragmentation seule, inconnu avant de le faire. Lecon jvns.ca 17/07/2026 : maintenance planifiee service
coupe plutot que de gros nettoyages sous les ecrivains ; ANALYZE compte (ici `PRAGMA optimize` echantillonne, jamais
un ANALYZE complet sur la base vivante) ; une sauvegarde VACUUM INTO se VERIFIE.

POURQUOI UN MODULE NEUF : forge_backup_hotswap sauvegarde vers un disque amovible (pas de compaction ni bascule) ;
aucune tache « a l'arret » n'existait (introspect 17/11). Declenche par tools/nokido_stop.ps1 SEULEMENT si le drapeau
sandbox/maintenance/vacuum_v.wanted existe (un seul tir, consomme en cas de succes).

Garanties : rien n'est supprime — l'ancienne base est DEPLACEE sur E: et gardee ; une copie ratee remet l'ancienne en
place ; une poignee encore ouverte sur V: fait echouer le deplacement Windows = abandon propre (ILLISIBLE, pas « fait »).

Usage : --executer [--basculer] [--seuil 0.05] | --armer | --mesurer
"""
from __future__ import annotations

__FORGE_COLOR__ = "memoire/maintenance-arret"

import json
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = Path(os.environ.get("NOKIDO_RAG_DB") or "%NOKIDO_DATA%\embeddings.db")
TRAVAIL = Path(os.environ.get("NOKIDO_MAINT_DIR") or "E:/nokido_maintenance")
def _racine_donnees():
    """DONNEES par forge_db_path.racine_donnees() (cliquet racine_donnees) ; repli : racine du code, comme avant."""
    try:
        from nokido_agent.app.forge_db_path import racine_donnees
    except ImportError:
        try:
            from forge_db_path import racine_donnees
        except ImportError:
            return ROOT
    return racine_donnees()


DONNEES = _racine_donnees()
DRAPEAU = DONNEES / "sandbox" / "maintenance" / "vacuum_v.wanted"
RAPPORTS = DONNEES / "sandbox" / "maintenance"


def decider_bascule(octets_avant: int, octets_apres: int, seuil: float) -> tuple[bool, float]:
    """Bascule seulement si la copie est plus petite d'au moins `seuil` (fraction). Pure (NR)."""
    if octets_avant <= 0 or octets_apres <= 0:
        return False, 0.0
    gain = (octets_avant - octets_apres) / octets_avant
    return gain >= seuil, round(gain, 4)


def tables_fts5(con: sqlite3.Connection) -> list[str]:
    """Tables virtuelles FTS5 (pas leurs tables d'ombre). Pure sur la connexion (NR)."""
    return [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND lower(sql) LIKE '%using fts5%'")]


def _mesure(p: Path) -> dict:
    c = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        r = {k: c.execute(f"PRAGMA {k}").fetchone()[0] for k in ("page_size", "page_count", "freelist_count")}
    finally:
        c.close()
    r["octets"] = r["page_size"] * r["page_count"]
    return r


def _optimiser(con: sqlite3.Connection) -> list[str]:
    faits = []
    for t in tables_fts5(con):
        con.execute(f'INSERT INTO "{t}"("{t}") VALUES(\'optimize\')')
        faits.append(f"fts5_optimize:{t}")
    # Doc SQLite (pragma.html#pragma_optimize, ingeree) : optimize pose SEUL une limite d'analyse temporaire
    # qui le garde rapide « meme sur d'enormes bases » ; ne pas en imposer une.
    con.execute("PRAGMA optimize")
    con.commit()
    faits.append("pragma_optimize")
    return faits


def executer(basculer: bool, seuil: float) -> dict:
    t0 = time.time()
    r: dict = {"base": str(BASE), "debut": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if not BASE.exists() or not Path(TRAVAIL.anchor).exists():
        return {**r, "ok": False, "etat": "ILLISIBLE", "raison": "base ou volume de travail absent"}
    r["avant"] = _mesure(BASE)
    libre = shutil.disk_usage(TRAVAIL.anchor).free
    if libre < r["avant"]["octets"] * 2.2:  # copie compacte + ancienne base deplacee
        return {**r, "ok": False, "etat": "REFUSE", "raison": f"E: libre {libre} < 2,2 x base"}
    TRAVAIL.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    copie = TRAVAIL / f"embeddings_compact_{stamp}.db"
    con = sqlite3.connect(str(BASE), timeout=30)
    try:
        r["checkpoint"] = con.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        con.execute(f"VACUUM INTO '{copie.as_posix()}'")
    finally:
        con.close()
    cc = sqlite3.connect(str(copie))
    try:
        r["quick_check_copie"] = cc.execute("PRAGMA quick_check").fetchone()[0]
        r["optimise_copie"] = _optimiser(cc) if r["quick_check_copie"] == "ok" else []
    finally:
        cc.close()
    r["apres"] = _mesure(copie)
    go, r["gain"] = decider_bascule(r["avant"]["octets"], r["apres"]["octets"], seuil)
    if not (basculer and go and r["quick_check_copie"] == "ok"):
        lc = sqlite3.connect(str(BASE), timeout=30)
        try:
            r["optimise_base"] = _optimiser(lc)
        finally:
            lc.close()
        return {**r, "ok": True, "etat": "SANS_BASCULE", "copie_gardee": str(copie), "duree_s": round(time.time() - t0)}
    ancienne = TRAVAIL / f"embeddings_avant_vacuum_{stamp}.db"
    try:
        shutil.move(str(BASE), str(ancienne))  # echoue si une poignee tient encore la base
    except OSError as e:
        return {**r, "ok": False, "etat": "ILLISIBLE", "raison": f"base tenue, deplacement refuse : {e}"}
    for suf in ("-wal", "-shm"):
        s = Path(str(BASE) + suf)
        if s.exists():
            shutil.move(str(s), str(ancienne) + suf)
    tmp = BASE.with_name(BASE.name + ".bascule")
    try:
        shutil.copy2(copie, tmp)
        if _mesure(tmp)["page_count"] != r["apres"]["page_count"]:
            raise OSError("copie sur V: incoherente (page_count)")
        os.replace(tmp, BASE)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        shutil.move(str(ancienne), str(BASE))
        return {**r, "ok": False, "etat": "RETOUR_ARRIERE", "raison": str(e)}
    return {**r, "ok": True, "etat": "BASCULE", "ancienne_gardee": str(ancienne), "duree_s": round(time.time() - t0)}


def main(argv: list[str]) -> int:
    if "--armer" in argv:
        DRAPEAU.parent.mkdir(parents=True, exist_ok=True)
        DRAPEAU.write_text(json.dumps({"arme": time.strftime("%Y-%m-%dT%H:%M:%S"), "basculer": "--basculer" in argv}))
        print(json.dumps({"ok": True, "drapeau": str(DRAPEAU)}))
        return 0
    if "--mesurer" in argv:
        print(json.dumps({"ok": True, "base": _mesure(BASE)}))
        return 0
    if "--executer" not in argv:
        print(__doc__)
        return 2
    seuil = float(argv[argv.index("--seuil") + 1]) if "--seuil" in argv else 0.05
    try:
        res = executer("--basculer" in argv, seuil)
    except sqlite3.Error as e:
        res = {"ok": False, "etat": "ECHEC_SQLITE", "raison": str(e)}
    RAPPORTS.mkdir(parents=True, exist_ok=True)
    (RAPPORTS / f"vacuum_{time.strftime('%Y%m%d_%H%M%S')}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    if res.get("ok") and DRAPEAU.exists():
        DRAPEAU.rename(DRAPEAU.with_suffix(".fait"))
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
