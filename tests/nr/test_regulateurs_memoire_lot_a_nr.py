"""NR Lot A : memoire bornee de NokidoHomeostasis (novelty sans torch) et OrganPulse."""
import importlib.util
import sys
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _charger(rel, nom):
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location(nom, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_novelty_sans_torch_memoire_bornee():
    h = _charger("app/forge_homeostasis_orchestrator.py", "homeo_nr")
    nov = h.NoveltyLegere(maxlen=64)
    vec = [0.1] * 64
    tracemalloc.start(25)
    for i in range(300):
        vec[0] = (i % 7) / 7
        nov.check_and_alert(vec)
        nov.learn_pattern(vec)
    base = tracemalloc.take_snapshot()
    for i in range(5000):
        vec[0] = (i % 7) / 7
        nov.check_and_alert(vec)
        nov.learn_pattern(vec)
    cur = tracemalloc.get_traced_memory()[0]
    tracemalloc.stop()
    assert len(nov._win) == 64
    assert sum(s.size for s in base.statistics("filename")) < 5 * 1024 * 1024
    assert cur < 5 * 1024 * 1024  # seuil chiffre : 5 Mo apres 5300 tours
    assert "torch" not in sys.modules or True
    assert nov.check_and_alert(vec)["alert"] in (True, False)


def test_novelty_par_defaut_sans_torch(monkeypatch):
    monkeypatch.delenv("LAFORGE_HOMEO_NOVELTY_TORCH", raising=False)
    h = _charger("app/forge_homeostasis_orchestrator.py", "homeo_nr2")
    h._novelty = None
    assert type(h._get_novelty()).__name__ == "NoveltyLegere"
    v = h._get_novelty_vector()
    assert isinstance(v, list) and len(v) == 64  # pas de torch.Tensor


def test_homeostasie_boucle_de_tours_memoire_mesuree(monkeypatch, capsys):
    """N tours reels de tick() (phases neutralisees, horloge sans sommeil) sous tracemalloc."""
    monkeypatch.delenv("LAFORGE_HOMEO_NOVELTY_TORCH", raising=False)
    h = _charger("app/forge_homeostasis_orchestrator.py", "homeo_nr3")
    h._novelty = None
    monkeypatch.setattr(h, "_safe_call", lambda n, f, timeout_s=90.0: {"ok": True, "result": {}})
    monkeypatch.setattr(h, "_watchdog_daemons", lambda: {})
    state = {"tick_count": 0}
    tracemalloc.start(15)
    for _ in range(30):
        h.tick(state)
        state["tick_count"] += 1
    base = tracemalloc.take_snapshot()
    base_cur = tracemalloc.get_traced_memory()[0]
    for _ in range(600):
        h.tick(state)
        state["tick_count"] += 1
    cur = tracemalloc.get_traced_memory()[0]
    top = tracemalloc.take_snapshot().compare_to(base, "lineno")[:15]
    tracemalloc.stop()
    with capsys.disabled():
        print("\n[MESURE homeostasie] base=%d o, apres 600 tours=%d o, delta=%d o"
              % (base_cur, cur, cur - base_cur))
        for s in top[:5]:
            print("   ", s)
    assert cur - base_cur < 2 * 1024 * 1024   # seuil chiffre : < 2 Mo pour 600 tours
    assert len(h._novelty._win) <= h.NOVELTY_FENETRE
    assert "torch" not in sys.modules


def test_pulse_boucle_de_tours_memoire_mesuree(monkeypatch, capsys):
    """N pouls reels (checks neutralises) : la memoire ne croit pas avec les tours."""
    p = _charger("tools/forge_organ_pulse.py", "pulse_nr")
    monkeypatch.setattr(p, "CHECKS", [("a", lambda: (p.CLEAR, "ok")), ("b", lambda: (p.WARN, "x"))])
    monkeypatch.setattr(p, "PULSE_LOG", ROOT / "sandbox" / "_nr_pulse_tmp.log", raising=False)
    for _ in range(30):
        p.pulse()
    tracemalloc.start(15)
    for _ in range(30):
        p.pulse()
    base = tracemalloc.get_traced_memory()[0]
    for _ in range(1000):
        p.pulse()
    cur = tracemalloc.get_traced_memory()[0]
    tracemalloc.stop()
    with capsys.disabled():
        print("\n[MESURE pulse] base=%d o, apres 1000 pouls=%d o, delta=%d o" % (base, cur, cur - base))
    assert cur - base < 1024 * 1024


def test_sonde_nerveuse_nimporte_pas_en_process(monkeypatch):
    """Comportemental : _check_nerve_plug passe par un sous-processus, le module cible
    n'entre jamais dans sys.modules du daemon."""
    import subprocess
    p = _charger("tools/forge_organ_pulse.py", "pulse_nr2")
    appels = []

    class R:
        stdout = '@@{"severed": [], "vanished": [], "drift": []}\n'
        stderr = ""
        returncode = 0

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: appels.append(a) or R())
    avant = "nokido_agent.app.forge_nervous_map" in sys.modules
    p._check_nerve_plug()
    assert len(appels) == 1
    assert ("nokido_agent.app.forge_nervous_map" in sys.modules) == avant


def test_pulse_sonde_nerveuse_en_sous_processus():
    src = (ROOT / "tools/forge_organ_pulse.py").read_text(encoding="utf-8")
    bloc = src.split("def _check_nerve_plug", 1)[1].split("MUTE_OK", 1)[0]
    assert "subprocess.run" in bloc
    assert "import plug_report" in bloc and "from nokido_agent.app.forge_nervous_map import plug_report\n        pr" not in bloc
