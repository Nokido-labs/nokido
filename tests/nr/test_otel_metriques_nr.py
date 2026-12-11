"""NR 2026-11-24 (decision owner OTLP -> OpenObserve, « ne rate plus rien, sans ca l'auto-regulation homeostatique
ne fonctionnera jamais ») : forge_otel_export exporte en METRIQUES OTLP tout ce que le corps mesure deja.

- TOUS les canaux numeriques de la ligne vitale (forge_vitals_channels, palier serie) partent, nommes par SCHEMA :
  aucune liste ecrite a la main, donc un canal ajoute demain part aussi ; non numerique ignore, jamais force a 0.
- sampler_tick (garde-fou owner n2) aplati.
- surfaces : cardinalite BORNEE (services Nokido par nom, top N externes, le reste agrege).
- inerte sans drapeau d'armement ; branche dans l'echantillonneur (_append_vitals_history), pas un second sampler."""
import inspect
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))
sys.path.insert(0, str(RACINE / "app"))
import forge_otel_export as oe  # noqa: E402


def test_aplatir_garde_tout_le_numerique_et_rien_d_autre():
    row = {"ts": 1.0, "ram_pct": 62.9, "cmax": 41, "ior": 0.5, "tdr_recent": 0, "top": [{"n": "x"}],
           "texte": "abc", "vide": None, "drapeau": True}
    snap = {"sampler_tick": {"n": 240, "total_ms_p99": 608.5, "mesure_ms_p99": None}}
    a = oe.aplatir(row, snap)
    assert a["ram_pct"] == 62.9 and a["cmax"] == 41.0 and a["ior"] == 0.5 and a["tdr_recent"] == 0.0
    assert a["drapeau"] == 1.0
    assert a["sampler_tick.total_ms_p99"] == 608.5 and a["sampler_tick.n"] == 240.0
    for absent in ("ts", "top", "texte", "vide", "sampler_tick.mesure_ms_p99"):
        assert absent not in a  # UNKNOWN n'est pas 0


def test_nom_par_schema_et_repli():
    assert oe.nom_metrique("cmax") == "nokido.vitaux.cpu.coeur_max_pct"
    assert oe.nom_metrique("ram_pct") == "nokido.vitaux.ram_pct"
    assert oe.nom_metrique("sampler_tick.total_ms_p99") == "nokido.sampler.tick.total_ms_p99"
    assert oe.unite("nokido.vitaux.cpu.coeur_max_pct") == "%"
    assert oe.unite("nokido.vitaux.io.lecture_mb_s") == "MBy/s"


def test_surfaces_cardinalite_bornee():
    ident = {"10": {"service": "NokidoMCP"}}
    procs = [{"pid": 10, "nom": "python.exe", "prive": 100.0, "rss": 120.0, "cpu_pct": 1.0, "io": 0.0}]
    procs += [{"pid": 100 + i, "nom": "app%d.exe" % i, "prive": float(i), "rss": float(i), "cpu_pct": 0.0, "io": 0.0}
              for i in range(30)]
    s = oe.agreger_surfaces(procs, ident, {}, {}, top_externes=5)
    assert s["service:NokidoMCP"]["process"] == 1 and s["service:NokidoMCP"]["prive_mo"] == 100.0
    externes = [k for k in s if k.startswith("externe:")]
    assert len(externes) == 6 and "externe:autre" in s  # 5 nommes + l'agregat
    assert s["externe:autre"]["process"] == 25
    assert abs(sum(v["prive_mo"] for v in s.values()) - (100.0 + sum(range(30)))) < 1e-6  # rien ne se perd


def test_inerte_sans_armement(monkeypatch):
    monkeypatch.setattr(oe, "metriques_armees", lambda: False)
    oe._METRIQUES.update(provider=None, meter=None, init_en_cours=False)
    oe.publier_vitaux({"ram_pct": 50.0}, {})
    assert oe._METRIQUES["provider"] is None and oe._METRIQUES["dernier"]["ram_pct"] == 50.0


def test_observations_reelles_via_le_sdk(monkeypatch):
    from opentelemetry.sdk.metrics.export import InMemoryMetricReader

    monkeypatch.setattr(oe, "metriques_armees", lambda: True)
    # 09/12 : publier_vitaux demarre le VRAI fil [otel-surfaces] (capteurs natifs) dans le worker -- access
    # violation en CI (run 48186393838). Le test mesure les jauges, pas le fil : fil interdit.
    monkeypatch.setitem(oe._METRIQUES, "fil_permis", False)
    oe._METRIQUES.update(provider=None, meter=None, instruments={}, dernier={}, surfaces={}, panne="",
                         init_en_cours=False)
    lecteur = InMemoryMetricReader()
    assert oe._init_metriques(lecteur=lecteur, fil_surfaces=False)
    oe.publier_vitaux({"ram_pct": 61.5, "cmax": 33}, {"sampler_tick": {"total_ms_p99": 600.0}})
    import time

    oe._METRIQUES["surfaces"] = {"service:NokidoMCP": {"process": 1, "prive_mo": 100.0, "rss_mo": 120.0,
                                                       "cpu_pct": 1.0, "io_mo_s": 0.0}}
    oe._METRIQUES["surfaces_ts"] = time.time()
    noms = {}
    for rm in lecteur.get_metrics_data().resource_metrics:
        for sm in rm.scope_metrics:
            for m in sm.metrics:
                noms[m.name] = [p.value for p in m.data.data_points]
    assert noms["nokido.vitaux.ram_pct"] == [61.5]
    assert noms["nokido.vitaux.cpu.coeur_max_pct"] == [33.0]
    assert noms["nokido.sampler.tick.total_ms_p99"] == [600.0]
    assert noms["nokido.surface.memoire.privee"] == [100.0 * 2**20]


def test_canal_disparu_et_serie_perimee_ne_sont_plus_exportes(monkeypatch):
    """STALE n'est pas une valeur : un canal absent du dernier tour, ou une serie trop vieille, ne part plus."""
    from opentelemetry.sdk.metrics.export import InMemoryMetricReader

    monkeypatch.setattr(oe, "metriques_armees", lambda: True)
    monkeypatch.setitem(oe._METRIQUES, "fil_permis", False)
    oe._METRIQUES.update(provider=None, meter=None, instruments={}, dernier={}, dernier_sonde={}, surfaces={},
                         surfaces_ts=0.0, panne="", init_en_cours=False)
    lecteur = InMemoryMetricReader()
    assert oe._init_metriques(lecteur=lecteur, fil_surfaces=False)
    oe.publier_vitaux({"ram_pct": 61.5, "cmax": 33}, {})
    oe.publier_vitaux({"ram_pct": 60.0}, {})  # cmax a disparu : groupe cpu en panne

    def points():
        d = {}
        lot = lecteur.get_metrics_data()  # None quand AUCUNE observation : c'est le comportement attendu
        for rm in (lot.resource_metrics if lot is not None else []):
            for sm in rm.scope_metrics:
                for m in sm.metrics:
                    d[m.name] = [p.value for p in m.data.data_points]
        return d

    p = points()
    assert p.get("nokido.vitaux.ram_pct") == [60.0]
    assert not p.get("nokido.vitaux.cpu.coeur_max_pct")
    oe._METRIQUES["ts"] -= 10_000  # le sampler s'est tu
    assert not points().get("nokido.vitaux.ram_pct")
    assert not points().get("nokido.surface.memoire.privee")  # jamais collectees : rien, pas des zeros


def test_branche_dans_l_echantillonneur():
    import forge_resource_manager as frm

    assert "publier_vitaux(" in inspect.getsource(frm._append_vitals_history)
