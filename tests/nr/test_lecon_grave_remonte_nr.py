# -*- coding: utf-8 -*-
"""NR — la GRAVITE DECLAREE d'une lecon remonte au rang, sans ecraser la pertinence.

Source : `docs/rapports/veille_9_depots_gains_nokido_20261122.md` (gain 5, patron
`generative_agents`). Ce depot pondere sa memoire par
`[recence, importance, pertinence]` ; Nokido ne pesait que la pertinence de
retrieval. Une lecon qui a coute une panne grave etait donc classee comme une
lecon anodine, a egalite de score lexical.

CE QUE CE NR GARDE, ET RIEN DE PLUS :

  1. a pertinence EGALE, la lecon declaree grave (9) sort devant la benigne (2) ;
  2. gravite ABSENTE (NULL, 0, illisible, hors bornes) -> le rang est EXACTEMENT
     le score de retrieval : aucune regression pour les milliers d'ancrages deja
     en base, qui ne portent aucune gravite ;
  3. le boost est BORNE : une lecon grave mais HORS SUJET ne passe pas devant une
     lecon pertinente. Sans plafond, la gravite deviendrait un second classement
     qui remplacerait la pertinence — exactement le travers que la ponderation de
     generative_agents evite en gardant la pertinence preponderante.

Le stockage ne cree NI table NI colonne : la gravite vit dans le `meta` JSON du
chunk, la ou la lecon vit deja (consigne : metadonnee existante).

Hermetique : bases SQLite FACTICES (`:memory:` / tmp_path), `_DB` redirige,
aucun RAGEngine, aucune installation.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import types
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(120)

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "app") not in sys.path:
    sys.path.insert(0, str(ROOT / "app"))

SC = pytest.importorskip("forge_self_correction")


# ---------------------------------------------------------------------------
# 1. LE RANG (fonction pure) — base SQLite factice, table `lecons`
# ---------------------------------------------------------------------------


@pytest.fixture
def lecons():
    """Deux lecons de pertinence EGALE, gravite 9 vs 2."""
    con = sqlite3.connect(":memory:")
    con.execute(
        "CREATE TABLE lecons (id INTEGER PRIMARY KEY, texte TEXT, pertinence REAL, gravite INTEGER NULL)"
    )
    con.executemany(
        "INSERT INTO lecons (id, texte, pertinence, gravite) VALUES (?,?,?,?)",
        [
            (1, "purge d'un disque plein en production", 0.8, 9),
            (2, "renommage d'un fichier de travail", 0.8, 2),
        ],
    )
    con.commit()
    try:
        yield con
    finally:
        con.close()


def _ordre(con):
    """Ordre rendu par la fonction de classement, sur la table `lecons`."""
    rows = con.execute("SELECT id, pertinence, gravite FROM lecons").fetchall()
    return [ident for ident, _rang in SC.classer_lecons(rows)]


def test_a_pertinence_egale_la_lecon_grave_sort_devant(lecons):
    """LE coeur du gain : gravite 9 vs 2, pertinence identique."""
    assert _ordre(lecons) == [1, 2]


def test_gravite_absente_rend_le_comportement_d_avant(lecons):
    """Les ancrages existants n'ont pas de gravite : leur ordre ne bouge pas."""
    lecons.execute("UPDATE lecons SET gravite = NULL")
    lecons.execute("UPDATE lecons SET pertinence = 0.4 WHERE id = 2")
    lecons.commit()
    assert _ordre(lecons) == [1, 2], "l'ordre doit rester celui de la pertinence seule"


def test_le_boost_est_borne_une_grave_hors_sujet_ne_passe_pas_devant(lecons):
    """gravite 9 mais pertinence 0.2 ne doit PAS battre pertinence 0.8."""
    lecons.execute("UPDATE lecons SET pertinence = 0.2 WHERE id = 1")
    lecons.commit()
    assert _ordre(lecons) == [2, 1], (
        "le boost de gravite a renverse la pertinence : il n'est pas borne"
    )


def test_une_gravite_illisible_ou_hors_bornes_reste_neutre():
    for g in (None, 0, "x", "", [], {}):
        assert SC.gravite_facteur(g) == 1.0, g


def test_le_facteur_de_gravite_est_plafonne():
    assert SC.gravite_facteur(1) == 1.0
    assert SC.gravite_facteur(10) > 1.0
    assert SC.gravite_facteur(10) <= 1.25 + 1e-9, "le boost doit rester borne"
    assert SC.gravite_facteur(99) == SC.gravite_facteur(10), "au-dela de 10, on plafonne"
    assert SC.gravite_facteur(9) > SC.gravite_facteur(2)


# ---------------------------------------------------------------------------
# 2. L'ECRITURE — la gravite vit dans le `meta` existant du chunk
# ---------------------------------------------------------------------------


@pytest.fixture
def base(tmp_path, monkeypatch):
    """Base minimale + effets de bord neutralises (fichier de lecons, ZMQ, gate).

    Le gate memoire est neutralise : il rejette les contenus triviaux, or un test
    en est fait par construction (meme fixture que `test_ancrage_sans_redite_nr`).
    """
    faux_gate = types.ModuleType("forge_memory_gate")
    faux_gate.should_ingest = lambda *a, **k: {"ok": True}
    monkeypatch.setitem(sys.modules, "forge_memory_gate", faux_gate)
    monkeypatch.setitem(sys.modules, "nokido_agent.tools.forge_memory_gate", faux_gate)

    db = tmp_path / "embeddings.db"
    con = sqlite3.connect(str(db))
    con.execute(
        "CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, source TEXT, "
        "domain TEXT, role_hint TEXT, meta TEXT, embedding BLOB, created_at REAL)"
    )
    con.execute("CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id, text, source, domain)")
    import importlib.util as _ilu

    _sp = _ilu.spec_from_file_location(
        "forge_rag_fts_migration", ROOT / "tools" / "forge_rag_fts_migration.py"
    )
    _mig = _ilu.module_from_spec(_sp)
    _sp.loader.exec_module(_mig)
    assert _mig.migrer_base_factice(con).get("ok")
    con.commit()
    con.close()

    # LES DEUX FORMES DU MODULE, PAS UNE (meme piege que l'anti-redite, 2026-09-16).
    _formes = ["forge_self_correction", "nokido_agent.app.forge_self_correction"]
    _patchees = 0
    for _nom in _formes:
        _mod = sys.modules.get(_nom)
        if _mod is None:
            try:
                import importlib

                _mod = importlib.import_module(_nom)
            except Exception:  # noqa: BLE001 - forme absente = rien a patcher
                continue
        monkeypatch.setattr(_mod, "_DB", db, raising=False)
        monkeypatch.setattr(_mod, "_LESSONS", tmp_path / "lessons.md", raising=False)
        monkeypatch.setattr(_mod, "_zmq_nudge_brain", lambda *a, **k: None, raising=False)
        _patchees += 1
    assert _patchees, "aucune forme du module n'a pu etre redirigee : le test ecrirait en base reelle"
    return db


def _meta(db, prefixe):
    con = sqlite3.connect(str(db))
    try:
        row = con.execute(
            "SELECT id, meta FROM rag_chunks WHERE id GLOB ? LIMIT 1", (prefixe + "*",)
        ).fetchone()
    finally:
        con.close()
    assert row, "aucun chunk ancre (%s)" % prefixe
    return row[0], json.loads(row[1] or "{}")


def test_anchor_solution_stocke_la_gravite_dans_le_meta(base):
    SC.anchor_solution("panne grave mesuree", "remede", domain="ci_smoke", gravite=9)
    _id, meta = _meta(base, "lesson_sol_")
    assert meta.get("gravite") == 9


def test_anchor_error_stocke_la_gravite_dans_le_meta(base):
    SC.anchor_error("timeout mesure", "contexte", domain="ci_smoke", gravite=7)
    _id, meta = _meta(base, "lesson_err_")
    assert meta.get("gravite") == 7


def test_sans_gravite_le_meta_ne_change_pas(base):
    """Aucune clef ajoutee : le comportement d'avant, a la clef pres."""
    SC.anchor_solution("panne banale", "remede", domain="ci_smoke")
    _id, meta = _meta(base, "lesson_sol_")
    assert "gravite" not in meta
    assert set(meta) == {"ring", "trust_score", "auto_learned", "tags", "trace_id"}


def test_gravite_hors_bornes_n_est_pas_ecrite(base):
    SC.anchor_solution("panne X", "remede Y", domain="ci_smoke", gravite=42)
    _id, meta = _meta(base, "lesson_sol_")
    assert "gravite" not in meta, "une gravite hors 1-10 ne doit pas entrer en base"


def test_redite_met_a_jour_la_gravite_sans_dupliquer(base):
    premier = SC.anchor_solution("panne X", "remede Y", domain="ci_smoke")
    second = SC.anchor_solution("panne X", "remede Y", domain="ci_smoke", gravite=10)
    assert second["chunk_id"] == premier["chunk_id"]
    con = sqlite3.connect(str(base))
    try:
        n = con.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0]
    finally:
        con.close()
    assert n == 1, "la mise a jour de gravite a cree une seconde copie"
    _id, meta = _meta(base, "lesson_sol_")
    assert meta.get("gravite") == 10


def test_une_redite_sans_gravite_n_efface_pas_la_gravite_declaree(base):
    SC.anchor_solution("panne X", "remede Y", domain="ci_smoke", gravite=8)
    SC.anchor_solution("panne X", "remede Y", domain="ci_smoke")
    _id, meta = _meta(base, "lesson_sol_")
    assert meta.get("gravite") == 8, "une redite muette ne doit pas oublier la gravite"


def test_appel_positionnel_inchange(base):
    """Le nouveau parametre est AJOUTE EN QUEUE : les appelants existants ne bougent pas."""
    r = SC.anchor_solution("panne X", "remede Y", "exemple", "ci_smoke")
    assert r.get("ok") is True


# ---------------------------------------------------------------------------
# 3. LE BRANCHEMENT — le rang s'applique aux resultats de retrieval
# ---------------------------------------------------------------------------


def test_le_boost_est_branche_sur_les_resultats(base):
    """Le boost n'est pas une fonction morte : `_classer_resultats` le branche."""
    con = sqlite3.connect(str(base))
    try:
        for cid, g in (("c_grave", 9), ("c_benin", 2)):
            con.execute(
                "INSERT INTO rag_chunks (id, text, source, domain, role_hint, meta) "
                "VALUES (?,?,?,?,?,?)",
                (
                    cid,
                    "lecon " + cid,
                    "session:2026-11-22:solution",
                    "ci_smoke",
                    "rule",
                    json.dumps({"gravite": g}),
                ),
            )
        con.commit()
    finally:
        con.close()
    resultats = [
        (0.8, "lecon c_grave", "session:2026-11-22:solution", "c_grave"),
        (0.8, "lecon c_benin", "session:2026-11-22:solution", "c_benin"),
    ]
    ordre = [r[3] for r in SC._classer_resultats(resultats)]
    assert ordre == ["c_grave", "c_benin"]


def test_sans_gravite_l_ordre_des_resultats_est_intact(base):
    """Aucune gravite lisible -> la liste est rendue TELLE QUELLE."""
    resultats = [
        (0.9, "a", "session:a:solution", "c_inconnu"),
        (0.1, "b", "session:b:solution", "c_absent"),
    ]
    assert SC._classer_resultats(resultats) == resultats


def test_les_resultats_sans_identifiant_ne_cassent_pas_le_rang():
    """Les niveaux ragengine/FTS peuvent rendre 3 champs : on ne doit pas exploser."""
    resultats = [(0.5, "a", "session:a:solution"), (0.4, "b", "session:b:solution")]
    assert SC._classer_resultats(resultats) == resultats
