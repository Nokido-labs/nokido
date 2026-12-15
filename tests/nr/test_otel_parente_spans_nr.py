"""NR observabilite 12/12 (texte owner « Confrontation avec le reel », constats verifies dans le code) :
  1. `forge_otel_export.export_span` creait un span OTel NEUF a l'export (ids aleatoires, duree en attribut) : la
     parente span_id/parent_id d'audit.db se perdait, Jaeger ne pouvait pas reconstruire l'arbre ;
  2. `forge_span` n'avait qu'un NR d'appui (chargement seul) ; il ne transmettait ni span_id ni parent_id.
Contrat : le span exporte PORTE le trace_id, le span_id et le parent Nokido (W3C) et ses horodatages reels ; un
trace_id non W3C (« system ») reste exporte, sans planter ; forge_span imbrique et transmet la parente.
"""
import pytest

oe = pytest.importorskip("nokido_agent.tools.forge_otel_export")
pytest.importorskip("opentelemetry.sdk.trace")

from opentelemetry.sdk.trace import TracerProvider  # noqa: E402
from opentelemetry.sdk.trace.export import SimpleSpanProcessor  # noqa: E402
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter  # noqa: E402

T = "4bf92f3577b34da6a3ce929d0e0e4736"
S1, S2 = "00f067aa0ba902b7", "b7ad6b7169203331"


@pytest.fixture
def capture(monkeypatch):
    exp = InMemorySpanExporter()
    prov = TracerProvider(id_generator=oe._generateur_ids())
    prov.add_span_processor(SimpleSpanProcessor(exp))
    monkeypatch.setattr(oe, "_get_tracer", lambda: prov.get_tracer("nr"))
    return exp


def test_le_span_exporte_porte_ids_parent_et_horodatages(capture):
    oe.export_span("racine", T, span_id=S1, start_ns=1_000, end_ns=5_000)
    oe.export_span("enfant", T, span_id=S2, parent_id=S1, start_ns=2_000, end_ns=3_000)
    racine, enfant = capture.get_finished_spans()
    assert racine.context.trace_id == int(T, 16) and racine.context.span_id == int(S1, 16)
    assert racine.parent is None
    assert enfant.context.trace_id == int(T, 16) and enfant.context.span_id == int(S2, 16)
    assert enfant.parent is not None and enfant.parent.span_id == int(S1, 16)
    assert (enfant.start_time, enfant.end_time) == (2_000, 3_000)


def test_trace_non_w3c_reste_exporte_sans_planter(capture):
    oe.export_span("sys", "system", span_id="pas-hex", parent_id="")
    (s,) = capture.get_finished_spans()
    assert s.attributes["nokido.trace_id"] == "system"
    assert s.context.span_id != 0


def test_ids_forces_ne_fuient_pas_sur_le_span_suivant(capture):
    oe.export_span("a", T, span_id=S1)
    oe.export_span("b", "system")
    a, b = capture.get_finished_spans()
    assert b.context.span_id != int(S1, 16) and b.context.trace_id != int(T, 16)


def test_le_tracer_reel_utilise_le_generateur_nokido(monkeypatch):
    """Comportement (CI-HERM-SOURCE-002) : le TracerProvider que _get_tracer construit porte le generateur Nokido.
    Collecteur suppose joignable (etat sonde force), provider global capture au lieu d'etre installe."""
    from opentelemetry import trace as _trace
    ep = "http://127.0.0.1:9"
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", ep)
    for nom, val in (("_tracer", None), ("_sdk_inerte", False), ("_probe_state", True), ("_probe_endpoint", ep)):
        monkeypatch.setattr(oe, nom, val, raising=False)
    monkeypatch.setattr(oe, "_etat_frais", lambda *_a, **_k: True)
    vus = []
    monkeypatch.setattr(_trace, "set_tracer_provider", vus.append)
    assert oe._get_tracer() is not None
    (prov,) = vus
    try:
        assert type(prov.id_generator).__name__ == "_GenerateurNokido"
    finally:
        prov.shutdown()


def test_forge_span_imbrique_et_transmet_la_parente(monkeypatch):
    fs = pytest.importorskip("nokido_agent.app.forge_span")
    al = pytest.importorskip("nokido_agent.app.forge_audit_log")
    persistes, exportes = [], []
    monkeypatch.setattr(al, "persist", lambda name, **kw: persistes.append((name, kw)))
    monkeypatch.setattr(oe, "export_span", lambda name, trace_id, **kw: exportes.append((name, kw)))
    with fs.span("externe") as externe:
        with fs.span("interne") as interne:
            assert fs.current_span_id() == interne
    par_nom = {n: kw for n, kw in persistes}
    assert par_nom["interne"]["parent_id"] == externe
    assert not par_nom["externe"]["parent_id"]
    exp = {n: kw for n, kw in exportes}
    assert exp["interne"]["span_id"] == interne and exp["interne"]["parent_id"] == externe
    assert exp["interne"]["start_ns"] <= exp["interne"]["end_ns"]
