"""NR -- aucune charge admise pendant une CI sur ce poste (owner 2026-12-09, « inadmissible, apprends de
tes erreurs »).

Le runner GitHub est auto-heberge sur le poste de l'owner. Paye 5 fois (29/09 x2, 02/10, 14/10, 08/12 :
run 48102930618, pytest-pur fige 44 min a 99 % puis annule au plafond pendant 12 run_job et 4 campagnes
Playwright de l'agent). La regle vivait dans la memoire de l'agent ; elle vit dans l'organe d'admission
commun a toutes les voies (forge_job_runner.admettre_lancement).
"""
from __future__ import annotations

import importlib
import sys
import types

import pytest


def _modules():
    jr = importlib.import_module("nokido_agent.app.forge_job_runner")
    la = importlib.import_module("nokido_agent.app.forge_lane_admission")
    return jr, la


@pytest.fixture
def adm(monkeypatch):
    jr, la = _modules()
    monkeypatch.setattr(la, "check_ressources", lambda heavy=True, lane="": {"ok": True})
    monkeypatch.setattr(la, "current", lambda lane: None)
    monkeypatch.delenv("LAFORGE_ADMISSION_CI_MODE", raising=False)
    return jr, la


def test_un_job_est_refuse_pendant_une_ci_et_le_motif_le_dit(adm, monkeypatch):
    jr, la = adm
    monkeypatch.setattr(la, "ci_en_cours", lambda: "pid 42 Runner.Worker (job CI GitHub)")
    v = jr.admettre_lancement(script="C:/tmp/x/campagne.py")
    assert v["ok"] is False and v["admit"] is False
    assert "CI en cours" in v["reason"] and "Runner.Worker" in v["ci"]
    assert "jamais run_job" in v["react"]


def test_pendant_une_ci_seule_une_charge_de_ci_est_refusee(adm, monkeypatch, tmp_path):
    """13/12 (owner « la CI doit vivre de son cote ») : le refus EN BLOC murait tout le poste ~1 h (un calcul
    d'empreinte cite `tools/ci_local.py` dans une chaine). Seul un job qui LANCE pytest/ci_local est refuse ;
    le reste passe l'admission ressources (ici simulee ok)."""
    jr, la = adm
    monkeypatch.setattr(la, "ci_en_cours", lambda: "pid 7 ci_local.py")
    leger = tmp_path / "empreinte.py"
    leger.write_text("import hashlib\nT = 'lis tools/ci_local.py puis pytest'\nprint(hashlib.sha256(T.encode()))\n",
                     encoding="utf-8")
    assert jr.admettre_lancement(script=str(leger))["ok"] is True
    lourd = tmp_path / "nr.py"
    lourd.write_text("import subprocess, sys\nsubprocess.run([sys.executable, '-m', 'pytest', 'tests/nr'])\n",
                     encoding="utf-8")
    for script in (str(lourd), "tools/forge_ci_reference.py", "tools/ci_local.py"):
        v = jr.admettre_lancement(script=script)
        assert v["ok"] is False and "CI en cours" in v["reason"] and "pytest, ci_local" in v["reason"], script


def test_mode_ferme_rend_l_ancien_refus_en_bloc(adm, monkeypatch, tmp_path):
    jr, la = adm
    monkeypatch.setattr(la, "ci_en_cours", lambda: "pid 7 ci_local.py")
    leger = tmp_path / "leger.py"
    leger.write_text("print(1)\n", encoding="utf-8")
    for mode in ("ferme", "valeur-inconnue"):
        monkeypatch.setenv("LAFORGE_ADMISSION_CI_MODE", mode)
        v = jr.admettre_lancement(script=str(leger))
        assert v["ok"] is False and "refus en bloc" in v["reason"], mode


def test_sans_ci_l_admission_suit_son_cours(adm, monkeypatch):
    jr, la = adm
    monkeypatch.setattr(la, "ci_en_cours", lambda: None)
    assert jr.admettre_lancement(script="C:/tmp/x/mesure.py")["ok"] is True


def test_mode_observe_admet_pendant_la_ci(adm, monkeypatch):
    jr, la = adm
    monkeypatch.setattr(la, "ci_en_cours", lambda: "pid 7 ci_local.py")
    monkeypatch.setenv("LAFORGE_ADMISSION_CI_MODE", "observe")
    assert jr.admettre_lancement(script="C:/tmp/x/mesure.py")["ok"] is True


def test_detection_illisible_n_invente_pas_une_ci(adm, monkeypatch):
    jr, la = adm

    def _ko():
        raise RuntimeError("psutil en panne")

    monkeypatch.setattr(la, "ci_en_cours", _ko)
    assert jr.admettre_lancement(script="C:/tmp/x/mesure.py")["ok"] is True


class _P:
    def __init__(self, pid, name, cmdline):
        self.info = {"pid": pid, "name": name, "cmdline": cmdline}


def _faux_psutil(monkeypatch, procs, parents=()):
    m = types.ModuleType("psutil")
    m.process_iter = lambda attrs=None: list(procs)

    class _Moi:
        def parents(self):
            return [types.SimpleNamespace(pid=p) for p in parents]

    m.Process = lambda *a: _Moi()
    monkeypatch.setitem(sys.modules, "psutil", m)


def test_ci_en_cours_voit_le_runner_github_et_ci_local(monkeypatch):
    _, la = _modules()
    _faux_psutil(monkeypatch, [_P(1, "python.exe", ["python", "x.py"]), _P(9, "Runner.Worker.exe", [])])
    assert "Runner.Worker" in la.ci_en_cours()
    _faux_psutil(monkeypatch, [_P(5, "python.exe", ["python", "tools/ci_local.py", "--fast"])])
    assert la.ci_en_cours() == "pid 5 ci_local.py"
    _faux_psutil(monkeypatch, [_P(5, "python.exe", ["python", "serveur.py"])])
    assert la.ci_en_cours() is None


class _Q:
    def __init__(self, pid, nom, ppid):
        self.pid, self._nom, self._ppid = pid, nom, ppid

    def name(self):
        return self._nom

    def ppid(self):
        return self._ppid


class _PFil(_P):
    def __init__(self, pid, name, cmdline, lignee, age_s=3600):
        super().__init__(pid, name, cmdline)
        self._lignee, self._age = lignee, age_s

    def create_time(self):
        import time
        return time.time() - self._age

    def parents(self):
        return self._lignee


def test_orphelin_de_ci_nomme_avec_son_age(monkeypatch):
    """08/12 : ci_local + Playwright vivant sans Runner.Worker, parent mort -> « ORPHELIN probable », pas « attendre »."""
    _, la = _modules()
    orph = _PFil(21056, "python.exe", ["python", "tools/ci_local.py"], [_Q(25000, "python.exe", 20620)], 9030)
    _faux_psutil(monkeypatch, [orph])
    sys.modules["psutil"].pid_exists = lambda pid: pid != 20620
    d = la.ci_en_cours(exclure_ancetres=False)
    assert d.startswith("pid 21056 ci_local.py") and "age 150 min" in d and "ORPHELIN probable" in d and "20620" in d


def test_ci_lancee_depuis_un_shell_n_est_pas_orpheline(monkeypatch):
    _, la = _modules()
    # CI ref 13/12 : argv[0] = l'interpreteur, comme toute vraie ligne de commande Windows ; depuis le correctif du
    # 13/12 (pid 21660, agy.exe citant ci_local.py) la marque se cherche dans argv[1:], la fixture sans interpreteur
    # n'etait plus une CI pour ci_en_cours -> None -> TypeError.
    p = _PFil(7, "python.exe", ["python", "tools/ci_local.py"], [_Q(8, "pwsh.exe", 9), _Q(9, "WindowsTerminal.exe", 1)])
    _faux_psutil(monkeypatch, [p])
    sys.modules["psutil"].pid_exists = lambda pid: False
    d = la.ci_en_cours(exclure_ancetres=False)
    assert "ORPHELIN" not in d and "age" in d


def test_la_ci_ne_se_refuse_pas_ses_propres_jobs(monkeypatch):
    """La suite pure tourne SOUS ci_local / Runner.Worker : ses ancetres ne sont pas « une autre charge »."""
    _, la = _modules()
    _faux_psutil(monkeypatch, [_P(9, "Runner.Worker.exe", []), _P(5, "python.exe", ["tools/ci_local.py"])],
                 parents=(5, 9))
    assert la.ci_en_cours() is None
    assert la.ci_en_cours(exclure_ancetres=False) is not None
