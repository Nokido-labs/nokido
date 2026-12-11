"""NR 22/11 (owner : « encore une alerte de coagulation escalade... l'alerte est sur opencodeglm ») :
l'executeur se RECYCLE volontairement apres chaque tache (`_doit_recycler_apres_tache`, sortie propre, le
superviseur relance) et ecrit `task_executor_<agent>.dernier_recyclage`. Dans la fenetre de respawn, le registre
du superviseur montre `running` + pid mort : `_check_phantom_services` rendait EMBOLIE -> COAGULATION ESCALADE
sev=high (29 escalades OpencodeGlm en 2 jours, logs/coagulation.log).

Contrat : un recyclage volontaire RECENT n'escalade pas ; un recyclage ANCIEN (respawn jamais venu) ou absent
garde l'EMBOLIE (pas de faux calme)."""
import importlib
import os
import time

inv = importlib.import_module("nokido_agent.tools.forge_process_inventory")
pulse = importlib.import_module("nokido_agent.tools.forge_organ_pulse")


def _prevu(tmp_path, age_recyclage_s):
    hb = tmp_path / "task_executor_x.heartbeat"
    hb.write_text("{}", encoding="utf-8")
    vieux = time.time() - 3600
    os.utime(hb, (vieux, vieux))
    if age_recyclage_s is not None:
        marque = tmp_path / "task_executor_x.dernier_recyclage"
        marque.write_text("2026-11-22T19:54:18", encoding="utf-8")
        t = time.time() - age_recyclage_s
        os.utime(marque, (t, t))
    return {"heartbeat": str(hb), "interval_s": 60}


def _statut_pulse(monkeypatch, qualification):
    monkeypatch.setattr(inv, "collect", lambda *a, **k: {
        "fantomes": [{"service": "NokidoTaskExecutorX", "pid_declare": 1, "qualification": qualification}],
        "figes": [], "totaux": {}})
    return pulse._check_phantom_services()


def test_recyclage_recent_qualifie_et_n_escalade_pas(tmp_path, monkeypatch):
    q = inv._qualifier_fantome(_prevu(tmp_path, 30), time.time())
    assert q.startswith("RECYCLAGE"), q
    statut, detail = _statut_pulse(monkeypatch, q)
    assert statut != pulse.EMBOLIE, detail


def test_recyclage_recent_prime_sur_le_lanceur_interactif(tmp_path):
    prevu = dict(_prevu(tmp_path, 30), runAs="interactive")
    assert inv._qualifier_fantome(prevu, time.time()).startswith("RECYCLAGE")


def test_recyclage_ancien_garde_l_embolie(tmp_path, monkeypatch):
    q = inv._qualifier_fantome(_prevu(tmp_path, 3600), time.time())
    assert not q.startswith("RECYCLAGE"), q
    statut, _ = _statut_pulse(monkeypatch, q)
    assert statut == pulse.EMBOLIE


def test_sans_marque_de_recyclage_garde_l_embolie(tmp_path, monkeypatch):
    q = inv._qualifier_fantome(_prevu(tmp_path, None), time.time())
    assert not q.startswith("RECYCLAGE"), q
    statut, _ = _statut_pulse(monkeypatch, q)
    assert statut == pulse.EMBOLIE


def test_melange_un_vrai_fantome_suffit_a_l_embolie(monkeypatch):
    monkeypatch.setattr(inv, "collect", lambda *a, **k: {
        "fantomes": [
            {"service": "A", "pid_declare": 1, "qualification": "RECYCLAGE volontaire il y a 20s"},
            {"service": "B", "pid_declare": 2, "qualification": "mort silencieuse probable : dernier battement il y a 900s"},
        ], "figes": [], "totaux": {}})
    statut, detail = pulse._check_phantom_services()
    assert statut == pulse.EMBOLIE and "B" in detail and "'A'" not in detail.split("|")[0]
