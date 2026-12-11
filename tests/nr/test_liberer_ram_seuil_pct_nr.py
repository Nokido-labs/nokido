"""NR 30/11 (owner : « ça devrait être systématique si tu es bloqué ») : zone morte entre l'admission et liberer_ram.

L'admission de run_job refuse si la RAM utilisee depasse `seuil_ram_effectif()` (85 %) OU si le disponible est sous
la reserve (4 Go). `liberer_ram_pour_hub` n'alignait le besoin que sur la RESERVE : mesure 30/11, 86,3 % utilises et
4,6 Go libres -> admission refusee, `request_resources` voyait 4,6 Go libres pour 4 demandes -> noop. Le garde
bloquait sans que le regulateur se sente concerne. Le besoin couvre desormais les DEUX criteres.
"""

from __future__ import annotations

from types import SimpleNamespace

from nokido_agent.app import forge_resource_manager as rm


def test_besoin_couvre_le_seuil_en_pourcentage(monkeypatch):
    vu = {}
    monkeypatch.setattr(rm, "request_resources", lambda besoin, **k: vu.update(besoin=besoin) or {"ok": True})
    monkeypatch.setattr(rm, "seuil_ram_effectif", lambda *a, **k: 85.0)
    import psutil
    monkeypatch.setattr(psutil, "virtual_memory", lambda: SimpleNamespace(total=32 * 1024 ** 3, available=4.6 * 1024 ** 3))
    rm.liberer_ram_pour_hub(1.0, prouve=True)
    # 15 % de 32 Go = 4,8 Go libres pour repasser sous 85 % : la reserve seule (4 Go) laissait la zone morte
    assert vu["besoin"] > 4.8


def test_reserve_integree_a_l_admission_couvre_aussi_le_seuil(monkeypatch):
    # meme zone morte dans forge_lane_admission._try_reserve (mesure 30/11 : Ollama 1,3 Go eveille, reserve noop)
    from nokido_agent.app import forge_lane_admission as la
    vu = {}
    monkeypatch.setattr(rm, "request_resources", lambda needed_ram_gb, **k: vu.update(besoin=needed_ram_gb) or {})
    monkeypatch.setattr(rm, "seuil_ram_effectif", lambda *a, **k: 85.0)
    import psutil
    monkeypatch.setattr(psutil, "virtual_memory", lambda: SimpleNamespace(total=32 * 1024 ** 3, available=4.7 * 1024 ** 3))
    monkeypatch.setattr(la, "_ram_dispo_go", lambda: 4.7)
    monkeypatch.setattr(la, "_relacher_substrat_async", lambda: {})
    la._try_reserve()
    assert vu["besoin"] > 4.8


def test_besoin_borne_et_identite_toujours_exigee(monkeypatch):
    vu = {}
    monkeypatch.setattr(rm, "request_resources", lambda besoin, **k: vu.update(besoin=besoin) or {"ok": True})
    monkeypatch.setattr(rm, "seuil_ram_effectif", lambda *a, **k: 10.0)   # seuil absurde : le besoin reste borne
    import psutil
    monkeypatch.setattr(psutil, "virtual_memory", lambda: SimpleNamespace(total=64 * 1024 ** 3, available=1 * 1024 ** 3))
    rm.liberer_ram_pour_hub(2.0, prouve=True)
    assert vu["besoin"] == 12
    assert rm.liberer_ram_pour_hub(2.0, prouve=False)["ok"] is False
