"""NR 06/12 (owner « corriger durablement l'ingestion de veille, trop de veilles ratees »).

Le digest chargeait au plus 120 fragments (sources du job : LIMIT 120 ; veille adoptee : 40 sources x 3 fragments),
puis le tri deterministe (choisir_matiere_veille) travaillait sur ce seul echantillon et l'en-tete disait « 0 NON
retenus » : coupe MUETTE. Mesure : Obsidian adopte, 68 fragments lus sur 3 522 ; canari torpeur 120 lus sur 142.
Correctif : la lecture prend TOUTE la matiere indexee (par source, index, jamais de SCAN) jusqu'a une borne
haute EXPLICITE, et rend son bilan {disponibles, lus, borne} ; l'en-tete du brouillon le DIT.
"""
from __future__ import annotations

import sqlite3

from nokido_agent.app import forge_watch_agent as W


def _base(n_sources: int, par_source: int, prefixe: str = "github:org/depot/", domain: str = "ingest"):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, domain TEXT, active INTEGER)")
    c.execute("CREATE INDEX idx_rag_source ON rag_chunks(source)")
    for s in range(n_sources):
        nom = "%s%s/page_%03d.md" % (prefixe, "liens" if s % 10 == 0 else "divers", s)
        for k in range(par_source):
            c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,1)",
                      ("c%03d_%d" % (s, k), nom, "texte %d %d de la page" % (s, k), domain))
    return c


def test_adoption_lit_toute_la_matiere_et_le_dit():
    c = _base(300, 4)
    bilan: dict = {}
    rows = W._lire_prefixes_adoptes(c, {"prefixes": ["github:org/depot/"], "termes": []}, bilan=bilan)
    assert len(rows) == 1200, len(rows)
    assert bilan["disponibles"] == 1200 and bilan["lus"] == 1200, bilan


def test_adoption_bornee_dit_ce_qu_elle_ecarte_et_sert_les_termes_d_abord():
    c = _base(300, 4)
    bilan: dict = {}
    rows = W._lire_prefixes_adoptes(c, {"prefixes": ["github:org/depot/"], "termes": ["liens"]}, total=50,
                                    bilan=bilan)
    assert len(rows) == 50 and bilan == dict(bilan, disponibles=1200, lus=50, borne=50), bilan
    assert sum(1 for r in rows if "/liens/" in r[1]) >= 30, "les sources a terme (30 x 4) passent d'abord"
    assert "1150 NON lus" in W._ligne_lecture_digest(bilan), W._ligne_lecture_digest(bilan)


def test_sources_du_job_au_dela_de_120():
    c = _base(1, 142, prefixe="https://exemple.org/", domain="watch_veille")
    src = c.execute("SELECT source FROM rag_chunks LIMIT 1").fetchone()[0]
    bilan: dict = {}
    rows = W._lire_sources_du_job(c, [src], bilan=bilan)
    assert len(rows) == 142 and bilan["disponibles"] == 142 and bilan["lus"] == 142, (len(rows), bilan)
    assert "NON lus" not in W._ligne_lecture_digest(bilan)
