# -*- coding: utf-8 -*-
"""NR paliers relatifs du chien de garde memoire : rss et horloge injectes, ni thread ni processus, rien dans sandbox/ reel."""
import json

import pytest

from app.hardware import mem_watchdog as mw


@pytest.fixture
def w(monkeypatch, tmp_path):
    monkeypatch.delenv("LAFORGE_MEM_TRACE", raising=False)
    monkeypatch.setattr(mw, "_ETAT_PATH", tmp_path / "hub_mem_palier.json")
    monkeypatch.setattr(mw, "_LOGS_DIR", tmp_path)
    monkeypatch.setattr(mw.gc, "collect", lambda *a: 0)
    return mw.MemWatchdog(warn_mb=300, dump_mb=500, poll_interval=30)


def _amorce(w, base=100.0, n=12):
    for i in range(n):
        w._check(rss=base, maintenant=float(i))
    return float(n)


def _deux(w, rss, t):
    """03/12 : une MONTEE de palier exige deux echantillons consecutifs (une sonde unique ne decide pas)."""
    w._check(rss=rss, maintenant=t)
    w._check(rss=rss, maintenant=t + 0.5)


def test_pic_isole_ne_decide_pas(w, monkeypatch):
    """Mesure 03/12 (sandbox/hub.log) : 23:00:57 DETRESSE RAM=2046 base=1044 (plafond 1500) puis 23:01:27 CALME 1025 ;
    entre les deux, un `run` synchrone a ete REFUSE (differer_taches_lourdes_in_process) avec 11 Go libres. Le pic
    venait d'une recherche RAG (~+1 Go pendant moins de 30 s). Un echantillon isole ne publie ni palier ni intention."""
    monkeypatch.setattr(mw, "PLAFOND_MB", 1500.0)
    t = _amorce(w, base=1044.0)
    w._check(rss=2046.0, maintenant=t)
    s = w.status()
    assert s["palier"] == "CALME" and s["intentions"] == []
    w._check(rss=1025.0, maintenant=t + 30)
    assert w.status()["palier"] == "CALME"


def test_pic_soutenu_monte_au_second_echantillon(w, monkeypatch):
    monkeypatch.setattr(mw, "PLAFOND_MB", 1500.0)
    t = _amorce(w, base=1044.0)
    w._check(rss=2046.0, maintenant=t)
    w._check(rss=2100.0, maintenant=t + 30)
    assert w.status()["palier"] == "DETRESSE"


def test_deux_echantillons_trop_espaces_ne_confirment_pas(w, monkeypatch):
    """Revue du pair 04/12 : deux echantillons separes de plusieurs minutes ne valent pas deux mesures consecutives.
    Fenetre = 2,5 intervalles de controle (poll 30 s -> 75 s)."""
    monkeypatch.setattr(mw, "PLAFOND_MB", 1500.0)
    t = _amorce(w, base=1044.0)
    w._check(rss=2046.0, maintenant=t)
    # aucun controle pendant 10 min (hub fige, veille) : le pic suivant n'est PAS une confirmation du premier
    w._check(rss=2046.0, maintenant=t + 600)
    assert w.status()["palier"] == "CALME"
    w._check(rss=2046.0, maintenant=t + 630)
    assert w.status()["palier"] == "DETRESSE"


def test_urgence_physique_immediate(w, monkeypatch):
    """Un vrai plafond physique franchi protege TOUT DE SUITE, sans attendre une confirmation."""
    monkeypatch.setattr(mw, "PLAFOND_URGENCE_MB", 4000.0)
    t = _amorce(w, base=1044.0)
    w._check(rss=4100.0, maintenant=t)
    assert w.status()["palier"] == "DETRESSE"


def test_plafond_suit_la_ram_physique():
    """04/12 (mesure job_d6c05c2c9767) : RAM 31,2 Go ; RSS du hub p95 2033 Mo, max 2133 Mo, base max 1389 Mo ; le plafond
    fixe de 1500 Mo (hub a ~500 Mo en 10/2026) etait franchi en fonctionnement normal (32 transitions DETRESSE).
    Defaut : 10 % de la RAM physique ; urgence : 15 %."""
    import os

    if os.environ.get("LAFORGE_MEM_PLAFOND_MB") or os.environ.get("LAFORGE_MEM_URGENCE_MB"):
        pytest.skip("plafond impose par l'environnement")
    assert mw._RAM_MB and abs(mw.PLAFOND_MB - 0.10 * mw._RAM_MB) < 1.0
    assert abs(mw.PLAFOND_URGENCE_MB - 0.15 * mw._RAM_MB) < 1.0


def test_pic_isole_est_dit(w, caplog):
    t = _amorce(w)
    with caplog.at_level("INFO", logger="Nokido.MemWatchdog"):
        w._check(rss=250.0, maintenant=t)
    assert any("non confirme" in r.getMessage() for r in caplog.records)


def test_base_illisible_n_est_pas_calme(w):
    for i in range(9):
        w._check(rss=100.0, maintenant=float(i))
    assert w.status()["palier"] == "ILLISIBLE"
    w._check(rss=100.0, maintenant=9.0)
    assert w.status()["palier"] == "CALME"


def test_repli_absolu_tant_que_base_illisible(w, monkeypatch):
    """Mesure 28/10 15:40 : le hub DEMARRE a 1103 Mo et vit autour de 500 Mo ; l'ancien repli warn/dump (300/500)
    le declarait DETRESSE a chaque demarrage (et refusait les run synchrones lourds). Base illisible : seul le
    plafond absolu prouve une detresse ; sinon ILLISIBLE, sans intention (ni CALME, ni fausse detresse)."""
    monkeypatch.setattr(mw, "PLAFOND_MB", 1500.0)
    w._check(rss=600.0, maintenant=0.0)
    assert w.status()["palier"] == "ILLISIBLE"
    assert w.status()["intentions"] == []
    _deux(w, 1600.0, 1.0)
    assert w.status()["palier"] == "DETRESSE"


def test_paliers_par_ratio_et_intentions_cumulatives(w):
    t = _amorce(w)
    _deux(w, 130.0, t)
    s = w.status()
    assert s["palier"] == "PREFERENCE"
    assert s["intentions"] == ["preferer_jobs_detaches", "differer_taches_lourdes_in_process"]
    _deux(w, 160.0, t + 1)
    s = w.status()
    assert s["palier"] == "GENE" and s["intentions"][-2:] == ["gc_collect", "vider_caches_bornes"]
    _deux(w, 250.0, t + 2)
    s = w.status()
    assert s["palier"] == "DETRESSE" and s["intentions"][-1] == "dump_borne" and len(s["intentions"]) == 5


def test_plafond_absolu_donne_detresse(w, monkeypatch):
    monkeypatch.setattr(mw, "PLAFOND_MB", 1500.0)
    t = _amorce(w, base=1400.0)
    _deux(w, 1500.0, t)
    assert w.status()["palier"] == "DETRESSE"


def test_hysteresis_a_la_descente(w):
    t = _amorce(w)
    _deux(w, 130.0, t)
    w._check(rss=120.0, maintenant=t + 1)  # < 1.25 mais >= 1.25*0.9 : on reste
    assert w.status()["palier"] == "PREFERENCE"
    w._check(rss=105.0, maintenant=t + 2)
    assert w.status()["palier"] == "CALME"


def test_journal_a_la_transition_seulement(w, caplog):
    t = _amorce(w)
    with caplog.at_level("DEBUG", logger="Nokido.MemWatchdog"):
        for i in range(5):
            w._check(rss=160.0, maintenant=t + i)
    # 1er echantillon : pic « non confirme » (INFO, dit) ; 2e : transition GENE (WARNING), une seule fois
    msgs = [r for r in caplog.records if r.levelno >= 30]
    assert len(msgs) == 1 and msgs[0].levelname == "WARNING"


def test_niveaux_de_journal_par_palier(w, caplog):
    t = _amorce(w)
    with caplog.at_level("INFO", logger="Nokido.MemWatchdog"):
        _deux(w, 130.0, t)
        _deux(w, 160.0, t + 1)
        _deux(w, 250.0, t + 2)
    transitions = [r.levelname for r in caplog.records if "non confirme" not in r.getMessage()]
    assert transitions == ["INFO", "WARNING", "ERROR"]


def test_etat_publie_atomiquement(w, tmp_path):
    t = _amorce(w)
    _deux(w, 130.0, t)
    d = json.loads((tmp_path / "hub_mem_palier.json").read_text(encoding="utf-8"))
    assert set(d) == {"ts", "rss_mb", "base_mb", "ratio", "palier", "intentions"}
    assert d["palier"] == "PREFERENCE" and d["base_mb"] == 100.0
    assert list(tmp_path.glob("*.tmp")) == []


def test_fenetre_glissante(w, monkeypatch):
    monkeypatch.setattr(mw, "BASE_FENETRE_S", 100.0)
    for i in range(12):
        w._check(rss=100.0, maintenant=float(i))
    for i in range(12):
        w._check(rss=100.0, maintenant=1000.0 + i)
    assert len(w._echantillons) == 12


def test_gc_et_dump_seulement_sur_demande(w, monkeypatch):
    appels = []
    monkeypatch.setattr(mw.gc, "collect", lambda *a: appels.append(1) or 0)
    t = _amorce(w)
    w._check(rss=250.0, maintenant=t)
    assert appels == [] and not w._tracing
