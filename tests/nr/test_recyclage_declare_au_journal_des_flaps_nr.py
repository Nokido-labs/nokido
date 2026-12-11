"""NR 22/11 (owner : alertes flap:NokidoTaskExecutor* a chaque tache) : l'executeur se recycle volontairement
(`_noter_recyclage`) ; le superviseur compte un restart et forge_flap_journal le classait en FLAP. La regulation
dispose deja de l'excuse `forge_flap_journal.noter_sommeil(service)` (fenetre FENETRE_SOMMEIL_S) : le recyclage doit
s'y declarer, sous le NOM DE SERVICE du superviseur retrouve dans proxy_deno/core/services.toml (chemin reel)."""
import importlib
import json
import time

te = importlib.import_module("nokido_agent.tools.forge_task_executor")
fj = importlib.import_module("nokido_agent.app.forge_flap_journal")


def test_service_retrouve_depuis_le_vrai_services_toml():
    f = te.SANDBOX / "task_executor_opencode_glm.dernier_recyclage"
    assert te._service_de_l_executeur(f) == "NokidoTaskExecutorOpencodeGlm"


def test_agent_inconnu_rend_none():
    assert te._service_de_l_executeur(te.SANDBOX / "task_executor_agent_qui_n_existe_pas.dernier_recyclage") is None


def test_recyclage_note_comme_sommeil_au_journal_des_flaps(tmp_path, monkeypatch):
    trace = tmp_path / "regulation_sommeils.json"
    monkeypatch.setattr(fj, "SOMMEIL_TRACE", trace)
    marque = tmp_path / "task_executor_opencode_glm.dernier_recyclage"
    now = time.time()
    te._noter_recyclage(marque, now)
    assert float(marque.read_text(encoding="utf-8")) == now
    sommeils = json.loads(trace.read_text(encoding="utf-8"))
    assert "NokidoTaskExecutorOpencodeGlm" in sommeils
    assert fj._sommeil_recent("NokidoTaskExecutorOpencodeGlm", sommeils, now + 60, None)


def test_crash_apres_la_fenetre_de_respawn_n_est_pas_excuse(tmp_path, monkeypatch):
    """Revue contradictoire AGY 22/11 (6ffc5c126) : l'excuse de 900 s masquait un crash survenant juste apres un
    recyclage (faux calme). L'excuse d'un recyclage ne couvre que la fenetre de respawn (grace, defaut 180 s)."""
    trace = tmp_path / "regulation_sommeils.json"
    monkeypatch.setattr(fj, "SOMMEIL_TRACE", trace)
    monkeypatch.delenv("LAFORGE_RECYCLAGE_GRACE_S", raising=False)
    now = time.time()
    te._noter_recyclage(tmp_path / "task_executor_opencode_glm.dernier_recyclage", now)
    sommeils = json.loads(trace.read_text(encoding="utf-8"))
    assert fj._sommeil_recent("NokidoTaskExecutorOpencodeGlm", sommeils, now + 120, None)
    assert not fj._sommeil_recent("NokidoTaskExecutorOpencodeGlm", sommeils, now + 300, None)
