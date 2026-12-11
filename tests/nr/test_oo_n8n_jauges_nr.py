"""NR 04/12 : les metriques de n8n atteignent le temoin OpenObserve (fiche_n8n_3x_metriques_runners_mcp_2026-12-04,
choix owner « brancher la vraie metrique »).

Mesure (job_5013fa85e5fa) : apres N8N_METRICS=true, /metrics de n8n 3.4.3 expose n8n_version_info, l'histogramme
n8n_workflow_execution_duration_seconds, 32 familles process/nodejs. Contrat :
- le texte Prometheus se lit en (nom, labels, valeur) ; NaN/Inf et lignes illisibles ecartes ;
- n8n eteint ou /metrics illisible -> AUCUNE observation (UNKNOWN), jamais un 0 invente ;
- cardinalite bornee : seuls les labels de la liste blanche passent, prefixes `n8n.`.
"""
from nokido_agent.tools import forge_otel_export as O

TEXTE = """# HELP n8n_process_resident_memory_bytes Resident memory size in bytes.
# TYPE n8n_process_resident_memory_bytes gauge
n8n_process_resident_memory_bytes 312475648
n8n_workflow_execution_duration_seconds_count{status="success",workflow_id="WMbus07vTMm0WBSA",mode="manual"} 3
n8n_workflow_execution_duration_seconds_count{status="error",workflow_id="clV8\\"x",mode="manual"} 7
n8n_nodejs_eventloop_lag_seconds NaN
ligne illisible
n8n_version_info{version="v3.4.3",major="3"} 1
"""


def test_texte_prometheus_lu_nan_et_illisible_ecartes():
    lignes = O._parse_prometheus(TEXTE)
    noms = [n for n, _l, _v in lignes]
    assert ("n8n_process_resident_memory_bytes", {}, 312475648.0) in lignes
    assert "n8n_nodejs_eventloop_lag_seconds" not in noms  # NaN ecarte
    assert len(lignes) == 4
    err = [l for n, l, v in lignes if l.get("status") == "error"][0]
    assert err["workflow_id"] == 'clV8\\"x'


def test_labels_hors_liste_blanche_ecartes():
    obs = O._observations_n8n(O._parse_prometheus(TEXTE), "n8n_workflow_execution_duration_seconds_count")
    assert sorted(v for v, _a in obs) == [3.0, 7.0]
    for _v, attrs in obs:
        assert set(attrs) == {"n8n.status", "n8n.workflow_id"}  # `mode` hors liste blanche


def test_n8n_eteint_aucune_observation(monkeypatch):
    monkeypatch.setattr(O, "N8N_METRICS_URL", "http://127.0.0.1:9/metrics")  # port ferme
    O._METRIQUES.pop("n8n_cache", None)
    assert O._n8n_photo() == []
    assert O._observations_n8n(O._n8n_photo(), "n8n_process_resident_memory_bytes") == []
    O._METRIQUES.pop("n8n_cache", None)


def test_jauges_enregistrees_une_fois(monkeypatch):
    noms = []

    class FauxMeter:
        def create_observable_gauge(self, nom, callbacks=None, unit=""):
            noms.append(nom)
            assert callbacks and callable(callbacks[0])

    monkeypatch.setitem(O._METRIQUES, "inst_n8n", False)
    O._enregistrer_jauges_n8n(FauxMeter())
    O._enregistrer_jauges_n8n(FauxMeter())  # idempotent
    assert noms and all(n.startswith("nokido.n8n.") for n in noms)
    assert len(noms) == len(set(noms)) == len(O._N8N_JAUGES)
