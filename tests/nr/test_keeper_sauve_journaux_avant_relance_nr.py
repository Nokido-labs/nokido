"""NR 30/11 (owner « ok » au correctif) : Docker Desktop RÉÉCRIT ses journaux host (com.docker.backend.exe.log, monitor.log…)
à chaque redémarrage — les 4 morts de la nuit du 30/11 n'ont laissé AUCUNE trace (cause ILLISIBLE). Contrat :
(1) `_sauver_journaux_docker` copie log/host/*.log, sans rien supprimer, sous un dossier horodaté ;
(2) `_launch_docker_desktop` sauve AVANT de relancer ; un échec de sauvegarde ne bloque jamais la relance ;
(3) plafond de copies atteint -> aucune nouvelle copie (jamais de purge automatique).
"""
import sys
from pathlib import Path

_R = Path(__file__).resolve().parents[2]
for _p in (str(_R / "tools"), str(_R)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import forge_docker_keeper as K  # noqa: E402


def _faux_host(tmp_path):
    host = tmp_path / "Docker" / "log" / "host"
    host.mkdir(parents=True)
    (host / "com.docker.backend.exe.log").write_text("mort de la VM", encoding="utf-8")
    (host / "monitor.log").write_text("monitor", encoding="utf-8")
    return host


def test_sauvegarde_copie_les_journaux_sans_rien_supprimer(tmp_path, monkeypatch):
    host = _faux_host(tmp_path)
    monkeypatch.setattr(K, "_journal_docker_desktop", lambda: host / "com.docker.backend.exe.log")
    d = K._sauver_journaux_docker("test", _dest_racine=tmp_path / "crash")
    assert d is not None and sorted(p.name for p in d.iterdir()) == ["com.docker.backend.exe.log", "monitor.log"]
    assert (host / "monitor.log").exists()


def test_relance_sauve_avant_de_lancer_et_n_est_pas_bloquee(tmp_path, monkeypatch):
    ordre = []
    monkeypatch.setattr(K.os.path, "exists", lambda p: True)
    monkeypatch.setattr(K, "_own_session_id", lambda: None)
    monkeypatch.setattr(K, "_active_console_session_id", lambda: 1)
    monkeypatch.setattr(K, "_audit", lambda *a, **k: None)
    monkeypatch.setattr(K, "_marquer_lancement_keeper", lambda: None)

    def _sauve(*a, **k):
        ordre.append("sauve")
        raise OSError("disque plein")       # un echec de sauvegarde ne bloque jamais la relance

    monkeypatch.setattr(K, "_sauver_journaux_docker", _sauve)
    monkeypatch.setattr(K.subprocess, "Popen", lambda *a, **k: ordre.append("lance"))
    assert K._launch_docker_desktop() is True
    assert ordre == ["sauve", "lance"]


def test_plafond_atteint_aucune_copie_ni_purge(tmp_path, monkeypatch):
    host = _faux_host(tmp_path)
    monkeypatch.setattr(K, "_journal_docker_desktop", lambda: host / "com.docker.backend.exe.log")
    racine = tmp_path / "crash"
    for i in range(K._PLAFOND_COPIES_DOCKER):
        (racine / ("ancien_%02d" % i)).mkdir(parents=True)
    assert K._sauver_journaux_docker("test", _dest_racine=racine) is None
    assert sum(1 for _ in racine.iterdir()) == K._PLAFOND_COPIES_DOCKER
