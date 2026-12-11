"""NR 08/12 : `--delegations --listen` branche le veilleur en PUSH sur `subscriptions/listen` (nokido://taches).

La notification est un signal : le veilleur RELIT, puis dit les transitions au format du sondage. Un flux refuse,
coupe ou une ressource absente se DIT (« PUSH indisponible ») et retombe sur le sondage. Aucun hub reel.
"""
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_job_watch_cli as W  # noqa: E402

PY = '"%USERPROFILE%/miniforge3/python.exe"'
CLI = '"%NOKIDO_ROOT%/tools/forge_job_watch_cli.py"'
TID = "job_aaaa1111_x"


def _base(tmp_path):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT, agent TEXT, status TEXT, from_agent TEXT, created_at REAL, "
              "progress_at REAL, result TEXT)")
    c.execute("INSERT INTO tasks VALUES (?, 'AGY', 'pending', 'claude', 1.0, NULL, NULL)", (TID,))
    c.commit()
    c.close()
    return db


def _passer(db, statut):
    c = sqlite3.connect(db)
    c.execute("UPDATE tasks SET status = ?", (statut,))
    c.commit()
    c.close()


def _trame(objet):
    return ["event: message\n", "data: %s\n" % json.dumps(objet), "\n"]


def _ack(uris=("nokido://taches",)):
    return _trame({"jsonrpc": "2.0", "method": "notifications/subscriptions/acknowledged",
                   "params": {"notifications": {"resourceSubscriptions": list(uris)} if uris else {}}})


MAJ = _trame({"jsonrpc": "2.0", "method": "notifications/resources/updated",
              "params": {"uri": "nokido://taches"}})


class Horloge:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.t += s


def _suivre(db, ouvrir, relire=None, h=None, max_s=100):
    h = h or Horloge()
    lignes = []
    rc = W.ecouter_delegations(db=db, de="claude", gel_s=300, max_s=max_s, intervalle=20, ecrire=lignes.append,
                               horloge=h, dormir=h.dormir, ouvrir_flux=ouvrir,
                               relire=relire or (lambda: {"etat": "FRAIS"}))
    assert rc == 0
    return lignes


def test_une_notification_relit_puis_dit_la_transition(tmp_path):
    db, h, relectures = _base(tmp_path), Horloge(), []

    def flux():
        yield from _ack()
        _passer(db, "running")
        yield from MAJ
        h.t += 1000

        yield ": keepalive\n"

    def relire():
        relectures.append(1)
        return {"etat": "FRAIS"}

    lignes = _suivre(db, flux, relire, h)
    assert len([l for l in lignes if "%s STATUT pending -> running" % TID in l]) == 1
    assert relectures, "la ressource doit etre relue"
    assert not [l for l in lignes if "PUSH indisponible" in l]


def test_flux_coupe_dit_et_retombe_sur_le_sondage_borne(tmp_path):
    db, h, essais = _base(tmp_path), Horloge(), []

    def ouvrir():
        essais.append(1)
        yield from _ack()
        raise ConnectionResetError("coupe")

    def dormir(s):
        h.t += s
        _passer(db, "running")

    h.dormir = dormir
    lignes = _suivre(db, ouvrir, h=h, max_s=600)
    assert [l for l in lignes if l.startswith("PUSH indisponible : ConnectionResetError")]
    assert [l for l in lignes if "STATUT pending -> running" in l], "le sondage de repli doit voir la transition"
    assert len(essais) == W._PUSH_ESSAIS
    assert len([l for l in lignes if "PUSH abandonne" in l]) == 1


def test_ressource_non_honoree_ou_absente_est_dite(tmp_path):
    db = _base(tmp_path)
    lignes = _suivre(db, lambda: iter(_ack(())))
    assert [l for l in lignes if l.startswith("PUSH indisponible : ressource non honoree")]
    lignes = _suivre(db, lambda: iter(_ack() + MAJ), relire=lambda: {"etat": "ABSENT"})
    assert [l for l in lignes if l.startswith("PUSH indisponible : ") and "ABSENT" in l]


def test_la_cause_ne_porte_jamais_le_jeton(tmp_path):
    def ouvrir():
        raise ValueError("Bearer SECRET-XYZ")

    lignes = _suivre(_base(tmp_path), ouvrir)
    assert lignes and not [l for l in lignes if "SECRET-XYZ" in l]


def test_gel_juge_localement_sur_un_flux_muet(tmp_path):
    db, h = _base(tmp_path), Horloge()
    c = sqlite3.connect(db)
    c.execute("UPDATE tasks SET status='running', progress_at=?", (h.t - 400,))
    c.commit()
    c.close()

    def flux():
        yield from _ack()
        yield ": keepalive\n"
        h.t += 1000
        yield ": keepalive\n"

    lignes = _suivre(db, flux, h=h)
    assert len([l for l in lignes if " GEL " in l]) == 1


def test_main_listen_et_gel_par_defaut_300(monkeypatch):
    vu = {}
    monkeypatch.setattr(W, "ecouter_delegations", lambda **k: vu.update(k) or 0)
    assert W.main(["--delegations", "--listen", "--de", "claude"]) == 0
    assert vu["gel_s"] == 300 and vu["de"] == "claude"
    assert W.main(["--job", "job_x", "--listen"]) == 2
    assert W.main(["--delegations", "--listen", "--barriere"]) == 2


def _rc(commande):
    charge = json.dumps({"tool_name": "Monitor", "tool_input": {"command": commande}})
    return subprocess.run([sys.executable, str(ROOT / "tools" / "bash_guard.py")], input=charge,
                          capture_output=True, text=True, timeout=60).returncode


def test_bash_guard_accepte_listen_et_refuse_l_arbitraire():
    assert _rc(f"{PY} {CLI} --delegations --listen") == 0
    assert _rc(f"{PY} {CLI} --delegations --de CLAUDE --listen --gel-s 300") == 0
    assert _rc(f"{PY} {CLI} --delegations --listen && del x") == 2
    assert _rc(f"{PY} {CLI} --job job_x --listen") == 2
    assert _rc("del x") == 2
