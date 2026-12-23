"""NR revue externe 18/12 (verifiee sur alpha fb47eb0c1) -- forge_homeostasis_orchestrator.

1. `_safe_call` : une phase qui depasse son delai n'est PAS relancee tant que son thread vit encore
   (avant : chaque tick en empilait une nouvelle) ; la reprise redevient possible une fois terminee.
2. `_watchdog_etat_lire` : premier demarrage (fichier absent) = etat neuf ; fichier corrompu = ILLISIBLE,
   jamais un etat neuf qui remettrait les quarantaines a zero ; le watchdog s'abstient alors de relancer.
3. `_load_state` : un etat corrompu est mis de cote et signale, pas ecrase en silence.
Hermetique : chemins rediriges vers tmp_path, aucun daemon reel touche.
"""
import json
import threading
import time

import pytest

from nokido_agent.app import forge_homeostasis_orchestrator as H


@pytest.fixture(autouse=True)
def _registre_vide():
    H._PHASES_EN_VOL.clear()
    yield
    H._PHASES_EN_VOL.clear()


def test_phase_en_timeout_pas_relancee_tant_qu_elle_vit():
    lache = threading.Event()
    appels = []

    def bloquee():
        appels.append(1)
        lache.wait(5)
        return "tardif"

    r1 = H._safe_call("phase_nr", bloquee, timeout_s=0.1)
    assert r1["timeout"] is True
    r2 = H._safe_call("phase_nr", bloquee, timeout_s=0.1)
    r3 = H._safe_call("phase_nr", bloquee, timeout_s=0.1)
    assert len(appels) == 1, "un tick ulterieur a relance une phase encore vivante"
    assert r2.get("en_vol") is True and r3.get("en_vol") is True
    assert r2["ok"] is False

    lache.set()
    for _ in range(50):
        if not H._PHASES_EN_VOL["phase_nr"]["thread"].is_alive():
            break
        time.sleep(0.05)
    r4 = H._safe_call("phase_nr", lambda: "neuf", timeout_s=1)
    assert r4 == {"ok": True, "result": "neuf", "resultat_tardif_precedent": "tardif"} or (
        r4["ok"] is True and r4["result"] == "neuf")
    assert r4.get("resultat_tardif_precedent") == "tardif"


def test_phase_normale_inchangee():
    assert H._safe_call("phase_ok", lambda: 3, timeout_s=1) == {"ok": True, "result": 3}
    r = H._safe_call("phase_err", lambda: 1 / 0, timeout_s=1)
    assert r["ok"] is False and "ZeroDivisionError" in r["err"]


def test_watchdog_etat_absent_neuf(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "_WATCHDOG_ETAT", tmp_path / "absent.json")
    assert H._watchdog_etat_lire() == {}


def test_watchdog_etat_sain_relu(tmp_path, monkeypatch):
    p = tmp_path / "wd.json"
    p.write_text(json.dumps({"d": {"echecs": 3, "quarantaine_jusqua": 9e9}}), encoding="utf-8")
    monkeypatch.setattr(H, "_WATCHDOG_ETAT", p)
    assert H._watchdog_etat_lire()["d"]["echecs"] == 3


def test_watchdog_etat_corrompu_illisible_pas_neuf(tmp_path, monkeypatch):
    p = tmp_path / "wd.json"
    p.write_text("{pas du json", encoding="utf-8")
    monkeypatch.setattr(H, "_WATCHDOG_ETAT", p)
    etat = H._watchdog_etat_lire()
    assert H.ETAT_ILLISIBLE in etat, "un etat corrompu a ete lu comme un premier demarrage"


def test_watchdog_s_abstient_sur_etat_illisible(tmp_path, monkeypatch):
    p = tmp_path / "wd.json"
    p.write_text("{pas du json", encoding="utf-8")
    monkeypatch.setattr(H, "_WATCHDOG_ETAT", p)
    hb = tmp_path / "hb.json"
    hb.write_text(json.dumps({"ts": "2000-01-01T00:00:00"}), encoding="utf-8")
    monkeypatch.setattr(H, "DAEMON_WATCHDOGS", [{"name": "d_nr", "heartbeat": hb}])
    lances = []
    monkeypatch.setattr("subprocess.run", lambda *a, **k: lances.append(a))
    monkeypatch.setattr("subprocess.Popen", lambda *a, **k: lances.append(a))
    res = H._watchdog_daemons()
    assert not lances, "relance tentee alors que l'etat des quarantaines est illisible"
    assert any("ILLISIBLE" in str(v) for v in res.values())
    assert p.read_text(encoding="utf-8") == "{pas du json", "l'etat corrompu a ete ecrase"


def test_load_state_corrompu_mis_de_cote(tmp_path, monkeypatch):
    p = tmp_path / "homeo.json"
    p.write_text("{casse", encoding="utf-8")
    monkeypatch.setattr(H, "STATE_FILE", p)
    st = H._load_state()
    assert st["tick_count"] == 0
    assert st.get("etat_precedent_illisible")
    assert list(tmp_path.glob("homeo.json.illisible.*")), "l'etat corrompu n'a pas ete conserve"


def test_load_state_absent_et_sain(tmp_path, monkeypatch):
    p = tmp_path / "homeo.json"
    monkeypatch.setattr(H, "STATE_FILE", p)
    assert H._load_state()["tick_count"] == 0
    p.write_text(json.dumps({"tick_count": 41}), encoding="utf-8")
    assert H._load_state()["tick_count"] == 41
