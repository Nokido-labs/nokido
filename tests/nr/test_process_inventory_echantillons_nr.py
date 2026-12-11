"""NR hermetiques de l'echantillonneur RAM de tools/forge_process_inventory.py (faux psutil, aucune lecture reelle).

Contrat : psutil rend des OCTETS -> toujours des Mo (octets / 1e6, 1 decimale), sans heuristique ; valeur absente ou
refusee = "ILLISIBLE" (jamais 0, jamais None, jamais un nombre devine) ; une seule cle francaise par grandeur.
"""

import importlib.util
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _charger():
    spec = importlib.util.spec_from_file_location("fpi_echantillons", ROOT / "tools" / "forge_process_inventory.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _AccessDenied(Exception):
    pass


def _faux_psutil(monkeypatch, table):
    """table : pid -> dict(create_time, private, wset, uss, cpu, io) ; uss=None => AccessDenied."""

    class Proc:
        def __init__(self, pid):
            if pid not in table:
                raise _AccessDenied(pid)
            self.d = table[pid]

        def create_time(self):
            return self.d["create_time"]

        def memory_full_info(self):
            if self.d.get("refuse"):
                raise _AccessDenied(self.d)
            return types.SimpleNamespace(private=self.d["private"], wset=self.d["wset"], uss=self.d["uss"])

        def cpu_times(self):
            return types.SimpleNamespace(user=self.d["cpu"], system=0.0)

        def io_counters(self):
            return types.SimpleNamespace(read_bytes=self.d["io"], write_bytes=0)

    mod = types.ModuleType("psutil")
    mod.Process = Proc
    mod.AccessDenied = _AccessDenied
    monkeypatch.setitem(sys.modules, "psutil", mod)


def _rapport():
    return {
        "identifies": {"10": {"pid": 10, "service": "NokidoOllama", "ppid": 1}},
        "herites": {"11": {"service": "NokidoOllama", "via_parent": "NokidoOllama", "ppid": 10}},
    }


def _table(**surcharge):
    base = {"create_time": 1000.0, "private": 512_000, "wset": 2_000_000, "uss": 1_500_000, "cpu": 1.0, "io": 100}
    base.update(surcharge)
    return {10: dict(base), 11: dict(base, private=1_000_000)}


def test_octets_vers_mo_exact():
    m = _charger()
    v = m._octets_vers_mo(512_000)
    assert v == 0.5 and isinstance(v, float)
    assert m._octets_vers_mo(None) == "ILLISIBLE"


def test_valeur_refusee_illisible_pas_zero(monkeypatch):
    m = _charger()
    _faux_psutil(monkeypatch, _table(refuse=True))
    ech = m.echantillonner(_rapport(), now=1060.0)
    for p in ech["processus"]:
        assert p["uss_mo"] == "ILLISIBLE"
        assert p["memoire_privee_mo"] == "ILLISIBLE"
        assert p["working_set_mo"] == "ILLISIBLE"


def test_enfant_rattache_au_parent_et_unites(monkeypatch):
    m = _charger()
    _faux_psutil(monkeypatch, _table())
    ech = m.echantillonner(_rapport(), now=1060.0)
    par_pid = {p["pid"]: p for p in ech["processus"]}
    assert par_pid[10]["enfants"] == [11]
    assert par_pid[11]["via_parent"] == "NokidoOllama" and par_pid[11]["ppid"] == 10
    assert par_pid[10]["memoire_privee_mo"] == 0.5
    assert par_pid[10]["age_s"] == 60.0


def test_cles_uniques_francaises(monkeypatch):
    m = _charger()
    _faux_psutil(monkeypatch, _table())
    ech = m.echantillonner(_rapport(), now=1060.0)
    assert "processus" in ech and "processes" not in ech
    for p in ech["processus"]:
        assert "uss_mo" in p and "uss" not in p
        assert len(p) == len(set(p))


def test_deltas_depuis_echantillon_precedent(monkeypatch):
    m = _charger()
    _faux_psutil(monkeypatch, _table())
    premier = m.echantillonner(_rapport(), now=1060.0)
    assert premier["processus"][0]["delta_cpu_s"] == "ILLISIBLE"  # pas de precedent : pas de delta invente
    _faux_psutil(monkeypatch, _table(cpu=3.5, io=400))
    second = m.echantillonner(_rapport(), precedent=premier, now=1070.0)
    p10 = next(p for p in second["processus"] if p["pid"] == 10)
    assert p10["delta_cpu_s"] == 2.5 and p10["delta_io_octets"] == 300


def test_etiquette_situation():
    m = _charger()
    e = m.etiqueter_situation
    assert e({"ram_pct": 50, "taches_running": {}, "jobs_en_vol": 0, "delta_cpu_sidecar_s": 0.0,
              "delta_cpu_embedder_s": 0.0, "refus_admission": 0}) == "repos"
    assert e({"ram_pct": 50, "taches_running": {"A": 1}, "jobs_en_vol": 1, "delta_cpu_sidecar_s": 0.0,
              "delta_cpu_embedder_s": 0.0, "refus_admission": 0}) == "tache locale"
    assert e({"ram_pct": 50, "taches_running": {"A": 1, "B": 1}, "jobs_en_vol": 2, "delta_cpu_sidecar_s": 0.0,
              "delta_cpu_embedder_s": 0.0, "refus_admission": 0}) == "multi-CLI"
    assert e({"ram_pct": 50, "taches_running": {}, "jobs_en_vol": 0, "delta_cpu_sidecar_s": 2.0,
              "delta_cpu_embedder_s": 0.0, "refus_admission": 0}) == "RAG actif"
    assert e({"ram_pct": 50, "taches_running": {"A": 1}, "jobs_en_vol": 1, "delta_cpu_sidecar_s": 0.0,
              "delta_cpu_embedder_s": 0.0, "refus_admission": 2}) == "pression"
    # observables muets : INCERTAIN, jamais « repos »
    assert e({"ram_pct": None, "taches_running": None, "jobs_en_vol": None, "delta_cpu_sidecar_s": None,
              "delta_cpu_embedder_s": None, "refus_admission": None}) == "INCERTAIN"


def test_sortie_bornee(tmp_path):
    m = _charger()
    sortie = tmp_path / "ech.jsonl"
    for i in range(10):
        m.ecrire_echantillon(sortie, {"i": i}, plafond=4)
    lignes = [json.loads(x) for x in sortie.read_text(encoding="utf-8").splitlines()]
    assert [x["i"] for x in lignes] == [6, 7, 8, 9]
