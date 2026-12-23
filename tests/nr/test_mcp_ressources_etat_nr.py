"""NR 08/12 (decision owner : abonnements MCP sur l'etat) : taches, jobs, abonnements fournisseurs, corps.
Un client est NOTIFIE d'un changement au lieu de sonder. Bases et fichiers factices sous tmp_path ; aucun hub reel,
aucune lecture de V:.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
import time
from types import SimpleNamespace

import pytest

from nokido_agent.app import forge_mcp_ressources as res

URIS = ("nokido://taches", "nokido://jobs", "nokido://abonnements", "nokido://corps")


def _base_taches(tmp_path, lignes):
    p = tmp_path / "tasks.db"
    c = sqlite3.connect(str(p))
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, description TEXT, agent TEXT, status TEXT, result TEXT, "
              "created_at TEXT, updated_at TEXT, job_id TEXT, depend_de TEXT)")
    c.executemany("INSERT INTO tasks (id, agent, status, updated_at, depend_de) VALUES (?,?,?,?,?)", lignes)
    c.commit()
    c.close()
    return p


def _sql(p, requete):
    c = sqlite3.connect(str(p))
    c.execute(requete)
    c.commit()
    c.close()


def _taches(tmp_path):
    return _base_taches(tmp_path, [("t1", "A", "running", "2026-12-08T01:00:00", '["t2"]'),
                                   ("t2", "B", "done", "2026-12-08T00:00:00", None)])


def _hormone(niveau, source="emetteur", expired=False):
    return SimpleNamespace(level=niveau, source=source, reason="raison", expired=expired)


def _diag(tmp_path, score=90):
    p = tmp_path / "health_diagnostic.json"
    p.write_text(json.dumps({"ts": "x", "score": score, "confiance": 0.9}), encoding="utf-8")
    return p


def _corps(tmp_path, niveau, **kw):
    return res.projeter_corps(lecteur=lambda h: _hormone(niveau, **kw) if h == "H" else None,
                              hormones=["H", "ABSENTE"], diag=_diag(tmp_path))


# (a)
def test_les_quatre_uris_ring_1_seulement():
    visibles = {r["uri"] for r in res.lister(ring=1)["resources"]}
    assert set(URIS) <= visibles
    assert res.lister(ring=2)["resources"] == []
    for u in URIS:
        assert res.lire(u, ring=2) is None
        assert res.filtre_honore({"resourceSubscriptions": [u]}, ring=2) == {}


@pytest.mark.parametrize("uri,nom", [("nokido://taches", "taches"), ("nokido://jobs", "jobs"),
                                     ("nokido://abonnements", "abonnements"), ("nokido://corps", "corps")])
def test_lire_et_version_aiguillent_vers_la_bonne_projection(monkeypatch, uri, nom):
    monkeypatch.setitem(res.PROJECTIONS, uri, (lambda: {"etat": "FRAIS", "marqueur": nom}, lambda p: "v-" + nom))
    texte = json.loads(res.lire(uri, ring=1)["contents"][0]["text"])
    assert texte["marqueur"] == nom and texte["version"] == "v-" + nom
    assert res.version_de(uri) == "v-" + nom


# (b)
def test_taches_absent_et_illisible(tmp_path):
    p = res.projeter_taches(tmp_path / "rien.db")
    assert p["etat"] == "ABSENT" and "taches" not in p
    assert not (tmp_path / "rien.db").exists()
    (tmp_path / "x.db").write_bytes(b"pas une base" * 100)
    p = res.projeter_taches(tmp_path / "x.db")
    assert p["etat"] == "ILLISIBLE" and "taches" not in p


def test_jobs_absent_et_illisible(tmp_path):
    p = res.projeter_jobs(tmp_path / "rien")
    assert p["etat"] == "ABSENT" and "jobs" not in p
    d = tmp_path / "jobs"
    d.mkdir()
    (d / "job_x.json").write_text("{tronque", encoding="utf-8")
    p = res.projeter_jobs(d)
    assert p["etat"] == "ILLISIBLE" and p["illisibles"] == 1 and "jobs" not in p


def test_abonnements_absent_et_illisible(tmp_path, monkeypatch):
    from nokido_agent.app import forge_quota_tracker as qt

    monkeypatch.setattr(qt, "CAPACITE_DIR", tmp_path / "cap")
    reg = tmp_path / "surfaces.json"
    args = dict(registre=reg, agy=dict, exclusions={})
    p = res.projeter_abonnements(**args)
    assert p["etat"] == "ABSENT" and "surfaces" not in p
    reg.write_text("{tronque", encoding="utf-8")
    assert res.projeter_abonnements(**args)["etat"] == "ILLISIBLE"


def test_corps_illisible_et_absent(tmp_path, monkeypatch):
    def casse(h):
        raise sqlite3.OperationalError("verrou")

    p = res.projeter_corps(lecteur=casse, hormones=["H"], diag=tmp_path / "rien.json")
    assert p["etat"] == "ILLISIBLE" and "hormones" not in p and p["diagnostic"] == "ABSENT"
    from nokido_agent.app import forge_endocrine

    monkeypatch.setattr(forge_endocrine, "DB", tmp_path / "rien.db")
    p = res.projeter_corps(diag=tmp_path / "rien.json")
    assert p["etat"] == "ABSENT" and "hormones" not in p
    assert not (tmp_path / "rien.db").exists()


# (c)
def test_taches_contenu_et_version(tmp_path):
    db = _taches(tmp_path)
    p = res.projeter_taches(db)
    # 17/12 : 6e389ead8 (SB-3) ajoute l'etat statebus a chaque tache ; NR non realigne depuis
    assert [{k: v for k, v in t.items() if k != "statebus"} for t in p["taches"]] == [
        {"job_id": "t1", "agent": "A", "status": "running", "depend_de": '["t2"]'}]
    assert p["taches"][0]["statebus"]["tache"] == "t1"
    assert [t["job_id"] for t in p["transitions"]] == ["t1", "t2"]
    v1 = res.version_taches(p)
    _sql(db, "UPDATE tasks SET updated_at='2026-12-08T09:00:00'")
    _sql(db, "UPDATE tasks SET updated_at='2026-12-08T10:00:00' WHERE id='t2'")
    assert res.version_taches(res.projeter_taches(db)) == v1
    assert res.version_taches(res.projeter_taches(db, transitions=False)) == v1
    _sql(db, "UPDATE tasks SET status='awaiting_approval' WHERE id='t1'")
    assert res.version_taches(res.projeter_taches(db)) != v1


def test_jobs_etats_rc_cause_sans_rien_ecrire(tmp_path):
    fiche = {"job_id": "job_a", "status": "running", "log": str(tmp_path / "job_a.log"),
             "rc_file": str(tmp_path / "job_a.rc")}
    f = tmp_path / "job_a.json"
    f.write_text(json.dumps(fiche), encoding="utf-8")
    p = res.projeter_jobs(tmp_path)
    assert p["jobs"][0]["status"] == "running" and p["jobs"][0]["rc"] is None
    v1 = res.version_jobs(p)
    (tmp_path / "job_a.rc").write_text("0", encoding="utf-8")
    p = res.projeter_jobs(tmp_path)
    assert p["jobs"] == [{"job_id": "job_a", "status": "done", "rc": 0, "cause": "NORMALE"}]
    assert res.version_jobs(p) != v1
    assert json.loads(f.read_text(encoding="utf-8")) == fiche


def test_abonnements_etats_sources_et_version(tmp_path, monkeypatch):
    from nokido_agent.app import forge_quota_tracker as qt

    monkeypatch.setattr(qt, "CAPACITE_DIR", tmp_path / "cap")
    reg = tmp_path / "surfaces.json"
    reg.write_text(json.dumps({"CODEX": {"jusqu_a": time.time() + 3600}, "VIEUX": {"jusqu_a": 1}}), encoding="utf-8")
    agy = {"m-ok": {"status": "ok", "marque": 1}, "m-?": {"status": "inconnu"}}
    args = dict(registre=reg, agy=lambda: agy, exclusions={"gemini": "2999-01-01"})
    p = res.projeter_abonnements(**args)
    etats = {s["surface"]: s for s in p["surfaces"]}
    assert etats["agy:m-ok"]["etat"] == "disponible"
    assert etats["agy:m-?"]["etat"] == "INCONNU"
    assert etats["CODEX"]["etat"] == "a_sec"
    assert etats["VIEUX"]["etat"] == "INCONNU"
    assert etats["gemini"]["etat"] == "exclu" and etats["gemini"]["exclu_jusqu_au"] == "2999-01-01"
    assert all(s["source"] for s in p["surfaces"])
    v1 = res.version_abonnements(p)
    agy["m-ok"]["marque"] = 2
    assert res.version_abonnements(res.projeter_abonnements(**args)) == v1
    agy["m-ok"]["status"] = "quota_reached"
    assert res.version_abonnements(res.projeter_abonnements(**args)) != v1


def test_jobs_ignore_les_fichiers_de_progression(tmp_path):
    (tmp_path / "job_a.json").write_text(json.dumps({"job_id": "job_a", "status": "running"}), encoding="utf-8")
    (tmp_path / "job_a.progress.json").write_text(json.dumps({"job_id": "job_a", "pct": 5}), encoding="utf-8")
    p = res.projeter_jobs(tmp_path)
    assert [j["job_id"] for j in p["jobs"]] == ["job_a"] and p["total"] == 1 and p["illisibles"] == 0


def test_abonnements_capture_reinitialisee_n_est_plus_a_sec(tmp_path, monkeypatch):
    from nokido_agent.app import forge_quota_tracker as qt

    monkeypatch.setattr(qt, "CAPACITE_DIR", tmp_path)
    for nom, reset in (("sec", "1h"), ("revenu", "1s")):
        (tmp_path / (nom + ".json")).write_text(json.dumps({
            "provider": nom, "capture_le": time.time() - 10,
            "entetes": {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": reset}}),
            encoding="utf-8")
    p = res.projeter_abonnements(registre=tmp_path / "absent", agy=dict, exclusions={})
    assert {s["surface"]: s["etat"] for s in p["surfaces"]} == {"sec": "a_sec", "revenu": "INCONNU"}


def test_taches_completed_de_l_executeur_est_terminal(tmp_path):
    db = _base_taches(tmp_path, [(s, "A", s, "x", None) for s in
                                 ("completed", "done", "failed", "cancelled", "pending", "needs_human")])
    assert {t["status"] for t in res.projeter_taches(db)["taches"]} == {"pending", "needs_human"}


# (d)
def _etat_agy(dossier, tache, **champs):
    etat = {"tache": tache, "modele_demande": "UNKNOWN", "modele_effectif": "gemini-4-hydrogen-low",
            "conversation": "c1", "etape_courante": 4, "dernier_outil": "call_mcp_tool", "n_outils": 2,
            "inconnus": 0, "tokens": "UNKNOWN", "statut": "UNKNOWN", "dernier_signe": time.time() - 5}
    etat.update(champs)
    (dossier / ("agy_%s.etat.json" % tache)).write_text(json.dumps(etat), encoding="utf-8")


def test_taches_sert_l_etat_statebus_agy_sb3(tmp_path):
    """SB-3 (docs/gouvernance/CONTRAT_STATEBUS_AGY_STREAM_2026-12-15.md) : l'etat agy_<tache>.etat.json que publie
    l'executeur pendant la session est lisible par nokido://taches, et sa progression change la version."""
    db = _taches(tmp_path)
    jobs = tmp_path / "jobs"
    jobs.mkdir()
    _etat_agy(jobs, "t1")
    sb = res.projeter_taches(db, dossier_agy=jobs)["taches"][0]["statebus"]
    assert (sb["etape_courante"], sb["dernier_outil"], sb["n_outils"]) == (4, "call_mcp_tool", 2)
    assert 0 <= sb["age_s"] < 60
    v1 = res.version_taches(res.projeter_taches(db, transitions=False, dossier_agy=jobs))
    _etat_agy(jobs, "t1", n_outils=3, etape_courante=6)
    assert res.version_taches(res.projeter_taches(db, transitions=False, dossier_agy=jobs)) != v1


def test_taches_statebus_absent_illisible_et_sans_signe(tmp_path):
    """Pas de session agy : aucune cle inventee. Fichier corrompu : ILLISIBLE, jamais avale. Sans signe : UNKNOWN."""
    db = _taches(tmp_path)
    jobs = tmp_path / "jobs"
    jobs.mkdir()
    assert "statebus" not in res.projeter_taches(db, dossier_agy=jobs)["taches"][0]
    (jobs / "agy_t1.etat.json").write_text("{tronque", encoding="utf-8")
    assert res.projeter_taches(db, dossier_agy=jobs)["taches"][0]["statebus"] == {
        "etat": "ILLISIBLE", "motif": "JSONDecodeError"}
    _etat_agy(jobs, "t1", dernier_signe=None)
    assert res.projeter_taches(db, dossier_agy=jobs)["taches"][0]["statebus"]["age_s"] == "UNKNOWN"


def test_corps_version_arrondie(tmp_path):
    p = _corps(tmp_path, 0.83)
    assert "declarees seules" in p["perimetre"]
    assert p["etat"] == "FRAIS" and p["score"] == 90 and p["confiance"] == 0.9
    assert p["hormones"] == [{"hormone": "H", "niveau": 0.8, "source": "emetteur", "raison": "raison"}]
    v1 = res.version_corps(p)
    assert res.version_corps(_corps(tmp_path, 0.82)) == v1
    assert res.version_corps(_corps(tmp_path, 0.52)) != v1
    assert res.version_corps(_corps(tmp_path, 0.83, source="autre")) != v1
    assert _corps(tmp_path, 0.83, expired=True)["etat"] == "VIDE"


# (e)
def test_flux_signale_un_changement_de_statut(tmp_path, monkeypatch):
    db = _taches(tmp_path)
    monkeypatch.setattr(res, "SOURCE_TACHES", db)
    ticks = []

    async def attendre():
        ticks.append(1)
        if len(ticks) == 1:
            _sql(db, "UPDATE tasks SET status='done' WHERE id='t1'")
        if len(ticks) > 3:
            raise AssertionError("aucune notification")

    async def prendre():
        gen = res.flux_listen(3, {"resourceSubscriptions": ["nokido://taches"]}, ring=1, server_info={},
                              attendre=attendre)
        out = [await gen.__anext__(), await gen.__anext__()]
        await gen.aclose()
        return out

    maj = json.loads(asyncio.run(prendre())[1].split("data: ", 1)[1])
    assert maj["method"] == "notifications/resources/updated"
    assert maj["params"]["uri"] == "nokido://taches"


def test_flux_calcule_les_versions_hors_de_la_boucle():
    """Les projections lisent des bases et des journaux : sur le thread de la boucle, elles figeraient le hub."""
    fils, versions = [], iter(["v1", "v2"])

    def version_lente(uri):
        fils.append(threading.current_thread())
        return next(versions)

    async def attendre():
        return None

    async def prendre():
        gen = res.flux_listen(4, {"resourceSubscriptions": ["nokido://jobs"]}, ring=1, server_info={},
                              attendre=attendre, version_de=version_lente)
        await gen.__anext__()
        await gen.__anext__()
        await gen.aclose()
        return threading.current_thread()

    boucle = asyncio.run(prendre())
    assert len(fils) == 2 and boucle not in fils
