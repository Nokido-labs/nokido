"""NR 03/12 (owner : « le rythme du pouls est trop lent ! » puis « caler le pouls sur les ticks ») : le worker de
veille bat au TICK DU COEUR via `forge_heartbeat.Cadence`, jamais par un timer ou un thread a lui.

Mesure 03/12 : le pouls ne s'ecrivait qu'a la FIN d'un tour `execute_pending`. Relance 14:24:26, premier tour long
-> fichier de pouls vieux de 5646 s, processus vivant, flap « uptime_recule ». Premier correctif (thread a 15 s)
REFAIT l'erreur du 03/09 (« sept pacemakers qui derivent ») : retire. Contrat : `tour()` declare
`travail_en_cours` et bat AVANT le travail (occupe != fige) ; `dormir()` bat en fin de tick, periode imposee par le
coeur ; la pause endocrinienne bat aussi (pause != mort)."""
from __future__ import annotations

import importlib.util
import inspect
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("forge_watch_agent_worker_nr_pouls",
                                               ROOT / "tools" / "forge_watch_agent_worker.py")
w = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(w)


def test_le_worker_bat_au_rythme_de_cadence():
    from nokido_agent.app.forge_heartbeat import Cadence

    c = w._cadence()
    assert isinstance(c, Cadence)
    assert c.nom == "watch_agent_worker"  # -> sandbox/watch_agent_worker.heartbeat (services.toml)
    assert c.cycle_s == w.INTERVAL_S
    assert c.tick_s <= w.INTERVAL_S


def test_l_entree_en_travail_est_publiee_avant_le_travail(tmp_path, monkeypatch):
    from nokido_agent.app import forge_heartbeat as fh

    monkeypatch.setattr(fh, "_ROOT", tmp_path)
    monkeypatch.setattr(fh.Cadence, "_accorder", lambda self: None)
    c = w._cadence()
    assert c.tour() is True  # premier tour : le travail est du
    etat = json.loads((tmp_path / "sandbox" / "watch_agent_worker.heartbeat").read_text(encoding="utf-8"))
    assert etat["travail_en_cours"] is True and etat["pid"]


def test_le_pouls_bat_a_chaque_tick_pendant_un_travail_long():
    """Mesure 03/12 14:34-14:40 : 1 seul battement en 180 s pendant un execute_pending long (pid 20236)."""
    import asyncio

    class _Cad:
        tick_s = 0.05
        battements = 0

        def pouls_de_tick(self):
            self.battements += 1

    cad = _Cad()
    rendu = asyncio.run(w._travailler_en_battant(cad, asyncio.sleep(0.32, result="fini")))
    assert rendu == "fini"
    assert cad.battements >= 4, cad.battements


def test_pouls_de_tick_publie_un_travail_qui_dure(tmp_path, monkeypatch):
    import time
    from nokido_agent.app import forge_heartbeat as fh

    monkeypatch.setattr(fh, "_ROOT", tmp_path)
    monkeypatch.setattr(fh.Cadence, "_accorder", lambda self: None)
    c = w._cadence()
    assert c.tour() is True
    time.sleep(0.05)
    c.pouls_de_tick()
    etat = json.loads((tmp_path / "sandbox" / "watch_agent_worker.heartbeat").read_text(encoding="utf-8"))
    assert etat["travail_en_cours"] is True and etat["travail_depuis_s"] > 0


def test_cliquet_pas_de_pacemaker_propre():
    src = inspect.getsource(w)
    boucle = inspect.getsource(w._loop)
    assert "threading.Thread" not in src, "un thread de battement = un pacemaker de plus (doctrine 03/09)"
    assert "HEARTBEAT.write_text" not in src, "le pouls passe par beat_daemon, chemin unique"
    assert boucle.count("cad.dormir") >= 2, "fin de tick ET pause endocrinienne doivent battre"
    assert "cad.tour()" in boucle
    assert "_travailler_en_battant(cad, executor.execute_pending())" in boucle, "un tour long refigerait le pouls"
    assert "await asyncio.sleep(1)" not in boucle, "l'attente fixe de 30 s sans pouls est revenue"
