"""NR NEURO-2 : liberer_ram endort le NON-DEMANDE (inactif, sans veto/.wanted frais), jamais un executeur en
tache, jamais un organe vital, jamais le demande ; s'arrete des que X est couvert ; gain mesure par DEUX
observateurs (psutil + echantillonneur), non mesurable -> ILLISIBLE, ok False. Tout est simule."""
import app.forge_resource_manager as rm


def _monde(monkeypatch, libre, vols, rendu, vetos=None):
    etat = {"libre": libre, "dormis": []}
    registre = {"NokidoTaskExecutorOisif": 1, "NokidoTaskExecutorOccupe": 2,
                "NokidoTaskExecutorDemande": 3, "NokidoQdrantServer": 4, "NokidoTaskExecutorOisif2": 5}
    monkeypatch.setattr(rm, "_registre_corps", lambda: registre)
    monkeypatch.setattr(rm, "_memoire_privee_mb", lambda pid: {1: 1500.0, 2: 1600.0, 3: 1400.0, 4: 9000.0, 5: 1200.0}[pid])
    monkeypatch.setattr(rm, "_travail_en_vol", lambda s: vols.get(s, []))
    monkeypatch.setattr(rm, "_agent_du_service", lambda s: None)
    monkeypatch.setattr(rm, "_taches_de_l_agent", lambda a: 0)
    monkeypatch.setattr(rm, "vetos_sommeil_actifs", lambda *a, **k: dict(vetos or {}))
    monkeypatch.setattr(rm, "_free_now", lambda: etat["libre"])

    def dormir(s):
        etat["dormis"].append(s)
        etat["libre"] += rendu.get(s, 0.0)
        return True, "ACCEPTE"

    monkeypatch.setattr(rm, "_sleep_service_verdict", dormir)
    return etat


def test_inactif_endormi_en_tache_demande_et_vital_epargnes(monkeypatch):
    etat = _monde(monkeypatch, 1.0, {"NokidoTaskExecutorOccupe": ["t1"]},
                  {"NokidoTaskExecutorOisif": 1.5, "NokidoTaskExecutorOisif2": 1.2, "NokidoQdrantServer": 9.0},
                  vetos={"NokidoTaskExecutorDemande": "demande fraiche"})
    actions = rm.endormir_executeurs_inactifs(99.0, refresh=lambda: etat["libre"])
    assert "NokidoTaskExecutorOisif" in etat["dormis"]
    assert "NokidoTaskExecutorOccupe" not in etat["dormis"]
    assert "NokidoTaskExecutorDemande" not in etat["dormis"]
    assert "NokidoQdrantServer" not in etat["dormis"]
    assert any("NokidoTaskExecutorDemande" in a and "DEMANDE" in a for a in actions)


def test_arret_des_que_x_est_couvert(monkeypatch):
    etat = _monde(monkeypatch, 1.0, {}, {"NokidoTaskExecutorOccupe": 1.5, "NokidoTaskExecutorOisif": 1.5})
    rm.endormir_executeurs_inactifs(2.0, refresh=lambda: etat["libre"])
    assert etat["dormis"] == ["NokidoTaskExecutorOccupe"]  # le plus gros d'abord, puis arret : X couvert


def test_bilan_deux_observateurs_mesure():
    b = rm.bilan_liberation(["sleep:NokidoTaskExecutorOisif(1.50GB)"], 1.0, 2.5, 1.1, 2.6)
    assert b["ok"] is True
    assert b["endormis"] == ["NokidoTaskExecutorOisif"]
    assert b["gain_psutil_gb"] == 1.5 and b["gain_sampler_gb"] == 1.5


def test_bilan_gain_non_mesurable_est_illisible_pas_ok():
    # sampler muet
    b = rm.bilan_liberation(["sleep:NokidoTaskExecutorOisif(1.50GB)"], 1.0, 2.5, None, None)
    assert b["ok"] is False and "ILLISIBLE" in b["raison"]
    # les deux observateurs divergent : le sampler ne voit pas le gain
    b = rm.bilan_liberation(["sleep:NokidoTaskExecutorOisif(1.50GB)"], 1.0, 2.5, 1.0, 1.0)
    assert b["ok"] is False and "ILLISIBLE" in b["raison"]


def test_bilan_rien_endormi_ne_pretend_rien():
    b = rm.bilan_liberation(["noop"], 1.0, 1.0, 1.0, 1.0)
    assert b["endormis"] == [] and b["ok"] is True
