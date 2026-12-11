"""NR 16/11 : un job `run_job` (enfant du hub) n'est plus etiquete comme le hub dans l'attribution RAM.

Mesure : le docset Go (forge_docset_ingest, pid 20056, enfant de l'enveloppe de job 9132, elle-meme enfant du hub) tenait
5,3 a 7 Go ; `attribuer_pression` le rangeait sous « NokidoMCP 7,02 Go » parce que l'etiquette remontait les parents
jusqu'au premier service du registre. Sur ce faux signal, le hub a ete redemarre pour rien (ordre-770ac90909b3).
L'identite PROUVEE du processus (job, battement, parente) passe avant l'organe ancetre.
"""
import sys
import types

from nokido_agent.app import forge_resource_manager as frm

Go = 1024 ** 3


class _Mem:
    def __init__(self, gb):
        self.private = gb * Go
        self.rss = gb * Go


class _Proc:
    def __init__(self, pid, ppid, nom, gb):
        self.info = {"pid": pid, "ppid": ppid, "name": nom}
        self._gb = gb

    def memory_info(self):
        return _Mem(self._gb)

    def num_handles(self):
        return 10


def test_job_enfant_du_hub_etiquete_par_son_identite(monkeypatch):
    procs = [_Proc(100, 4, "python.exe", 0.5),      # hub (registre)
             _Proc(200, 100, "python.exe", 0.01),   # enveloppe du job
             _Proc(300, 200, "python.exe", 5.0)]    # forge_docset_ingest.py Go
    monkeypatch.setattr(frm.psutil, "process_iter", lambda attrs=None: iter(procs))
    faux = types.ModuleType("forge_service_rss_watch")
    faux._registre = lambda: {"NokidoMCP": 100}
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_service_rss_watch", faux)
    monkeypatch.setattr(frm, "_identites_corps", lambda procs: {
        200: {"identite": "job:job_abda1da82dcd", "preuve": "job"},
        300: {"identite": "job:job_abda1da82dcd", "preuve": "parente"}})
    monkeypatch.setattr(frm, "_perf_systeme", lambda: {})
    monkeypatch.setattr(frm, "_verser_hist_handles", lambda *a, **k: None)
    monkeypatch.setattr(frm, "_proposer_remedes_hors_corps", lambda *a, **k: None)
    out = frm.attribuer_pression(force=True)
    top = out["top_soi"][0]
    assert "NokidoMCP" not in top["organe"], "le job de 5 Go est encore impute au hub : %s" % out["top_soi"]
    assert "job_abda1da82dcd" in top["organe"] and top["gb"] >= 5.0
    hub = [t for t in out["top_soi"] if t["organe"] == "NokidoMCP"]
    assert hub and hub[0]["gb"] < 1.0, out["top_soi"]
