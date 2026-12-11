"""23/11 owner : « pourquoi graphiquement on ne voit toujours rien sur la vue postale ? si ca passe bien par le hub,
afficher les flux devrait etre simple ». Cause : forge_swarm_bus est IN-PROCESS ; forge_postal._emit publie depuis les
executeurs et delegues (autres processus) -> la vue live du hub (/api/swarm/stream, subscribe()) ne les recevait
jamais, alors que chaque evenement est deja ecrit dans le miroir JSONL `sandbox/reflexion.jsonl`. Contrat : un abonne
recoit aussi ce qu'un AUTRE processus publie, et jamais deux fois ce que son propre processus publie."""
# pylint: disable=wrong-import-position,import-error
import json
import os
import queue
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_swarm_bus as B  # noqa: E402


def _attendre(q, pred, delai=6.0):
    fin = time.time() + delai
    vus = []
    while time.time() < fin:
        try:
            ev = json.loads(q.get(timeout=0.3))
        except queue.Empty:
            continue
        vus.append(ev)
        if pred(ev):
            return ev, vus
    return None, vus


def _etat_vierge(monkeypatch):
    """23/11 : un test precedent (ex. test_chat_postal_trames_m2m) laisse un relais demarre et un anneau rempli ;
    l'echec dependait de l'ORDRE des tests. Chaque test part d'un relais neuf et d'un anneau vide."""
    monkeypatch.setattr(B, "_RELAIS", None)
    monkeypatch.setattr(B, "_RING", [])


@pytest.mark.timeout(90)  # sous-processus a 30 s : borne pytest exigee par test_cliquet_appels_non_bornes
def test_abonne_recoit_un_evenement_publie_par_un_autre_processus(tmp_path, monkeypatch):
    _etat_vierge(monkeypatch)
    miroir = tmp_path / "reflexion.jsonl"
    miroir.write_text("", encoding="utf-8")
    monkeypatch.setattr(B, "_REFLEX_LOG", str(miroir))
    B._mirror_close()
    q = B.subscribe()
    try:
        code = ("import sys; sys.path[:0]=[%r]; import forge_swarm_bus as B; "
                "B.publish('lettre', {'de': 'NR'}, topic='postal')" % str(ROOT / "app"))
        env = dict(os.environ, NOKIDO_SWARM_MIRROR=str(miroir), PYTHONNOUSERSITE="1")
        subprocess.run([sys.executable, "-c", code], check=True, env=env, timeout=30)
        ev, vus = _attendre(q, lambda e: e.get("topic") == "postal" and e.get("kind") == "lettre")
        assert ev is not None, vus
    finally:
        B.unsubscribe(q)
        B._mirror_close()


def test_evenement_du_meme_processus_n_arrive_qu_une_fois(tmp_path, monkeypatch):
    _etat_vierge(monkeypatch)
    miroir = tmp_path / "reflexion.jsonl"
    miroir.write_text("", encoding="utf-8")
    monkeypatch.setattr(B, "_REFLEX_LOG", str(miroir))
    B._mirror_close()
    q = B.subscribe()
    try:
        B.publish("unique", {"n": 1}, topic="postal")
        time.sleep(2.0)
        recus = []
        while True:
            try:
                recus.append(json.loads(q.get_nowait()))
            except queue.Empty:
                break
        assert sum(1 for e in recus if e.get("kind") == "unique") == 1, recus
    finally:
        B.unsubscribe(q)
        B._mirror_close()
