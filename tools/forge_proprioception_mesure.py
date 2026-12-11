"""Mesure en lecture seule sur tasks.db des trous de la chaine des taches (lot 1 proprioception)."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from tools.forge_job_watch_cli import (
        _age_s,
        _livraison,
        _nb_reaffectations,
        _pouls_executeur,
    )
except ImportError:
    from forge_job_watch_cli import (
        _age_s,
        _livraison,
        _nb_reaffectations,
        _pouls_executeur,
    )

try:
    from app.forge_motivation import RESULTATS as _MOTIVATION_RESULTATS
    from app.forge_motivation import _cle_job, lire_resultats
except ImportError:
    from forge_motivation import RESULTATS as _MOTIVATION_RESULTATS
    from forge_motivation import _cle_job, lire_resultats


ILLISIBLE = "ILLISIBLE"


def _ouvrir_ro(db_path: Path) -> sqlite3.Connection:
    """Ouvre la base SQLite strictement en mode lecture seule (URI mode=ro)."""
    uri = f"{db_path.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _colonnes_table(conn: sqlite3.Connection, table: str = "tasks") -> set[str]:
    """Retourne l'ensemble des noms de colonnes de `table` via PRAGMA table_info."""
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {str(r[1]) for r in rows}


def _entree_courte(
    row: sqlite3.Row,
    colonnes: set[str],
    maintenant: float,
) -> dict[str, Any]:
    """Formate une entree courte (id, agent, reaffectations, statut, age_s)."""
    nb_reaff = _nb_reaffectations(row["reaffectations"]) if "reaffectations" in colonnes else None
    brut_ts = None
    for col in ("created_at", "updated_at"):
        if col in colonnes and row[col] is not None:
            brut_ts = row[col]
            break
    age = _age_s(maintenant, brut_ts) if brut_ts is not None else None
    return {
        "id": row["id"] if "id" in colonnes else None,
        "agent": row["agent"] if "agent" in colonnes else None,
        "reaffectations": nb_reaff,
        "statut": row["status"] if "status" in colonnes else None,
        "age_s": round(age, 1) if age is not None else None,
    }


_MOTIFS_GARDE = (
    ("CONTEXTE_NON_SERVI", "CONTEXTE_NON_SERVI"),
    ("artefact absent", "ARTEFACT_ABSENT"),
    ("[AUCUN EFFET]", "AUCUN_EFFET"),
    ("[RIEN PRODUIT]", "RIEN_PRODUIT"),
    ("[LIVRAISON VIDE]", "LIVRAISON_VIDE"),
    ("[RECOPIE CONSIGNE]", "RECOPIE_CONSIGNE"),
)


def _motif_garde(resultat: Any) -> str:
    """Motif de la garde qui a marque la tache `failed`, lu dans son resultat ; `AUTRE` si aucun marqueur connu."""
    texte = str(resultat or "").lower()
    for marque, motif in _MOTIFS_GARDE:
        if marque.lower() in texte:
            return motif
    return "AUTRE"


def _critere_illisible(raison: str) -> dict[str, Any]:
    """Represente un critere non mesurable (jamais 0, jamais une exception)."""
    return {"statut": ILLISIBLE, "compte": None, "raison": raison, "elements": []}


def _critere_ok(elements: list[dict[str, Any]], limite: int) -> dict[str, Any]:
    """Represente un critere mesure avec son compte et sa liste courte."""
    return {
        "statut": "OK",
        "compte": len(elements),
        "elements": elements[:limite],
    }


def mesurer_taches(
    db_path: Path | str | None = None,
    pouls_dir: Path | str | None = None,
    registre_path: Path | str | None = None,
    fenetre_jours: float = 7.0,
    limite: int = 20,
    maintenant: float | None = None,
) -> dict[str, Any]:
    """Mesure en lecture seule les 4 trous sur tasks.db.

    (a) taches reaffectees >= 1 fois
    (b) taches `done` dont la livraison n'est pas SUCCESS (`_statut_livraison`)
    (c) taches `claimed`/`running` sans pouls frais
    (d) reussites automatiques NON consignees au registre `motivation_resultats.jsonl`
    """
    now = float(maintenant if maintenant is not None else time.time())
    db = Path(db_path) if db_path is not None else _racine_donnees() / "sandbox" / "tasks.db"
    pouls = Path(pouls_dir) if pouls_dir is not None else _racine_donnees() / "sandbox"
    registre = Path(registre_path) if registre_path is not None else Path(_MOTIVATION_RESULTATS)

    base_vide = {
        "base": str(db),
        "fenetre_jours": fenetre_jours,
        "criteres": {
            "reaffectees": _critere_illisible("base_absente"),
            "done_non_success": _critere_illisible("base_absente"),
            "actives_sans_pouls": _critere_illisible("base_absente"),
            "reussites_non_consignees": _critere_illisible("base_absente"),
            "faux_echecs": _critere_illisible("base_absente"),
        },
    }

    if not db.is_file():
        return base_vide

    try:
        conn = _ouvrir_ro(db)
    except sqlite3.Error as exc:
        for k in base_vide["criteres"]:
            base_vide["criteres"][k] = _critere_illisible(f"ouverture_impossible:{exc}")
        return base_vide

    try:
        colonnes = _colonnes_table(conn, "tasks")
        if not colonnes:
            for k in base_vide["criteres"]:
                base_vide["criteres"][k] = _critere_illisible("table_tasks_absente")
            return base_vide

        rows_all = conn.execute("SELECT * FROM tasks").fetchall()
    except sqlite3.Error as exc:
        for k in base_vide["criteres"]:
            base_vide["criteres"][k] = _critere_illisible(f"lecture_impossible:{exc}")
        return base_vide
    finally:
        conn.close()

    seuil_s = fenetre_jours * 86400.0 if fenetre_jours and fenetre_jours > 0 else None
    rows: list[sqlite3.Row] = []
    for r in rows_all:
        if seuil_s is not None and "created_at" in colonnes and r["created_at"] is not None:
            age = _age_s(now, r["created_at"])
            if age is not None and age > seuil_s:
                continue
        rows.append(r)

    criteres: dict[str, Any] = {}

    # (a) reaffectees >= 1
    if "reaffectations" not in colonnes:
        criteres["reaffectees"] = _critere_illisible("colonne_absente:reaffectations")
    else:
        reaff = [
            _entree_courte(r, colonnes, now)
            for r in rows
            if (_nb_reaffectations(r["reaffectations"]) or 0) >= 1
        ]
        criteres["reaffectees"] = _critere_ok(reaff, limite)

    # (b) done dont _statut_livraison != SUCCESS
    if not {"status", "result"}.issubset(colonnes):
        manq = sorted({"status", "result"} - colonnes)
        criteres["done_non_success"] = _critere_illisible(f"colonne_absente:{','.join(manq)}")
    else:
        non_succ = [
            _entree_courte(r, colonnes, now)
            for r in rows
            if r["status"] == "done" and _livraison(r["result"], r["status"]) != "SUCCESS"
        ]
        criteres["done_non_success"] = _critere_ok(non_succ, limite)

    # (c) claimed/running sans pouls frais
    if not {"id", "status"}.issubset(colonnes):
        manq = sorted({"id", "status"} - colonnes)
        criteres["actives_sans_pouls"] = _critere_illisible(f"colonne_absente:{','.join(manq)}")
    else:
        sans_pouls = [
            _entree_courte(r, colonnes, now)
            for r in rows
            if r["status"] in ("claimed", "running")
            and _pouls_executeur(str(r["id"]), pouls) is None
        ]
        criteres["actives_sans_pouls"] = _critere_ok(sans_pouls, limite)

    # (d) reussites automatiques NON consignees au registre
    if not {"status", "result", "job_id"}.issubset(colonnes):
        manq = sorted({"status", "result", "job_id"} - colonnes)
        criteres["reussites_non_consignees"] = _critere_illisible(f"colonne_absente:{','.join(manq)}")
    elif not registre.is_file():
        criteres["reussites_non_consignees"] = _critere_illisible("registre_absent")
    else:
        lignes_reg = lire_resultats(registre)
        cles_reg: set[str] = set()
        for lg in lignes_reg:
            if not isinstance(lg, dict):
                continue
            cle = _cle_job(lg)
            if cle:
                cles_reg.add(cle)
            if lg.get("job_id"):
                cles_reg.add(str(lg["job_id"]))

        non_cons = []
        for r in rows:
            if r["status"] == "done" and _livraison(r["result"], r["status"]) == "SUCCESS":
                jid = str(r["job_id"] or "").strip()
                cle = _cle_job({"job_id": jid}) if jid else None
                if not jid or (jid not in cles_reg and (cle is None or cle not in cles_reg)):
                    non_cons.append(_entree_courte(r, colonnes, now))
        criteres["reussites_non_consignees"] = _critere_ok(non_cons, limite)

    # (e) faux echecs : `failed` par garde, puis decision INTEGREE de l'integrateur (comptes par motif de garde)
    if not {"status", "result", "job_id"}.issubset(colonnes):
        manq = sorted({"status", "result", "job_id"} - colonnes)
        criteres["faux_echecs"] = _critere_illisible(f"colonne_absente:{','.join(manq)}")
    elif not registre.is_file():
        criteres["faux_echecs"] = _critere_illisible("registre_absent")
    else:
        integrees = {
            _cle_job(lg)
            for lg in lire_resultats(registre)
            if isinstance(lg, dict) and lg.get("source") in ("integrateur", "integrateur_retro")
            and str(lg.get("verdict")).upper() == "INTEGREE" and _cle_job(lg)
        }
        faux: list[dict[str, Any]] = []
        par_motif: dict[str, int] = {}
        for r in rows:
            jid = str(r["job_id"] or "").strip()
            cle = _cle_job({"job_id": jid}) if jid else None
            if r["status"] == "failed" and cle and cle in integrees:
                motif = _motif_garde(r["result"])
                par_motif[motif] = par_motif.get(motif, 0) + 1
                faux.append({**_entree_courte(r, colonnes, now), "motif": motif})
        criteres["faux_echecs"] = {**_critere_ok(faux, limite), "par_motif": par_motif}

    return {
        "base": str(db),
        "fenetre_jours": fenetre_jours,
        "total_taches_fenetre": len(rows),
        "criteres": criteres,
    }


def formater_bilan(rapport: dict[str, Any]) -> str:
    """Formate la ligne BILAN synthetique a partir du rapport."""
    c = rapport["criteres"]

    def _val(cle: str) -> str:
        item = c[cle]
        return str(item["compte"]) if item["statut"] == "OK" else ILLISIBLE

    return (
        f"BILAN fenetre={rapport['fenetre_jours']}j "
        f"reaffectees={_val('reaffectees')} "
        f"done_non_success={_val('done_non_success')} "
        f"actives_sans_pouls={_val('actives_sans_pouls')} "
        f"reussites_non_consignees={_val('reussites_non_consignees')} "
        f"faux_echecs={_val('faux_echecs')}"
    )


def main(argv: list[str] | None = None) -> int:
    """Point d'entree CLI : affiche le JSON court puis une ligne BILAN."""
    parser = argparse.ArgumentParser(description="Mesure lecture seule sur tasks.db (proprioception lot 1)")
    parser.add_argument("--db", default=None, help="Chemin vers tasks.db (defaut: sandbox/tasks.db)")
    parser.add_argument("--pouls-dir", default=None, help="Dossier des fichiers .heartbeat")
    parser.add_argument("--registre", default=None, help="Chemin vers motivation_resultats.jsonl")
    parser.add_argument("--fenetre-jours", type=float, default=7.0, help="Fenetre en jours (defaut: 7)")
    parser.add_argument("--limite", type=int, default=20, help="Nombre max d'elements par liste")
    args = parser.parse_args(argv)

    rapport = mesurer_taches(
        db_path=args.db,
        pouls_dir=args.pouls_dir,
        registre_path=args.registre,
        fenetre_jours=args.fenetre_jours,
        limite=args.limite,
    )
    print(json.dumps(rapport, ensure_ascii=False))
    print(formater_bilan(rapport))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
