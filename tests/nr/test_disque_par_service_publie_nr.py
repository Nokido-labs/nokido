"""NR 04/12 : le debit disque PAR SERVICE, deja mesure par _regulation_disque_tick (_cout_des_pids, fenetre ~3 s,
enfants compris), est PUBLIE (photo sandbox) puis lu par le temoin OpenObserve. Choix owner « chercher capteur
Nokido » : source reelle du workflow Nod (essai NOKIDO_VERIF_CURIOSITY, cas codes en dur).

Contrat :
- la photo porte E/S = LU + ECRIT (nom `es_mo_s`), jamais presentee comme lecture seule ;
- valeur non finie ecartee (illisible) ;
- photo absente, abimee ou PERIMEE (STALE) -> aucune observation, jamais 0 (STALE != DEAD, UNKNOWN != NO).
"""
import json
import time

from nokido_agent.app import forge_resource_manager as RM
from nokido_agent.tools import forge_otel_export as O


def test_photo_ecarte_les_valeurs_illisibles():
    p = RM.photo_couts_disque({"curiosite": (12.5, 3.0), "abime": (float("nan"), 1.0)}, 40.0, 1000.0)
    assert p == {"ts": 1000.0, "total_es_mo_s": 40.0, "services": {"curiosite": {"es_mo_s": 12.5, "cpu_pct": 3.0}}}


def test_tick_publie_la_photo(tmp_path, monkeypatch):
    monkeypatch.setenv("NOKIDO_REGULATION_DISQUE", "observer")
    monkeypatch.setattr(RM, "_registre_corps", lambda: {"curiosite": 4242})
    monkeypatch.setattr(RM, "_services_du_toml", lambda: {})
    monkeypatch.setattr(RM, "_cout_des_pids", lambda pids: {"curiosite": (12.5, 3.0)})
    monkeypatch.setattr(RM, "_echantillons_disque", lambda: [])
    monkeypatch.setattr(RM, "regulation_disque", lambda *a, **k: {"pression": "NORMALE", "gestes": {}, "etat": {}})
    monkeypatch.setattr(RM, "_jobs_vivants_detail", lambda: {})
    monkeypatch.setattr(RM, "_DISQUE_ETAT_PATH", tmp_path / "etat.json")
    monkeypatch.setattr(RM, "_DISQUE_JOBS_ETAT_PATH", tmp_path / "jobs.json")
    monkeypatch.setattr(RM, "_DISQUE_COUTS_PATH", tmp_path / "disque_par_service.json")
    RM._regulation_disque_tick()
    photo = json.loads((tmp_path / "disque_par_service.json").read_text(encoding="utf-8"))
    assert photo["services"]["curiosite"]["es_mo_s"] == 12.5


def test_oo_lit_la_photo_fraiche_et_s_abstient_sinon(tmp_path, monkeypatch):
    f = tmp_path / "disque_par_service.json"
    monkeypatch.setattr(O, "DISQUE_SERVICES_PATH", f)
    assert O._observations_disque_services() == []  # absente
    f.write_text("{abime", encoding="utf-8")
    assert O._observations_disque_services() == []  # illisible
    photo = {"ts": time.time(), "total_es_mo_s": 40.0, "services": {"curiosite": {"es_mo_s": 12.5, "cpu_pct": 3.0}}}
    f.write_text(json.dumps(photo), encoding="utf-8")
    assert O._observations_disque_services() == [(12.5, {"nokido.service": "curiosite"})]
    photo["ts"] = time.time() - 3600
    f.write_text(json.dumps(photo), encoding="utf-8")
    assert O._observations_disque_services() == []  # perimee : STALE, pas 0


def test_lecture_pour_workflow_dit_son_etat(tmp_path, monkeypatch):
    """Route hub /api/disque/services (choix owner « route hub en lecture ») : OK seulement si la photo est fraiche ;
    absente/abimee = ILLISIBLE, vieille = STALE, jamais une valeur presentee comme saine."""
    f = tmp_path / "disque_par_service.json"
    monkeypatch.setattr(RM, "_DISQUE_COUTS_PATH", f)
    assert RM.lire_photo_couts_disque()["etat"] == "ILLISIBLE"
    f.write_text("{abime", encoding="utf-8")
    assert RM.lire_photo_couts_disque()["etat"] == "ILLISIBLE"
    f.write_text(json.dumps(RM.photo_couts_disque({"curiosite": (12.5, 3.0)}, 40.0, time.time())), encoding="utf-8")
    r = RM.lire_photo_couts_disque()
    assert r["etat"] == "OK" and r["services"]["curiosite"]["es_mo_s"] == 12.5 and r["mesure"] == "lu+ecrit"
    f.write_text(json.dumps(RM.photo_couts_disque({"curiosite": (12.5, 3.0)}, 40.0, time.time() - 3600)), encoding="utf-8")
    r = RM.lire_photo_couts_disque()
    assert r["etat"] == "STALE" and r["age_s"] >= 3600


def test_route_hub_declaree():
    from pathlib import Path
    src = (Path(RM.__file__).resolve().parents[1] / "tools" / "nokido_hub.py").read_text(encoding="utf-8")
    assert 'Route("/api/disque/services", disque_services_ep, methods=["GET"])' in src


def test_jauge_enregistree_une_fois(monkeypatch):
    noms = []

    class FauxMeter:
        def create_observable_gauge(self, nom, callbacks=None, unit=""):
            noms.append(nom)

    monkeypatch.setitem(O._METRIQUES, "inst_disque_services", False)
    O._enregistrer_jauges_disque_services(FauxMeter())
    O._enregistrer_jauges_disque_services(FauxMeter())
    assert noms == ["nokido.service.disque.es"]
