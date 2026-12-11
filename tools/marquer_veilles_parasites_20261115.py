"""Marque [PERIME] les 3 veilles parasites (themes = consignes brutes du banc redaction_dlp) et leurs chunks.

Primitive existante : rag_chunks.active=0 + retraction_status (reversible, jamais de DELETE).
Chunks d'une veille : domain='watch_veille' AND role_hint='veille:<theme[:30]>' (cf. forge_watch_agent).
DRY-RUN par defaut ; --appliquer pour ecrire. EXPLAIN QUERY PLAN avant toute requete.
"""
import argparse
import sqlite3
import sys

__FORGE_COLOR__ = "digestif/veille-quarantaine"

BORNE_LECTURE = 1000
JOBS = ("wj_d23a8ab1fe", "wj_413f79a0da", "wj_d28a521a08")
MOTIF = "[PERIME] veille parasite 15/11 : theme = consigne brute de banc"


def _expliquer(con, sql, args):
    plan = [r[-1] for r in con.execute("EXPLAIN QUERY PLAN " + sql, args)]
    print("  EXPLAIN:", "; ".join(plan))
    if any(p.startswith("SCAN") and "USING" not in p for p in plan):
        raise SystemExit("balayage complet refuse : " + sql)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--appliquer", action="store_true")
    a = ap.parse_args(argv)
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from nokido_agent.app.forge_watch_agent import _get_conn
    from nokido_agent.app.forge_db_path import db_path
    wcon = _get_conn()
    rcon = sqlite3.connect(str(db_path()), timeout=30)
    try:
        for j in JOBS:
            sql = "SELECT theme, status, error FROM watch_jobs WHERE id=?"
            _expliquer(wcon, sql, (j,))
            row = wcon.execute(sql, (j,)).fetchone()
            if not row:
                print(j, "introuvable")
                continue
            hint = "veille:%s" % row[0][:30]
            # Jamais de COUNT sur rag_chunks (cliquet test_soin_cible_et_cliquet_count_nr) : lecture indexee BORNEE.
            sql2 = ("SELECT rowid FROM rag_chunks WHERE domain=? AND role_hint=? AND +active=1 LIMIT %d"
                    % BORNE_LECTURE)
            args2 = ("watch_veille", hint)
            _expliquer(rcon, sql2, args2)
            n = len(rcon.execute(sql2, args2).fetchall())
            print("%s theme=%r chunks actifs=%s%d -> %s" % (j, row[0][:60], ">=" if n >= BORNE_LECTURE else "", n,
                                                          "MARQUE" if a.appliquer else "dry-run"))
            if a.appliquer:
                # watch_jobs et rag_chunks vivent dans la MEME base (open_writer() = db_path()) : deux
                # connexions = auto-verrou (15/11, job_95a1102e5928). Une seule ecriture, atomique, reprise.
                from nokido_agent.app.forge_db_path import write_retry

                def _op(c, hint=hint, j=j):
                    c.execute("BEGIN IMMEDIATE")
                    try:
                        c.execute("UPDATE rag_chunks SET active=0, retraction_status=? "
                                  "WHERE domain='watch_veille' AND role_hint=? AND +active=1", (MOTIF, hint))
                        c.execute("UPDATE watch_jobs SET error=? WHERE id=?", (MOTIF, j))
                        c.execute("COMMIT")
                    except Exception:
                        c.execute("ROLLBACK")
                        raise
                write_retry(_op)
    finally:
        rcon.close()
        wcon.close()


if __name__ == "__main__":
    main()
