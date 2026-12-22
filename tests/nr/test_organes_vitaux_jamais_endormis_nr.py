"""NR E-007/BUS-C02 : liste centrale des organes vitaux, lue a chaque delestage ; jamais endormis."""
import app.forge_resource_manager as rm


def _monde(monkeypatch, toml, noms):
    reg = {n: i + 1 for i, n in enumerate(noms)}
    monkeypatch.setattr(rm, "_services_du_toml", lambda: toml)
    monkeypatch.setattr(rm, "_registre_corps", lambda: reg)
    monkeypatch.setattr(rm, "_memoire_privee_mb", lambda pid: 5000.0)
    monkeypatch.setattr(rm, "_travail_en_vol", lambda s: [])
    monkeypatch.setattr(rm, "_agent_du_service", lambda s: None)
    monkeypatch.setattr(rm, "_taches_de_l_agent", lambda a: 0)
    monkeypatch.setattr(rm, "vetos_sommeil_actifs", lambda *a, **k: {})
    etat = {"libre": 0.0, "dormis": []}
    monkeypatch.setattr(rm, "_free_now", lambda: etat["libre"])

    def dormir(s):
        etat["dormis"].append(s)
        etat["libre"] += 2.0
        return True, "ACCEPTE"
    monkeypatch.setattr(rm, "_sleep_service_verdict", dormir)
    return etat


def test_liste_derivee_du_toml_et_tronc(monkeypatch):
    monkeypatch.setattr(rm, "_services_du_toml", lambda: {
        "A": {"name": "A", "essential": True}, "B": {"name": "B", "neverSleep": True},
        "C": {"name": "C", "essential": False}})
    v = rm.organes_vitaux()
    assert {"A", "B", "NokidoMCP", "NokidoWebHub", "NokidoTaskExecutor", "NokidoHubBlackbox"} <= v
    assert "C" not in v


def test_vital_jamais_choisi_sous_forte_pression(monkeypatch):
    toml = {"NokidoTaskExecutorV": {"essential": True}, "NokidoTaskExecutorN": {"essential": False}}
    etat = _monde(monkeypatch, toml, ["NokidoTaskExecutorV", "NokidoTaskExecutorN", "NokidoTaskExecutor"])
    rm.endormir_executeurs_inactifs(999.0, refresh=lambda: etat["libre"])
    assert "NokidoTaskExecutorV" not in etat["dormis"]
    assert "NokidoTaskExecutor" not in etat["dormis"]
    assert "NokidoTaskExecutorN" in etat["dormis"]  # negatif : non vital selectionnable


def test_toml_illisible_tout_protege(monkeypatch):
    etat = _monde(monkeypatch, None, ["NokidoTaskExecutorN"])
    rm.endormir_executeurs_inactifs(999.0, refresh=lambda: etat["libre"])
    assert etat["dormis"] == []
    assert rm.est_vital("NokidoTaskExecutorN") is True


def test_garde_globale_au_point_d_endormissement(monkeypatch):
    """Toute voie de delestage passe par _sleep_service_verdict : un vital y est refuse AVANT tout appel au
    superviseur, meme en urgence vitale (garde globale, jamais site par site -- revue Claude 16/12)."""
    import urllib.request as _ur

    monkeypatch.setattr(rm, "_services_du_toml", lambda: {"NokidoVital": {"essential": True}})

    def _interdit(*_a, **_k):
        raise AssertionError("superviseur appele pour un organe vital")

    monkeypatch.setattr(_ur, "urlopen", _interdit)
    monkeypatch.setattr(rm, "_travail_en_vol", lambda s: [])
    monkeypatch.setattr(rm, "_ram_libre_gb", lambda: 0.1)  # urgence vitale : le vital ne cede pas pour autant
    ok, motif = rm._sleep_service_verdict("NokidoVital")
    assert ok is False and motif.startswith("VITAL")
    ok2, motif2 = rm._sleep_service_verdict("NokidoMCP")
    assert ok2 is False and motif2.startswith("VITAL")


def test_declaration_illisible_protegee(monkeypatch):
    monkeypatch.setattr(rm, "_services_du_toml", lambda: {"X": "pas un dict"})
    assert rm.est_vital("X") is True
    assert rm.est_vital("Inconnu") is False
