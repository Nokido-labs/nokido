"""NR : liberer_ram endort un executeur OISIF, epargne celui qui a une tache en vol, et ne compte
jamais comme libere un sommeil dont la RAM ne baisse pas (REQUESTED != ACHIEVED). Etat factice,
symboles reels (_registre_corps, _memoire_privee_mb, _travail_en_vol, _sleep_service_verdict, _free_now)."""
import inspect

import app.forge_resource_manager as rm


def _monde(monkeypatch, libre, vols, rendu):
    """libre: Go ; vols: {svc: [ids]} ; rendu: {svc: Go rendus au sommeil}."""
    etat = {"libre": libre, "dormis": []}
    registre = {"NokidoTaskExecutorOisif": 1, "NokidoTaskExecutorOccupe": 2, "NokidoTaskExecutorPetit": 3}
    monkeypatch.setattr(rm, "_registre_corps", lambda: registre)
    monkeypatch.setattr(rm, "_memoire_privee_mb",
                        lambda pid: {1: 1500.0, 2: 1600.0, 3: 100.0}[pid])
    monkeypatch.setattr(rm, "_travail_en_vol", lambda s: vols.get(s, []))
    monkeypatch.setattr(rm, "_free_now", lambda: etat["libre"])

    def dormir(s):
        etat["dormis"].append(s)
        etat["libre"] += rendu.get(s, 0.0)
        return True, "ACCEPTE"

    monkeypatch.setattr(rm, "_sleep_service_verdict", dormir)
    return etat


def test_seul_l_oisif_est_endormi_et_gain_mesure(monkeypatch):
    etat = _monde(monkeypatch, 1.0, {"NokidoTaskExecutorOccupe": ["t1"]},
                  {"NokidoTaskExecutorOisif": 1.5})
    actions = rm.endormir_executeurs_inactifs(3.0, refresh=lambda: etat["libre"])
    assert etat["dormis"] == ["NokidoTaskExecutorOisif"]
    assert any(a.startswith("sleep:NokidoTaskExecutorOisif") and "1.50GB" in a for a in actions)
    assert any("NokidoTaskExecutorOccupe" in a and "TRAVAIL_EN_VOL" in a for a in actions)


def test_held_process_sans_baisse_de_ram_est_illisible_pas_libere(monkeypatch):
    etat = _monde(monkeypatch, 1.0, {}, {})  # accepte mais RAM inchangee
    actions = rm.endormir_executeurs_inactifs(9.0, refresh=lambda: etat["libre"])
    oisif = [a for a in actions if "NokidoTaskExecutorOisif" in a]
    assert oisif and "ILLISIBLE" in oisif[0] and "GB)" not in oisif[0]
    assert not any("GB)" in a and "ILLISIBLE" not in a for a in actions)


def test_file_illisible_epargne(monkeypatch):
    etat = _monde(monkeypatch, 1.0, {}, {})
    monkeypatch.setattr(rm, "_travail_en_vol", lambda s: None)
    actions = rm.endormir_executeurs_inactifs(9.0, refresh=lambda: etat["libre"])
    assert etat["dormis"] == []
    assert any("ILLISIBLE" in a for a in actions)


def test_request_resources_appelle_la_voie():
    assert "endormir_executeurs_inactifs" in inspect.getsource(rm.request_resources)
