"""NR : zone morte entre le garde d'admission de run_job (seuil ABSOLU : dispo < reserve 4 Go)
et le delestage (seuil en POURCENTAGE). A 83 % / 3,9 Go libres l'admission refuse et
request_resources ne dormait rien. Chemin REEL `request_resources`, etat RAM FACTICE
(aucune lecture de la machine), ESPION sur le sommeil effectif."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))

import forge_resource_manager as rm  # noqa: E402

RESERVE = 4.0
LIBRE = 3.9
PCT = 83.0
EXEC = "NokidoTaskExecutor_X"


def _installer(monkeypatch, plan_delester, en_vol=None):
    """Etat factice + etapes anterieures neutralisees. Rend la liste espion des sommeils."""
    dormis = []
    monkeypatch.setattr(rm.psutil, "virtual_memory",
                        lambda: SimpleNamespace(percent=PCT, available=LIBRE * 1024 ** 3,
                                                total=16 * 1024 ** 3))
    monkeypatch.setattr(rm, "_free_now", lambda: LIBRE)
    monkeypatch.setattr(rm.time, "sleep", lambda *_a, **_k: None)
    monkeypatch.setattr(rm, "_ADMISSION_RESERVE_GB", RESERVE, raising=False)
    monkeypatch.setattr(rm, "get_snapshot", lambda: {})
    monkeypatch.setattr(rm, "run_reclaimers", lambda *_a, **_k: {"ok": False})
    monkeypatch.setattr(rm, "_evincer_ollama_lru", lambda *_a, **_k: [])
    monkeypatch.setattr(rm, "get_active_intents", lambda: {})
    monkeypatch.setattr(rm, "llamacpp_native_status", lambda: {"verdict": "ABSENT"})
    monkeypatch.setattr(rm, "_heavy_evictable_services", lambda *_a, **_k: [])
    monkeypatch.setattr(rm, "endormir_executeurs_inactifs", lambda *_a, **_k: [])
    monkeypatch.setattr(rm, "docker_pause_all", lambda: 0)
    monkeypatch.setattr(rm, "docker_release_prothese", lambda: {"fait": False, "raison": "nr"})
    monkeypatch.setattr(rm, "_bloated_recoverable_pillars", lambda *_a, **_k: [])
    monkeypatch.setattr(rm, "_audit_lifecycle", lambda *_a, **_k: None)
    monkeypatch.setattr(rm, "_publish_evict_trace", lambda *_a, **_k: None)
    monkeypatch.setattr(rm, "attribuer_pression", lambda *_a, **_k: {"verdict": "INCERTAIN"})
    monkeypatch.setattr(rm, "vetos_sommeil_actifs", lambda *_a, **_k: {})
    monkeypatch.setattr(rm, "plan_hamilton",
                        lambda *_a, **_k: {"delester": list(plan_delester)})

    def _verdict(svc):
        dormis.append(svc)
        return True, "ok"

    monkeypatch.setattr(rm, "_sleep_service_verdict", _verdict)
    monkeypatch.setattr(rm, "_travail_en_vol", lambda s: list(en_vol or []))
    return dormis


def _cand(svc=EXEC, classe="DIFFERABLE", mb=1536.0):
    return {"service": svc, "classe": classe, "rss_mb": mb}


def _appel():
    return rm.request_resources(needed_ram_gb=RESERVE, allow_evict=True, deleguer=False)


def test_a_executeur_differable_oisif_endormi_a_83pct_3_9go(monkeypatch):
    dormis = _installer(monkeypatch, [_cand()])
    out = _appel()
    assert dormis == [EXEC], (dormis, out)
    assert any(str(a).startswith("sleep:" + EXEC) for a in out["action"]), out


def test_b_executeur_avec_travail_en_vol_epargne(monkeypatch):
    dormis = _installer(monkeypatch, [_cand()], en_vol=["task-1"])
    out = _appel()
    assert dormis == [], (dormis, out)
    assert not any(str(a).startswith("sleep:") for a in out["action"]), out


def test_c_aucun_candidat_motif_nomme_les_ecartes(monkeypatch):
    dormis = _installer(monkeypatch, [_cand("Exec_occupe"), _cand("Svc_utile", "UTILE")],
                        en_vol=["task-9"])
    out = _appel()
    assert dormis == [], (dormis, out)
    motif = " | ".join(str(a) for a in out["action"])
    assert "Exec_occupe" in motif and "Svc_utile" in motif, out
    assert "travail en vol" in motif, out
