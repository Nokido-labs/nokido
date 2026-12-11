"""NR : sous 90 %, le cumul de delestage n'emporte que les DIFFERABLE oisifs.

C1 (docs/rapports/regulabilite_surface_20261115.md §4) : a 86 % -- au-dessus du seuil d'urgence
(15 % libres) et sous le seuil de cumul (90 %) -- le manque est couvert par les seuls candidats
de classe "DIFFERABLE". Un UTILE n'est pas touche ; un DIFFERABLE qui a du travail en vol est
epargne (une tache perdue reclame et relance).
"""
from nokido_agent.app import forge_resource_manager as rm

GIB = 1024.0


def _dormir(appeles):
    def _d(service):
        appeles.append(service)
        return True, "ACCEPTE"
    return _d


def _plan():
    return [
        {"service": "exec_differable_oisif", "classe": "DIFFERABLE", "rss_mb": 1.5 * GIB},
        {"service": "exec_differable_en_vol", "classe": "DIFFERABLE", "rss_mb": 1.5 * GIB},
        {"service": "exec_utile", "classe": "UTILE", "rss_mb": 1.0 * GIB},
        {"service": "exec_vital", "classe": "VITAL", "rss_mb": 2.0 * GIB},
    ]


def test_a_86_pct_seul_le_differable_oisif_dort(monkeypatch):
    monkeypatch.setattr(rm, "_travail_en_vol",
                        lambda s: ["tache_en_vol"] if s == "exec_differable_en_vol" else [])
    appeles = []
    r = rm.delester_jusqu_au_manque(2.0, _plan(), {}, _dormir(appeles), 86.0)
    assert appeles == ["exec_differable_oisif"]
    assert r["actions"] == ["sleep:exec_differable_oisif(~1.50GB)"]
    assert r["couvert_gb"] == 1.5
    assert r["reste_gb"] == 0.5
    ecartes = {e["service"]: e["motif"] for e in r["ecartes"]}
    assert "exec_utile" in ecartes and "exec_vital" in ecartes
    assert "exec_differable_en_vol" in ecartes and "vol" in ecartes["exec_differable_en_vol"]


def test_a_86_pct_un_utile_n_est_pas_endormi_meme_oisif(monkeypatch):
    monkeypatch.setattr(rm, "_travail_en_vol", lambda s: [])
    appeles = []
    plan = [
        {"service": "exec_differable_oisif", "classe": "DIFFERABLE", "rss_mb": 1.5 * GIB},
        {"service": "exec_utile_oisif", "classe": "UTILE", "rss_mb": 1.0 * GIB},
    ]
    r = rm.delester_jusqu_au_manque(2.0, plan, {}, _dormir(appeles), 86.0)
    assert appeles == ["exec_differable_oisif"]
    assert r["couvert_gb"] == 1.5 and r["reste_gb"] == 0.5


def test_sous_le_seuil_d_urgence_rien_n_est_cumule(monkeypatch):
    monkeypatch.setattr(rm, "_travail_en_vol", lambda s: [])
    appeles = []
    r = rm.delester_jusqu_au_manque(2.0, _plan(), {}, _dormir(appeles), 85.0)
    assert appeles == [] and r["actions"] == [] and r["reste_gb"] == 2.0


def test_au_dessus_de_90_l_utile_redevient_candidat(monkeypatch):
    monkeypatch.setattr(rm, "_travail_en_vol", lambda s: [])
    appeles = []
    plan = [
        {"service": "exec_differable_oisif", "classe": "DIFFERABLE", "rss_mb": 1.5 * GIB},
        {"service": "exec_utile_oisif", "classe": "UTILE", "rss_mb": 1.0 * GIB},
    ]
    r = rm.delester_jusqu_au_manque(2.0, plan, {}, _dormir(appeles), 92.0)
    assert appeles == ["exec_differable_oisif", "exec_utile_oisif"]
    assert r["couvert_gb"] == 2.5 and r["reste_gb"] == 0.0
