"""NR 2026-11-24 (garde-fou owner n°2, decision OTLP) : la latence de l'echantillonneur se MESURE.

Critere de bascule Python -> Rust : p99 du tick > 150 ms sous charge (gels GC/GIL), en plus du CPU moyen > 0,8 %.
Avant ce NR, _sampler_loop ne mesurait ni la duree de ses tours ni son retard au reveil : le critere etait
inverifiable. stats_tick() rend p50/p95/p99/max de la duree totale, de la mesure seule et du retard, sur une
fenetre glissante ; un echantillon vide rend des None (UNKNOWN n'est pas 0)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import forge_resource_manager as frm  # noqa: E402


def _vider():
    frm._TICKS_SAMPLER.clear()


def test_fenetre_vide_rend_inconnu():
    _vider()
    s = frm.stats_tick()
    assert s["n"] == 0 and s["total_ms_p99"] is None and s["retard_ms_p99"] is None


def test_p99_et_max_sur_valeurs_connues():
    _vider()
    for i in range(1, 101):  # 1..100 ms
        frm._noter_tick(float(i), float(i) / 2, 0.0)
    s = frm.stats_tick()
    assert s["n"] == 100
    assert s["total_ms_max"] == 100.0
    assert 98.0 <= s["total_ms_p99"] <= 100.0
    assert 49.0 <= s["total_ms_p50"] <= 51.0
    assert s["mesure_ms_max"] == 50.0


def test_un_gel_isole_se_voit_au_max_et_au_retard():
    _vider()
    for _ in range(99):
        frm._noter_tick(5.0, 4.0, 0.0)
    frm._noter_tick(420.0, 4.0, 380.0)  # gel GC : tour long ET reveil en retard
    s = frm.stats_tick()
    assert s["total_ms_max"] == 420.0 and s["retard_ms_max"] == 380.0
    assert s["seuil_bascule_ms"] == 150.0


def test_fenetre_bornee():
    _vider()
    for _ in range(frm._TICKS_SAMPLER.maxlen + 50):
        frm._noter_tick(1.0, 1.0, 0.0)
    assert frm.stats_tick()["n"] == frm._TICKS_SAMPLER.maxlen


def test_la_boucle_publie_la_mesure():
    """Chemin reel : la boucle appelle _noter_tick et publie sampler_tick dans le snapshot."""
    import inspect

    src = inspect.getsource(frm._sampler_loop)
    assert "_noter_tick(" in src and '"sampler_tick"' in src
