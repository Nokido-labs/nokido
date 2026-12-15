"""NR 13/12 (owner « tu devrais le monitorer a chaque fois ») : `forge_job_watch_cli --ordre` suit une decision du tray
dans logs/ordres_bureau.jsonl, rend la main a la decision, dit l'attente epuisee, et ne lit jamais un journal illisible
comme « pas de decision ». Le garde du Monitor admet la forme, refuse un chemin."""
import json
import subprocess
import sys
from pathlib import Path

from tools import forge_job_watch_cli as W

_HOOK = Path(__file__).resolve().parents[2] / "tools" / "bash_guard.py"

OID = "ordre-3607ee7e82f5"


def _journal(p, evts):
    p.write_text("".join(json.dumps(e) + "\n" for e in evts), encoding="utf-8")


def _horloge(pas=1.0):
    t = [0.0]

    def h():
        t[0] += pas
        return t[0]
    return h


def test_rend_la_main_a_la_decision(tmp_path):
    j = tmp_path / "o.jsonl"
    _journal(j, [{"evenement": "depose", "id": OID, "action": "negociation-pare-feu"},
                 {"evenement": "depose", "id": "ordre-aaaaaaaaaaaa"},
                 {"evenement": "pris", "id": OID, "consommateur": "TRAY"},
                 {"evenement": "decide", "id": OID, "oui": True}])
    out = []
    assert W.surveiller_ordre(OID, journal=j, ecrire=out.append, horloge=_horloge(), dormir=lambda s: None) == 0
    assert len(out) == 3 and "oui=True" in out[-1] and all(OID in l for l in out)


def test_attente_epuisee_dite(tmp_path):
    j = tmp_path / "o.jsonl"
    _journal(j, [{"evenement": "depose", "id": OID}])
    out = []
    rc = W.surveiller_ordre(OID, max_s=5, journal=j, ecrire=out.append, horloge=_horloge(), dormir=lambda s: None)
    assert rc == 3 and "AUCUNE decision" in out[-1]


def test_journal_illisible_jamais_lu_comme_non(tmp_path):
    out = []
    rc = W.surveiller_ordre(OID, max_s=3, journal=tmp_path / "absent.jsonl", ecrire=out.append,
                            horloge=_horloge(), dormir=lambda s: None)
    assert rc == 3 and "ILLISIBLE" in out[0] and sum("ILLISIBLE" in l for l in out) == 1


def _verdict_monitor(commande):
    """bash_guard est un hook (il lit stdin et sort a l'import) : on le joue en sous-processus, comme ses NR."""
    p = subprocess.run([sys.executable, str(_HOOK)], capture_output=True, text=True, errors="replace", timeout=60,
                       input=json.dumps({"tool_name": "Monitor", "tool_input": {"command": commande}}))
    return p.returncode


def test_garde_monitor_admet_ordre_refuse_chemin():
    # CI ref 13/12 (cliquet test_chemins_profil_contenu_nr 279 > 278) : aucun chemin du profil machine en dur ;
    # la forme reste celle que bash_guard sanctionne (interpreteur Python + chemin du CLI), calculee a l'execution.
    cli = Path(__file__).resolve().parents[2] / "tools" / "forge_job_watch_cli.py"
    base = '"%s" "%s" ' % (Path(sys.executable).as_posix(), cli.as_posix())
    assert _verdict_monitor(base + "--ordre " + OID) == 0
    assert _verdict_monitor(base + "--ordre ../logs/x") == 2
