# -*- coding: utf-8 -*-
"""NR consigne ui_lot_owner_20261123_soir section A : une alerte owner se CLOT au retablissement.

Mesure owner 23/11 : alerte 996 `immunite:garde_intent_lexical_degrade` restee ouverte alors que l'embedder servait
de nouveau ; alerte 997 `organ_pulse:heartbeat` (COAGULATION, RAM=96 %) idem au retour du pouls sain.
`forge_critical_events` n'avait aucune API de cloture.

Revue REFUSEE de 41d1105d7, rejouee ici :
  (1) `CREATE TABLE IF NOT EXISTS` n'ajoute aucune colonne a une table EXISTANTE -> « no such column » en production.
      Les tests partent donc d'une base PRE-EXISTANTE a l'ANCIEN schema, avec de vraies lignes 996 et 997.
  (2) la resolution comparait alertes_owner.id au rowid d'alertes_etat (tables sans rapport). Ici la resolution est
      liee au SUJET ; les ids 996/997 ne coincident avec aucun rowid d'alertes_etat (1, 2).
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE.parent), str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_critical_events as ce  # noqa: E402
from nokido_agent.app import forge_intent_risk as ir  # noqa: E402
from nokido_agent.tools import forge_organ_pulse as op  # noqa: E402

SUJET_996 = "immunite:garde_intent_lexical_degrade"
SUJET_997 = "organ_pulse:heartbeat"
T996 = 1795463016.5076551   # horodatages reels des alertes 996 / 997 (hub action=alertes, 23/11)
T997 = 1795467199.9045365

ANCIEN_SCHEMA = """
CREATE TABLE forge_critical_events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, kind TEXT NOT NULL,
    severity TEXT NOT NULL, payload TEXT NOT NULL, processed_at REAL);
CREATE TABLE alertes_owner (id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL, sujet TEXT NOT NULL, gravite TEXT NOT NULL, detail TEXT NOT NULL, emetteur TEXT,
    vu_demarrage REAL, vu_tray REAL);
CREATE TABLE alertes_etat (sujet TEXT PRIMARY KEY, dernier_ts REAL NOT NULL, gravite TEXT NOT NULL);
CREATE TABLE alertes_flaps (jour TEXT NOT NULL, service TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (jour, service));
"""


@pytest.fixture()
def base_ancienne(tmp_path, monkeypatch):
    """Base a l'ANCIEN schema (sans colonne de resolution), alertes 996 et 997 ouvertes, non vues."""
    db = tmp_path / "critical_events.db"
    c = sqlite3.connect(str(db))
    c.executescript(ANCIEN_SCHEMA)
    c.execute("INSERT INTO alertes_owner (id, ts, sujet, gravite, detail, emetteur) VALUES (996, ?, ?, 'error', "
              "'Garde semantique MCP sans embedding', 'forge_intent_risk')", (T996, SUJET_996))
    c.execute("INSERT INTO alertes_owner (id, ts, sujet, gravite, detail, emetteur) VALUES (997, ?, ?, 'high', "
              "'[COAGULATION][ESCALADE] organ_pulse:heartbeat sev=high (ram: RAM=96%)', 'COAGULATION')",
              (T997, SUJET_997))
    c.execute("INSERT INTO alertes_etat (sujet, dernier_ts, gravite) VALUES (?, ?, 'error')", (SUJET_996, T996))
    c.execute("INSERT INTO alertes_etat (sujet, dernier_ts, gravite) VALUES (?, ?, 'high')", (SUJET_997, T997))
    c.commit()
    c.close()
    monkeypatch.setattr(ce, "DB_PATH", db)
    monkeypatch.setattr(ce, "_INITIALIZED", False)
    monkeypatch.setattr(op, "PULSE_LOG", tmp_path / "pulse.jsonl")
    monkeypatch.setattr(op, "ESCALADE_ETAT", tmp_path / "escalade.json")
    ir.reset_alerte_degrade()
    ir.stats_reset()
    return db


def _ouvertes(surface: str) -> set:
    return {a["id"] for a in ce.alertes_en_attente(surface, maintenant=T997 + 60)}


def _colonnes(db: Path) -> set:
    c = sqlite3.connect(str(db))
    try:
        return {r[1] for r in c.execute("PRAGMA table_info(alertes_owner)")}
    finally:
        c.close()


def _sans_statique(monkeypatch):
    """Hermetique : le modele statique local (Model2Vec) de la machine repondait et masquait le repli (KeyError
    'mode', 09/12) ; la sonde :8099 est simulee (eveille) : ni reseau reel, ni embed.wanted ecrit."""
    monkeypatch.setattr(ir, "get_static_embedder", lambda: (None, "absent", "test hermetique"))
    monkeypatch.setattr(ir, "_sonder_embedder", lambda: True)


def _embedder_sain(monkeypatch):
    _sans_statique(monkeypatch)
    vec = [1.0] + [0.0] * (ir.EMBED_DIM - 1)
    monkeypatch.setattr(ir, "_embed_local", lambda textes: [list(vec) for _ in textes])
    monkeypatch.setattr(ir, "EXAMPLE_VECS", {})


def _embedder_mort(monkeypatch):
    _sans_statique(monkeypatch)
    monkeypatch.setattr(ir, "_embed_local", lambda textes: None)


APPEL = {"tools": [{"function": {"name": "read_file", "description": "lire un fichier"}}]}


def test_base_preexistante_migree_sans_no_such_column(base_ancienne):
    """L'ancienne base se lit (tray, Claude, hub) : la colonne est AJOUTEE par ALTER TABLE, et deux fois sans erreur."""
    assert _ouvertes("tray") == {996, 997}
    assert _ouvertes("demarrage") == {996, 997}
    assert ce.alertes_recentes(limit=10)["etat"] == "OK"
    assert "resolu_ts" in _colonnes(base_ancienne)
    ce._INITIALIZED = False
    ce._init_db()   # idempotent : seconde migration = aucun « duplicate column »
    assert _ouvertes("tray") == {996, 997}


def test_hub_alertes_sur_base_ancienne_sans_init_prealable(base_ancienne):
    """`hub action=alertes` (alertes_recentes) peut etre le PREMIER lecteur du processus : il doit migrer, pas ILLISIBLE."""
    r = ce.alertes_recentes(limit=10)
    assert r["etat"] == "OK", r
    assert {a["id"] for a in r["alertes"]} == {996, 997}


def test_996_se_clot_au_premier_embedding_reussi(base_ancienne, monkeypatch):
    _embedder_mort(monkeypatch)
    assert ir.evaluate_intent(APPEL)["mode"] == ir.MODE_DEGRADE
    assert 996 in _ouvertes("tray")
    _embedder_sain(monkeypatch)
    ir.evaluate_intent(APPEL)
    assert 996 not in _ouvertes("tray"), "embedder revenu : l'alerte ne doit plus etre montree au tray"
    assert 996 not in _ouvertes("demarrage"), "ni a Claude (demarrage / inbox tick)"
    assert 997 in _ouvertes("tray"), "resolution liee au SUJET : 997 (autre sujet) reste ouverte"
    c = sqlite3.connect(str(base_ancienne))
    ts, = c.execute("SELECT resolu_ts FROM alertes_owner WHERE id = 996").fetchone()
    c.close()
    assert ts is not None, "alerte marquee resolue AVEC horodatage"
    assert 996 not in {a["id"] for a in ce.alertes_recentes(limit=10)["alertes"]}, "hub action=alertes ne la montre plus"


def test_996_se_clot_meme_apres_redemarrage_du_processus(base_ancienne, monkeypatch):
    """Alerte emise par un processus precedent (hub redemarre) : le premier embedding reussi la clot quand meme."""
    _embedder_sain(monkeypatch)
    ir.evaluate_intent(APPEL)
    assert 996 not in _ouvertes("tray")


def test_redegradation_apres_cloture_realerte_sans_silence_24h(base_ancienne, monkeypatch):
    _embedder_sain(monkeypatch)
    ir.evaluate_intent(APPEL)
    assert 996 not in _ouvertes("tray")
    _embedder_mort(monkeypatch)
    # Decision owner 26/11 : le repli lexical n'alerte qu'apres REPLI_ALERTE_APRES_S, embedder eveille.
    # Horloge figee (garde ET base d'alertes) : 1er passage = debut d'attente, 2e au-dela du delai = alerte.
    horloge = {"t": T997 + 1}
    monkeypatch.setattr(ir, "_horloge", lambda: horloge["t"])
    monkeypatch.setattr(ce.time, "time", lambda: horloge["t"])
    ir.evaluate_intent(APPEL)
    assert not [a for a in ce.alertes_en_attente("tray", maintenant=T997 + 60) if a["sujet"] == SUJET_996], \
        "repli tout juste commence : pas encore d'alerte (delai owner)"
    horloge["t"] = T997 + 2 + ir.REPLI_ALERTE_APRES_S
    ir.evaluate_intent(APPEL)
    nouvelles = [a for a in ce.alertes_en_attente("tray", maintenant=horloge["t"] + 60) if a["sujet"] == SUJET_996]
    assert len(nouvelles) == 1 and nouvelles[0]["id"] != 996, "une nouvelle panne est un nouvel etat : nouvelle alerte"


def test_997_coagulation_se_clot_au_pouls_sain(base_ancienne):
    ce.alerter_owner("organ_pulse:heartbeat:ram", "high", "persiste", "ORGAN_PULSE", maintenant=T997 + 1)
    ce.alerter_owner("organ_pulse:heartbeatX", "high", "autre sujet", "X", maintenant=T997 + 1)
    assert 997 in _ouvertes("tray")
    op._alert({"verdict": op.CLEAR, "embolies": [], "warns": [], "points": {}})
    restantes = {a["sujet"] for a in ce.alertes_en_attente("tray", maintenant=T997 + 60)}
    assert SUJET_997 not in restantes and "organ_pulse:heartbeat:ram" not in restantes
    assert "organ_pulse:heartbeatX" in restantes, "prefixe borne au separateur ':'"
    assert SUJET_996 in restantes, "le pouls ne clot que ses propres sujets"


def test_997_reste_ouverte_tant_que_l_embolie_dure(base_ancienne):
    op._alert({"verdict": op.EMBOLIE, "embolies": ["ram"], "warns": [], "points": {}})
    assert 997 in _ouvertes("tray")


def test_resoudre_alerte_api(base_ancienne):
    assert ce.resoudre_alerte("inexistant", "x") == 0
    assert ce.resoudre_alerte(SUJET_997, "pouls sain", maintenant=T997 + 5) == 1
    assert ce.resoudre_alerte(SUJET_997, "pouls sain") == 0, "deja resolue : rien a refaire"
    assert ce.purger_alertes(jours=0, maintenant=T997 + 10) >= 1, "une alerte resolue jamais vue reste purgeable"
