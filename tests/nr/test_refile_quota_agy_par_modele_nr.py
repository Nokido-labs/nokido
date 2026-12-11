# -*- coding: utf-8 -*-
"""NR 28/11 -- Le refile ne voit pas un quota AGY epuise PAR MODELE (bb:active_bugs/bug_refile_vers_surface_quota_epuise_20261128).

Faits mesures : job_0dc3d090 (27/11) et job_1fa16816 (28/11, MAMMOUTH_HEADLESS -> ANTIGRAVITY, boucle pending/running
« quota AGY atteint pour gemini-3.8-flash-medium », RIEN_PRODUIT).
`_noter_indisponibilite` inscrit `AGY:<MODELE>` au registre partage ; `surface_est_indisponible("ANTIGRAVITY")` ne
teste que (`ANTIGRAVITY`, `AGY:ANTIGRAVITY`), jamais `AGY:<MODELE>`.

Contrat :
- `_candidat_eligible` recoit la description (ou la taille) de la tache ;
- pour ANTIGRAVITY/AGY (PAS ANTIGRAVITY_GCP : slot Vertex, credits distincts), resout le modele par
  `forge_palier_effort.resoudre("agy", taille)` (sans lire `LAFORGE_AGY_MODEL` du processus courant) et refuse la cible
  si `surface_est_indisponible("AGY:" + modele)` ;
- modele irresoluble (table KO, ModeleHorsQuota, modele vide) = cible NON prouvee saine -> non eligible, journalise.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_palier_effort as pe  # noqa: E402
import forge_task_executor as E  # noqa: E402

pytestmark = pytest.mark.timeout(60)

NOW = time.mktime((2026, 11, 28, 2, 15, 0, 0, 0, -1))


def _iso(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t))


def _ecrire_pouls(agent: str, ts: float, *, reclamation: str = "ok") -> None:
    p = E._hb_file(agent)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps({"ts": _iso(ts), "boucle_ts": _iso(ts), "pid": 12345, "reclamation": reclamation}),
        encoding="utf-8",
    )


def _ecrire_registre(fichier: Path, entrees: dict) -> None:
    fichier.write_text(json.dumps(entrees, ensure_ascii=False), encoding="utf-8")


def _entree_epuisee(motif: str = "Individual quota reached. Resets in 2h.") -> dict:
    return {"marque": NOW - 60, "motif": motif, "jusqu_a": NOW + 7200, "echeance_lue": True}


def _inserer_tache(db: Path, tid: str, agent: str, desc: str, *, depuis: float = NOW - 20 * 60) -> None:
    c = sqlite3.connect(db)
    c.execute(
        "INSERT INTO tasks (id, agent, status, description, result, created_at, updated_at) "
        "VALUES (?, ?, 'pending', ?, '', ?, ?)",
        (tid, agent, desc, _iso(depuis), _iso(depuis)),
    )
    c.commit()
    c.close()


def _lire_tache(db: Path, tid: str) -> dict:
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    row = dict(c.execute("SELECT id, agent, status, reaffectations FROM tasks WHERE id=?", (tid,)).fetchone())
    c.close()
    return row


@pytest.fixture
def banc(tmp_path, monkeypatch):
    db = tmp_path / "tasks.db"
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir(parents=True, exist_ok=True)
    f_indispo = sandbox / "surfaces_indisponibles.json"
    f_indispo.write_text("{}", encoding="utf-8")

    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, description TEXT, result TEXT, "
        "updated_at TEXT, created_at TEXT, lease_until TEXT, attempt INTEGER DEFAULT 0, "
        "checkpoint TEXT DEFAULT '{}', progress_at TEXT, garde INTEGER DEFAULT 0, job_id TEXT, "
        "exec_pid INTEGER, exec_cree REAL, cause_echec TEXT, depend_de TEXT, reaffectations TEXT, classe TEXT)"
    )
    conn.commit()
    conn.close()

    def db_conn():
        c = sqlite3.connect(db, timeout=5)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(E, "TASKS_DB", db)
    monkeypatch.setattr(E, "_db", db_conn)
    monkeypatch.setattr(E, "SANDBOX", sandbox)
    monkeypatch.setattr(E, "_RACINE_DEPOT", tmp_path)
    monkeypatch.setattr(E, "_FICHIER_INDISPO", f_indispo)
    monkeypatch.setattr(E, "_SURFACES_INDISPONIBLES", {})
    monkeypatch.setattr(E.time, "time", lambda: NOW)
    monkeypatch.delenv("LAFORGE_AGY_MODEL", raising=False)
    monkeypatch.delenv("LAFORGE_AGY_SLOT", raising=False)

    monkeypatch.setattr(E, "_alerter_owner", lambda *a, **k: "emise", raising=False)
    monkeypatch.setattr(E, "_repli_gratuit_seul", lambda: False)
    monkeypatch.setattr(E, "surface_capable", lambda a, exig: True)
    monkeypatch.setattr(E, "autoriser_essai_half_open", lambda a, *k: (True, "ok"))
    monkeypatch.setattr(E, "_executeur_suspendu", lambda a: None)
    monkeypatch.setattr(E, "_opencode_hors_quota", lambda a: False)
    monkeypatch.setattr(E, "statut_coupe_circuit", lambda a, **k: ("CLOSED", ""))
    monkeypatch.setattr(E, "_modele_hors_quota", lambda *a, **k: None)

    # MAMMOUTH_HEADLESS endormi (pouls de boucle perime) ; ANTIGRAVITY et ANTIGRAVITY_GCP battent frais
    _ecrire_pouls("MAMMOUTH_HEADLESS", NOW - 1200)
    _ecrire_pouls("ANTIGRAVITY", NOW - 10)
    _ecrire_pouls("ANTIGRAVITY_GCP", NOW - 10)
    _ecrire_pouls("AGY", NOW - 10)

    return {"db": db, "sandbox": sandbox, "indispo": f_indispo}


def test_refile_ne_choisit_pas_antigravity_si_modele_epuise_et_laisse_antigravity_gcp_eligible(banc, monkeypatch):
    """Scenario reproduit 2x (job_0dc3d090 / job_1fa16816) : AGY:GEMINI-3.8-FLASH-MEDIUM epuise au registre,
    tache M pending chez MAMMOUTH_HEADLESS -> le refile ecarte ANTIGRAVITY et choisit ANTIGRAVITY_GCP."""
    _ecrire_registre(banc["indispo"], {
        "AGY:GEMINI-3.8-FLASH-MEDIUM": _entree_epuisee("quota AGY atteint pour gemini-3.8-flash-medium"),
    })
    monkeypatch.setattr(
        pe, "resoudre",
        lambda surface, taille="M", **kw: {"surface": surface, "taille": taille, "modele": "gemini-3.8-flash-medium",
                                           "effort": "medium"},
    )
    monkeypatch.setattr(E, "_ordre_repli_pour", lambda *a, **k: ("ANTIGRAVITY", "ANTIGRAVITY_GCP"))

    _inserer_tache(banc["db"], "job_1fa16816", "MAMMOUTH_HEADLESS", "taille: M\nconsigne test refile")
    out = E.refiler_non_reclamees(maintenant=NOW)

    assert len(out["refilees"]) == 1
    assert out["refilees"][0]["vers"] == "ANTIGRAVITY_GCP"
    row = _lire_tache(banc["db"], "job_1fa16816")
    assert row["agent"] == "ANTIGRAVITY_GCP"
    assert row["status"] == "pending"


def test_refile_laisse_pending_si_seul_antigravity_et_modele_epuise(banc, monkeypatch):
    """Si ANTIGRAVITY est seul candidat et son modele est epuise, la tache reste pending chez MAMMOUTH_HEADLESS."""
    _ecrire_registre(banc["indispo"], {
        "AGY:GEMINI-3.8-FLASH-MEDIUM": _entree_epuisee("quota AGY atteint pour gemini-3.8-flash-medium"),
    })
    monkeypatch.setattr(
        pe, "resoudre",
        lambda surface, taille="M", **kw: {"surface": surface, "taille": taille, "modele": "gemini-3.8-flash-medium",
                                           "effort": "medium"},
    )
    monkeypatch.setattr(E, "_ordre_repli_pour", lambda *a, **k: ("ANTIGRAVITY",))

    _inserer_tache(banc["db"], "job_0dc3d090", "MAMMOUTH_HEADLESS", "taille: M\nconsigne test refile")
    out = E.refiler_non_reclamees(maintenant=NOW)

    assert out["refilees"] == []
    assert out["laissees"] == ["job_0dc3d090"]
    row = _lire_tache(banc["db"], "job_0dc3d090")
    assert row["agent"] == "MAMMOUTH_HEADLESS"


def test_candidat_eligible_antigravity_agy_vs_antigravity_gcp(banc, monkeypatch):
    """ANTIGRAVITY et AGY sont refuses si AGY:<modele> est epuise ; ANTIGRAVITY_GCP (Vertex) reste eligible."""
    _ecrire_registre(banc["indispo"], {
        "AGY:GEMINI-3.8-FLASH-MEDIUM": _entree_epuisee(),
    })
    monkeypatch.setattr(
        pe, "resoudre",
        lambda surface, taille="M", **kw: {"surface": surface, "taille": taille, "modele": "gemini-3.8-flash-medium",
                                           "effort": "medium"},
    )

    assert E._candidat_eligible("ANTIGRAVITY", "taille: M\ntravail") is False
    assert E._candidat_eligible("AGY", "taille: M\ntravail") is False
    assert E._candidat_eligible("ANTIGRAVITY_GCP", "taille: M\ntravail") is True

    # Modele sain -> ANTIGRAVITY redevient eligible
    _ecrire_registre(banc["indispo"], {})
    assert E._candidat_eligible("ANTIGRAVITY", "taille: M\ntravail") is True


def test_table_reelle_tous_modeles_M_epuises_refuse_mais_repli_sain_accepte(banc, monkeypatch):
    """Avec la table reelle `forge_palier_effort.resoudre` : si tous les modeles M (table + replis) sont epuises,
    ANTIGRAVITY est ecarte ; si un repli reste sain, ANTIGRAVITY reste eligible."""
    tous_M = [pe.TABLE["agy"]["M"][0]] + [m for m, _e in pe.REPLIS.get("agy", {}).get("M", ())]
    _ecrire_registre(banc["indispo"], {f"AGY:{m.upper()}": _entree_epuisee() for m in tous_M if m})
    monkeypatch.setattr(E, "_ordre_repli_pour", lambda *a, **k: ("ANTIGRAVITY", "ANTIGRAVITY_GCP"))

    _inserer_tache(banc["db"], "job_table_reelle", "MAMMOUTH_HEADLESS", "taille: M\ntous modeles epuises")
    out = E.refiler_non_reclamees(maintenant=NOW)
    assert out["refilees"] == [{
        "id": "job_table_reelle", "de": "MAMMOUTH_HEADLESS", "vers": "ANTIGRAVITY_GCP",
        "motif": out["refilees"][0]["motif"],
    }]
    assert E._candidat_eligible("ANTIGRAVITY", "taille: M") is False
    assert E._candidat_eligible("ANTIGRAVITY_GCP", "taille: M") is True

    # Seul le modele principal epuise, repli encore sain -> ANTIGRAVITY reste eligible (jamais tout AGY)
    principal = pe.TABLE["agy"]["M"][0]
    _ecrire_registre(banc["indispo"], {f"AGY:{principal.upper()}": _entree_epuisee()})
    assert E._candidat_eligible("ANTIGRAVITY", "taille: M") is True


def test_modele_irresoluble_non_eligible_et_journalise(banc, monkeypatch, caplog):
    """Modele irresoluble (exception ou None) = cible NON prouvee saine -> non eligible + warning journalise."""
    def _boom(*a, **k):
        raise RuntimeError("table palier illisible")

    monkeypatch.setattr(pe, "resoudre", _boom)
    with caplog.at_level(logging.WARNING):
        assert E._candidat_eligible("ANTIGRAVITY", "taille: M") is False
    assert any("ANTIGRAVITY" in r.message and ("irresoluble" in r.message.lower() or "illisible" in r.message.lower()
                                               or "modele" in r.message.lower())
               for r in caplog.records)
    # ANTIGRAVITY_GCP reste eligible meme si la table agy leve
    assert E._candidat_eligible("ANTIGRAVITY_GCP", "taille: M") is True

    caplog.clear()
    monkeypatch.setattr(pe, "resoudre", lambda *a, **k: {"modele": None})
    with caplog.at_level(logging.WARNING):
        assert E._candidat_eligible("ANTIGRAVITY", "taille: M") is False
    assert any("ANTIGRAVITY" in r.message for r in caplog.records)


def test_taille_L_transmise_et_env_courant_ignore(banc, monkeypatch):
    """La taille L de la description est passee a `resoudre('agy', 'L')` et `LAFORGE_AGY_MODEL` courant est ignore."""
    appels = []

    def _faux_resoudre(surface, taille="M", **kw):
        appels.append((surface, taille))
        return {"surface": surface, "taille": taille, "modele": "gemini-4-hydrogen-high", "effort": "high"}

    monkeypatch.setattr(pe, "resoudre", _faux_resoudre)
    monkeypatch.setenv("LAFORGE_AGY_MODEL", "gemini-4-argon-high")
    _ecrire_registre(banc["indispo"], {
        "AGY:GEMINI-4-HYDROGEN-HIGH": _entree_epuisee(),
    })

    assert E._candidat_eligible("ANTIGRAVITY", "taille: L\ngros lot") is False
    assert appels == [("agy", "L")]
